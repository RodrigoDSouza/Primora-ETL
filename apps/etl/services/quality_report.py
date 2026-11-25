"""Read-only aggregates of persisted treatment snapshots, never a revalidation.

The report has its own presentation catalogue/version. Missing validation events
prove neither approval nor lack of evaluation. No personal values leave this module.
A top-level PostgreSQL repeatable-read/read-only transaction pins every query;
callers inside another transaction must finish it before invoking this service.
"""

from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, connections, transaction
from django.db.models import Case, CharField, Count, F, Func, Q, Value, When

from apps.etl.models import (
    AlteracaoAuditada,
    ClienteTratado,
    ExecucaoETL,
    RegistroBruto,
    ResultadoValidacao,
)

from .readers.base import REQUIRED_COLUMNS

REPORT_VERSION = "qualidade_snapshot.1"
BATCH_SIZE = 500
KNOWN_VERSIONS = frozenset({"2.0.0", "2.0.1", "3a.1+local2.0.1", "3a.1+local2.0.1-2f"})
# Presentation allowlist, not executable rules or a claim of historical coverage.
VALIDATION_CODES = frozenset(
    {
        "TIPO_INVALIDO",
        "CNPJ_AUSENTE",
        "CNPJ_ESTRUTURA_INVALIDA",
        "CNPJ_EXCEDE_LIMITE",
        "CNPJ_SEQUENCIA_REPETIDA",
        "CNPJ_VERIFICADOR_INVALIDO",
        "TELEFONE_FORMATO_INVALIDO",
        "TELEFONE_DDD_OU_TAMANHO",
        "TELEFONE_INVALIDO",
        "EMAIL_SINTAXE_INVALIDA",
        "CEP_AUSENTE",
        "CEP_FORMATO_INVALIDO",
        "CEP_ZERADO",
        "UF_AUSENTE",
        "UF_INVALIDA",
        "CIDADE_AUSENTE",
        "BAIRRO_AUSENTE",
        "BAIRRO_CONTEXTO_NAO_CONFIRMADO",
        "DATA_AUSENTE",
        "DATA_INVALIDA",
        "DATA_AMBIGUA",
        "DATA_FORMATO_NAO_SUPORTADO",
        "ID_AUSENTE",
        "RAZAO_AUSENTE",
        "ID_DUPLICADO",
        "EMAIL_DUPLICADO",
        "CEP_CONSULTA_EXTERNA",
        "CEP_LOCALIDADE_DF_PENDENTE",
        "CEP_CONFLITO_GEOGRAFICO",
        "BAIRRO_API_CONTEXTO_INCOMPLETO",
        "BAIRRO_NAO_INFORMADO_API",
        "BAIRRO_API_EQUIVALENTE",
        "BAIRRO_API_PARCIAL",
        "BAIRRO_API_DIVERGENTE",
        "BAIRRO_API_SEM_EVIDENCIA_ESPECIFICA",
        "BAIRRO_PREENCHIDO_API",
    }
)
DUPLICATE_CODES = {"id_cliente": "ID_DUPLICADO", "email": "EMAIL_DUPLICADO"}
COMPLETE = ("concluido", "concluido_com_alertas")
UNKNOWN_FIELD = "CAMPO_NAO_PUBLICADO"
UNKNOWN_RULE = "REGRA_NAO_PUBLICADA"
ERRORS = {
    "execucao_indisponivel": "Execução indisponível para este proprietário.",
    "estado_incompativel": "O relatório exige um snapshot de tratamento concluído.",
    "snapshot_inconsistente": "Não foi possível confirmar a integridade do snapshot.",
    "contexto_transacional_incompativel": "O relatório exige uma transação PostgreSQL própria.",
    "cursores_servidor_indisponiveis": "O relatório exige cursores do servidor habilitados.",
    "relatorio_indisponivel": "Não foi possível concluir o relatório de qualidade.",
}


def _fail(code):
    raise ValidationError(ERRORS[code], code=code)


def is_absent(value):
    """Presence is independent from type compatibility and validation success."""
    return value is None or isinstance(value, str) and not value.strip()


def _public_field():
    return Case(
        When(campo__in=REQUIRED_COLUMNS, then=F("campo")),
        default=Value(UNKNOWN_FIELD),
        output_field=CharField(),
    )


