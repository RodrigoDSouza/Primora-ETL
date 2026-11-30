"""Gold/export REST contracts over real PostgreSQL pipelines and durable audit."""

import csv
import hashlib
import io
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.contrib.auth.models import Permission
from django.db import DatabaseError, connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import resolve, reverse

from apps.etl.models import ArquivoImportado, EventoAuditoria, ExecucaoETL, ResultadoValidacao
from apps.etl.services import exports
from apps.etl.services.gold import project_gold
from apps.etl.services.review import decide_pending, propose_correction

from . import test_exports as export_checks
from . import test_gold as fixtures

gold_factory = fixtures.gold_factory
gold_row = fixtures.gold_row
postal_row = fixtures.postal_row
no_real_postal_queries = fixtures.no_real_postal_queries
pytestmark = pytest.mark.django_db(transaction=True)
FORMATS = ("csv", "xlsx", "json")


def route(execution, action="gold"):
    pk = execution.pk if hasattr(execution, "pk") else execution
    return reverse(f"api:execucao-{action}", args=[str(pk)])


@pytest.fixture
def browser(user):
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(user)
    return browser


def token(browser):
    response = browser.get(reverse("api:auth-csrf"))
    assert response.status_code == 200
    return response.json()["csrf_token"]


def body(browser, execution, format="csv", only=True):
    response = browser.get(route(execution))
    assert response.status_code == 200
    return {
        "formato": format,
        "sha256_gold": response.json()["sha256_gold"],
        "somente_elegiveis": only,
    }


def download(browser, execution, payload):
    return browser.post(
        route(execution, "exportacoes"),
        payload,
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token(browser),
    )


def parsed(response, format):
    return export_checks.records(SimpleNamespace(conteudo=response.content), format)


def test_gold_uses_real_projection_and_get_preserves_every_etl_table(browser, gold_factory, user):
    execution = gold_factory()
    expected = project_gold(execucao_id=execution.pk, user=user)
    before = fixtures.history()

    def readonly(execute, sql, params, many, context):
        assert (
            not sql.lstrip()
            .upper()
            .startswith(("INSERT", "UPDATE", "DELETE", "CREATE", "ALTER", "DROP"))
        ), sql
        return execute(sql, params, many, context)

    with connection.execute_wrapper(readonly):
        response = browser.get(route(execution))
    assert response.status_code == 200
    result = response.json()
    assert set(result) == {
        "count",
        "next",
        "previous",
        "results",
        "execucao_id",
        "arquivo_id",
        "versao_politica",
        "sha256_gold",
        "indicadores",
    }
    assert result["sha256_gold"] == expected["sha256_projecao"]
    assert result["indicadores"]["elegiveis"] == 1
    row = result["results"][0]
    assert set(row) == {
        "cliente_id",
        "numero_linha",
        "valores_efetivos",
        "status_cnpj",
        "status_cep",
        "elegivel",
        "motivos_nao_elegibilidade",
    }
    assert row["valores_efetivos"] == expected["registros"][0]["valores_efetivos"]
    assert row["elegivel"] is True
    assert fixtures.history() == before
    assert "no-store" in response.headers["Cache-Control"]


def test_gold_does_not_expose_internal_messages_references_or_metadata(browser, gold_factory):
    execution = gold_factory()
    ExecucaoETL.objects.filter(pk=execution.pk).update(
        metricas={"token": "private-secret"}, erro_resumido="private-secret"
    )
    ResultadoValidacao.objects.create(
        execucao=execution,
        cliente=execution.clientes_tratados.get(),
        campo="private-secret",
        codigo_regra="private-secret",
        resultado="private-secret",
        severidade="erro",
        mensagem="password=private-secret",
        detalhes={"token": "private-secret"},
    )
    response = browser.get(route(execution))
    assert response.status_code == 200
    assert "private-secret" not in response.content.decode()
    assert response.json()["results"][0]["motivos_nao_elegibilidade"] == [
        {"campo": None, "codigo": "REGRA_NAO_PUBLICADA"}
    ]
    assert response.json()["results"][0]["elegivel"] is False
    assert "referencia" not in response.json()
    assert "registros_bloqueados_por_codigo" not in response.json()["indicadores"]


