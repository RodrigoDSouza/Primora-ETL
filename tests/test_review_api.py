"""Contratos REST de revisão, sessão real, CSRF e serviços transacionais."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock

import pytest
from django.contrib.auth.models import Permission
from django.db import DatabaseError, close_old_connections
from django.test import Client
from django.urls import reverse

from apps.api.views import revisao
from apps.etl.models import DecisaoRevisao, EventoAuditoria, PendenciaRevisao
from apps.etl.services.processing import process_import
from apps.etl.services.review import decide_pending, propose_correction

from . import test_review as fixtures

enabled_cep = fixtures.enabled_cep
postal_row = fixtures.postal_row
postal_import = fixtures.postal_import
no_real_postal_queries = fixtures.no_real_postal_queries
pending_factory = fixtures.pending_factory

pytestmark = pytest.mark.django_db

DECISION = {"resultado": "aprovada", "justificativa": "Endereço conferido pelo proprietário."}


def url(name, pk):
    return reverse(f"api:{name}", kwargs={"pk": str(pk)})


def post(client, path, payload):
    return client.post(path, json.dumps(payload), content_type="application/json")


def response_json(response, status=200):
    assert response.status_code == status, response.content
    assert response.headers["Content-Type"].split(";", 1)[0] == "application/json"
    assert "no-store" in response.headers["Cache-Control"]
    return response.json()


@pytest.fixture
def missing_validation(enabled_cep, postal_import, user):
    document, _ = postal_import()
    execution = process_import(arquivo_id=document.pk, user=user)
    return execution.validacoes.get(codigo_regra="BAIRRO_AUSENTE")


def test_list_detail_shape_evidence_and_minimal_context(authenticated_client, pending_factory):
    pending = pending_factory()
    before = fixtures.snapshot()
    events = EventoAuditoria.objects.count()
    body = response_json(authenticated_client.get(url("pendencia-detail", pending.pk)))
    assert set(body) == {
        "id",
        "execucao_id",
        "cliente_id",
        "registro_bruto_id",
        "validacao_origem",
        "consulta_cep_id",
        "origem",
        "campos",
        "valores_anteriores",
        "valores_propostos",
        "proposta_por",
        "situacao",
        "versao_contrato",
        "criado_em",
        "decisao",
    }
    assert body["id"] == str(pending.pk)
    assert body["execucao_id"] == str(pending.execucao_id)
    assert body["cliente_id"] == pending.cliente_id
    assert body["registro_bruto_id"] == pending.registro_bruto_id
    assert body["valores_anteriores"] == {"bairro_informado": "Bairro informado"}
    assert body["valores_propostos"] == {"bairro_informado": "Sé"}
    assert body["validacao_origem"]["codigo_regra"] == "BAIRRO_API_DIVERGENTE"
    assert body["decisao"] is None and body["proposta_por"] is None
    listing = response_json(
        authenticated_client.get(url("execucao-pendencias", pending.execucao_id))
    )
    assert listing == {"count": 1, "next": None, "previous": None, "results": [body]}
    assert "sha256" not in json.dumps(body)
    assert "dados_originais" not in json.dumps(body)
    assert fixtures.snapshot() == before
    assert EventoAuditoria.objects.count() == events


def test_empty_list_for_owned_execution(authenticated_client, missing_validation):
    body = response_json(
        authenticated_client.get(url("execucao-pendencias", missing_validation.execucao_id))
    )
    assert body == {"count": 0, "next": None, "previous": None, "results": []}


def test_proposal_delegates_to_service_and_replays_same_object(
    authenticated_client, missing_validation, user, monkeypatch
):
    spy = Mock(wraps=revisao.review.propose_correction)
    monkeypatch.setattr(revisao.review, "propose_correction", spy)
    path = url("validacao-propostas", missing_validation.pk)
    payload = {"valores_propostos": {"bairro_informado": "  Novo Bairro  "}}
    before = fixtures.snapshot()
    first = response_json(post(authenticated_client, path, payload))
    second = response_json(post(authenticated_client, path, payload))
    assert first == second
    assert first["origem"] == "usuario"
    assert first["proposta_por"]["id"] == user.pk
    assert first["valores_propostos"] == payload["valores_propostos"]
    assert first["situacao"] == "aberta" and first["decisao"] is None
    assert spy.call_count == 2
    assert spy.call_args.kwargs == {"validacao_id": missing_validation.pk, "user": user, **payload}
    assert PendenciaRevisao.objects.count() == 1
    assert fixtures.snapshot() == before
    conflict = response_json(
        post(
            authenticated_client,
            path,
            {"valores_propostos": {"bairro_informado": "Outra proposta"}},
        ),
        409,
    )
    assert conflict["code"] == "conflito_revisao"


def test_api_accepts_allowlisted_existing_value_correction_without_changing_audit_contract(
    authenticated_client, user, enabled_cep, postal_import, postal_row
):
    document, _ = postal_import([{**postal_row, "cnpj": "12ABC34501DE36"}])
    execution = process_import(arquivo_id=document.pk, user=user)
    validation = execution.validacoes.get(campo="cnpj", codigo_regra="CNPJ_VERIFICADOR_INVALIDO")
    events_before = EventoAuditoria.objects.count()
    path = url("validacao-propostas", validation.pk)

    invalid = response_json(
        post(authenticated_client, path, {"valores_propostos": {"cnpj": "11111111111111"}}), 400
    )
    assert "tecnicamente inválido" in str(invalid).lower()
    assert not PendenciaRevisao.objects.exists()

    body = response_json(
        post(authenticated_client, path, {"valores_propostos": {"cnpj": "12ABC34501DE35"}})
    )
    assert body["validacao_origem"]["id"] == validation.pk
    assert body["valores_propostos"] == {"cnpj": "12ABC34501DE35"}
    assert body["proposta_por"]["id"] == user.pk
    assert body["execucao_id"] == str(execution.pk)
    # Proposal authorship/time remain on the pending resource; decision events
    # retain the current public audit contract.
    assert EventoAuditoria.objects.count() == events_before


@pytest.mark.parametrize("result", ["aprovada", "rejeitada"])
def test_decision_delegates_audits_preserves_snapshot_and_replays(
    authenticated_client, pending_factory, user, monkeypatch, result
):
    pending = pending_factory(cnpj="11111111111111")
    spy = Mock(wraps=revisao.review.decide_pending)
    monkeypatch.setattr(revisao.review, "decide_pending", spy)
    before = fixtures.snapshot()
    path = url("pendencia-decisoes", pending.pk)
    payload = {**DECISION, "resultado": result}
    body = response_json(post(authenticated_client, path, payload))
    assert response_json(post(authenticated_client, path, payload)) == body
    assert body["usuario"]["id"] == user.pk
    assert body["pendencia_id"] == str(pending.pk)
    assert body["resultado"] == result
    assert body["valores_aprovados"] == (
        {"bairro_informado": "Sé", "bairro_agrupamento": "Sé"} if result == "aprovada" else {}
    )
    assert DecisaoRevisao.objects.count() == 1
    decision = DecisaoRevisao.objects.get()
    assert body["evento_id"] == str(decision.evento_id)
    assert decision.evento.usuario_iniciador == decision.evento.usuario_decisor == user
    assert decision.evento.operacao == f"correcao_{result}"
    assert spy.call_count == 2
    assert spy.call_args.kwargs == {"pendencia_id": pending.pk, "user": user, **payload}
    detail = response_json(authenticated_client.get(url("pendencia-detail", pending.pk)))
    assert detail["situacao"] == result and detail["decisao"] == body
    assert fixtures.snapshot() == before
    conflict = response_json(
        post(authenticated_client, path, {**payload, "justificativa": "Outra justificativa."}), 409
    )
    assert conflict["code"] == "conflito_revisao"
    response_json(
        post(
            authenticated_client,
            path,
            {**payload, "resultado": "rejeitada" if result == "aprovada" else "aprovada"},
        ),
        409,
    )
    assert DecisaoRevisao.objects.count() == 1


@pytest.mark.parametrize(
    "payload",
    [
        {},
        [],
        None,
        {"resultado": "aprovada"},
        {"justificativa": "Conferido."},
        {**DECISION, "resultado": "pendente"},
        {**DECISION, "justificativa": ""},
        {**DECISION, "justificativa": "   "},
        {**DECISION, "justificativa": None},
        {**DECISION, "justificativa": 123},
        {**DECISION, "justificativa": True},
        {**DECISION, "justificativa": "x" * 2001},
        {**DECISION, "justificativa": "x\x00y"},
        {**DECISION, "usuario_decisor": 999},
        {**DECISION, "proprietario_id": 999},
        {**DECISION, "valores_aprovados": {"cnpj": "valido"}},
    ],
)
def test_decision_payload_is_strict(authenticated_client, pending_factory, payload):
    pending = pending_factory()
    before = EventoAuditoria.objects.count()
    response_json(post(authenticated_client, url("pendencia-decisoes", pending.pk), payload), 400)
    assert not DecisaoRevisao.objects.exists()
    pending.refresh_from_db()
    assert pending.situacao == "aberta"
    assert EventoAuditoria.objects.count() == before


@pytest.mark.parametrize(
    "payload",
    [
        {},
        [],
        {"valores_propostos": {}},
        {"valores_propostos": []},
        {"valores_propostos": {"bairro_informado": 1}},
        {"valores_propostos": {"bairro_informado": False}},
        {"valores_propostos": {"bairro_informado": None}},
        {"valores_propostos": {"bairro_informado": {"valor": "Sé"}}},
        {"valores_propostos": {"bairro_informado": " "}},
        {"valores_propostos": {"bairro_informado": "x" * 10001}},
        {"valores_propostos": {"status_qualidade": "valido"}},
        {"valores_propostos": {"cidade": "São Paulo"}},
        {"valores_propostos": {"bairro_informado": "Sé"}, "usuario": 999},
    ],
)
def test_proposal_payload_is_strict(authenticated_client, missing_validation, payload):
    response_json(
        post(authenticated_client, url("validacao-propostas", missing_validation.pk), payload), 400
    )
    assert not PendenciaRevisao.objects.exists()


@pytest.mark.parametrize(
    "body",
    [
        '{"resultado":"aprovada","resultado":"rejeitada","justificativa":"Conferido"}',
        '{"resultado":NaN,"justificativa":"Conferido"}',
        '{"resultado":Infinity,"justificativa":"Conferido"}',
        '{"resultado":',
    ],
)
def test_json_parse_errors_are_sanitized(authenticated_client, pending_factory, body):
    pending = pending_factory()
    result = response_json(
        authenticated_client.post(
            url("pendencia-decisoes", pending.pk), body, content_type="application/json"
        ),
        400,
    )
    assert set(result) == {"detail"}
    assert "Traceback" not in result["detail"]
    assert not DecisaoRevisao.objects.exists()


def test_nested_duplicate_keys_and_form_payload_are_rejected(
    authenticated_client, missing_validation
):
    path = url("validacao-propostas", missing_validation.pk)
    response_json(
        authenticated_client.post(
            path,
            '{"valores_propostos":{"bairro_informado":"A","bairro_informado":"B"}}',
            content_type="application/json",
        ),
        400,
    )
    response_json(authenticated_client.post(path, {"valores_propostos": "A"}), 415)
    assert not PendenciaRevisao.objects.exists()


@pytest.mark.parametrize(
    "route,method",
    [
        ("execucao-pendencias", "get"),
        ("pendencia-detail", "get"),
        ("validacao-propostas", "post"),
        ("pendencia-decisoes", "post"),
    ],
)
def test_anonymous_access_is_json_403(client, pending_factory, route, method):
    pending = pending_factory()
    pk = (
        pending.execucao_id
        if route == "execucao-pendencias"
        else pending.validacao_origem_id
        if route == "validacao-propostas"
        else pending.pk
    )
    path = url(route, pk)
    result = client.get(path) if method == "get" else post(client, path, DECISION)
    response_json(result, 403)
    assert "Location" not in result.headers


@pytest.mark.parametrize("privilege", ["normal", "staff", "superuser", "auditor"])
def test_other_owners_resources_are_hidden_for_every_endpoint(
    client, pending_factory, other_user, privilege
):
    pending = pending_factory()
    if privilege == "staff":
        other_user.is_staff = True
    elif privilege == "superuser":
        other_user.is_staff = other_user.is_superuser = True
    elif privilege == "auditor":
        other_user.user_permissions.add(Permission.objects.get(codename="view_all_audit"))
    other_user.save()
    client.force_login(other_user)
    for path in (
        url("execucao-pendencias", pending.execucao_id),
        url("pendencia-detail", pending.pk),
    ):
        response_json(client.get(path), 404)
    response_json(
        post(
            client,
            url("validacao-propostas", pending.validacao_origem_id),
            {"valores_propostos": {"bairro_informado": "Outro"}},
        ),
        404,
    )
    response_json(post(client, url("pendencia-decisoes", pending.pk), DECISION), 404)
    assert not DecisaoRevisao.objects.exists()


@pytest.mark.parametrize("bad_id", ["invalido", "00000000-0000-0000-0000-000000000000"])
def test_bad_or_missing_uuid_returns_json_404(authenticated_client, bad_id):
    for route in ("execucao-pendencias", "pendencia-detail"):
        response_json(authenticated_client.get(url(route, bad_id)), 404)
    response_json(post(authenticated_client, url("pendencia-decisoes", bad_id), DECISION), 404)


@pytest.mark.parametrize(
    "bad_id", ["invalido", "3077a0c4-f02a-4779-afc6-35b2eba34583", "0", "-1", str(2**63), "99999999"]
)
def test_validation_id_is_positive_bigint_and_scoped(authenticated_client, bad_id):
    response_json(
        post(
            authenticated_client,
            url("validacao-propostas", bad_id),
            {"valores_propostos": {"bairro_informado": "Sé"}},
        ),
        404,
    )


def test_csrf_and_real_login_session_for_both_commands(pending_factory, missing_validation, user):
    pending = pending_factory()
    client = Client(enforce_csrf_checks=True)
    client.get(reverse("core:login"))
    token = client.cookies["csrftoken"].value
    login = client.post(
        reverse("core:login"),
        {"username": user.username, "password": "senha-sintetica-teste-123"},
        HTTP_X_CSRFTOKEN=token,
    )
    assert login.status_code == 302
    token = client.cookies["csrftoken"].value  # login rotaciona o token
    for path, payload in (
        (
            url("validacao-propostas", missing_validation.pk),
            {"valores_propostos": {"bairro_informado": "Novo Bairro"}},
        ),
        (url("pendencia-decisoes", pending.pk), DECISION),
    ):
        response_json(post(client, path, payload), 403)
        response_json(
            client.post(
                path,
                json.dumps(payload),
                content_type="application/json",
                HTTP_X_CSRFTOKEN="a" * 64,
            ),
            403,
        )
        response_json(
            client.post(
                path,
                json.dumps(payload),
                content_type="application/json",
                HTTP_X_CSRFTOKEN=token,
                HTTP_ORIGIN="https://origem-invalida.example",
            ),
            403,
        )
        response_json(
            client.post(
                path, json.dumps(payload), content_type="application/json", HTTP_X_CSRFTOKEN=token
            )
        )
    assert DecisaoRevisao.objects.count() == 1
    client.post(reverse("core:logout"), HTTP_X_CSRFTOKEN=token)
    response_json(client.get(url("pendencia-detail", pending.pk)), 403)


def test_pagination_and_filters_are_bounded_and_ordered(
    authenticated_client, enabled_cep, postal_import, postal_row, user
):
    rows = [
        {**postal_row, "id_cliente": str(index), "bairro_informado": "Bairro informado"}
        for index in range(27)
    ]
    document, _ = postal_import(rows)
    execution = process_import(
        arquivo_id=document.pk,
        user=user,
        consult_cep=True,
        cep_lookup_factory=fixtures.postal.mock_lookup_factory(),
    )
    query = execution.pendencias_revisao.order_by("criado_em", "pk")
    ids = list(query.values_list("pk", flat=True))
    path = url("execucao-pendencias", execution.pk)
    first = response_json(authenticated_client.get(path))
    assert first["count"] == 27 and len(first["results"]) == 25
    assert [row["id"] for row in first["results"]] == [str(pk) for pk in ids[:25]]
    second = response_json(authenticated_client.get(path, {"page": 2}))
    assert [row["id"] for row in second["results"]] == [str(pk) for pk in ids[25:]]
    response_json(authenticated_client.get(path, {"page": 3}), 404)
    response_json(authenticated_client.get(path, {"page": "bad"}), 404)
    decide_pending(pendencia_id=ids[0], user=user, **DECISION)
    filtered = response_json(
        authenticated_client.get(
            path, {"situacao": "aprovada", "origem": "postal", "campo": "bairro_informado"}
        )
    )
    assert filtered["count"] == 1
    assert response_json(authenticated_client.get(path, {"situacao": "aberta"}))["count"] == 26
    assert response_json(authenticated_client.get(path, {"origem": "usuario"}))["count"] == 0
    assert response_json(authenticated_client.get(path, {"campo": "cnpj"}))["count"] == 0
    for suffix in (
        "?situacao=invalida",
        "?origem=invalida",
        "?usuario=1",
        "?page_size=1000",
        "?situacao=aberta&situacao=aprovada",
    ):
        response_json(authenticated_client.get(path + suffix), 400)


def test_stale_context_is_409_without_audit_write(
    authenticated_client, enabled_cep, postal_import, postal_row, user
):
    document, _ = postal_import([{**postal_row, "uf": None}])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()
    uf = propose_correction(
        validacao_id=client.validacoes.get(codigo_regra="UF_AUSENTE").pk,
        user=user,
        valores_propostos={"uf": "SP"},
    )
    neighborhood = propose_correction(
        validacao_id=client.validacoes.get(codigo_regra="BAIRRO_AUSENTE").pk,
        user=user,
        valores_propostos={"bairro_informado": "Sé"},
    )
    response_json(post(authenticated_client, url("pendencia-decisoes", uf.pk), DECISION))
    count = EventoAuditoria.objects.count()
    body = response_json(
        post(authenticated_client, url("pendencia-decisoes", neighborhood.pk), DECISION), 409
    )
    assert body["code"] == "conflito_revisao"
    assert EventoAuditoria.objects.count() == count
    assert DecisaoRevisao.objects.count() == 1


def test_invalid_technical_proposal_is_400(
    authenticated_client, enabled_cep, postal_import, postal_row, user
):
    document, _ = postal_import([{**postal_row, "cnpj": None}])
    execution = process_import(arquivo_id=document.pk, user=user)
    validation = execution.validacoes.get(codigo_regra="CNPJ_AUSENTE")
    body = response_json(
        post(
            authenticated_client,
            url("validacao-propostas", validation.pk),
            {"valores_propostos": {"cnpj": "11111111111111"}},
        ),
        400,
    )
    assert "non_field_errors" in body
    assert not PendenciaRevisao.objects.exists()


def test_cross_owner_evidence_is_not_serialized(authenticated_client, pending_factory, other_user):
    pending = pending_factory()
    pending.execucao.arquivo.usuario = other_user
    pending.execucao.arquivo.save(update_fields=["usuario"])
    response_json(authenticated_client.get(url("pendencia-detail", pending.pk)), 404)


def test_inconsistent_cross_owner_relationship_is_hidden_from_detail_and_list(
    authenticated_client, pending_factory, other_user
):
    pending = pending_factory()
    foreign = pending_factory()
    foreign.execucao.arquivo.usuario = other_user
    foreign.execucao.arquivo.save(update_fields=["usuario"])
    PendenciaRevisao.objects.filter(pk=pending.pk).update(cliente_id=foreign.cliente_id)
    response_json(authenticated_client.get(url("pendencia-detail", pending.pk)), 404)
    response_json(post(authenticated_client, url("pendencia-decisoes", pending.pk), DECISION), 404)
    listing = response_json(
        authenticated_client.get(url("execucao-pendencias", pending.execucao_id))
    )
    assert listing["count"] == 0


def test_inactive_session_cannot_decide(client, pending_factory, user):
    pending = pending_factory()
    client.force_login(user)
    user.is_active = False
    user.save(update_fields=["is_active"])
    response_json(post(client, url("pendencia-decisoes", pending.pk), DECISION), 403)
    assert not DecisaoRevisao.objects.exists()


@pytest.mark.parametrize(
    "failure,status",
    [
        (DatabaseError("password=nao-publicar"), 503),
        (RuntimeError("privado/nao-publicar.csv"), 500),
    ],
)
def test_command_errors_are_sanitized_and_do_not_persist_decisions(
    authenticated_client, pending_factory, monkeypatch, failure, status
):
    pending = pending_factory()
    monkeypatch.setattr(revisao.review, "decide_pending", Mock(side_effect=failure))
    response = post(authenticated_client, url("pendencia-decisoes", pending.pk), DECISION)
    response_json(response, status)
    assert b"nao-publicar" not in response.content
    assert not DecisaoRevisao.objects.exists()


def test_service_rollback_is_preserved_through_api(
    authenticated_client, pending_factory, monkeypatch
):
    pending = pending_factory()
    count = EventoAuditoria.objects.count()
    monkeypatch.setattr(
        DecisaoRevisao.objects, "create", Mock(side_effect=DatabaseError("synthetic"))
    )
    response_json(post(authenticated_client, url("pendencia-decisoes", pending.pk), DECISION), 503)
    assert not DecisaoRevisao.objects.exists()
    assert EventoAuditoria.objects.count() == count
    pending.refresh_from_db()
    assert pending.situacao == "aberta"


@pytest.mark.parametrize(
    "route,method",
    [
        ("pendencia-detail", "patch"),
        ("pendencia-detail", "delete"),
        ("pendencia-decisoes", "get"),
        ("validacao-propostas", "get"),
        ("execucao-pendencias", "post"),
    ],
)
def test_unsupported_methods_are_405(authenticated_client, pending_factory, route, method):
    pending = pending_factory()
    pk = (
        pending.execucao_id
        if route == "execucao-pendencias"
        else pending.validacao_origem_id
        if route == "validacao-propostas"
        else pending.pk
    )
    response_json(getattr(authenticated_client, method)(url(route, pk)), 405)


@pytest.mark.django_db(transaction=True)
def test_concurrent_identical_http_commands_return_one_decision(pending_factory, user):
    pending = pending_factory()
    barrier = Barrier(2)

    def worker(_):
        close_old_connections()
        try:
            client = Client()
            client.force_login(user)
            barrier.wait(timeout=10)
            return response_json(post(client, url("pendencia-decisoes", pending.pk), DECISION))[
                "id"
            ]
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, range(2)))
    assert results[0] == results[1]
    assert DecisaoRevisao.objects.count() == 1
