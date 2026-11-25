"""Quality snapshot aggregates: synthetic data, real PostgreSQL, no external calls."""

import json
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from django.contrib.auth.models import AnonymousUser, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, close_old_connections, connection, transaction
from django.test.utils import CaptureQueriesContext
from drf_spectacular.generators import SchemaGenerator

from apps.etl.models import (
    AlteracaoAuditada,
    ArquivoImportado,
    ClienteTratado,
    ConsultaCEP,
    ExecucaoETL,
    RegistroBruto,
    ResultadoValidacao,
)
from apps.etl.services import gold, normalization, quality_report, review
from apps.etl.services.quality_report import build_quality_report, is_absent
from apps.etl.services.readers.base import REQUIRED_COLUMNS

from .test_gold import gold_factory as gold_factory
from .test_gold import gold_row as gold_row
from .test_gold import history
from .test_gold import postal_row as postal_row

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def isolated_postgresql_only():
    assert connection.vendor == "postgresql"
    name = connection.settings_dict["NAME"]
    assert name.startswith("test_") and name not in {"primora", "primora_backend_dev"}


@pytest.fixture
def snapshot_factory(user):
    def create(*, count=1, owner=None, originals=None, treated=None, version="2.0.1"):
        actor = owner or user
        base = {field: "synthetic" for field in REQUIRED_COLUMNS}
        base.update(cnpj="12ABC34501DE35", cep="01001000", uf="SP", data_cadastro="2024-01-01")
        originals = originals if originals is not None else [dict(base) for _ in range(count)]
        count = len(originals)
        document = ArquivoImportado.objects.create(
            usuario=actor,
            nome_original="synthetic.json",
            formato="json",
            tamanho_bytes=1,
            sha256="a" * 64,
        )
        source = ExecucaoETL.objects.create(
            arquivo=document,
            usuario=actor,
            tipo="importacao",
            status="concluido",
            total_linhas=count,
        )
        execution = ExecucaoETL.objects.create(
            arquivo=document,
            usuario=actor,
            tipo="tratamento",
            status="concluido",
            total_linhas=count,
            execucao_origem=source,
            versao_regras=version,
        )
        raws = RegistroBruto.objects.bulk_create(
            [
                RegistroBruto(execucao=source, numero_linha=i + 1, dados_originais=row)
                for i, row in enumerate(originals)
            ]
        )
        values = treated if treated is not None else [dict(base) for _ in originals]
        ClienteTratado.objects.bulk_create(
            [
                ClienteTratado(
                    execucao=execution,
                    registro_bruto=raw,
                    status_cnpj="valido",
                    status_cep="formato_valido_nao_consultado",
                    status_qualidade="valido",
                    **row,
                )
                for raw, row in zip(raws, values, strict=True)
            ]
        )
        return execution

    return create


def report(execution, user):
    return build_quality_report(execucao_id=execution.pk, user=user)


def column(result, field):
    return next(item for item in result["colunas"] if item["campo"] == field)


def validation(client, field, code, severity="erro", execution=None):
    return ResultadoValidacao.objects.create(
        cliente=client,
        execucao=execution or client.execucao,
        campo=field,
        codigo_regra=code,
        resultado="private-result",
        severidade=severity,
        mensagem="private-message",
        detalhes={"private": "never-output"},
    )


def change(client, field, code):
    return AlteracaoAuditada.objects.create(
        cliente=client,
        execucao=client.execucao,
        registro_bruto=client.registro_bruto,
        campo=field,
        codigo_regra=code,
        versao_regra="private-version",
        valor_original={"private": "never-output"},
        valor_tratado="never-output",
    )


def assert_error(code, callback):
    with pytest.raises(ValidationError) as caught:
        callback()
    assert caught.value.code == code
    assert caught.value.message == quality_report.ERRORS[code]


@pytest.mark.parametrize(
    "value,expected",
    [
        (None, True),
        ("", True),
        (" \t\n", True),
        ("\u00a0", True),
        (0, False),
        (False, False),
        ({}, False),
        ([], False),
        ("0", False),
        ("\u200b", False),
    ],
)
def test_absence_is_not_type_validity(value, expected):
    assert is_absent(value) is expected