def test_gold_filters_preserve_scope_and_exact_client_id(
    browser, gold_factory, gold_row, other_user
):
    execution = gold_factory(rows=[gold_row, {**gold_row, "id_cliente": "00018", "cnpj": None}])
    gold_factory(owner=other_user)
    filtered = browser.get(route(execution), {"cliente": "00018", "elegivel": "false"})
    assert filtered.status_code == 200
    assert filtered.json()["count"] == 1
    assert filtered.json()["results"][0]["valores_efetivos"]["id_cliente"] == "00018"
    assert filtered.json()["indicadores"]["total_registros"] == 2
    assert browser.get(route(execution), {"cliente": "18"}).json()["count"] == 0
    assert browser.get(route(execution), {"elegivel": "true"}).json()["count"] == 1
    assert browser.get(route(execution), {"elegivel": "false"}).json()["count"] == 1


@pytest.mark.parametrize(
    "params",
    [
        {"page": "0"},
        {"page": "-1"},
        {"page": "1.0"},
        {"page": "last"},
        {"page": "abc"},
        {"page": ""},
        {"cliente": ""},
        {"elegivel": ""},
        {"page_size": "999"},
        {"ordering": "id"},
        {"cliente": "x" * 256},
        {"elegivel": "1"},
        {"elegivel": "True"},
        {"cliente": ["a", "b"]},
        {"referencia": "private"},
    ],
)
def test_invalid_gold_filters_fail_closed(browser, gold_factory, params):
    execution = gold_factory()
    response = browser.get(route(execution), params)
    assert response.status_code == 400
    assert "results" not in response.json()


def test_gold_pagination_has_fixed_limit_and_persisted_line_order(browser, gold_factory, gold_row):
    execution = gold_factory(
        rows=[{**gold_row, "id_cliente": f"C-{index:03d}"} for index in range(27)]
    )
    first = browser.get(route(execution)).json()
    second = browser.get(route(execution), {"page": "2"}).json()
    assert first["count"] == 27 and len(first["results"]) == 25
    assert len(second["results"]) == 2 and second["next"] is None
    assert [row["numero_linha"] for row in first["results"] + second["results"]] == list(
        range(1, 28)
    )
    assert first["sha256_gold"] == second["sha256_gold"]
    assert browser.get(route(execution), {"page": "3"}).status_code == 404


@pytest.mark.parametrize("format", FORMATS)
def test_download_reuses_export_service_and_receipt_is_durable(browser, gold_factory, user, format):
    execution = gold_factory()
    payload = body(browser, execution, format)
    before = fixtures.history()
    response = download(browser, execution, payload)
    assert response.status_code == 200
    assert response.headers["Content-Type"] == exports.CONTENT_TYPES[format]
    assert response.headers["Content-Disposition"].startswith('attachment; filename="primora-gold-')
    assert response.headers["Content-Disposition"].endswith(f'.{format}"')
    assert int(response.headers["Content-Length"]) == len(response.content)
    assert response.headers["X-Conteudo-SHA256"] == hashlib.sha256(response.content).hexdigest()
    assert response.headers["X-Gold-SHA256"] == payload["sha256_gold"]
    assert response.headers["X-Registros-Exportados"] == "1"
    assert response.headers["X-Registros-Excluidos"] == "0"
    rows = parsed(response, format)
    assert len(rows) == 1 and set(rows[0]) == set(exports.COLUMNS)
    assert rows[0]["id_cliente"] == "00017" and rows[0]["cnpj"] == "12ABC34501DE35"
    assert rows[0]["data_cadastro"] == "2026-02-01" and rows[0]["elegivel"] is True
    event = EventoAuditoria.objects.get(pk=response.headers["X-Exportacao-Id"])
    assert event.operacao == "exportacao_gerada" and event.usuario_iniciador_id == user.pk
    assert event.metadados["sha256_conteudo"] == response.headers["X-Conteudo-SHA256"]
    verification = connection.copy(alias="gold_export_verification")
    try:
        with verification.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM etl_eventoauditoria WHERE id = %s", [event.pk])
            assert cursor.fetchone()[0] == 1
    finally:
        verification.close()
    after = fixtures.history()
    for name in before:
        if name != "EventoAuditoria":
            assert after[name] == before[name]
    assert len(after["EventoAuditoria"]) == len(before["EventoAuditoria"]) + 1
    assert "no-store" in response.headers["Cache-Control"]
    assert response.headers["Content-Security-Policy"] == "sandbox"


