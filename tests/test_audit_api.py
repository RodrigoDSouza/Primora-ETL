"""Audit REST authorization, stable projections and read-only PostgreSQL queries."""

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from django.apps import apps
from django.contrib.auth.models import Permission
from django.db import DatabaseError, connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.etl.models import (
    ArquivoImportado,
    ClienteTratado,
    EventoAuditoria,
    ExecucaoETL,
    RegistroBruto,
)

pytestmark = pytest.mark.django_db
EVENT_FIELDS = {
    "id",
    "criado_em",
    "operacao",
    "origem",
    "resultado",
    "arquivo_id",
    "execucao_id",
    "usuario_iniciador",
    "usuario_decisor",
    "evento_origem_id",
}
EXECUTION_FIELDS = {
    "id",
    "arquivo",
    "tipo",
    "status",
    "iniciado_em",
    "finalizado_em",
    "usuario_solicitante",
    "executor",
    "total_linhas",
    "versao_regras",
}


def url(kind="eventos", pk=None):
    if pk is not None:
        return reverse("api:auditoria-evento-detail", args=[str(pk)])
    return reverse(f"api:auditoria-{kind}")


def grant(user):
    user.user_permissions.add(
        Permission.objects.get(content_type__app_label="etl", codename="view_all_audit")
    )


@pytest.fixture
def history_factory(user):
    def make(owner=None, *, events=True):
        owner = owner or user
        document = ArquivoImportado.objects.create(
            usuario=owner,
            nome_original="sintetico.csv",
            formato="csv",
            tamanho_bytes=1,
            sha256="a" * 64,
            arquivo="privado/segredo.csv",
            mensagem_validacao="segredo",
        )
        execution = ExecucaoETL.objects.create(
            arquivo=document,
            usuario=owner,
            status="concluido",
            total_linhas=1,
            erro_resumido="password=segredo",
            metricas={"token": "segredo"},
        )
        event = None
        if events:
            event = EventoAuditoria.objects.create(
                arquivo=document,
                execucao=execution,
                usuario_iniciador=owner,
                operacao="importacao_confirmada",
                origem="usuario",
                resultado="sucesso",
                metadados={"token": "segredo", "texto_livre": "<script>segredo</script>"},
                codigo_regra="segredo",
                registro_id="segredo",
            )
        return document, execution, event

    return make


@pytest.mark.parametrize("kind", ["eventos", "execucoes", "detail"])
def test_authentication_and_session(client, history_factory, kind):
    _, _, event = history_factory()
    target = url(pk=event.pk) if kind == "detail" else url(kind)
    # No session may disclose audit records.
    client.logout()
    response = client.get(target)
    assert response.status_code == 403
    assert response.headers["Content-Type"].startswith("application/json")
    assert "Location" not in response.headers
    from django.contrib.auth import get_user_model

    client.force_login(get_user_model().objects.get(pk=event.usuario_iniciador_id))
    response = client.get(target)
    assert response.status_code == 200
    assert "no-store" in response.headers["Cache-Control"]
    assert "private" in response.headers["Cache-Control"]