def test_absence_projects_keys_without_loading_extra_data(snapshot_factory, user):
    execution = snapshot_factory(
        originals=[
            {},
            {"email": " \t"},
            {"email": 0},
            {"email": False},
            {"email": {}},
            {"email": []},
            {"email": "sentinel-personal", "extra": {"secret": "never-output"}},
        ]
    )
    clients = list(execution.clientes_tratados.all())
    for client, value in zip(clients, [None, "", " ", "ok", "ok", "ok", "ok"], strict=True):
        client.email = value
    ClienteTratado.objects.bulk_update(clients, ["email"])
    with CaptureQueriesContext(connection) as queries:
        result = report(execution, user)
    email = column(result, "email")
    assert email["ausentes_origem"] == {"quantidade": 2, "denominador": 7}
    assert email["ausentes_tratado"] == {"quantidade": 3, "denominador": 7}
    serialized = json.dumps(result, allow_nan=False)
    assert "sentinel-personal" not in serialized and "never-output" not in serialized
    selects = [q["sql"] for q in queries if q["sql"].lstrip().upper().startswith("SELECT")]
    assert all('"password"' not in sql and '"detalhes"' not in sql for sql in selects)
    projection = next(q["sql"] for q in queries if "origin_email" in q["sql"])
    assert "->" in projection and "extra" not in projection
    assert [c["campo"] for c in result["colunas"]] == list(REQUIRED_COLUMNS)
    assert "bairro_agrupamento" not in serialized


def test_distinct_records_occurrences_severity_overlap_and_changes(snapshot_factory, user):
    execution = snapshot_factory(count=2)
    first, second = execution.clientes_tratados.all()
    validation(first, "cnpj", "CNPJ_ESTRUTURA_INVALIDA")
    validation(first, "cnpj", "CNPJ_VERIFICADOR_INVALIDO")
    validation(first, "cnpj", "CNPJ_AUSENTE", "alerta")
    validation(second, "cnpj", "TIPO_INVALIDO")
    change(first, "cnpj", "one")
    change(first, "cnpj", "two")
    change(second, "cnpj", "three")
    result = column(report(execution, user), "cnpj")
    assert (
        result["registros_com_erro"],
        result["registros_com_alerta"],
        result["registros_com_erro_ou_alerta"],
    ) == (2, 1, 2)
    assert result["tipos_incompativeis_registrados"] == 1
    assert result["alteracoes_automaticas"] == {"eventos": 3, "registros": 2}
    assert sum(rule["ocorrencias"] for rule in result["regras"]) == 4
    assert all(rule["registros"] == 1 for rule in result["regras"])


def test_duplicates_are_only_the_persisted_findings(snapshot_factory, user):
    execution = snapshot_factory(count=3)
    first, second, _ = execution.clientes_tratados.all()
    for client in (first, second):
        validation(client, "id_cliente", "ID_DUPLICADO", "alerta")
    validation(first, "email", "EMAIL_DUPLICADO", "alerta")
    result = report(execution, user)
    assert column(result, "id_cliente")["duplicidades_identificadas"] == {
        "aplicavel": True,
        "registros": 2,
    }
    assert column(result, "email")["duplicidades_identificadas"]["registros"] == 1
    assert column(result, "cnpj")["duplicidades_identificadas"] == {
        "aplicavel": False,
        "registros": None,
    }


@pytest.mark.parametrize(
    "version,known",
    [
        ("2.0.0", True),
        ("2.0.1", True),
        ("3a.1+local2.0.1", True),
        ("3a.1+local2.0.1-2f", True),
        ("", False),
        ("private-old-version", False),
    ],
)
def test_historical_coverage_never_infers_approval(snapshot_factory, user, version, known):
    execution = snapshot_factory(version=version)
    result = report(execution, user)
    assert result["versao_historica_reconhecida"] is known
    assert result["versao_regras_execucao"] == (version if known else None)
    assert all(
        c["nao_avaliados"] == {"quantidade": None, "motivo": "cobertura_nao_persistida"}
        for c in result["colunas"]
    )
    assert all(c["regras"] == [] for c in result["colunas"])


