"""Adapters over the existing Gold/export services; no ETL rules live here."""

from functools import partial

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.http import HttpResponse
from django.http.response import content_disposition_header
from django.utils.decorators import method_decorator
from rest_framework import generics
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.response import Response

from apps.api.pagination import ApiPagination
from apps.api.parsers import StrictJSONParser
from apps.api.serializers.gold import (
    INDICATOR_FIELDS,
    ExportInputSerializer,
    GoldFilterSerializer,
    GoldRecordSerializer,
    public_export_projection,
)
from apps.api.serializers.processamento import public_counts
from apps.etl.models import ArquivoImportado, ExecucaoETL
from apps.etl.services import exports, gold

from .base import OwnedReadOnlyMixin, UUIDLookupMixin


class GoldConflict(APIException):
    status_code = 409
    default_detail = {
        "erro": {
            "codigo": "gold_incompativel",
            "mensagem": "Execucao, evidencias ou limites incompativeis com a operacao Gold.",
        }
    }


class GoldBaseView(OwnedReadOnlyMixin, UUIDLookupMixin, generics.GenericAPIView):
    pagination_class = ApiPagination

    def get_queryset(self):
        return (
            ExecucaoETL.objects.filter(arquivo__usuario=self.request.user)
            .select_related("arquivo")
            .only(
                "id",
                "arquivo_id",
                "arquivo__id",
                "arquivo__usuario_id",
            )
        )

    def handle_exception(self, exc):
        if isinstance(exc, DjangoValidationError):
            exc = GoldConflict()
        elif isinstance(exc, (ExecucaoETL.DoesNotExist, ArquivoImportado.DoesNotExist)):
            exc = NotFound()
        return super().handle_exception(exc)


class ExecucaoGoldView(GoldBaseView):
    serializer_class = GoldRecordSerializer

    def get(self, request, *args, **kwargs):
        execution = self.get_object()
        params = request.query_params
        if any(len(params.getlist(key)) != 1 for key in params):
            raise ValidationError({"detail": "Filtros nao podem ser repetidos."})
        filters = GoldFilterSerializer(data=params.dict())
        filters.is_valid(raise_exception=True)
        values = filters.validated_data
        projection = gold.project_gold(execucao_id=execution.pk, user=request.user)
        records = projection["registros"]
        if "cliente" in values:
            records = [
                row for row in records if row["valores_efetivos"]["id_cliente"] == values["cliente"]
            ]
        if "elegivel" in values:
            records = [row for row in records if row["elegivel"] == (values["elegivel"] == "true")]
        page = self.paginate_queryset(records)
        response = self.get_paginated_response(self.get_serializer(page, many=True).data)
        response.data.update(
            {
                "execucao_id": projection["execucao_id"],
                "arquivo_id": projection["arquivo_id"],
                "versao_politica": projection["versao_politica"],
                "sha256_gold": projection["sha256_projecao"],
                "indicadores": public_counts(projection["indicadores"], INDICATOR_FIELDS),
            }
        )
        return response


@method_decorator(transaction.non_atomic_requests, name="dispatch")
class ExecucaoExportView(GoldBaseView):
    http_method_names = ["post", "options"]
    parser_classes = [StrictJSONParser]
    serializer_class = ExportInputSerializer

    def post(self, request, *args, **kwargs):
        execution = self.get_object()
        if request.query_params:
            raise ValidationError(
                {"detail": "Use somente o corpo JSON, sem parametros de consulta."}
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        # The public hash pins what the caller saw, without exposing the internal
        # evidence/dependency reference. The service receives its exact real cut.
        projection = gold.project_gold(execucao_id=execution.pk, user=request.user)
        if projection["sha256_projecao"] != values["sha256_gold"]:
            return Response(
                {
                    "erro": {
                        "codigo": "referencia_desatualizada",
                        "mensagem": "A Gold mudou. Consulte novamente antes de exportar.",
                    }
                },
                status=409,
            )
        if (
            not values["somente_elegiveis"]
            and projection["indicadores"]["nao_elegiveis"] > 0
        ):
            return Response(
                {
                    "erro": {
                        "codigo": "pendencias_bloqueantes",
                        "mensagem": (
                            "A exportação integral está bloqueada enquanto houver registros "
                            "com pendências bloqueantes. Resolva as pendências ou exporte "
                            "somente os registros elegíveis."
                        ),
                        "registros_bloqueados": projection["indicadores"]["nao_elegiveis"],
                    }
                },
                status=409,
            )
        artifact = exports.export_gold(
            execucao_id=execution.pk,
            user=request.user,
            formato=values["formato"],
            referencia_gold=projection["referencia"],
            somente_elegiveis=values["somente_elegiveis"],
            projection_policy=partial(
                public_export_projection, expected_sha256=values["sha256_gold"]
            ),
        )
        response = HttpResponse(artifact.conteudo, content_type=artifact.content_type)
        response["Content-Disposition"] = content_disposition_header(True, artifact.nome_arquivo)
        response["Content-Length"] = str(len(artifact.conteudo))
        response["Content-Security-Policy"] = "sandbox"
        response["X-Exportacao-Id"] = artifact.recibo["evento_id"]
        response["X-Conteudo-SHA256"] = artifact.sha256
        response["X-Gold-SHA256"] = artifact.recibo["sha256_gold"]
        response["X-Registros-Exportados"] = str(artifact.recibo["quantidade_exportada"])
        response["X-Registros-Excluidos"] = str(artifact.recibo["quantidade_excluida"])
        return response
