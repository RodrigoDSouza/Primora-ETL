"""Consulta paginada da revisão direta na tela Carga."""

from uuid import UUID

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache

from django.db.models import (
    Case,
    CharField,
    Count,
    Exists,
    F,
    OuterRef,
    Prefetch,
    Q,
    Subquery,
    Value,
    When,
)
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.pagination import ApiPagination
from apps.api.parsers import StrictJSONParser
from apps.api.permissions import IsResourceOwner
from apps.etl.models import (
    AvaliacaoRegistro,
    ClienteTratado,
    ExecucaoETL,
    ResultadoValidacao,
    RevisaoRegistro,
)

from .base import OwnedReadOnlyMixin
from apps.api.serializers.carga_direta import (
    CorrecaoDiretaInputSerializer,
    DetalheRegistroCargaDiretaSerializer,
    RegistroCargaDiretaSerializer,
    RevalidacaoDiretaInputSerializer,
    RevisaoDiretaCriadaSerializer,
)


class CargaDiretaPagination(ApiPagination):
    page_size = 25


class ExecucaoRegistrosCargaDiretaView(OwnedReadOnlyMixin, APIView):
    """Lista registros e situação operacional da revisão direta."""

    pagination_class = CargaDiretaPagination
    http_method_names = ["get", "head", "options"]

    def get(self, request, pk):
        try:
            execution_id = UUID(str(pk))
        except (ValueError, TypeError, AttributeError):
            raise NotFound() from None

        execution = get_object_or_404(
            ExecucaoETL.objects.select_related("arquivo", "execucao_origem").filter(
                pk=execution_id,
                arquivo__usuario=request.user,
                usuario=request.user,
                tipo=ExecucaoETL.Tipo.TRATAMENTO,
                status__in=(
                    ExecucaoETL.Status.CONCLUIDO,
                    ExecucaoETL.Status.CONCLUIDO_COM_ALERTAS,
                ),
                execucao_origem__tipo=ExecucaoETL.Tipo.IMPORTACAO,
                execucao_origem__status=ExecucaoETL.Status.CONCLUIDO,
            )
        )
        if execution.execucao_origem_id is None or execution.execucao_origem.arquivo_id != execution.arquivo_id:
            raise NotFound()

        params = request.query_params
        if set(params) - {"situacao", "page"} or any(
            len(params.getlist(key)) != 1 for key in params
        ):
            raise ValidationError(
                {"detail": "Use somente situacao e page, sem parâmetros repetidos."}
            )
        situation = params.get("situacao", "todos")
        if situation not in {"todos", "pendente", "resolvido"}:
            raise ValidationError(
                {"situacao": "Informe todos, pendente ou resolvido."}
            )

        latest_revision = RevisaoRegistro.objects.filter(
            execucao_id=execution.pk, cliente_id=OuterRef("pk")
        ).order_by("-versao", "-criado_em", "-pk")
        latest_assessment = AvaliacaoRegistro.objects.filter(
            execucao_id=execution.pk, cliente_id=OuterRef("pk")
        ).order_by("-criado_em", "-pk")
        has_original_error = ResultadoValidacao.objects.filter(
            execucao_id=execution.pk,
            cliente_id=OuterRef("pk"),
            severidade=ResultadoValidacao.Severidade.ERRO,
        )

        records = (
            ClienteTratado.objects.filter(
                execucao_id=execution.pk,
                execucao__arquivo__usuario=request.user,
                registro_bruto__execucao_id=execution.execucao_origem_id,
                registro_bruto__execucao__arquivo_id=execution.arquivo_id,
            )
            .annotate(
                api_ultima_revisao_id=Subquery(latest_revision.values("pk")[:1]),
                api_ultima_avaliacao_id=Subquery(latest_assessment.values("pk")[:1]),
                api_avaliacao_revisao_id=Subquery(
                    latest_assessment.values("revisao_id")[:1]
                ),
                api_avaliacao_situacao=Subquery(
                    latest_assessment.values("situacao")[:1]
                ),
                api_tem_erro_original=Exists(has_original_error),
            )
            .annotate(
                situacao=Case(
                    When(
                        Q(api_ultima_revisao_id__isnull=False)
                        & (
                            Q(api_avaliacao_revisao_id__isnull=True)
                            | ~Q(api_avaliacao_revisao_id=F("api_ultima_revisao_id"))
                        ),
                        then=Value("pendente"),
                    ),
                    When(
                        api_avaliacao_situacao=AvaliacaoRegistro.Situacao.PENDENTE,
                        then=Value("pendente"),
                    ),
                    When(
                        api_avaliacao_situacao__in=(
                            AvaliacaoRegistro.Situacao.RESOLVIDO,
                            AvaliacaoRegistro.Situacao.RESOLVIDO_COM_ALERTAS,
                        ),
                        then=Value("resolvido"),
                    ),
                    When(api_tem_erro_original=True, then=Value("pendente")),
                    default=Value("resolvido"),
                    output_field=CharField(),
                )
            )
            .select_related("registro_bruto")
            .prefetch_related(
                Prefetch(
                    "revisoes_diretas",
                    queryset=RevisaoRegistro.objects.filter(execucao=execution).order_by(
                        "-versao", "-criado_em", "-pk"
                    ),
                    to_attr="api_revisoes_ordenadas",
                ),
                Prefetch(
                    "avaliacoes_revisao",
                    queryset=AvaliacaoRegistro.objects.filter(execucao=execution).order_by(
                        "-criado_em", "-pk"
                    ),
                    to_attr="api_avaliacoes_ordenadas",
                ),
                Prefetch(
                    "validacoes",
                    queryset=ResultadoValidacao.objects.filter(execucao=execution).order_by(
                        "campo", "codigo_regra", "pk"
                    ),
                    to_attr="api_validacoes_atuais",
                ),
            )
            .order_by("registro_bruto__numero_linha", "pk")
        )

        counts = records.aggregate(
            todos=Count("pk"),
            pendentes=Count("pk", filter=Q(situacao="pendente")),
            resolvidos=Count("pk", filter=Q(situacao="resolvido")),
        )
        filtered = records if situation == "todos" else records.filter(situacao=situation)

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(filtered, request, view=self)
        for client in page:
            revisions = getattr(client, "api_revisoes_ordenadas", [])
            assessments = getattr(client, "api_avaliacoes_ordenadas", [])
            client.api_revisao_atual = revisions[0] if revisions else None
            client.api_avaliacao_atual = assessments[0] if assessments else None

        response = paginator.get_paginated_response(
            RegistroCargaDiretaSerializer(page, many=True).data
        )
        response.data["execucao_id"] = str(execution.pk)
        response.data["situacao_selecionada"] = situation
        response.data["contadores"] = counts
        return response