@pytest.mark.parametrize("format", FORMATS)
def test_no_eligible_rows_generate_valid_empty_files(browser, gold_factory, gold_row, format):
    execution = gold_factory(rows=[{**gold_row, "cnpj": None}])
    response = download(browser, execution, body(browser, execution, format))
    assert response.status_code == 200
    assert parsed(response, format) == [] and len(response.content) > 0
    assert response.headers["X-Registros-Exportados"] == "0"
    assert response.headers["X-Registros-Excluidos"] == "1"
    all_rows = download(browser, execution, body(browser, execution, format, only=False))
    assert len(parsed(all_rows, format)) == 1
    assert parsed(all_rows, format)[0]["elegivel"] is False


@pytest.mark.parametrize("format", FORMATS)
@pytest.mark.parametrize(
    "text",
    [
        "=1+1",
        "+SUM(A1:A2)",
        "-1+1",
        "@SUM(A1:A2)",
        "\t=1+1",
        "\r=1+1",
        "\n=1+1",
        " +SUM(A1:A2)",
        "\ufeff=1+1",
        "=cmd|'/C calc'!A0",
    ],
)
def test_formula_payloads_remain_literal_in_downloads(
    browser, gold_factory, gold_row, format, text
):
    execution = gold_factory(rows=[{**gold_row, "razao_social": text}])
    response = download(browser, execution, body(browser, execution, format, only=False))
    assert response.status_code == 200
    # The service's CSV protection is reversible; XLSX stores literal text.
    expected = project_gold(execucao_id=execution.pk, user=execution.arquivo.usuario)["registros"][
        0
    ]["valores_efetivos"]["razao_social"]
    assert parsed(response, format)[0]["razao_social"] == expected
    if format == "csv":
        raw_rows = list(
            csv.DictReader(
                io.StringIO(response.content.decode("utf-8-sig"), newline=""), delimiter=";"
            )
        )
        assert raw_rows[0]["razao_social"] == "'" + expected
    if format == "xlsx":
        import openpyxl

        book = openpyxl.load_workbook(io.BytesIO(response.content), data_only=False)
        try:
            column = exports.COLUMNS.index("razao_social") + 1
            assert book.active.cell(2, column).data_type == "s"
        finally:
            book.close()


@pytest.mark.parametrize("privilege", ["normal", "staff", "global", "superuser"])
def test_other_owner_is_inaccessible_even_with_global_audit(
    browser, gold_factory, user, other_user, privilege
):
    execution = gold_factory(owner=other_user)
    if privilege in {"staff", "superuser"}:
        user.is_staff = True
        user.is_superuser = privilege == "superuser"
        user.save(update_fields=["is_staff", "is_superuser"])
    if privilege == "global":
        user.user_permissions.add(
            Permission.objects.get(content_type__app_label="etl", codename="view_all_audit")
        )
    assert browser.get(route(execution)).status_code == 404
    payload = {"formato": "json", "sha256_gold": "0" * 64, "somente_elegiveis": False}
    assert download(browser, execution, payload).status_code == 404
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


