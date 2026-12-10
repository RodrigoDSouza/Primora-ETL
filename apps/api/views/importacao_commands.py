
import logging
from uuid import UUID

from django.conf import settings
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db import DatabaseError
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.etl.forms import UploadForm
from apps.etl.models import ArquivoImportado, ExecucaoETL
from apps.etl.services.audit import AuditContext
from apps.etl.services.import_access import ImportAccessContext
from apps.etl.services.imports import (
    build_prevalidation_report,
    confirm_import,
    preview_original_rows,
    preview_rows,
    receive_upload,
)
from apps.etl.services.imports import prevalidate as prevalidate_import
from apps.etl.services.readers import ImportValidationError

logger = logging.getLogger(__name__)


def import_payload(arquivo):
    """Representação pública dos metadados da importação."""
    return {
        "id": str(arquivo.pk),
        "nome_original": arquivo.nome_original,
        "formato": arquivo.formato,
        "tamanho_bytes": arquivo.tamanho_bytes,
        "status_validacao": arquivo.status_validacao,
        "mensagem_validacao": arquivo.mensagem_validacao,
        "colunas": arquivo.colunas,
        "total_linhas": arquivo.total_linhas,
        "abas": arquivo.abas,
        "aba_selecionada": arquivo.aba_selecionada,
    }


class ImportacaoCommandView(APIView):
    permission_classes = [IsAuthenticated]

    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def owned_file(self, pk):
        try:
            identifier = UUID(str(pk))
        except (ValueError, TypeError, AttributeError):
            raise NotFound() from None

        return get_object_or_404(
            ArquivoImportado.objects.filter(usuario=self.request.user),
            pk=identifier,
        )


