"""Tratamento local versionado, preservando importação e snapshots anteriores."""

import json
import logging
from dataclasses import asdict, replace
from datetime import date, datetime

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from apps.etl.models import (
    AlteracaoAuditada,
    ArquivoImportado,
    ClienteTratado,
    ConsultaCEP,
    EventoAuditoria,
    ExecucaoETL,
    ResultadoValidacao,
)

from . import normalization
from .audit import operation_context, record_event
from .cep import CepLookup, CepPolicy
from .cep_enrichment import RULE_VERSION as CEP_RULE_VERSION
from .cep_enrichment import enrich_rows
from .failures import FAILURE_KEY, classify_failure
from .readers import REQUIRED_COLUMNS, ImportValidationError
from .review import _create_postal_pending

logger = logging.getLogger(__name__)
COMPLETE_STATUSES = (ExecucaoETL.Status.CONCLUIDO, ExecucaoETL.Status.CONCLUIDO_COM_ALERTAS)
TREATED_FIELDS = (*REQUIRED_COLUMNS, "bairro_agrupamento")


def _metrics(rows):
    return {
        "recebidos": len(rows),
        "tratados": len(rows),
        "registros_com_alertas": sum(
            any(issue.severity in {"erro", "alerta"} for issue in row.issues) for row in rows
        ),
        "cnpj_validos": sum(row.values["status_cnpj"] == "valido" for row in rows),
        "cnpj_invalidos": sum(
            row.values["status_cnpj"] in {"estrutura_invalida", "verificador_invalido"}
            for row in rows
        ),
        "cnpj_ausentes": sum(row.values["status_cnpj"] == "ausente" for row in rows),
        "ceps_com_problemas": sum(
            row.values["status_cep"] not in {"formato_valido_nao_consultado", "confirmado_api"}
            for row in rows
        ),
        "datas_inconsistentes": sum(
            any(
                issue.field == "data_cadastro" and issue.severity in {"erro", "alerta"}
                for issue in row.issues
            )
            for row in rows
        ),
        "campos_normalizados": sum(
            len({change.field for change in row.changes if change.field in REQUIRED_COLUMNS})
            for row in rows
        ),
    }


def _save_rows(execucao, raw_records, rows, consultations=None):
    consultations = consultations or {}
    for offset in range(0, len(raw_records), 500):
        pairs = list(
            zip(raw_records[offset : offset + 500], rows[offset : offset + 500], strict=True)
        )
        clients = ClienteTratado.objects.bulk_create(
            [
                ClienteTratado(
                    execucao=execucao,
                    registro_bruto=raw,
                    consulta_cep=consultations.get(row.values["cep"]),
                    **row.values,
                )
                for raw, row in pairs
            ],
            batch_size=500,
        )
        changes, issues = [], []
        for cliente, (raw, row) in zip(clients, pairs, strict=True):
            changes.extend(
                AlteracaoAuditada(
                    cliente=cliente,
                    execucao=execucao,
                    registro_bruto=raw,
                    campo=change.field,
                    valor_original=change.original,
                    valor_tratado=change.treated,
                    codigo_regra=change.rule_code,
                    versao_regra=change.rule_version,
                )
                for change in row.changes
            )
            issues.extend(
                ResultadoValidacao(
                    cliente=cliente,
                    execucao=execucao,
                    campo=issue.field,
                    codigo_regra=issue.code,
                    resultado=issue.code,
                    severidade=issue.severity,
                    mensagem=issue.message,
                    detalhes=issue.details,
                )
                for issue in row.issues
            )
        AlteracaoAuditada.objects.bulk_create(changes, batch_size=500)
        saved_issues = ResultadoValidacao.objects.bulk_create(issues, batch_size=500)
        _create_postal_pending(saved_issues)


def _save_consultations(execucao, lookup):
    consultations = []
    for cep, result in lookup.results.items():
        if result.status in {"formato_invalido", "nao_consultado"}:
            continue
        consultations.append(
            ConsultaCEP(
                execucao=execucao,
                cep=cep,
                resultado=result.status,
                consultado_em=(result.attempts[0].queried_at if result.attempts else None),
                tentativas=[attempt.as_dict() for attempt in result.attempts],
                endereco=asdict(result.address) if result.address else None,
                versao_regra=CEP_RULE_VERSION,
            )
        )
    return {item.cep: item for item in ConsultaCEP.objects.bulk_create(consultations)}


def _cep_metrics(policy, lookup, rows=()):
    results = lookup.results if lookup else {}
    return {
        "configuracao": asdict(policy),
        "requisicoes": lookup.request_count if lookup else 0,
        "ceps_distintos": len(results),
        "consultas_com_tentativas": sum(bool(result.attempts) for result in results.values()),
        "bairros_preenchidos": sum(
            any(change.rule_code == "BAIRRO_PREENCHIDO_API" for change in row.changes)
            for row in rows
        ),
    }