class ExecucaoRegistroCargaDiretaDetailView(OwnedReadOnlyMixin, APIView):
    """Detalha um registro da Carga, incluindo histórico de correções."""

    http_method_names = ["get", "head", "options"]

    def get(self, request, pk, cliente_id):
        try:
            execution_id = UUID(str(pk))
        except (ValueError, TypeError, AttributeError):
            raise NotFound() from None

        execution = get_object_or_404(
            ExecucaoETL.objects.select_related("arquivo", "execucao_origem").filter(
                pk=execution_id,
                arquivo__usuario=request.user,
                usuario=request.user,
                tipo=ExecucaoETL.Tipo.TRATAMENTO,
                status__in=(
                    ExecucaoETL.Status.CONCLUIDO,
                    ExecucaoETL.Status.CONCLUIDO_COM_ALERTAS,
                ),
                execucao_origem__tipo=ExecucaoETL.Tipo.IMPORTACAO,
                execucao_origem__status=ExecucaoETL.Status.CONCLUIDO,
            )
        )
        if (
            execution.execucao_origem_id is None
            or execution.execucao_origem.arquivo_id != execution.arquivo_id
        ):
            raise NotFound()

        latest_revision = RevisaoRegistro.objects.filter(
            execucao=execution, cliente_id=OuterRef("pk")
        ).order_by("-versao", "-criado_em", "-pk")
        latest_assessment = AvaliacaoRegistro.objects.filter(
            execucao=execution, cliente_id=OuterRef("pk")
        ).order_by("-criado_em", "-pk")
        has_original_error = ResultadoValidacao.objects.filter(
            execucao=execution,
            cliente_id=OuterRef("pk"),
            severidade=ResultadoValidacao.Severidade.ERRO,
        )
        client = (
            ClienteTratado.objects.filter(
                pk=cliente_id,
                execucao=execution,
                execucao__arquivo__usuario=request.user,
                registro_bruto__execucao_id=execution.execucao_origem_id,
                registro_bruto__execucao__arquivo_id=execution.arquivo_id,
            )
            .annotate(
                api_ultima_revisao_id=Subquery(latest_revision.values("pk")[:1]),
                api_avaliacao_revisao_id=Subquery(latest_assessment.values("revisao_id")[:1]),
                api_avaliacao_situacao=Subquery(latest_assessment.values("situacao")[:1]),
                api_tem_erro_original=Exists(has_original_error),
            )
            .annotate(
                situacao=Case(
                    When(
                        Q(api_ultima_revisao_id__isnull=False)
                        & (
                            Q(api_avaliacao_revisao_id__isnull=True)
                            | ~Q(api_avaliacao_revisao_id=F("api_ultima_revisao_id"))
                        ),
                        then=Value("pendente"),
                    ),
                    When(api_avaliacao_situacao=AvaliacaoRegistro.Situacao.PENDENTE,
                         then=Value("pendente")),
                    When(api_avaliacao_situacao__in=(
                        AvaliacaoRegistro.Situacao.RESOLVIDO,
                        AvaliacaoRegistro.Situacao.RESOLVIDO_COM_ALERTAS,
                    ), then=Value("resolvido")),
                    When(api_tem_erro_original=True, then=Value("pendente")),
                    default=Value("resolvido"),
                    output_field=CharField(),
                )
            )
            .select_related("registro_bruto")
            .prefetch_related(
                Prefetch(
                    "revisoes_diretas",
                    queryset=RevisaoRegistro.objects.filter(execucao=execution).select_related(
                        "usuario"
                    ).order_by("versao", "criado_em", "pk"),
                    to_attr="api_historico_revisoes",
                ),
                Prefetch(
                    "avaliacoes_revisao",
                    queryset=AvaliacaoRegistro.objects.filter(execucao=execution).order_by(
                        "-criado_em", "-pk"
                    ),
                    to_attr="api_avaliacoes_ordenadas",
                ),
                Prefetch(
                    "validacoes",
                    queryset=ResultadoValidacao.objects.filter(execucao=execution).order_by(
                        "campo", "codigo_regra", "pk"
                    ),
                    to_attr="api_validacoes_atuais",
                ),
            )
            .first()
        )
        if client is None:
            raise NotFound()
        revisions = getattr(client, "api_historico_revisoes", [])
        assessments = getattr(client, "api_avaliacoes_ordenadas", [])
        client.api_revisao_atual = revisions[-1] if revisions else None
        client.api_avaliacao_atual = assessments[0] if assessments else None

        return Response(DetalheRegistroCargaDiretaSerializer(client).data)



