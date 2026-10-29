"""Tratamento local versionado, preservando importação e snapshots anteriores."""

import json
import logging
from datetime import date, datetime

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from apps.etl.models import (
    AlteracaoAuditada,
    ArquivoImportado,
    ClienteTratado,
    ExecucaoETL,
    ResultadoValidacao,
)

from . import normalization
from .readers import REQUIRED_COLUMNS, ImportValidationError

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
            row.values["status_cep"] != "formato_valido_nao_consultado" for row in rows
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


def _save_rows(execucao, raw_records, rows):
    for offset in range(0, len(raw_records), 500):
        pairs = list(
            zip(raw_records[offset : offset + 500], rows[offset : offset + 500], strict=True)
        )
        clients = ClienteTratado.objects.bulk_create(
            [
                ClienteTratado(execucao=execucao, registro_bruto=raw, **row.values)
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
                )
                for issue in row.issues
            )
        AlteracaoAuditada.objects.bulk_create(changes, batch_size=500)
        ResultadoValidacao.objects.bulk_create(issues, batch_size=500)


@transaction.atomic
def process_import(*, arquivo_id, user, reprocess=False, expected_execution_id=None):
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
    latest = source.tratamentos.order_by("-iniciado_em", "-pk").first()
    if reprocess:
        if latest is None or expected_execution_id is None:
            raise ImportValidationError("Atualize a página antes de solicitar o reprocessamento.")
        # Reenvio de um formulário antigo retorna a rodada que ele já criou.
        if str(latest.pk) != str(expected_execution_id):
            return latest
    elif (
        latest
        and latest.status in COMPLETE_STATUSES
        and latest.versao_regras == normalization.RULE_VERSION
    ):
        return latest
    if latest and latest.status == ExecucaoETL.Status.EXECUTANDO:
        return latest
    execucao = ExecucaoETL.objects.create(
        arquivo=arquivo,
        usuario=user,
        tipo=ExecucaoETL.Tipo.TRATAMENTO,
        execucao_origem=source,
        versao_regras=normalization.RULE_VERSION,
        total_linhas=source.total_linhas,
    )
    try:
        with transaction.atomic():
            raw_records = list(source.registros.order_by("numero_linha"))
            if len(raw_records) != source.total_linhas or not raw_records:
                raise ValueError("Contagem de registros brutos inconsistente.")
            rows = normalization.normalize_records([raw.dados_originais for raw in raw_records])
            if len(rows) != len(raw_records):
                raise ValueError("O tratamento alterou a quantidade de registros.")
            _save_rows(execucao, raw_records, rows)
            metricas = _metrics(rows)
    except Exception as exc:
        logger.error("Falha no tratamento %s (%s).", execucao.pk, type(exc).__name__)
        execucao.status = ExecucaoETL.Status.FALHOU
        execucao.erro_resumido = "Não foi possível concluir o tratamento. Nenhum resultado parcial desta execução foi salvo. Os dados brutos e os tratamentos anteriores foram preservados."
        execucao.metricas = {"recebidos": source.total_linhas, "tratados": 0}
    else:
        execucao.metricas = metricas
        execucao.status = (
            ExecucaoETL.Status.CONCLUIDO_COM_ALERTAS
            if metricas["registros_com_alertas"]
            else ExecucaoETL.Status.CONCLUIDO
        )
    execucao.finalizado_em = timezone.now()
    execucao.save(update_fields=["status", "erro_resumido", "metricas", "finalizado_em"])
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
