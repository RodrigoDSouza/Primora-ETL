"""Consultas e apresentação da auditoria, sem produzir eventos na leitura."""

import json
from datetime import date, datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone

from apps.etl.models import ArquivoImportado, EventoAuditoria, ExecucaoETL

from .readers import REQUIRED_COLUMNS

PAGE_SIZE = 25
MISSING_VALUE = object()
FIELD_LABELS = {
    "id_cliente": "Identificador do cliente",
    "razao_social": "Razão social",
    "cnpj": "CNPJ",
    "telefone": "Telefone",
    "email": "E-mail",
    "bairro_informado": "Bairro padronizado",
    "bairro_agrupamento": "Agrupamento comercial",
    "cep": "CEP",
    "cidade": "Cidade",
    "uf": "UF",
    "data_cadastro": "Data de cadastro",
    "vendedor_responsavel": "Vendedor responsável",
}
REASONS = {
    "falha_persistencia": "Falha na persistência do lote.",
    "falha_tratamento": "Falha no tratamento; resultados parciais descartados.",
    "original_indisponivel": "O original não pôde ser validado para a importação.",
}


def can_view_all_audit(user):
    return user.has_perm("etl.view_all_audit")


def visible_files(user):
    files = ArquivoImportado.objects.all()
    return files if can_view_all_audit(user) else files.filter(usuario=user)


def visible_executions(user):
    return ExecucaoETL.objects.filter(arquivo__in=visible_files(user)).select_related("arquivo")


def visible_events(user):
    events = EventoAuditoria.objects.all()
    if not can_view_all_audit(user):
        # Uma relação inconsistente não deve abrir informações de outro dono.
        events = events.filter(arquivo__usuario=user).filter(
            Q(execucao__isnull=True) | Q(execucao__arquivo__usuario=user)
        )
    return events.select_related(
        "arquivo", "execucao", "usuario_iniciador", "usuario_decisor", "evento_origem"
    )


def _day_start(value):
    return timezone.make_aware(datetime.combine(value, time.min), timezone.get_current_timezone())


def filter_history(events, executions, filters):
    """Aplica filtros somente depois do escopo de acesso; não infere autores legados."""
    if filters.get("inicio"):
        start = _day_start(filters["inicio"])
        events = events.filter(criado_em__gte=start)
        executions = executions.filter(iniciado_em__gte=start)
    if filters.get("fim"):
        end = _day_start(filters["fim"] + timedelta(days=1))
        events = events.filter(criado_em__lt=end)
        executions = executions.filter(iniciado_em__lt=end)
    if filters.get("arquivo"):
        events = events.filter(arquivo_id=filters["arquivo"])
        executions = executions.filter(arquivo_id=filters["arquivo"])
    if filters.get("execucao"):
        events = events.filter(execucao_id=filters["execucao"])
        executions = executions.filter(pk=filters["execucao"])
    if filters.get("cliente"):
        client = filters["cliente"]
        matching = executions.filter(
            Q(clientes_tratados__id_cliente=client)
            | Q(registros__dados_originais__id_cliente=client)
        ).values("pk")
        events = events.filter(execucao_id__in=matching)
        executions = executions.filter(pk__in=matching)
    if filters.get("usuario"):
        user = filters["usuario"]
        events = events.filter(Q(usuario_iniciador=user) | Q(usuario_decisor=user))
    if filters.get("operacao"):
        events = events.filter(operacao=filters["operacao"])
    if filters.get("resultado"):
        events = events.filter(resultado=filters["resultado"])
    if any(filters.get(field) for field in ("usuario", "operacao", "resultado")):
        # Sem evento não há prova de uma operação/autoria individual histórica.
        executions = executions.filter(eventos_auditoria__in=events)
    return events.distinct(), executions.distinct().order_by("-iniciado_em", "-pk")


def _name(user):
    return user.get_username() if user is not None else "Não identificado"


def _executor(event):
    if event.origem == EventoAuditoria.Origem.SISTEMA:
        return "Sistema ETL"
    if event.origem == EventoAuditoria.Origem.IA:
        return "IA"
    return _name(event.usuario_decisor or event.usuario_iniciador)