@pytest.mark.parametrize("identifier", ["invalid-uuid", "37549b05-8e14-4566-ad67-7f3f7e0a179b"])
def test_invalid_and_missing_executions_are_404(browser, identifier):
    assert browser.get(route(identifier)).status_code == 404
    assert (
        download(
            browser,
            identifier,
            {"formato": "csv", "sha256_gold": "0" * 64, "somente_elegiveis": True},
        ).status_code
        == 404
    )


def test_authentication_and_csrf_are_mandatory(browser, gold_factory):
    execution = gold_factory()
    payload = body(browser, execution)
    assert (
        browser.post(
            route(execution, "exportacoes"), payload, content_type="application/json"
        ).status_code
        == 403
    )
    anonymous = Client(enforce_csrf_checks=True)
    assert anonymous.get(route(execution)).status_code == 403
    assert (
        anonymous.post(
            route(execution, "exportacoes"), payload, content_type="application/json"
        ).status_code
        == 403
    )
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


@pytest.mark.parametrize(
    "change",
    [
        {"formato": "pdf"},
        {"formato": "CSV"},
        {"sha256_gold": "invalid"},
        {"somente_elegiveis": "true"},
        {"somente_elegiveis": 1},
        {"somente_elegiveis": None},
        {"private": "private-secret"},
        {"sha256_gold": None},
    ],
)
def test_invalid_export_payload_is_400_without_audit(browser, gold_factory, change):
    execution = gold_factory()
    payload = {**body(browser, execution), **change}
    response = download(browser, execution, payload)
    assert response.status_code == 400
    assert "Content-Disposition" not in response
    assert "private-secret" not in response.content.decode()
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


@pytest.mark.parametrize("field", ["formato", "sha256_gold", "somente_elegiveis"])
def test_export_fields_are_required(browser, gold_factory, field):
    execution = gold_factory()
    payload = body(browser, execution)
    del payload[field]
    assert download(browser, execution, payload).status_code == 400
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


def test_export_query_params_duplicate_json_and_get_are_rejected(browser, gold_factory):
    execution = gold_factory()
    payload = body(browser, execution)
    response = browser.post(
        route(execution, "exportacoes") + "?formato=csv",
        payload,
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token(browser),
    )
    assert response.status_code == 400
    response = browser.post(
        route(execution, "exportacoes"),
        '{"formato":"csv","formato":"json"}',
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token(browser),
    )
    assert response.status_code == 400
    assert browser.get(route(execution, "exportacoes")).status_code == 405
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


@pytest.mark.parametrize("limit", ["bytes", "rows", "cells", "expanded"])
@pytest.mark.parametrize("format", FORMATS)
def test_existing_export_budgets_are_enforced(
    browser, gold_factory, gold_row, settings, limit, format
):
    execution = gold_factory(rows=[gold_row, {**gold_row, "id_cliente": "00018"}])
    payload = body(browser, execution, format, only=False)
    if limit == "bytes":
        settings.ETL_MAX_EXPORT_BYTES = 128
    elif limit == "rows":
        settings.ETL_MAX_ROWS = 1
    elif limit == "cells":
        settings.ETL_MAX_CELLS = 1
    else:
        settings.ETL_MAX_EXPANDED_BYTES = 1
    response = download(browser, execution, payload)
    assert response.status_code == 409
    assert response.json()["erro"]["codigo"] == "gold_incompativel"
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


@pytest.mark.parametrize("failure", ["writer", "audit", "audit_after_insert", "io"])
def test_generation_failures_never_send_partial_files_or_false_receipts(
    browser, gold_factory, monkeypatch, failure
):
    execution = gold_factory()
    payload = body(browser, execution)

    def fail(*args, **kwargs):
        if failure == "io":
            raise OSError("private-secret")
        raise DatabaseError("password=private-secret SQL internal")

    if failure in {"writer", "io"}:
        monkeypatch.setattr(exports, "_csv", fail)
    elif failure == "audit":
        monkeypatch.setattr(exports, "record_event", fail)
    else:
        original = exports.record_event

        def insert_then_fail(**kwargs):
            original(**kwargs)
            fail()

        monkeypatch.setattr(exports, "record_event", insert_then_fail)
    response = download(browser, execution, payload)
    assert response.status_code == (500 if failure == "io" else 503)
    assert "Content-Disposition" not in response
    assert "private-secret" not in response.content.decode()
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