@pytest.mark.parametrize("privilege", ["normal", "staff", "view", "global"])
def test_owner_scope_and_explicit_global_permission(
    authenticated_client, history_factory, user, other_user, privilege
):
    own, own_execution, own_event = history_factory()
    foreign, foreign_execution, foreign_event = history_factory(other_user)
    if privilege == "staff":
        user.is_staff = True
        user.save(update_fields=["is_staff"])
    elif privilege == "view":
        user.user_permissions.add(
            Permission.objects.get(content_type__app_label="etl", codename="view_eventoauditoria")
        )
    elif privilege == "global":
        grant(user)
    expected = {str(own_event.pk)}
    if privilege == "global":
        expected.add(str(foreign_event.pk))
    assert {row["id"] for row in authenticated_client.get(url()).json()["results"]} == expected
    executions = authenticated_client.get(url("execucoes")).json()["results"]
    assert {row["id"] for row in executions} == (
        {str(own_execution.pk), str(foreign_execution.pk)}
        if privilege == "global"
        else {str(own_execution.pk)}
    )
    detail = authenticated_client.get(url(pk=foreign_event.pk))
    assert detail.status_code == (200 if privilege == "global" else 404)
    # Global audit never expands operational endpoints.
    assert (
        authenticated_client.get(
            reverse("api:execucao-detail", args=[foreign_execution.pk])
        ).status_code
        == 404
    )
    for response in (
        authenticated_client.get(url()),
        authenticated_client.get(url("execucoes")),
        detail,
    ):
        assert "segredo" not in response.content.decode()


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
@pytest.mark.parametrize("field", ["arquivo", "execucao", "usuario"])
def test_foreign_and_missing_filter_references_are_errors(
    authenticated_client, history_factory, other_user, kind, field
):
    history_factory()
    document, execution, _ = history_factory(other_user)
    values = {"arquivo": document.pk, "execucao": execution.pk, "usuario": other_user.pk}
    response = authenticated_client.get(url(kind), {field: str(values[field])})
    assert response.status_code == 400
    assert field in response.json()
    missing = "999999999" if field == "usuario" else str(uuid.uuid4())
    assert authenticated_client.get(url(kind), {field: missing}).status_code == 400


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
@pytest.mark.parametrize(
    "field", ["arquivo", "execucao", "usuario", "operacao", "resultado", "cliente"]
)
def test_valid_filters(authenticated_client, history_factory, user, kind, field):
    document, execution, event = history_factory()
    history_factory()
    RegistroBruto.objects.create(
        execucao=execution, numero_linha=1, dados_originais={"id_cliente": "00017"}
    )
    # A different operation/result prevents the other execution from matching.
    other = EventoAuditoria.objects.exclude(pk=event.pk).get()
    other.operacao, other.resultado, other.usuario_iniciador = "execucao_falhou", "falha", None
    other.save()
    values = {
        "arquivo": document.pk,
        "execucao": execution.pk,
        "usuario": user.pk,
        "operacao": "importacao_confirmada",
        "resultado": "sucesso",
        "cliente": "00017",
    }
    response = authenticated_client.get(url(kind), {field: str(values[field])})
    assert response.status_code == 200
    assert [row["id"] for row in response.json()["results"]] == [
        str(event.pk if kind == "eventos" else execution.pk)
    ]


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
def test_combined_filters_and_global_user_filter(
    authenticated_client, history_factory, user, other_user, kind
):
    history_factory()
    document, execution, event = history_factory(other_user)
    grant(user)
    params = {
        "arquivo": document.pk,
        "execucao": execution.pk,
        "usuario": other_user.pk,
        "operacao": event.operacao,
        "resultado": event.resultado,
    }
    response = authenticated_client.get(url(kind), params)
    assert response.status_code == 200
    assert response.json()["count"] == 1


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
def test_client_filter_matches_treated_and_raw_exactly(authenticated_client, history_factory, kind):
    document, source, source_event = history_factory()
    raw = RegistroBruto.objects.create(
        execucao=source, numero_linha=1, dados_originais={"id_cliente": "00017"}
    )
    treatment = ExecucaoETL.objects.create(
        arquivo=document, usuario=source.usuario, tipo="tratamento", execucao_origem=source
    )
    ClienteTratado.objects.create(
        execucao=treatment,
        registro_bruto=raw,
        id_cliente="CLI-NOVO",
        status_cnpj="ausente",
        status_cep="ausente",
        status_qualidade="com_alertas",
    )
    event = EventoAuditoria.objects.create(
        arquivo=document,
        execucao=treatment,
        operacao="tratamento_iniciado",
        origem="sistema",
        resultado="iniciado",
    )
    expected = [
        ("00017", source_event.pk if kind == "eventos" else source.pk),
        ("CLI-NOVO", event.pk if kind == "eventos" else treatment.pk),
    ]
    for client_id, record_id in expected:
        response = authenticated_client.get(url(kind), {"cliente": client_id})
        assert [item["id"] for item in response.json()["results"]] == [str(record_id)]
    assert authenticated_client.get(url(kind), {"cliente": "17"}).json()["count"] == 0


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
def test_inclusive_local_date_boundaries(authenticated_client, history_factory, kind):
    zone = ZoneInfo("America/Sao_Paulo")
    expected = []
    for instant, included in [
        ("2026-11-03T23:59:59", False),
        ("2026-11-04T00:00:00", True),
        ("2026-11-04T23:59:59", True),
        ("2026-11-05T00:00:00", False),
    ]:
        _, execution, event = history_factory()
        instant = datetime.fromisoformat(instant).replace(tzinfo=zone)
        EventoAuditoria.objects.filter(pk=event.pk).update(criado_em=instant)
        ExecucaoETL.objects.filter(pk=execution.pk).update(iniciado_em=instant)
        if included:
            expected.append(str(event.pk if kind == "eventos" else execution.pk))
    response = authenticated_client.get(url(kind), {"inicio": "2026-11-04", "fim": "2026-11-04"})
    assert {row["id"] for row in response.json()["results"]} == set(expected)


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
@pytest.mark.parametrize(
    "params",
    [
        {"inicio": "ontem"},
        {"fim": "2026-02-30"},
        {"fim": "9999-12-31"},
        {"inicio": "2026-11-05", "fim": "2026-11-04"},
        {"arquivo": "invalid"},
        {"execucao": "invalid"},
        {"usuario": "invalid"},
        {"operacao": "inventada"},
        {"resultado": "inventado"},
        {"cliente": "x" * 256},
        {"page": "0"},
        {"page": "-1"},
        {"page": "last"},
        {"page": "abc"},
        {"page_size": "9999"},
        {"ordering": "id"},
        {"operacao": ["arquivo_recebido", "execucao_falhou"]},
    ],
)
def test_invalid_filters_fail_closed(authenticated_client, history_factory, kind, params):
    history_factory()
    response = authenticated_client.get(url(kind), params)
    assert response.status_code == 400
    assert "results" not in response.json()


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
def test_mismatched_file_execution(authenticated_client, history_factory, kind):
    document, _, _ = history_factory()
    _, execution, _ = history_factory()
    assert (
        authenticated_client.get(
            url(kind), {"arquivo": document.pk, "execucao": execution.pk}
        ).status_code
        == 400
    )


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
def test_pagination_and_deterministic_ties(authenticated_client, history_factory, kind):
    records = [history_factory() for _ in range(27)]
    now = timezone.now()
    EventoAuditoria.objects.update(criado_em=now)
    ExecucaoETL.objects.update(iniciado_em=now)
    expected = sorted([str(row[2 if kind == "eventos" else 1].pk) for row in records], reverse=True)
    first = authenticated_client.get(url(kind)).json()
    second = authenticated_client.get(url(kind), {"page": "2"}).json()
    assert set(first) == {"count", "next", "previous", "results"}
    assert first["count"] == 27 and len(first["results"]) == 25
    assert first["previous"] is None and "page=2" in first["next"]
    assert len(second["results"]) == 2 and second["next"] is None
    assert [item["id"] for item in first["results"] + second["results"]] == expected
    assert authenticated_client.get(url(kind), {"page": "3"}).status_code == 404