def _event_message(event):
    actor = _executor(event)
    operation = event.operacao
    operations = EventoAuditoria.Operacao
    filename = event.arquivo.nome_original if event.arquivo_id else "não identificado"
    failed = event.resultado == EventoAuditoria.Resultado.FALHA
    if operation == operations.ARQUIVO_RECEBIDO:
        message = (
            f"O recebimento do arquivo {filename} falhou."
            if failed
            else (
                f"{actor} enviou o arquivo {filename}."
                if event.origem == EventoAuditoria.Origem.USUARIO
                else f"{actor} recebeu o arquivo {filename}."
            )
        )
    elif operation == operations.IMPORTACAO_CONFIRMADA:
        message = (
            f"A confirmação da importação de {filename} falhou."
            if failed
            else f"{actor} confirmou a importação do arquivo {filename}."
        )
    elif operation == operations.TRATAMENTO_INICIADO:
        message = f"{actor} iniciou o tratamento."
    elif operation == operations.TRATAMENTO_CONCLUIDO:
        if failed:
            return f"{actor} registrou falha no tratamento; nenhuma alteração foi confirmada."
        count = event.metadados.get("campos_normalizados")
        if count is None and event.execucao_id:
            count = event.execucao.metricas.get("campos_normalizados")
        message = (
            f"{actor} normalizou {count} campos."
            if type(count) is int and count >= 0
            else f"{actor} concluiu o tratamento."
        )
    elif operation == operations.REPROCESSAMENTO_SOLICITADO:
        message = f"{actor} solicitou o reprocessamento."
    elif operation == operations.EXECUCAO_FALHOU:
        message = f"{actor} registrou falha na execução; o lote parcial foi descartado."
    elif operation == operations.CONSULTA_CEP_SOLICITADA:
        message = f"{actor} solicitou consulta aos serviços de CEP."
    elif operation == operations.ENRIQUECIMENTO_CEP_CONCLUIDO:
        message = (
            "A rodada de enriquecimento de CEP falhou; não confirmou alterações parciais."
            if failed
            else f"{actor} concluiu a rodada de enriquecimento de CEP."
        )
    elif operation == operations.CORRECAO_APROVADA:
        message = f"{actor} registrou aprovação de correção."
    elif operation == operations.CORRECAO_REJEITADA:
        message = f"{actor} registrou rejeição de correção."
    else:
        message = f"{actor}: {event.get_operacao_display()}."
    if event.origem != EventoAuditoria.Origem.USUARIO and event.usuario_iniciador_id:
        message += f" Operação solicitada por {_name(event.usuario_iniciador)}."
    return message


def event_row(event, origin_event=None):
    return {
        "event": event,
        "message": _event_message(event),
        "executor": _executor(event),
        "requester": _name(event.usuario_iniciador),
        "responsible": _name(event.usuario_decisor)
        if event.usuario_decisor_id
        else "Não se aplica",
        "justification": REASONS.get(event.metadados.get("motivo"), "Não registrada"),
        "origin_event": origin_event,
    }


def event_rows(events, user):
    """Resolve referências de causa em lote e sob o mesmo escopo de autorização."""
    events = list(events)
    origin_ids = {event.evento_origem_id for event in events if event.evento_origem_id}
    origins = (
        {event.pk: event for event in visible_events(user).filter(pk__in=origin_ids)}
        if origin_ids
        else {}
    )
    return [event_row(event, origins.get(event.evento_origem_id)) for event in events]


def display_value(value):
    if value is MISSING_VALUE:
        return "Não registrado"
    if value is None:
        return "∅"
    if value == "":
        return "Texto vazio"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def record_row(record, *, is_treatment):
    """Usa referências persistidas; não cria cópias de valores no evento agregado."""
    raw = record.registro_bruto if is_treatment else record
    fields = (*REQUIRED_COLUMNS, "bairro_agrupamento") if is_treatment else REQUIRED_COLUMNS
    values = (
        {field: getattr(record, field) for field in fields}
        if is_treatment
        else {field: raw.dados_originais.get(field, MISSING_VALUE) for field in fields}
    )
    changes = list(record.alteracoes.all()) if is_treatment else []
    return {
        "record": record,
        "raw": raw,
        "number": raw.numero_linha,
        "client_id": record.id_cliente if is_treatment else raw.dados_originais.get("id_cliente"),
        "inserted_at": record.processado_em if is_treatment else None,
        "inserted_values": [
            {
                "field": field,
                "label": FIELD_LABELS.get(field, field),
                "value": display_value(values[field]),
            }
            for field in fields
        ],
        "changes": [
            {
                "change": change,
                "label": FIELD_LABELS.get(change.campo, change.campo),
                "before": display_value(change.valor_original),
                "after": display_value(change.valor_tratado),
            }
            for change in changes
        ],
        "validations": list(record.validacoes.all()) if is_treatment else [],
        "consultation": (
            record.consulta_cep
            if is_treatment
            and record.consulta_cep_id
            and record.consulta_cep.execucao_id == record.execucao_id
            else None
        ),
    }