class CargaDiretaWriteMixin:
    permission_classes = [IsAuthenticated, IsResourceOwner]
    parser_classes = [StrictJSONParser]

    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def handle_exception(self, exc):
        if isinstance(exc, DjangoValidationError):
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            exc = ValidationError(detail)
        elif isinstance(exc, DjangoPermissionDenied):
            exc = PermissionDenied()
        return super().handle_exception(exc)

    def execution(self, request, pk):
        try:
            execution_id = UUID(str(pk))
        except (ValueError, TypeError, AttributeError):
            raise NotFound() from None
        execution = get_object_or_404(
            ExecucaoETL.objects.select_related("arquivo", "execucao_origem").filter(
                pk=execution_id,
                arquivo__usuario=request.user,
                usuario=request.user,
                tipo=ExecucaoETL.Tipo.TRATAMENTO,
                status__in=(
                    ExecucaoETL.Status.CONCLUIDO,
                    ExecucaoETL.Status.CONCLUIDO_COM_ALERTAS,
                ),
                execucao_origem__tipo=ExecucaoETL.Tipo.IMPORTACAO,
                execucao_origem__status=ExecucaoETL.Status.CONCLUIDO,
            )
        )
        if (
            execution.execucao_origem_id is None
            or execution.execucao_origem.arquivo_id != execution.arquivo_id
        ):
            raise NotFound()
        self.check_object_permissions(request, execution)
        return execution


class RegistroCargaDiretaCorrecaoView(CargaDiretaWriteMixin, APIView):
    """Registra correção versionada sem alterar o snapshot original."""

    http_method_names = ["post", "options"]

    def post(self, request, pk, cliente_id):
        execution = self.execution(request, pk)
        client = get_object_or_404(
            ClienteTratado.objects.filter(
                pk=cliente_id,
                execucao=execution,
                registro_bruto__execucao_id=execution.execucao_origem_id,
                registro_bruto__execucao__arquivo_id=execution.arquivo_id,
            )
        )
        self.check_object_permissions(request, client)
        serializer = CorrecaoDiretaInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        from apps.etl.services.direct_corrections import registrar_correcao_direta

        revision = registrar_correcao_direta(
            cliente_id=client.pk,
            user=request.user,
            valores=serializer.validated_data["valores"],
        )
        return Response(RevisaoDiretaCriadaSerializer(revision).data, status=201)


class ExecucaoCargaDiretaRevalidarView(CargaDiretaWriteMixin, APIView):
    """Solicita revalidação integral do lote para a revisão mais recente."""

    http_method_names = ["post", "options"]

    def post(self, request, pk):
        execution = self.execution(request, pk)
        serializer = RevalidacaoDiretaInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        from apps.etl.services.direct_validation import revalidar_lote_correcao_direta

        result = revalidar_lote_correcao_direta(
            execucao_id=execution.pk,
            user=request.user,
            revisao_id=serializer.validated_data["revisao_id"],
        )
        return Response(
            {
                "lote_id": result["lote_id"],
                "execucao_id": result["execucao_id"],
                "total_registros": result["total_registros"],
                "pendentes": result["pendentes"],
                "resolvidos": result["resolvidos"],
                "resolvidos_com_alertas": result["resolvidos_com_alertas"],
            }
        )