def test_unknown_identifiers_are_bucketed_before_aggregation(snapshot_factory, user):
    execution = snapshot_factory()
    client = execution.clientes_tratados.get()
    for code in ("private-code-one", "private-code-two"):
        validation(client, "email", code)
    validation(client, "private-field", "private-code")
    change(client, "private-field", "private-code")
    result = report(execution, user)
    rule = column(result, "email")["regras"]
    assert rule == [
        {"codigo": "REGRA_NAO_PUBLICADA", "severidade": "erro", "ocorrencias": 2, "registros": 1}
    ]
    assert result["evidencias_fora_das_colunas"] == {"validacoes": 1, "alteracoes": 1}
    assert "private" not in json.dumps(result)


def test_coherent_empty_snapshot_has_zero_counts_and_undefined_denominators(snapshot_factory, user):
    result = report(snapshot_factory(count=0), user)
    assert result["total_registros"] == 0
    for c in result["colunas"]:
        assert c["ausentes_origem"] == c["ausentes_tratado"] == {"quantidade": 0, "denominador": 0}
        assert c["registros_com_erro"] == 0
        assert c["nao_avaliados"]["quantidade"] is None
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize(
    "identity",
    [
        "anonymous",
        "none",
        "inactive",
        "stale-inactive",
        "unsaved",
        "other",
        "staff",
        "superuser",
        "auditor",
    ],
)
def test_only_active_persisted_owner_can_read(
    snapshot_factory, user, other_user, django_user_model, identity
):
    execution = snapshot_factory()
    actor = other_user
    if identity == "anonymous":
        actor = AnonymousUser()
    elif identity == "none":
        actor = None
    elif identity == "inactive":
        user.is_active = False
        actor = user
    elif identity == "stale-inactive":
        django_user_model.objects.filter(pk=user.pk).update(is_active=False)
        actor = user
    elif identity == "unsaved":
        actor = django_user_model(pk=user.pk, username="unsaved")
    elif identity == "staff":
        other_user.is_staff = True
        other_user.save()
    elif identity == "superuser":
        other_user.is_superuser = True
        other_user.save()
    elif identity == "auditor":
        other_user.user_permissions.add(Permission.objects.get(codename="view_all_audit"))
    if identity in {"other", "staff", "superuser", "auditor"}:
        assert_error("execucao_indisponivel", lambda: report(execution, actor))
    else:
        with pytest.raises(PermissionDenied):
            report(execution, actor)


@pytest.mark.parametrize("identifier", ["bad", None, 123, uuid4()])
def test_bad_or_missing_execution_is_sanitized(user, identifier):
    assert_error(
        "execucao_indisponivel", lambda: build_quality_report(execucao_id=identifier, user=user)
    )


@pytest.mark.parametrize("state", ["executando", "falhou"])
def test_nonterminal_treatment_is_refused(snapshot_factory, user, state):
    execution = snapshot_factory()
    ExecucaoETL.objects.filter(pk=execution.pk).update(status=state)
    assert_error("estado_incompativel", lambda: report(execution, user))


def test_importation_is_not_a_treated_snapshot(snapshot_factory, user):
    execution = snapshot_factory()
    assert_error("estado_incompativel", lambda: report(execution.execucao_origem, user))