def test_review_changes_hash_and_stale_export_does_not_silently_switch_cut(
    browser, gold_factory, gold_row, user
):
    execution = gold_factory(rows=[{**gold_row, "cnpj": None}])
    old = body(browser, execution, "json", only=False)
    pending = propose_correction(
        validacao_id=execution.validacoes.get(codigo_regra="CNPJ_AUSENTE").pk,
        user=user,
        valores_propostos={"cnpj": "12ABC34501DE35"},
    )
    decide_pending(
        pendencia_id=pending.pk,
        user=user,
        resultado="aprovada",
        justificativa="Conferido em teste.",
    )
    response = download(browser, execution, old)
    assert (
        response.status_code == 409
        and response.json()["erro"]["codigo"] == "referencia_desatualizada"
    )
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()
    fresh = body(browser, execution, "json")
    assert fresh["sha256_gold"] != old["sha256_gold"]
    response = download(browser, execution, fresh)
    assert response.status_code == 200
    assert parsed(response, "json")[0]["cnpj"] == "12ABC34501DE35"


@pytest.mark.parametrize("kind", ["importacao", "falhou", "vazio"])
def test_invalid_or_empty_snapshots_are_refused_without_fabricated_gold(
    browser, gold_factory, user, kind
):
    execution = gold_factory()
    if kind == "importacao":
        execution = execution.execucao_origem
    elif kind == "falhou":
        ExecucaoETL.objects.filter(pk=execution.pk).update(status="falhou")
    else:
        document = ArquivoImportado.objects.create(
            usuario=user,
            nome_original="vazio.json",
            formato="json",
            tamanho_bytes=2,
            sha256="a" * 64,
            arquivo="privado/vazio.json",
        )
        source = ExecucaoETL.objects.create(
            arquivo=document, usuario=user, status="concluido", total_linhas=0
        )
        execution = ExecucaoETL.objects.create(
            arquivo=document,
            usuario=user,
            tipo="tratamento",
            execucao_origem=source,
            status="concluido",
            total_linhas=0,
            versao_regras="2.0.1",
        )
    response = browser.get(route(execution))
    assert response.status_code == 409
    assert (
        download(
            browser,
            execution,
            {"formato": "json", "sha256_gold": "0" * 64, "somente_elegiveis": True},
        ).status_code
        == 409
    )
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


def test_export_view_remains_non_atomic_with_atomic_requests_enabled(
    browser, gold_factory, monkeypatch
):
    execution = gold_factory()
    payload = body(browser, execution)
    assert "default" in resolve(route(execution, "exportacoes")).func._non_atomic_requests
    monkeypatch.setitem(connection.settings_dict, "ATOMIC_REQUESTS", True)
    response = download(browser, execution, payload)
    assert response.status_code == 200
    assert EventoAuditoria.objects.filter(operacao="exportacao_gerada").count() == 1


@pytest.mark.parametrize("mode", ["gold", *FORMATS])
def test_select_count_stays_constant_as_rows_grow(browser, gold_factory, gold_row, mode):
    counts = []
    for size in (1, 27):
        execution = gold_factory(
            rows=[{**gold_row, "id_cliente": f"C-{i:03d}"} for i in range(size)]
        )
        payload = body(browser, execution, mode) if mode != "gold" else None
        csrf = token(browser)
        with CaptureQueriesContext(connection) as queries:
            response = (
                browser.get(route(execution))
                if mode == "gold"
                else browser.post(
                    route(execution, "exportacoes"),
                    payload,
                    content_type="application/json",
                    HTTP_X_CSRFTOKEN=csrf,
                )
            )
        assert response.status_code == 200
        selects = [q["sql"] for q in queries if q["sql"].lstrip().upper().startswith("SELECT")]
        counts.append(len(selects))
        assert len(selects) <= (9 if mode == "gold" else 24)
    assert counts[0] == counts[1]


