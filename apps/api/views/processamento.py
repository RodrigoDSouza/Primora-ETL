"""Adaptadores REST sem duplicação das regras de transformação."""

import logging
from uuid import UUID

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db import DatabaseError, transaction
from django.db.models import Exists, F, OuterRef, Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.response import Response

from apps.api.pagination import ApiPagination
from apps.api.parsers import StrictJSONParser
from apps.api.serializers.processamento import (
    ProcessamentoInputSerializer,
    RegistroResultadoSerializer,
    ResultadoExecucaoSerializer,
    public_error,
)
from apps.etl.models import (
    AlteracaoAuditada,
    ArquivoImportado,
    ClienteTratado,
    EventoAuditoria,
    ExecucaoETL,
    PendenciaRevisao,
    RegistroBruto,
    ResultadoValidacao,
)
from apps.etl.services.audit import AuditContext
from apps.etl.services.failures import (
    DEPENDENCY_UNAVAILABLE,
    classify_failure,
    execution_failure_code,
    sqlstate,
)
from apps.etl.services.processing import process_import
from apps.etl.services.readers import ImportValidationError

from .base import OwnedReadOnlyMixin
from .importacao_commands import ImportacaoCommandView

logger = logging.getLogger(__name__)


def execution_response(execution, *, error_code=None):
    payload = dict(ResultadoExecucaoSerializer(execution).data)
    response_status = status.HTTP_200_OK
    if error_code:
        payload["erro"] = public_error(error_code)
        response_status = status.HTTP_409_CONFLICT
    elif execution.status == ExecucaoETL.Status.FALHOU:
        response_status = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if execution_failure_code(execution) == DEPENDENCY_UNAVAILABLE
            else status.HTTP_500_INTERNAL_SERVER_ERROR
        )
    elif execution.status == ExecucaoETL.Status.EXECUTANDO:
        response_status = status.HTTP_202_ACCEPTED
    return Response(payload, status=response_status)


class ProcessingErrorsMixin:
    def handle_exception(self, exc):
        # Não alterar o contrato do handler global das APIs anteriores.
        if isinstance(exc, DatabaseError):
            logger.error("Falha REST de processamento (%s).", type(exc).__name__)
            code = classify_failure(exc)
            http_status = 503 if code == DEPENDENCY_UNAVAILABLE else 500
            if sqlstate(exc) == "55P03":
                code, http_status = "processamento_em_andamento", 409
            exc = APIException({"erro": public_error(code)})
            exc.status_code = http_status
        elif not isinstance(exc, (APIException, Http404, DjangoPermissionDenied)):
            logger.error("Falha REST de processamento (%s).", type(exc).__name__)
            exc = APIException({"erro": public_error("falha_tecnica")})
        return super().handle_exception(exc)


class ImportacaoProcessarView(ProcessingErrorsMixin, ImportacaoCommandView):
    parser_classes = [StrictJSONParser]

    def post(self, request, pk):
        arquivo = self.owned_file(pk)
        serializer = ProcessamentoInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        # Mesmo bloqueio do serviço: validação e chamada não podem disputar com
        # outro POST que crie uma nova rodada entre elas.
        with transaction.atomic():
            arquivo = get_object_or_404(
                ArquivoImportado.objects.select_for_update(nowait=True).filter(
                    usuario=request.user
                ),
                pk=arquivo.pk,
            )
            previous = values.get("execucao_anterior_id")
            source = arquivo.execucoes.filter(
                tipo=ExecucaoETL.Tipo.IMPORTACAO,
                status=ExecucaoETL.Status.CONCLUIDO,
                usuario=request.user,
            ).first()
            if previous is not None:
                prior = get_object_or_404(
                    ExecucaoETL.objects.filter(arquivo__usuario=request.user), pk=previous
                )
                if (
                    prior.arquivo_id != arquivo.pk
                    or prior.tipo != ExecucaoETL.Tipo.TRATAMENTO
                    or source is None
                    or prior.execucao_origem_id != source.pk
                    or prior.usuario_id != request.user.pk
                ):
                    raise ValidationError(
                        {"execucao_anterior_id": ["Tratamento incompatível com esta importação."]}
                    )
            if arquivo.status_validacao != ArquivoImportado.Status.IMPORTADO or source is None:
                return Response({"erro": public_error("estado_incompativel")}, status=409)
            latest = source.tratamentos.order_by("-iniciado_em", "-pk").first()
            if not values["reprocessar"] and latest is not None:
                return execution_response(
                    latest,
                    error_code=(
                        "reprocessamento_exigido"
                        if latest.status == ExecucaoETL.Status.FALHOU
                        else None
                    ),
                )
            if previous is not None and latest is not None and latest.pk != previous:
                # Somente repetição da rodada diretamente produzida pela referência.
                # Uma requisição antiga não representa rodadas posteriores.
                if latest.eventos_auditoria.filter(
                    operacao=EventoAuditoria.Operacao.REPROCESSAMENTO_SOLICITADO,
                    metadados__execucao_anterior=str(previous),
                ).exists():
                    return execution_response(latest)
                return execution_response(latest, error_code="referencia_desatualizada")
            try:
                execution = process_import(
                    arquivo_id=arquivo.pk,
                    user=request.user,
                    reprocess=values["reprocessar"],
                    expected_execution_id=previous,
                    consult_cep=False,
                    verify_sources=False,
                    audit_context=AuditContext.for_user(request.user),
                )
            except ImportValidationError:
                return Response({"erro": public_error("estado_incompativel")}, status=409)
        return execution_response(execution)