@pytest.mark.parametrize(
    "corruption",
    [
        "declared",
        "source-count",
        "source-status",
        "source-owner",
        "execution-owner",
        "raw-source",
        "raw-shape",
        "validation-client",
        "validation-execution",
        "change-client",
        "change-execution",
        "change-raw",
        "severity",
        "consultation",
    ],
)
def test_integrity_errors_fail_closed(snapshot_factory, user, other_user, corruption):
    execution = snapshot_factory()
    other = snapshot_factory(owner=other_user)
    client = execution.clientes_tratados.get()
    foreign = other.clientes_tratados.get()
    if corruption == "declared":
        ExecucaoETL.objects.filter(pk=execution.pk).update(total_linhas=2)
    elif corruption == "source-count":
        ExecucaoETL.objects.filter(pk=execution.execucao_origem_id).update(total_linhas=2)
    elif corruption == "source-status":
        ExecucaoETL.objects.filter(pk=execution.execucao_origem_id).update(status="falhou")
    elif corruption == "source-owner":
        ExecucaoETL.objects.filter(pk=execution.execucao_origem_id).update(usuario=other_user)
    elif corruption == "execution-owner":
        ExecucaoETL.objects.filter(pk=execution.pk).update(usuario=other_user)
    elif corruption == "raw-source":
        ClienteTratado.objects.filter(pk=client.pk).update(registro_bruto=foreign.registro_bruto)
    elif corruption == "raw-shape":
        RegistroBruto.objects.filter(pk=client.registro_bruto_id).update(dados_originais=[])
    elif corruption == "validation-client":
        validation(foreign, "cnpj", "CNPJ_AUSENTE", execution=execution)
    elif corruption == "validation-execution":
        validation(client, "cnpj", "CNPJ_AUSENTE", execution=other)
    elif corruption in {"change-client", "change-execution", "change-raw"}:
        item = change(client, "cnpj", "synthetic")
        values = {
            "change-client": {"cliente": foreign},
            "change-execution": {"execucao": other},
            "change-raw": {"registro_bruto": foreign.registro_bruto},
        }[corruption]
        AlteracaoAuditada.objects.filter(pk=item.pk).update(**values)
    elif corruption == "severity":
        validation(client, "cnpj", "CNPJ_AUSENTE", "private")
    elif corruption == "consultation":
        consultation = ConsultaCEP.objects.create(
            execucao=other, cep="01001000", resultado="confirmado_api", versao_regra="synthetic"
        )
        ClienteTratado.objects.filter(pk=client.pk).update(consulta_cep=consultation)
    assert_error("snapshot_inconsistente", lambda: report(execution, user))


def business_reads(queries):
    """Classify business reads, excluding BEGIN/SET/COMMIT and cursor control."""
    common, cursors = [], []
    for query in queries:
        sql = query["sql"].lstrip()
        if sql.upper().startswith(("SELECT", "WITH")):
            common.append(sql)
        elif sql.upper().startswith("DECLARE") and re.search(r"\bCURSOR\b", sql, re.I):
            cursors.append(sql)
    return common, cursors


def assert_business_read_budget(queries):
    common, cursors = business_reads(queries)
    assert len(cursors) == 1, "Exactly one main projection cursor is required"
    assert len(common) + len(cursors) <= 10
    assert "origin_email" in cursors[0]
    return len(common), len(cursors)


def assert_public_projection(sql):
    projection = re.split(r"\bSELECT\s+", sql, maxsplit=1, flags=re.I)[1]
    projection = re.split(r"\s+FROM\s+", projection, maxsplit=1, flags=re.I)[0]
    expressions = projection.split(", ")
    allowed = {
        f'"{ClienteTratado._meta.db_table}"."{field}" AS "{field}"' for field in REQUIRED_COLUMNS
    }
    allowed.update(
        f'("{RegistroBruto._meta.db_table}"."dados_originais" -> \'{field}\') AS "origin_{field}"'
        for field in REQUIRED_COLUMNS
    )
    assert len(expressions) == 2 * len(REQUIRED_COLUMNS)
    assert set(expressions) == allowed