def _column(field, total):
    return {
        "campo": field,
        "ausentes_origem": {"quantidade": 0, "denominador": total},
        "ausentes_tratado": {"quantidade": 0, "denominador": total},
        "tipos_incompativeis_registrados": 0,
        "registros_com_erro": 0,
        "registros_com_alerta": 0,
        "registros_com_erro_ou_alerta": 0,
        "alteracoes_automaticas": {"eventos": 0, "registros": 0},
        "duplicidades_identificadas": {
            "aplicavel": field in DUPLICATE_CODES,
            "registros": 0 if field in DUPLICATE_CODES else None,
        },
        "nao_avaliados": {"quantidade": None, "motivo": "cobertura_nao_persistida"},
        "regras": [],
    }


def _build(identifier, user, alias):
    if not get_user_model().objects.using(alias).filter(pk=user.pk, is_active=True).exists():
        raise PermissionDenied
    execution = (
        ExecucaoETL.objects.using(alias)
        .filter(pk=identifier, arquivo__usuario_id=user.pk)
        .values(
            "id",
            "usuario_id",
            "arquivo_id",
            "tipo",
            "status",
            "total_linhas",
            "versao_regras",
            "execucao_origem_id",
            "execucao_origem__tipo",
            "execucao_origem__status",
            "execucao_origem__arquivo_id",
            "execucao_origem__usuario_id",
            "execucao_origem__total_linhas",
        )
        .first()
    )
    if execution is None:
        _fail("execucao_indisponivel")
    if execution["tipo"] != "tratamento" or execution["status"] not in COMPLETE:
        _fail("estado_incompativel")
    if (
        execution["usuario_id"] != user.pk
        or execution["execucao_origem__usuario_id"] != user.pk
        or execution["execucao_origem__arquivo_id"] != execution["arquivo_id"]
        or execution["execucao_origem__tipo"] != "importacao"
        or execution["execucao_origem__status"] != "concluido"
    ):
        _fail("snapshot_inconsistente")
    clients = ClienteTratado.objects.using(alias).filter(execucao_id=identifier)
    coherent = Q(registro_bruto__execucao_id=execution["execucao_origem_id"]) & (
        Q(consulta_cep__isnull=True) | Q(consulta_cep__execucao_id=identifier)
    )
    counts = clients.annotate(
        raw_type=Func(
            F("registro_bruto__dados_originais"), function="jsonb_typeof", output_field=CharField()
        )
    ).aggregate(total=Count("pk"), bad=Count("pk", filter=~coherent | ~Q(raw_type="object")))
    raw_count = (
        RegistroBruto.objects.using(alias)
        .filter(execucao_id=execution["execucao_origem_id"])
        .count()
    )
    total = counts["total"]
    if counts["bad"] or not (
        total
        == raw_count
        == execution["total_linhas"]
        == execution["execucao_origem__total_linhas"]
    ):
        _fail("snapshot_inconsistente")
    validations = ResultadoValidacao.objects.using(alias).filter(execucao_id=identifier)
    changes = AlteracaoAuditada.objects.using(alias).filter(execucao_id=identifier)
    for model in (ResultadoValidacao, AlteracaoAuditada):
        involved = model.objects.using(alias).filter(
            Q(execucao_id=identifier) | Q(cliente__execucao_id=identifier)
        )
        valid = Q(execucao_id=identifier, cliente__execucao_id=identifier)
        if model is AlteracaoAuditada:
            valid &= Q(registro_bruto_id=F("cliente__registro_bruto_id"))
        else:
            valid &= Q(severidade__in=("erro", "alerta", "info"))
        if involved.exclude(valid).exists():
            _fail("snapshot_inconsistente")
    columns = {field: _column(field, total) for field in REQUIRED_COLUMNS}
    # Project JSON keys in PostgreSQL: arbitrary/nested extra columns never enter memory.
    rows = clients.order_by("pk").values(
        *REQUIRED_COLUMNS,
        **{
            f"origin_{field}": F(f"registro_bruto__dados_originais__{field}")
            for field in REQUIRED_COLUMNS
        },
    )
    for row in rows.iterator(chunk_size=BATCH_SIZE):
        for field, column in columns.items():
            column["ausentes_origem"]["quantidade"] += int(is_absent(row[f"origin_{field}"]))
            column["ausentes_tratado"]["quantidade"] += int(is_absent(row[field]))
    outside = {"validacoes": 0, "alteracoes": 0}
    # Separate aggregations prevent the validation x change join multiplication.
    by_field = (
        validations.order_by()
        .annotate(public_field=_public_field())
        .values("public_field")
        .annotate(
            errors=Count("cliente_id", distinct=True, filter=Q(severidade="erro")),
            alerts=Count("cliente_id", distinct=True, filter=Q(severidade="alerta")),
            either=Count("cliente_id", distinct=True, filter=Q(severidade__in=("erro", "alerta"))),
            incompatible=Count("cliente_id", distinct=True, filter=Q(codigo_regra="TIPO_INVALIDO")),
            duplicates=Count(
                "cliente_id",
                distinct=True,
                filter=Q(campo="id_cliente", codigo_regra="ID_DUPLICADO")
                | Q(campo="email", codigo_regra="EMAIL_DUPLICADO"),
            ),
            events=Count("pk"),
        )
    )
    for row in by_field:
        field = row["public_field"]
        if field == UNKNOWN_FIELD:
            outside["validacoes"] += row["events"]
            continue
        column = columns[field]
        column.update(
            registros_com_erro=row["errors"],
            registros_com_alerta=row["alerts"],
            registros_com_erro_ou_alerta=row["either"],
            tipos_incompativeis_registrados=row["incompatible"],
        )
        if field in DUPLICATE_CODES:
            column["duplicidades_identificadas"]["registros"] = row["duplicates"]
    rule_rows = (
        validations.order_by()
        .annotate(
            public_field=_public_field(),
            public_code=Case(
                When(codigo_regra__in=VALIDATION_CODES, then=F("codigo_regra")),
                default=Value(UNKNOWN_RULE),
                output_field=CharField(),
            ),
        )
        .values("public_field", "public_code", "severidade")
        .annotate(occurrences=Count("pk"), records=Count("cliente_id", distinct=True))
        .order_by("public_field", "public_code", "severidade")
    )
    for row in rule_rows:
        if row["public_field"] in columns:
            columns[row["public_field"]]["regras"].append(
                {
                    "codigo": row["public_code"],
                    "severidade": row["severidade"],
                    "ocorrencias": row["occurrences"],
                    "registros": row["records"],
                }
            )
    change_rows = (
        changes.order_by()
        .annotate(public_field=_public_field())
        .values("public_field")
        .annotate(events=Count("pk"), records=Count("cliente_id", distinct=True))
    )
    for row in change_rows:
        if row["public_field"] in columns:
            columns[row["public_field"]]["alteracoes_automaticas"] = {
                "eventos": row["events"],
                "registros": row["records"],
            }
        else:
            outside["alteracoes"] += row["events"]
    known = execution["versao_regras"] in KNOWN_VERSIONS
    return {
        "versao_relatorio": REPORT_VERSION,
        "escopo": "snapshot_tratado",
        "execucao_id": str(identifier),
        "execucao_origem_id": str(execution["execucao_origem_id"]),
        "versao_regras_execucao": execution["versao_regras"] if known else None,
        "versao_historica_reconhecida": known,
        "cobertura": "ocorrencias_persistidas",
        "total_registros": total,
        "colunas": list(columns.values()),
        "evidencias_fora_das_colunas": outside,
    }