@transaction.atomic
def process_import(
    *,
    arquivo_id,
    user,
    reprocess=False,
    expected_execution_id=None,
    consult_cep=False,
    verify_sources=False,
    cep_lookup_factory=None,
    audit_context=None,
):
    context = operation_context(user, audit_context)
    arquivo = ArquivoImportado.objects.select_for_update().get(pk=arquivo_id)
    if arquivo.usuario_id != user.pk:
        raise PermissionDenied
    if arquivo.status_validacao != ArquivoImportado.Status.IMPORTADO:
        raise ImportValidationError("Confirme a importação bruta antes de iniciar o tratamento.")
    source = arquivo.execucoes.filter(
        tipo=ExecucaoETL.Tipo.IMPORTACAO, status=ExecucaoETL.Status.CONCLUIDO, usuario=user
    ).first()
    if source is None:
        raise ImportValidationError("Não há uma importação bruta concluída para tratar.")
    if (verify_sources or cep_lookup_factory is not None) and not consult_cep:
        raise ImportValidationError("A consulta de CEP precisa ser solicitada explicitamente.")
    policy = None
    rule_version = normalization.RULE_VERSION
    if consult_cep:
        try:
            policy = replace(CepPolicy.from_settings(), verify_secondary=verify_sources)
        except (ValueError, TypeError) as exc:
            raise ImportValidationError(
                "Configuração de consultas de CEP inválida; confira os limites documentados."
            ) from exc
        if not policy.enabled:
            raise ImportValidationError(
                "Configure ETL_CEP_ENABLED=True para autorizar consultas externas."
            )
        rule_version = CEP_RULE_VERSION + ("-2f" if verify_sources else "")
    latest = source.tratamentos.order_by("-iniciado_em", "-pk").first()
    if reprocess:
        if latest is None or expected_execution_id is None:
            raise ImportValidationError("Atualize a página antes de solicitar o reprocessamento.")
        # Reenvio de um formulário antigo retorna a rodada que ele já criou.
        if str(latest.pk) != str(expected_execution_id):
            return latest
    elif latest and latest.status in COMPLETE_STATUSES and latest.versao_regras == rule_version:
        return latest
    elif (
        latest
        and latest.status in COMPLETE_STATUSES
        and (consult_cep or latest.versao_regras.startswith("3a."))
    ):
        raise ImportValidationError(
            "A mudança de perfil exige reprocessamento explícito; use --reprocessar."
        )
    if latest and latest.status == ExecucaoETL.Status.EXECUTANDO:
        return latest
    execucao = ExecucaoETL.objects.create(
        arquivo=arquivo,
        usuario=user,
        tipo=ExecucaoETL.Tipo.TRATAMENTO,
        execucao_origem=source,
        versao_regras=rule_version,
        total_linhas=source.total_linhas,
    )
    event_context = {
        "context": context,
        "arquivo": arquivo,
        "execucao": execucao,
        "versao_regra": rule_version,
    }
    source_event = source.eventos_auditoria.filter(
        operacao=EventoAuditoria.Operacao.IMPORTACAO_CONFIRMADA,
        resultado=EventoAuditoria.Resultado.SUCESSO,
    ).first()
    start_parent = source_event
    if reprocess:
        previous_terminal = latest.eventos_auditoria.filter(
            operacao__in=(
                EventoAuditoria.Operacao.TRATAMENTO_CONCLUIDO,
                EventoAuditoria.Operacao.EXECUCAO_FALHOU,
            )
        ).first()
        start_parent = record_event(
            **event_context,
            operacao=EventoAuditoria.Operacao.REPROCESSAMENTO_SOLICITADO,
            resultado=EventoAuditoria.Resultado.SOLICITADO,
            evento_origem=previous_terminal or source_event,
            metadados={"execucao_anterior": str(latest.pk)},
        )
    start_event = record_event(
        **event_context,
        operacao=EventoAuditoria.Operacao.TRATAMENTO_INICIADO,
        origem=EventoAuditoria.Origem.SISTEMA,
        resultado=EventoAuditoria.Resultado.INICIADO,
        evento_origem=start_parent,
    )
    cep_request_event = None
    if consult_cep:
        cep_request_event = record_event(
            **event_context,
            operacao=EventoAuditoria.Operacao.CONSULTA_CEP_SOLICITADA,
            resultado=EventoAuditoria.Resultado.SOLICITADO,
            evento_origem=start_event,
            metadados={"consultar_cep": True, "verificar_fontes": verify_sources},
        )
    lookup = None
    try:
        with transaction.atomic():
            raw_records = list(source.registros.order_by("numero_linha"))
            if len(raw_records) != source.total_linhas or not raw_records:
                raise ValueError("Contagem de registros brutos inconsistente.")
            originals = [raw.dados_originais for raw in raw_records]
            rows = normalization.normalize_records(originals)
            if len(rows) != len(raw_records):
                raise ValueError("O tratamento alterou a quantidade de registros.")
            consultations = None
            if consult_cep:
                lookup = (cep_lookup_factory or CepLookup)(policy)
                if lookup.results or lookup.request_count:
                    raise ValueError("O serviço de CEP deve ser novo por execução.")
                enrich_rows(rows, originals, lookup)
                consultations = _save_consultations(execucao, lookup)
            if consultations is None:
                _save_rows(execucao, raw_records, rows)
            else:
                _save_rows(execucao, raw_records, rows, consultations)
            metricas = _metrics(rows)
            if lookup is not None:
                metricas["cep"] = _cep_metrics(policy, lookup, rows)
    except Exception as exc:
        logger.error("Falha no tratamento %s (%s).", execucao.pk, type(exc).__name__)
        execucao.status = ExecucaoETL.Status.FALHOU
        execucao.erro_resumido = "Não foi possível concluir o tratamento. Nenhum resultado parcial desta execução foi salvo. Os dados brutos e os tratamentos anteriores foram preservados."
        execucao.metricas = {
            "recebidos": source.total_linhas,
            "tratados": 0,
            FAILURE_KEY: classify_failure(exc),
        }
        if consult_cep:
            execucao.metricas["cep"] = _cep_metrics(policy, lookup)
    else:
        execucao.metricas = metricas
        execucao.status = (
            ExecucaoETL.Status.CONCLUIDO_COM_ALERTAS
            if metricas["registros_com_alertas"]
            else ExecucaoETL.Status.CONCLUIDO
        )
    execucao.finalizado_em = timezone.now()
    execucao.save(update_fields=["status", "erro_resumido", "metricas", "finalizado_em"])
    failed = execucao.status == ExecucaoETL.Status.FALHOU
    result = (
        EventoAuditoria.Resultado.FALHA
        if failed
        else (
            EventoAuditoria.Resultado.COM_ALERTAS
            if execucao.status == ExecucaoETL.Status.CONCLUIDO_COM_ALERTAS
            else EventoAuditoria.Resultado.SUCESSO
        )
    )
    if consult_cep:
        cep_metrics = execucao.metricas["cep"]
        record_event(
            **event_context,
            operacao=EventoAuditoria.Operacao.ENRIQUECIMENTO_CEP_CONCLUIDO,
            origem=EventoAuditoria.Origem.SISTEMA,
            resultado=result,
            evento_origem=cep_request_event,
            metadados={
                key: cep_metrics[key]
                for key in (
                    "requisicoes",
                    "ceps_distintos",
                    "consultas_com_tentativas",
                    "bairros_preenchidos",
                )
            },
        )
    record_event(
        **event_context,
        operacao=(
            EventoAuditoria.Operacao.EXECUCAO_FALHOU
            if failed
            else EventoAuditoria.Operacao.TRATAMENTO_CONCLUIDO
        ),
        origem=EventoAuditoria.Origem.SISTEMA,
        resultado=result,
        evento_origem=start_event,
        metadados=(
            {"motivo": "falha_tratamento"}
            if failed
            else {
                key: execucao.metricas[key]
                for key in ("recebidos", "tratados", "registros_com_alertas", "campos_normalizados")
            }
        ),
    )
    return execucao


def _display(value):
    if isinstance(value, (date, datetime)):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def comparison_row(cliente):
    labels = {
        "bairro_informado": "Bairro padronizado",
        "bairro_agrupamento": "Agrupamento comercial",
        "data_cadastro": "Data de cadastro",
        "vendedor_responsavel": "Vendedor responsável",
    }
    changes, issues = list(cliente.alteracoes.all()), list(cliente.validacoes.all())
    return {
        "cliente": cliente,
        "numero_linha": cliente.registro_bruto.numero_linha,
        "issues": issues,
        "changes": changes,
        "fields": [
            {
                "name": field,
                "label": labels.get(field, field.replace("_", " ").capitalize()),
                "original": _display(cliente.registro_bruto.dados_originais.get(field)),
                "treated": _display(getattr(cliente, field)),
                "issues": [issue for issue in issues if issue.campo == field],
                "changes": [change for change in changes if change.campo == field],
            }
            for field in TREATED_FIELDS
        ],
    }