class ImportacaoUploadView(ImportacaoCommandView):
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        # O handler interrompe uploads acima do limite configurado.
        request_data = request.data

        if getattr(request._request, "upload_too_large", False):
            return Response(
                {"detail": "O arquivo excede o limite de tamanho permitido."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        form = UploadForm(data=request_data, files=request._request.FILES)

        if not form.is_valid():
            errors = {
                field: [str(error) for error in messages]
                for field, messages in form.errors.items()
            }
            raise ValidationError(errors)

        try:
            arquivo = receive_upload(
                user=request.user,
                uploaded_file=form.cleaned_data["arquivo"],
                delimiter=form.cleaned_data["delimitador"],
                sheet_name=form.cleaned_data["aba"] or None,
                audit_context=AuditContext.for_user(request.user),
            )
        except ImportValidationError as exc:
            raise ValidationError({"arquivo": [str(exc)]}) from exc
        except (OSError, DatabaseError) as exc:
            logger.error(
                "Falha ao receber arquivo pela API (%s).",
                type(exc).__name__,
            )
            return Response(
                {"detail": "Não foi possível receber o arquivo. Tente novamente."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            import_payload(arquivo),
            status=status.HTTP_201_CREATED,
        )


class ImportacaoUploadTemporarioView(APIView):
    """Recebe uma importação sem conta e devolve a credencial uma única vez."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "temporary_import"
    parser_classes = [MultiPartParser, FormParser]

    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def post(self, request):
        request_data = request.data
        if getattr(request._request, "upload_too_large", False):
            return Response(
                {"detail": "O arquivo excede o limite de tamanho permitido."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )

        form = UploadForm(data=request_data, files=request._request.FILES)
        if not form.is_valid():
            errors = {
                field: [str(error) for error in messages]
                for field, messages in form.errors.items()
            }
            raise ValidationError(errors)

        try:
            arquivo, secret = receive_upload(
                user=None,
                uploaded_file=form.cleaned_data["arquivo"],
                delimiter=form.cleaned_data["delimitador"],
                sheet_name=form.cleaned_data["aba"] or None,
                audit_context=AuditContext.temporary(),
                return_temporary_secret=True,
            )
        except ImportValidationError as exc:
            raise ValidationError({"arquivo": [str(exc)]}) from exc
        except (OSError, DatabaseError) as exc:
            logger.error(
                "Falha ao receber importação temporária (%s).",
                type(exc).__name__,
            )
            return Response(
                {"detail": "Não foi possível receber o arquivo. Tente novamente."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        response = Response(
            {**import_payload(arquivo), "access_token": secret},
            status=status.HTTP_201_CREATED,
        )
        response["Cache-Control"] = "no-store, private"
        response["Pragma"] = "no-cache"
        return response


class ImportacaoPrevalidarTemporariaView(APIView):
    """Pré-valida somente o arquivo associado à credencial apresentada."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "temporary_import"

    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def post(self, request, pk):
        try:
            identifier = UUID(str(pk))
        except (ValueError, TypeError, AttributeError):
            raise NotFound() from None

        secret = request.headers.get("X-Import-Access", "")
        try:
            access_context = ImportAccessContext.for_temporary_secret(
                arquivo_id=identifier,
                secret=secret,
            )
        except (DjangoPermissionDenied, ValueError, TypeError):
            raise PermissionDenied("Credencial temporária inválida ou expirada.") from None

        serializer = SheetSelectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            arquivo = prevalidate_import(
                arquivo_id=access_context.arquivo.pk,
                access_context=access_context,
                sheet_name=serializer.validated_data["aba"],
            )
        except DjangoPermissionDenied:
            raise PermissionDenied("Credencial temporária inválida ou expirada.") from None
        except ImportValidationError as exc:
            raise ValidationError({"aba": [str(exc)]}) from exc

        response = Response(import_payload(arquivo))
        response["Cache-Control"] = "no-store, private"
        response["Pragma"] = "no-cache"
        return response


class ImportacaoPreviewTemporariaView(APIView):
    """Entrega a prévia do original somente mediante a credencial do arquivo."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "temporary_import"

    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def get(self, request, pk):
        try:
            identifier = UUID(str(pk))
        except (ValueError, TypeError, AttributeError):
            raise NotFound() from None

        secret = request.headers.get("X-Import-Access", "")
        try:
            access_context = ImportAccessContext.for_temporary_secret(
                arquivo_id=identifier,
                secret=secret,
            )
            records = preview_original_rows(
                arquivo_id=identifier,
                access_context=access_context,
            )
            validation_report = build_prevalidation_report(
                arquivo_id=identifier,
                access_context=access_context,
            )
        except DjangoPermissionDenied:
            raise PermissionDenied("Credencial temporária inválida ou expirada.") from None
        except ImportValidationError as exc:
            raise ValidationError({"detail": str(exc)}) from exc

        arquivo = access_context.arquivo
        response = Response(
            {
                "arquivo_id": str(arquivo.pk),
                "status_validacao": arquivo.status_validacao,
                "total_linhas": arquivo.total_linhas,
                "limite_previa": settings.ETL_PREVIEW_LIMIT,
                "colunas": arquivo.colunas,
                "registros": records,
                "validacao": validation_report,
            }
        )
        response["Cache-Control"] = "no-store, private"
        response["Pragma"] = "no-cache"
        return response


class SheetSelectionSerializer(serializers.Serializer):
    aba = serializers.CharField(max_length=255, allow_blank=False)


class ImportacaoPrevalidarView(ImportacaoCommandView):
    def post(self, request, pk):
        arquivo = self.owned_file(pk)

        serializer = SheetSelectionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            prevalidate_import(
                arquivo_id=arquivo.pk,
                user=request.user,
                sheet_name=serializer.validated_data["aba"],
            )
        except ImportValidationError as exc:
            raise ValidationError({"aba": [str(exc)]}) from exc

        arquivo.refresh_from_db()

        return Response(import_payload(arquivo))


class ImportacaoConfirmarView(ImportacaoCommandView):
    def post(self, request, pk):
        arquivo = self.owned_file(pk)

        try:
            execucao = confirm_import(
                arquivo_id=arquivo.pk,
                user=request.user,
                audit_context=AuditContext.for_user(request.user),
            )
        except ImportValidationError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        except DatabaseError as exc:
            logger.error(
                "Falha ao confirmar importação pela API (%s).",
                type(exc).__name__,
            )
            return Response(
                {"detail": "Não foi possível confirmar a importação."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if execucao is None:
            arquivo.refresh_from_db()
            return Response(
                {
                    "detail": arquivo.mensagem_validacao
                    or "A importação não pôde ser concluída."
                },
                status=status.HTTP_409_CONFLICT,
            )

        if execucao.status == ExecucaoETL.Status.FALHOU:
            return Response(
                {
                    "detail": "A importação não foi concluída. Nenhum lote parcial foi preservado.",
                    "execucao_id": str(execucao.pk),
                },
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            {
                "arquivo_id": str(arquivo.pk),
                "execucao_id": str(execucao.pk),
                "status": execucao.status,
                "total_linhas": execucao.total_linhas,
            }
        )


class ImportacaoPreviewView(ImportacaoCommandView):
    def get(self, request, pk):
        arquivo = self.owned_file(pk)

        execucao = arquivo.execucoes.filter(
            tipo=ExecucaoETL.Tipo.IMPORTACAO,
            status=ExecucaoETL.Status.CONCLUIDO,
        ).first()

        rows = preview_rows(arquivo, execucao)
        records = [
            dict(zip(arquivo.colunas, row, strict=True))
            for row in rows
        ]

        return Response(
            {
                "arquivo_id": str(arquivo.pk),
                "status_validacao": arquivo.status_validacao,
                "total_linhas": arquivo.total_linhas,
                "limite_previa": settings.ETL_PREVIEW_LIMIT,
                "colunas": arquivo.colunas,
                "registros": records,
            }
        )