class CargaResultadosPagination(ApiPagination):
    # Manter o contrato padrão da API: 25 registros por página.
    page_size = 25


class ExecucaoResultadosView(ProcessingErrorsMixin, OwnedReadOnlyMixin, generics.ListAPIView):
    serializer_class = RegistroResultadoSerializer
    pagination_class = CargaResultadosPagination

    def list(self, request, *args, **kwargs):
        try:
            identifier = UUID(str(kwargs["pk"]))
        except (ValueError, TypeError, AttributeError):
            raise NotFound() from None
        execution = get_object_or_404(
            ExecucaoETL.objects.filter(arquivo__usuario=request.user).select_related("arquivo"),
            pk=identifier,
        )
        self.check_object_permissions(request, execution)
        params = request.query_params
        if set(params) - {"page"} or any(len(params.getlist(key)) != 1 for key in params):
            raise ValidationError({"detail": "Use somente o parâmetro page, sem repetições."})
        source_id = (
            execution.pk
            if execution.tipo == ExecucaoETL.Tipo.IMPORTACAO
            else execution.execucao_origem_id
        )
        # Conferir também os vínculos: escritas privilegiadas incoerentes não
        # podem expor registros de outro proprietário ou snapshot.
        pending_items = (
            PendenciaRevisao.objects.filter(
                execucao=execution,
                execucao__arquivo__usuario=request.user,
                cliente__execucao_id=F("execucao_id"),
                cliente__registro_bruto_id=F("registro_bruto_id"),
                validacao_origem__cliente_id=F("cliente_id"),
                validacao_origem__execucao_id=F("execucao_id"),
                registro_bruto__execucao_id=F("execucao__execucao_origem_id"),
                registro_bruto__execucao__arquivo_id=F("execucao__arquivo_id"),
            )
            .filter(Q(consulta_cep__isnull=True) | Q(consulta_cep__execucao_id=F("execucao_id")))
            .select_related(
                "execucao__arquivo",
                "validacao_origem",
                "proposta_por",
                "decisao__usuario",
            )
            .order_by("criado_em", "pk")
        )
        clients = (
            ClienteTratado.objects.filter(
                execucao=execution,
                registro_bruto__execucao_id=source_id,
                registro_bruto__execucao__arquivo_id=execution.arquivo_id,
            )
            .annotate(api_has_pendencias=Exists(pending_items.filter(cliente_id=OuterRef("pk"))))
            .prefetch_related(
                Prefetch(
                    "alteracoes",
                    queryset=AlteracaoAuditada.objects.filter(
                        execucao=execution, registro_bruto_id=F("cliente__registro_bruto_id")
                    ),
                ),
                Prefetch(
                    "validacoes", queryset=ResultadoValidacao.objects.filter(execucao=execution)
                ),
            )
        )
        records = (
            RegistroBruto.objects.filter(
                execucao_id=source_id,
                execucao__arquivo_id=execution.arquivo_id,
                execucao__arquivo__usuario=request.user,
            )
            .order_by("numero_linha", "pk")
            .prefetch_related(
                Prefetch("clientes_tratados", queryset=clients, to_attr="api_tratados")
            )
        )
        page = self.paginate_queryset(records)
        page_clients = [client for raw in page for client in raw.api_tratados]
        clients_with_pending = [client.pk for client in page_clients if client.api_has_pendencias]
        pending_by_client = {}
        if clients_with_pending:
            for pending in pending_items.filter(cliente_id__in=clients_with_pending):
                pending_by_client.setdefault(pending.cliente_id, []).append(pending)
        for client in page_clients:
            client.api_pendencias = pending_by_client.get(client.pk, [])
        response = self.get_paginated_response(self.get_serializer(page, many=True).data)
        response.data["execucao"] = ResultadoExecucaoSerializer(execution).data
        return response