@pytest.mark.parametrize("pk", ["not-a-uuid", "dfee2431-3f4c-46bf-b169-f4a4a08cbe09"])
def test_missing_or_malformed_detail(authenticated_client, pk):
    assert authenticated_client.get(url(pk=pk)).status_code == 404


@pytest.mark.parametrize("global_access", [False, True])
def test_origin_and_inconsistent_execution_do_not_leak(
    authenticated_client, history_factory, user, other_user, global_access
):
    own_file, _, event = history_factory()
    _, foreign_execution, foreign_event = history_factory(other_user)
    event.evento_origem = foreign_event
    event.save(update_fields=["evento_origem"])
    if global_access:
        grant(user)
    detail = authenticated_client.get(url(pk=event.pk)).json()
    assert detail["evento_origem_id"] == (str(foreign_event.pk) if global_access else None)
    # Corrupt historical links are preserved in DB but cannot open another scope.
    event.execucao = foreign_execution
    event.save(update_fields=["execucao"])
    response = authenticated_client.get(url(pk=event.pk))
    assert response.status_code == (200 if global_access else 404)
    if global_access:
        assert response.json()["execucao_id"] is None
    event.refresh_from_db()
    assert event.execucao_id == foreign_execution.pk and event.arquivo_id == own_file.pk