def test_query_budget_streaming_and_no_write_locks(snapshot_factory, user, monkeypatch):
    monkeypatch.setattr(quality_report, "BATCH_SIZE", 2)
    counts = []
    for size in (1, 9, 501):
        execution = snapshot_factory(count=size)
        with CaptureQueriesContext(connection) as queries:
            assert report(execution, user)["total_registros"] == size
        counts.append(assert_business_read_budget(queries))
        common, cursors = business_reads(queries)
        assert_public_projection(cursors[0])
        assert all('"password"' not in sql and '"detalhes"' not in sql for sql in common + cursors)
        sql = [q["sql"].upper() for q in queries]
        assert not any("FOR UPDATE" in s or "FOR SHARE" in s for s in sql)
        assert not any(s.lstrip().startswith(("INSERT", "UPDATE", "DELETE")) for s in sql)
        # Negative controls: another cursor or a private projection must fail.
        with pytest.raises(AssertionError, match="Exactly one"):
            assert_business_read_budget(list(queries) + [{"sql": cursors[0]}])
        with pytest.raises(AssertionError):
            assert_public_projection(
                cursors[0].replace(' AS "origin_email"', ' AS "private_alias"')
            )
        with pytest.raises(AssertionError):
            assert_public_projection(
                cursors[0].replace(
                    f'"{ClienteTratado._meta.db_table}"."email" AS "email"',
                    '"auth_user"."password" AS "email"',
                )
            )
    assert len(set(counts)) == 1


def test_business_read_classifier_excludes_transaction_control():
    sql = [
        "BEGIN",
        "SET TRANSACTION READ ONLY",
        "SELECT 1",
        "DECLARE x CURSOR FOR SELECT 1",
        "FETCH FORWARD 2 FROM x",
        "CLOSE x",
        "COMMIT",
        "ROLLBACK",
    ]
    common, cursors = business_reads([{"sql": statement} for statement in sql])
    assert common == ["SELECT 1"]
    assert cursors == ["DECLARE x CURSOR FOR SELECT 1"]


def test_nested_transaction_is_rejected_without_changing_caller(snapshot_factory, user):
    execution = snapshot_factory()
    with transaction.atomic():
        assert_error("contexto_transacional_incompativel", lambda: report(execution, user))
        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_read_only")
            assert cursor.fetchone()[0] == "off"


def test_actual_postgres_transaction_modes_and_restore(snapshot_factory, user, monkeypatch):
    execution = snapshot_factory()
    original = quality_report._build

    def check(*args):
        with connection.cursor() as cursor:
            cursor.execute("SHOW transaction_isolation")
            assert cursor.fetchone()[0] == "repeatable read"
            cursor.execute("SHOW transaction_read_only")
            assert cursor.fetchone()[0] == "on"
        return original(*args)

    monkeypatch.setattr(quality_report, "_build", check)
    report(execution, user)
    with connection.cursor() as cursor:
        cursor.execute("SHOW transaction_isolation")
        assert cursor.fetchone()[0] == "read committed"
        cursor.execute("SHOW transaction_read_only")
        assert cursor.fetchone()[0] == "off"


def test_database_failure_is_sanitized_and_transaction_restored(
    snapshot_factory, user, monkeypatch
):
    execution = snapshot_factory()

    def failing(*args):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 / 0")

    monkeypatch.setattr(quality_report, "_build", failing)
    assert_error("relatorio_indisponivel", lambda: report(execution, user))
    assert connection.get_autocommit() and not connection.in_atomic_block
    assert ExecucaoETL.objects.filter(pk=execution.pk).exists()


def test_read_only_guard_really_prevents_accidental_writes(snapshot_factory, user, monkeypatch):
    execution = snapshot_factory()

    def write(*args):
        ExecucaoETL.objects.filter(pk=execution.pk).update(total_linhas=99)

    monkeypatch.setattr(quality_report, "_build", write)
    assert_error("relatorio_indisponivel", lambda: report(execution, user))
    execution.refresh_from_db()
    assert execution.total_linhas == 1


def test_repeatable_read_keeps_same_cut_without_blocking_writer(snapshot_factory, user):
    execution = snapshot_factory()
    client = execution.clientes_tratados.get()

    def write():
        close_old_connections()
        try:
            ClienteTratado.objects.filter(pk=client.pk).update(email=None)
            validation(client, "email", "EMAIL_SINTAXE_INVALIDA")
        finally:
            close_old_connections()

    started = False

    def interleave(execute, sql, params, many, context):
        nonlocal started
        result = execute(sql, params, many, context)
        if not started and "jsonb_typeof" in sql:
            started = True
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(write).result(timeout=10)
        return result

    with connection.execute_wrapper(interleave):
        old = column(report(execution, user), "email")
    new = column(report(execution, user), "email")
    assert started
    assert old["ausentes_tratado"]["quantidade"] == old["registros_com_erro"] == 0
    assert new["ausentes_tratado"]["quantidade"] == new["registros_com_erro"] == 1