def build_quality_report(*, execucao_id, user):
    """Return JSON-safe aggregates, scoped to a persisted active owner.

    Unknown versions/codes are never reflected as arbitrary output strings.
    Fractions are expressed as counts/denominators; a zero denominator is undefined.
    Server-side cursors must be enabled; Django otherwise materializes iterator()
    results despite chunk_size. Database failures expose only a stable error and
    never a partial report.
    """
    if (
        not isinstance(user, get_user_model())
        or user.pk is None
        or user._state.adding
        or not user.is_active
    ):
        raise PermissionDenied
    try:
        identifier = UUID(str(execucao_id))
    except (ValueError, TypeError, AttributeError):
        _fail("execucao_indisponivel")
    alias = "default"
    connection = connections[alias]
    try:
        # Match QuerySet.iterator(): this flag belongs to the selected connection.
        # Check before opening a transaction or evaluating any report queryset.
        if connection.settings_dict.get("DISABLE_SERVER_SIDE_CURSORS"):
            _fail("cursores_servidor_indisponiveis")
        if (
            connection.vendor != "postgresql"
            or connection.in_atomic_block
            or not connection.get_autocommit()
        ):
            _fail("contexto_transacional_incompativel")
        with transaction.atomic(using=alias):
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            return _build(identifier, user, alias)
    except DatabaseError:
        raise ValidationError(
            ERRORS["relatorio_indisponivel"], code="relatorio_indisponivel"
        ) from None
