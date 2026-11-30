"""Revalidação completa e versionada do lote após correção direta."""

import copy
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.etl.models import (
    AvaliacaoRegistro,
    ClienteTratado,
    ExecucaoETL,
    RevisaoRegistro,
)

from . import normalization
from .audit import operation_context
from .gold import (
    LOCAL_CODES,
    POSTAL_CODES,
    _issue,
    _postal,
)
from .review import COMPLETE, _snapshot

POSTAL_SNAPSHOT_STATES = {
    "ausente",
    "formato_invalido",
    "valor_zerado",
    "formato_valido_nao_consultado",
}


def _json_value(value):
    return value.isoformat() if hasattr(value, "isoformat") else copy.deepcopy(value)


@transaction.atomic
def revalidar_lote_correcao_direta(*, execucao_id, user, revisao_id):
    """Reavalia todos os registros do snapshot e persiste uma avaliação imutável.

    A normalização local e as duplicidades são recalculadas sobre o lote inteiro.
    Evidências postais existentes são reutilizadas sem novas chamadas externas.
    """
    operation_context(user)
    if not user.is_active:
        raise PermissionDenied

    execution = (
        ExecucaoETL.objects.select_related("arquivo", "execucao_origem")
        .filter(
            pk=execucao_id,
            arquivo__usuario=user,
            usuario=user,
            tipo=ExecucaoETL.Tipo.TRATAMENTO,
            status__in=COMPLETE,
        )
        .first()
    )
    if execution is None:
        raise PermissionDenied
    source = execution.execucao_origem
    supported_versions = {
        normalization.RULE_VERSION,
        "3a.1+" + normalization.RULE_VERSION,
        "3a.1+" + normalization.RULE_VERSION + "-2f",
        # Existing executions remain revalidatable after the severity-only rule update.
        "2.0.1",
        "3a.1+2.0.1",
        "3a.1+2.0.1-2f",
        "3a.1+local2.0.1",
        "3a.1+local2.0.1-2f",
        "3a.1+local2.0.2",
        "3a.1+local2.0.2-2f",
        "3a.1+local2.0.3",
        "3a.1+local2.0.3-2f",
    }
    if (
        source is None
        or source.tipo != ExecucaoETL.Tipo.IMPORTACAO
        or source.status != ExecucaoETL.Status.CONCLUIDO
        or source.arquivo_id != execution.arquivo_id
        or execution.versao_regras not in supported_versions
    ):
        raise ValidationError("A execução não possui uma origem ou versão de regras compatível.")

    requested_revision = (
        RevisaoRegistro.objects.select_related("cliente")
        .filter(pk=revisao_id, execucao=execution, usuario=user)
        .first()
    )
    if requested_revision is None:
        raise ValidationError("A revisão informada não pertence a esta execução.")

    clients = list(
        ClienteTratado.objects.select_for_update(of=("self",))
        .filter(execucao=execution)
        .select_related("consulta_cep", "registro_bruto")
        .order_by("registro_bruto__numero_linha", "pk")
    )
    raw_ids = set(source.registros.values_list("pk", flat=True))
    if (
        not clients
        or len(clients) != execution.total_linhas
        or len(raw_ids) != source.total_linhas
        or {client.registro_bruto_id for client in clients} != raw_ids
        or any(client.registro_bruto.execucao_id != source.pk for client in clients)
    ):
        raise ValidationError("Snapshot incompleto ou inconsistente; revalidação cancelada.")

    latest_revisions = {}
    revisions = list(
        RevisaoRegistro.objects.filter(execucao=execution, cliente__in=clients)
        .order_by("cliente_id", "-versao", "-criado_em")
    )
    for revision in revisions:
        latest_revisions.setdefault(revision.cliente_id, revision)

    if latest_revisions.get(requested_revision.cliente_id) != requested_revision:
        raise ValidationError("A revisão não é mais a versão efetiva. Atualize os dados antes de validar.")

    effective_values = []
    for client in clients:
        latest = latest_revisions.get(client.pk)
        values = (
            copy.deepcopy(latest.valores_efetivos)
            if latest is not None
            else _snapshot(client)
        )
        effective_values.append(values)

    rows = normalization.normalize_records(effective_values)
    if len(rows) != len(clients):
        raise ValidationError("A validação não preservou todas as linhas do lote.")

    historic = {}
    from apps.etl.models import ResultadoValidacao

    for item in ResultadoValidacao.objects.filter(execucao=execution, cliente__in=clients):
        historic.setdefault(item.cliente_id, []).append(item)

    assessments = []
    batch_id = uuid4()
    for client, values, row in zip(clients, effective_values, rows, strict=True):
        effective = {**values, **row.values}
        issues = [
            _issue(
                item.field,
                item.code,
                item.severity,
                item.message,
                "local_reavaliado",
                details=item.details,
            )
            for item in row.issues
        ]

        postal_status, postal_issues = _postal(client, effective, row)
        issues.extend(postal_issues)

        client_history = historic.get(client.pk, [])
        if client.consulta_cep_id is None and (
            client.status_cep not in POSTAL_SNAPSHOT_STATES
            or any(item.codigo_regra in POSTAL_CODES for item in client_history)
        ):
            issues.append(
                _issue(
                    "cep",
                    "GOLD_EVIDENCIA_POSTAL_AUSENTE",
                    "erro",
                    "O snapshot postal não possui a consulta de origem necessária para revalidação.",
                    "gold",
                )
            )

        for item in client_history:
            if item.codigo_regra in LOCAL_CODES:
                # As regras locais conhecidas foram recalculadas sobre o lote atual.
                continue
            if item.codigo_regra in POSTAL_CODES and postal_status is not None:
                continue
            # Regras desconhecidas são preservadas: não podem ser resolvidas implicitamente.
            issues.append(
                _issue(
                    item.campo,
                    item.codigo_regra,
                    item.severidade,
                    item.mensagem,
                    "historico_preservado",
                    item.pk,
                    item.detalhes,
                )
            )

        issues.sort(
            key=lambda item: (
                item["campo"],
                item["codigo"],
                item["origem"],
                item["referencia_id"] or "",
            )
        )
        blocking = any(item["bloqueante"] for item in issues)
        has_alerts = any(item["severidade"] == "alerta" for item in issues)
        situation = (
            AvaliacaoRegistro.Situacao.PENDENTE
            if blocking
            else AvaliacaoRegistro.Situacao.RESOLVIDO_COM_ALERTAS
            if has_alerts
            else AvaliacaoRegistro.Situacao.RESOLVIDO
        )
        assessments.append(
            AvaliacaoRegistro(
                lote_id=batch_id,
                execucao=execution,
                cliente=client,
                revisao=latest_revisions.get(client.pk),
                valores_efetivos={
                    key: _json_value(value) for key, value in effective.items()
                },
                ocorrencias=issues,
                situacao=situation,
                versao_regras=normalization.RULE_VERSION,
            )
        )

    AvaliacaoRegistro.objects.bulk_create(assessments, batch_size=500)
    return {
        "lote_id": str(batch_id),
        "execucao_id": str(execution.pk),
        "total_registros": len(assessments),
        "pendentes": sum(item.situacao == AvaliacaoRegistro.Situacao.PENDENTE for item in assessments),
        "resolvidos": sum(
            item.situacao
            in {
                AvaliacaoRegistro.Situacao.RESOLVIDO,
                AvaliacaoRegistro.Situacao.RESOLVIDO_COM_ALERTAS,
            }
            for item in assessments
        ),
        "resolvidos_com_alertas": sum(
            item.situacao == AvaliacaoRegistro.Situacao.RESOLVIDO_COM_ALERTAS
            for item in assessments
        ),
        "avaliacoes": assessments,
    }