def test_visible_origin_and_minimal_projection(authenticated_client, history_factory):
    document, execution, event = history_factory()
    child = EventoAuditoria.objects.create(
        arquivo=document,
        execucao=execution,
        evento_origem=event,
        operacao="tratamento_concluido",
        origem="sistema",
        resultado="sucesso",
        usuario_decisor=execution.usuario,
    )
    response = authenticated_client.get(url(pk=child.pk))
    payload = response.json()
    assert set(payload) == EVENT_FIELDS
    assert payload["evento_origem_id"] == str(event.pk)
    assert payload["usuario_iniciador"] is None
    assert payload["usuario_decisor"] == {
        "id": execution.usuario_id,
        "nome_exibicao": execution.usuario.username,
    }
    assert authenticated_client.get(url(pk=event.pk), {"metadados": "true"}).status_code == 400
    event.operacao, event.origem, event.resultado = "segredo", "segredo", "segredo"
    event.save()
    payload = authenticated_client.get(url(pk=event.pk)).json()
    assert payload["operacao"] is payload["origem"] is payload["resultado"] is None
    assert "segredo" not in authenticated_client.get(url()).content.decode()


def test_legacy_and_conflicting_authorship_is_not_invented(
    authenticated_client, history_factory, other_user
):
    document, execution, _ = history_factory(events=False)
    execution.usuario = other_user
    execution.save(update_fields=["usuario"])
    payload = authenticated_client.get(url("execucoes")).json()["results"][0]
    assert set(payload) == EXECUTION_FIELDS
    assert payload["usuario_solicitante"] is payload["executor"] is None
    assert authenticated_client.get(url()).json()["count"] == 0
    assert not EventoAuditoria.objects.exists()
    first = EventoAuditoria.objects.create(
        arquivo=document,
        execucao=execution,
        operacao="importacao_confirmada",
        origem="sistema",
        resultado="sucesso",
    )
    payload = authenticated_client.get(url("execucoes")).json()["results"][0]
    assert payload["usuario_solicitante"] is None
    assert payload["executor"] == {"tipo": "sistema", "nome_exibicao": "Sistema ETL"}
    first.usuario_iniciador = document.usuario
    first.save()
    EventoAuditoria.objects.create(
        arquivo=document,
        execucao=execution,
        usuario_iniciador=other_user,
        operacao="importacao_confirmada",
        origem="sistema",
        resultado="sucesso",
    )
    payload = authenticated_client.get(url("execucoes")).json()["results"][0]
    assert payload["usuario_solicitante"] is None


@pytest.mark.parametrize("kind", ["eventos", "execucoes", "detail"])
def test_reads_do_not_write_any_etl_table(authenticated_client, history_factory, kind):
    _, _, event = history_factory()
    models = apps.get_app_config("etl").get_models()
    snapshots = {model: list(model.objects.order_by("pk").values()) for model in models}

    def readonly(execute, sql, params, many, context):
        assert sql.lstrip().upper().startswith("SELECT"), sql
        return execute(sql, params, many, context)

    with connection.execute_wrapper(readonly):
        response = authenticated_client.get(url(pk=event.pk) if kind == "detail" else url(kind))
    assert response.status_code == 200
    for model, snapshot in snapshots.items():
        assert list(model.objects.order_by("pk").values()) == snapshot