def test_cross_origin_download_headers_and_no_permanent_storage(browser, gold_factory, settings):
    execution = gold_factory()
    origin = "http://localhost:4200"
    settings.CORS_ALLOWED_ORIGINS = [origin]
    settings.CSRF_TRUSTED_ORIGINS = [origin]
    before = sorted(
        path.as_posix() for path in settings.PRIVATE_UPLOAD_ROOT.rglob("*") if path.is_file()
    )
    response = browser.post(
        route(execution, "exportacoes"),
        body(browser, execution),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token(browser),
        HTTP_ORIGIN=origin,
    )
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == origin
    exposed = {
        name.strip().lower()
        for name in response.headers["Access-Control-Expose-Headers"].split(",")
    }
    assert {
        "content-disposition",
        "x-exportacao-id",
        "x-conteudo-sha256",
        "x-gold-sha256",
        "x-registros-exportados",
        "x-registros-excluidos",
    } <= exposed
    assert "set-cookie" not in exposed
    after = sorted(
        path.as_posix() for path in settings.PRIVATE_UPLOAD_ROOT.rglob("*") if path.is_file()
    )
    assert after == before


@pytest.mark.parametrize("format", FORMATS)
def test_public_policy_in_every_download_preserves_values_and_history(
    browser, gold_factory, user, format
):
    execution = gold_factory()
    execution.metricas = {"private": "private-metadata-secret"}
    execution.save(update_fields=["metricas"])
    for field, code in [
        ("private-field-secret", "private-code-secret"),
        ("razao_social", "private-code-secret"),
        ("private-field-secret", "CNPJ_AUSENTE"),
        ("cnpj", "CNPJ_AUSENTE"),
    ]:
        ResultadoValidacao.objects.create(
            execucao=execution,
            cliente=execution.clientes_tratados.get(),
            campo=field,
            codigo_regra=code,
            resultado="invalido",
            severidade="erro",
            mensagem="private-message-secret",
            detalhes={"token": "private-details-secret"},
        )
    before = fixtures.history()
    query = browser.get(route(execution))
    public_record = query.json()["results"][0]
    payload = {
        "formato": format,
        "sha256_gold": query.json()["sha256_gold"],
        "somente_elegiveis": False,
    }
    response = download(browser, execution, payload)
    assert response.status_code == 200
    row = parsed(response, format)[0]
    assert not any(
        value in json.dumps(row)
        for value in (
            "private-field-secret",
            "private-code-secret",
            "private-message-secret",
            "private-details-secret",
            "private-metadata-secret",
        )
    )
    actual = {(r["campo"], r["codigo"]) for r in row["motivos_nao_elegibilidade"]}
    expected = {(r["campo"], r["codigo"]) for r in public_record["motivos_nao_elegibilidade"]}
    assert actual == expected
    assert {
        ("razao_social", "REGRA_NAO_PUBLICADA"),
        (None, "REGRA_NAO_PUBLICADA"),
        (None, "CNPJ_AUSENTE"),
        ("cnpj", "CNPJ_AUSENTE"),
    } <= actual
    for field, value in public_record["valores_efetivos"].items():
        assert row[field] == value
    if format == "json":
        assert "private-" not in response.content.decode()
    if format == "xlsx":
        from zipfile import ZipFile

        with ZipFile(io.BytesIO(response.content)) as archive:
            assert all(b"private-" not in archive.read(name) for name in archive.namelist())
    if format == "csv":
        assert "private-" not in response.content.decode("utf-8-sig")
    after = fixtures.history()
    before.pop("EventoAuditoria")
    after.pop("EventoAuditoria")
    assert after == before
    event = EventoAuditoria.objects.get(operacao="exportacao_gerada")
    assert event.metadados["sha256_gold"] == payload["sha256_gold"]
    assert event.metadados["sha256_conteudo"] == hashlib.sha256(response.content).hexdigest()