def test_real_pipeline_review_gold_and_openapi_unchanged(gold_factory, user, monkeypatch):
    execution = gold_factory()
    before = history()
    projection = gold.project_gold(execucao_id=execution.pk, user=user)
    schema = SchemaGenerator().get_schema(request=None, public=True)

    def forbidden(*args, **kwargs):
        raise AssertionError("report called an operational service/network")

    monkeypatch.setattr(normalization, "normalize_records", forbidden)
    monkeypatch.setattr(review, "_effective", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    first = report(execution, user)
    assert report(execution, user) == first
    assert history() == before
    assert SchemaGenerator().get_schema(request=None, public=True) == schema
    monkeypatch.undo()
    assert gold.project_gold(execucao_id=execution.pk, user=user) == projection


def test_human_decision_is_not_applied_to_report(gold_factory, gold_row, user):
    execution = gold_factory(rows=[{**gold_row, "cnpj": None}])
    before = report(execution, user)
    evidence = execution.validacoes.get(codigo_regra="CNPJ_AUSENTE")
    pending = review.propose_correction(
        validacao_id=evidence.pk, user=user, valores_propostos={"cnpj": "12ABC34501DE35"}
    )
    review.decide_pending(
        pendencia_id=pending.pk, user=user, resultado="aprovada", justificativa="Synthetic review."
    )
    snapshot = history()
    gold_before = gold.project_gold(execucao_id=execution.pk, user=user)
    assert report(execution, user) == before
    assert history() == snapshot
    assert gold.project_gold(execucao_id=execution.pk, user=user) == gold_before


def test_connection_failure_before_first_query_is_sanitized(user, monkeypatch):
    def unavailable():
        raise DatabaseError("private connection details")

    monkeypatch.setattr(connection, "get_autocommit", unavailable)
    assert_error(
        "relatorio_indisponivel", lambda: build_quality_report(execucao_id=uuid4(), user=user)
    )


@pytest.mark.parametrize("disabled", [False, None, "absent"])
def test_enabled_server_cursors_preserve_current_result(
    snapshot_factory, user, monkeypatch, disabled
):
    execution = snapshot_factory()
    before = report(execution, user)
    if disabled == "absent":
        monkeypatch.delitem(connection.settings_dict, "DISABLE_SERVER_SIDE_CURSORS", raising=False)
    else:
        monkeypatch.setitem(connection.settings_dict, "DISABLE_SERVER_SIDE_CURSORS", disabled)
    assert report(execution, user) == before


def test_disabled_server_cursors_are_refused_before_any_report_query(
    snapshot_factory, user, monkeypatch
):
    execution = snapshot_factory()
    monkeypatch.setitem(connection.settings_dict, "DISABLE_SERVER_SIDE_CURSORS", True)

    def forbidden(*args, **kwargs):
        raise AssertionError("Report must refuse before transaction/queryset evaluation")

    monkeypatch.setattr(quality_report, "_build", forbidden)
    with CaptureQueriesContext(connection) as queries:
        assert_error("cursores_servidor_indisponiveis", lambda: report(execution, user))
    assert list(queries) == []
    assert connection.get_autocommit() and not connection.in_atomic_block


def test_installed_django_materializes_iterator_when_server_cursors_are_disabled(
    snapshot_factory, monkeypatch
):
    execution = snapshot_factory(count=5)
    fetched = []
    original_cursor = connection.cursor

    class Probe:
        def __init__(self, wrapped):
            self.wrapped = wrapped

        def __getattr__(self, name):
            return getattr(self.wrapped, name)

        def fetchmany(self, size):
            rows = self.wrapped.fetchmany(size)
            fetched.append(len(rows))
            return rows

    monkeypatch.setitem(connection.settings_dict, "DISABLE_SERVER_SIDE_CURSORS", True)
    monkeypatch.setattr(connection, "cursor", lambda *a, **k: Probe(original_cursor(*a, **k)))
    # Exercise the actual Django/psycopg path, not the guarded report.
    iterator = (
        execution.clientes_tratados.order_by("pk")
        .values_list("pk", flat=True)
        .iterator(chunk_size=2)
    )
    try:
        next(iterator)
        assert fetched == [2, 2, 1, 0], "All batches are fetched before the first value is yielded"
    finally:
        iterator.close()


@pytest.mark.parametrize("interruption", ["postgres-fetch-error", "keyboard-interrupt"])
def test_interruption_after_processed_batch_closes_cursor_and_restores_connection(
    gold_factory, gold_row, user, monkeypatch, interruption
):
    execution = gold_factory(rows=[{**gold_row, "email": None}, gold_row, gold_row])
    before = history()
    projection = gold.project_gold(execucao_id=execution.pk, user=user)
    observed = {"processed_values": 0, "batches": [], "close_calls": 0, "sqlstate": None}
    original_cursor = connection.chunked_cursor
    original_absent = quality_report.is_absent
    cursors = []

    def observe_absence(value):
        observed["processed_values"] += 1
        return original_absent(value)

    class InterruptedCursor:
        def __init__(self, wrapped):
            self.wrapped = wrapped

        def __getattr__(self, name):
            return getattr(self.wrapped, name)

        def fetchmany(self, size):
            if observed["batches"]:
                assert observed["processed_values"] == 2 * len(REQUIRED_COLUMNS) * 2
                if interruption == "keyboard-interrupt":
                    raise KeyboardInterrupt("synthetic external interruption")
                # Invalidate the real PostgreSQL portal. The following FETCH
                # fails in psycopg with SQLSTATE 34000, after a processed batch.
                name = self.wrapped.cursor.name
                with connection.cursor() as control:
                    control.execute("CLOSE " + connection.ops.quote_name(name))
                try:
                    return self.wrapped.fetchmany(size)
                except DatabaseError as error:
                    observed["sqlstate"] = error.__cause__.sqlstate
                    raise
            rows = self.wrapped.fetchmany(size)
            observed["batches"].append(len(rows))
            return rows

        def close(self):
            observed["close_calls"] += 1
            return self.wrapped.close()

    def open_cursor():
        wrapped = original_cursor()
        cursors.append(wrapped.cursor)
        return InterruptedCursor(wrapped)

    sentinel = object()
    result = sentinel
    with monkeypatch.context() as patch:
        patch.setattr(quality_report, "BATCH_SIZE", 2)
        patch.setattr(quality_report, "is_absent", observe_absence)
        patch.setattr(connection, "chunked_cursor", open_cursor)
        if interruption == "postgres-fetch-error":
            with pytest.raises(ValidationError) as caught:
                result = report(execution, user)
            assert caught.value.code == "relatorio_indisponivel"
            assert caught.value.message == quality_report.ERRORS["relatorio_indisponivel"]
            assert observed["sqlstate"] == "34000"
            assert cursors[0].name not in str(caught.value)
        else:
            with pytest.raises(KeyboardInterrupt, match="synthetic external interruption"):
                result = report(execution, user)
    assert result is sentinel, "No partial report was returned"
    assert observed["batches"] == [2] and observed["close_calls"] == 1
    assert len(cursors) == 1 and cursors[0].closed
    assert connection.get_autocommit() and not connection.in_atomic_block
    with connection.cursor() as cursor:
        cursor.execute("SHOW transaction_isolation")
        assert cursor.fetchone()[0] == "read committed"
        cursor.execute("SHOW transaction_read_only")
        assert cursor.fetchone()[0] == "off"
        cursor.execute("SELECT count(*) FROM pg_cursors WHERE name = %s", [cursors[0].name])
        assert cursor.fetchone()[0] == 0
        cursor.execute("SELECT 1")
        assert cursor.fetchone()[0] == 1
    assert history() == before
    assert gold.project_gold(execucao_id=execution.pk, user=user) == projection
    assert report(execution, user)["total_registros"] == 3