@pytest.mark.parametrize("kind", ["eventos", "execucoes", "detail"])
@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_mutations_are_rejected(authenticated_client, history_factory, kind, method):
    _, _, event = history_factory()
    target = url(pk=event.pk) if kind == "detail" else url(kind)
    assert (
        getattr(authenticated_client, method)(
            target, {}, content_type="application/json"
        ).status_code
        == 405
    )


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
def test_query_count_does_not_grow_with_page(history_factory, user, kind):
    client = APIClient()
    client.force_authenticate(user)
    document, execution, parent = history_factory()
    # Warm up permission cache, then compare a full page with a one-item page.
    client.get(url(kind))
    with CaptureQueriesContext(connection) as small:
        assert client.get(url(kind)).status_code == 200
    for _ in range(26):
        document, execution, event = history_factory()
        event.evento_origem = parent
        event.save(update_fields=["evento_origem"])
    with CaptureQueriesContext(connection) as full:
        response = client.get(url(kind))
        assert response.status_code == 200
        assert len(response.json()["results"]) == 25
    assert len(full) == len(small)
    assert len(full) <= (2 if kind == "eventos" else 3)


def test_database_errors_are_sanitized(authenticated_client, monkeypatch):
    def fail(*args, **kwargs):
        raise DatabaseError("password=segredo SELECT private")

    monkeypatch.setattr("apps.api.views.auditoria.visible_events", fail)
    response = authenticated_client.get(url())
    assert response.status_code == 503
    assert "segredo" not in response.content.decode()


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
@pytest.mark.parametrize(
    "page, expected",
    [
        ("1", 200),
        ("2", 200),
        ("0", 400),
        ("-1", 400),
        ("abc", 400),
        ("1.0", 400),
        ("1.00", 400),
        ("3", 404),
        ("+1", 400),
        (" 1 ", 400),
    ],
)
def test_positive_integer_page_contract(
    authenticated_client, history_factory, kind, page, expected
):
    for _ in range(26):
        history_factory()
    response = authenticated_client.get(url(kind), {"page": page})
    assert response.status_code == expected
    if expected == 200:
        assert len(response.json()["results"]) == (25 if page == "1" else 1)
    elif expected == 400:
        assert "page" in response.json()
        assert "results" not in response.json()


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
@pytest.mark.parametrize("global_access", [False, True])
def test_same_client_id_keeps_owner_scope(
    authenticated_client, history_factory, user, other_user, kind, global_access
):
    own_file, own_execution, own_event = history_factory()
    _, foreign_execution, foreign_event = history_factory(other_user)
    for execution in (own_execution, foreign_execution):
        RegistroBruto.objects.create(
            execucao=execution,
            numero_linha=1,
            dados_originais={"id_cliente": "CLIENTE-COMPARTILHADO", "email": "segredo"},
        )
    if global_access:
        grant(user)
    response = authenticated_client.get(url(kind), {"cliente": "CLIENTE-COMPARTILHADO"})
    assert response.status_code == 200
    expected = {str(own_event.pk if kind == "eventos" else own_execution.pk)}
    if global_access:
        expected.add(str(foreign_event.pk if kind == "eventos" else foreign_execution.pk))
    assert {item["id"] for item in response.json()["results"]} == expected
    narrowed = authenticated_client.get(
        url(kind),
        {
            "cliente": "CLIENTE-COMPARTILHADO",
            "arquivo": own_file.pk,
            "execucao": own_execution.pk,
            "resultado": "sucesso",
        },
    )
    assert narrowed.status_code == 200
    assert [item["id"] for item in narrowed.json()["results"]] == [
        str(own_event.pk if kind == "eventos" else own_execution.pk)
    ]
    assert "segredo" not in response.content.decode()


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
def test_actor_filter_matches_only_persisted_decisor(
    authenticated_client, history_factory, user, other_user, kind
):
    document, execution, event = history_factory()
    event.usuario_iniciador = None
    event.usuario_decisor = other_user
    event.operacao = "correcao_aprovada"
    event.save()
    history_factory()
    response = authenticated_client.get(
        url(kind),
        {
            "usuario": other_user.pk,
            "arquivo": document.pk,
            "execucao": execution.pk,
            "operacao": "correcao_aprovada",
            "resultado": "sucesso",
        },
    )
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["results"]] == [
        str(event.pk if kind == "eventos" else execution.pk)
    ]
    event.refresh_from_db()
    assert event.usuario_iniciador_id is None and event.usuario_decisor_id == other_user.pk