@pytest.mark.parametrize("format", FORMATS)
@pytest.mark.parametrize("change", ["decision", "base"])
def test_change_between_hash_validation_and_export_projection(
    browser, gold_factory, gold_row, user, monkeypatch, format, change
):
    execution = gold_factory(rows=[{**gold_row, "cnpj": None}])
    payload = body(browser, execution, format, only=False)
    original = project_gold(execucao_id=execution.pk, user=user)
    original_export = exports.export_gold
    calls = []

    def interleave(**kwargs):
        calls.append(kwargs["referencia_gold"])
        assert kwargs["referencia_gold"] == original["referencia"]
        if change == "decision":
            pending = propose_correction(
                validacao_id=execution.validacoes.get(codigo_regra="CNPJ_AUSENTE").pk,
                user=user,
                valores_propostos={"cnpj": "12ABC34501DE35"},
            )
            decide_pending(
                pendencia_id=pending.pk,
                user=user,
                resultado="aprovada",
                justificativa="Intercalacao controlada sem sleeps.",
            )
        else:
            ExecucaoETL.objects.filter(pk=execution.pk).update(metricas={"changed": True})
        return original_export(**kwargs)

    monkeypatch.setattr(exports, "export_gold", interleave)
    response = download(browser, execution, payload)
    assert len(calls) == 1
    events = EventoAuditoria.objects.filter(operacao="exportacao_gerada")
    if change == "base":
        assert response.status_code == 409
        assert not events.exists()
        return
    assert response.status_code == 200
    row = parsed(response, format)[0]
    assert row["cnpj"] is None
    assert row["elegivel"] is False
    event = events.get()
    assert event.metadados["referencia_gold"] == original["referencia"]
    assert event.metadados["sha256_gold"] == payload["sha256_gold"]
    assert response.headers["X-Gold-SHA256"] == payload["sha256_gold"]
    assert event.metadados["sha256_conteudo"] == hashlib.sha256(response.content).hexdigest()
    assert (
        project_gold(execucao_id=execution.pk, user=user)["sha256_projecao"]
        != payload["sha256_gold"]
    )
    if format == "json":
        descriptor = json.loads(response.content)
        assert descriptor["sha256_gold"] == payload["sha256_gold"]
        assert descriptor["referencia_gold"] == original["referencia"]


def test_second_projection_hash_is_checked_before_generation_or_receipt(
    browser, gold_factory, monkeypatch
):
    from apps.etl.services import gold

    execution = gold_factory()
    payload = body(browser, execution, "json", only=False)
    original = gold.project_gold

    def corrupt_only_second_projection(**kwargs):
        projection = original(**kwargs)
        if "referencia" in kwargs:
            projection = {**projection, "sha256_projecao": "0" * 64}
        return projection

    monkeypatch.setattr(gold, "project_gold", corrupt_only_second_projection)
    response = download(browser, execution, payload)
    assert response.status_code == 409
    assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()


@pytest.mark.parametrize("format", FORMATS)
def test_unknown_rule_identifier_does_not_redact_matching_cadastral_value(
    browser, gold_factory, gold_row, format
):
    execution = gold_factory(rows=[{**gold_row, "razao_social": "LEGACY_RULE"}])
    ResultadoValidacao.objects.create(
        execucao=execution,
        cliente=execution.clientes_tratados.get(),
        campo="razao_social",
        codigo_regra="LEGACY_RULE",
        resultado="invalido",
        severidade="erro",
        mensagem="historical internal message",
    )
    response = download(browser, execution, body(browser, execution, format, only=False))
    assert response.status_code == 200
    row = parsed(response, format)[0]
    assert row["razao_social"] == "LEGACY_RULE"
    assert row["motivos_nao_elegibilidade"] == [
        {"campo": "razao_social", "codigo": "REGRA_NAO_PUBLICADA"}
    ]
    assert execution.validacoes.filter(codigo_regra="LEGACY_RULE").exists()