@pytest.mark.parametrize("global_access", [False, True])
def test_unowned_anonymous_event_requires_global_permission(
    authenticated_client, history_factory, user, global_access
):
    _, _, own_event = history_factory()
    legacy = EventoAuditoria.objects.create(
        operacao="execucao_falhou",
        origem="sistema",
        resultado="falha",
        metadados={"token": "segredo"},
    )
    if global_access:
        grant(user)
    response = authenticated_client.get(url())
    assert response.status_code == 200
    expected = {str(own_event.pk)} | ({str(legacy.pk)} if global_access else set())
    assert {item["id"] for item in response.json()["results"]} == expected
    detail = authenticated_client.get(url(pk=legacy.pk))
    assert detail.status_code == (200 if global_access else 404)
    if global_access:
        payload = detail.json()
        for key in (
            "arquivo_id",
            "execucao_id",
            "usuario_iniciador",
            "usuario_decisor",
            "evento_origem_id",
        ):
            assert payload[key] is None
    assert "segredo" not in response.content.decode() + detail.content.decode()
    legacy.refresh_from_db()
    assert legacy.metadados == {"token": "segredo"}


@pytest.mark.parametrize("global_access", [False, True])
def test_list_hides_foreign_origin_using_same_scope_as_detail(
    authenticated_client, history_factory, user, other_user, global_access
):
    own_file, _, event = history_factory()
    _, _, foreign_event = history_factory(other_user)
    event.evento_origem = foreign_event
    event.save(update_fields=["evento_origem"])
    if global_access:
        grant(user)
    response = authenticated_client.get(url(), {"arquivo": own_file.pk})
    assert response.status_code == 200
    assert len(response.json()["results"]) == 1
    payload = response.json()["results"][0]
    detail = authenticated_client.get(url(pk=event.pk)).json()
    assert payload == detail
    assert payload["evento_origem_id"] == (str(foreign_event.pk) if global_access else None)
    if not global_access:
        assert str(foreign_event.pk) not in response.content.decode()


def _assert_no_private_audit_projection(queries):
    # SessionAuthentication legitimately loads the authenticated User. Check the
    # ETL queries and the actor filter query, not that framework session lookup.
    audit_queries = [q["sql"] for q in queries if '"etl_' in q["sql"]]
    assert audit_queries
    forbidden = {
        "password",
        "email",
        "is_superuser",
        "is_staff",
        "last_login",
        "metadados",
        "metricas",
        "erro_resumido",
        "mensagem_validacao",
        "sha256",
        "dados_originais",
        "arquivo",
        "colunas",
        "abas",
        "registro_id",
        "entidade",
    }
    for sql in audit_queries:
        # All SELECTs, including correlated subqueries, must omit private columns.
        for field in forbidden:
            assert f'."{field}"' not in sql, (field, sql)
    return audit_queries


@pytest.mark.parametrize("kind", ["eventos", "execucoes", "detail"])
def test_real_session_login_and_public_sql_projection(client, history_factory, user, kind):
    document, execution, event = history_factory()
    user.first_name, user.last_name = "Nome", "Público"
    user.email = "email-privado@example.invalid"
    user.save(update_fields=["first_name", "last_name", "email"])
    event.usuario_decisor = user
    event.save(update_fields=["usuario_decisor"])
    assert client.login(username=user.username, password="senha-sintetica-teste-123")
    target = url(pk=event.pk) if kind == "detail" else url(kind)
    params = (
        {}
        if kind == "detail"
        else {
            "usuario": user.pk,
            "arquivo": document.pk,
            "execucao": execution.pk,
            "operacao": "importacao_confirmada",
            "resultado": "sucesso",
        }
    )
    with CaptureQueriesContext(connection) as queries:
        response = client.get(target, params)
    assert response.status_code == 200
    _assert_no_private_audit_projection(queries.captured_queries)
    payload = response.json() if kind == "detail" else response.json()["results"][0]
    if kind == "execucoes":
        assert payload["usuario_solicitante"] == {"id": user.pk, "nome_exibicao": "Nome Público"}
        assert payload["executor"] == {"tipo": "usuario", "nome_exibicao": "Nome Público"}
    else:
        assert (
            payload["usuario_iniciador"]
            == payload["usuario_decisor"]
            == {
                "id": user.pk,
                "nome_exibicao": "Nome Público",
            }
        )
    for secret in (user.password, user.email, "segredo", "privado/"):
        assert secret not in response.content.decode()
    client.logout()
    assert client.get(target, params).status_code == 403


@pytest.mark.parametrize("kind", ["eventos", "execucoes"])
@pytest.mark.parametrize("global_access", [False, True])
def test_real_session_filtered_query_budget_is_constant(
    client, history_factory, user, kind, global_access
):
    if global_access:
        grant(user)
    assert client.login(username=user.username, password="senha-sintetica-teste-123")

    def add_execution():
        document, execution, first = history_factory()
        for index in range(4):
            EventoAuditoria.objects.create(
                arquivo=document,
                execucao=execution,
                usuario_iniciador=user,
                operacao="importacao_confirmada",
                origem="usuario",
                resultado="sucesso",
                evento_origem=first,
                metadados={"token": "segredo"},
            )

    add_execution()
    params = {"usuario": user.pk, "operacao": "importacao_confirmada", "resultado": "sucesso"}
    with CaptureQueriesContext(connection) as small:
        first = client.get(url(kind), params)
    assert first.status_code == 200
    assert first.json()["count"] == (5 if kind == "eventos" else 1)
    for _ in range(26):
        add_execution()
    with CaptureQueriesContext(connection) as full:
        response = client.get(url(kind), params)
    assert response.status_code == 200
    assert response.json()["count"] == (135 if kind == "eventos" else 27)
    assert len(response.json()["results"]) == 25
    assert len(full) == len(small)
    # Two session/authentication, two permission, one actor validation, count,
    # page, and (for executions only) one batched attribution prefetch.
    assert len(full) <= (7 if kind == "eventos" else 8)
    _assert_no_private_audit_projection(full.captured_queries)
    for item in response.json()["results"]:
        if kind == "execucoes":
            assert item["usuario_solicitante"]["id"] == user.pk
    assert "segredo" not in response.content.decode()


def test_event_projection_reduces_columns_without_changing_shared_history(history_factory, user):
    from apps.api.serializers.auditoria import EventoAuditoriaSerializer
    from apps.api.views.auditoria import public_events
    from apps.etl.services.audit_history import visible_events

    _, _, event = history_factory()
    legacy = visible_events(user).filter(pk=event.pk)
    optimized = public_events(legacy, user)
    before = legacy.query.get_compiler("default").get_select()[0]
    after = optimized.query.get_compiler("default").get_select()[0]
    assert len(after) < len(before)
    assert len(after) == 21
    with CaptureQueriesContext(connection) as queries:
        instance = optimized.get()
        payload = EventoAuditoriaSerializer(instance).data
    assert len(queries) == 1
    _assert_no_private_audit_projection(queries.captured_queries)
    assert {"metadados", "registro_id", "entidade"} <= instance.get_deferred_fields()
    assert "arquivo" not in instance._state.fields_cache
    assert "evento_origem" not in instance._state.fields_cache
    assert payload["id"] == str(event.pk)
    assert set(legacy.query.select_related) == {
        "arquivo",
        "execucao",
        "usuario_iniciador",
        "usuario_decisor",
        "evento_origem",
    }
