"""Read-only REST contracts preserve ownership, evidence and the existing UI."""

import json
import uuid

import pytest
from django.contrib.auth.models import Permission
from django.db import DatabaseError, connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import resolve, reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.etl.models import (
    AlteracaoAuditada,
    ArquivoImportado,
    ClienteTratado,
    ConsultaCEP,
    EventoAuditoria,
    ExecucaoETL,
    RegistroBruto,
    ResultadoValidacao,
)
from apps.etl.services.audit import AuditContext, record_event
from apps.etl.services.imports import confirm_import, receive_upload
from apps.etl.services.processing import process_import

from . import test_gold as gold_fixtures
from . import test_processing as processing_fixtures

imported_factory = processing_fixtures.imported_factory
treatment_row = processing_fixtures.treatment_row
gold_factory = gold_fixtures.gold_factory
gold_row = gold_fixtures.gold_row

pytestmark = pytest.mark.django_db

IMPORT_FIELDS = {
    "id",
    "nome_original",
    "formato",
    "status_validacao",
    "enviado_em",
    "responsavel",
    "total_linhas",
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


def api_url(resource, record=None):
    name = f"api:{resource}-detail" if record else f"api:{resource}-list"
    return reverse(name, kwargs={"pk": str(record.pk)}) if record else reverse(name)


def json_response(response, status=200):
    assert response.status_code == status
    assert response.headers["Content-Type"].split(";", 1)[0] == "application/json"
    assert "Traceback" not in response.content.decode()
    return response.json()


def person(user):
    return {"id": user.pk, "nome_exibicao": user.get_full_name().strip() or user.username}


@pytest.fixture
def api_record_factory(user):
    """Legacy metadata deliberately has no audit event or readable private file."""

    def make(*, owner=None):
        owner = owner or user
        document = ArquivoImportado.objects.create(
            usuario=owner,
            nome_original="clientes-sinteticos.csv",
            formato="csv",
            tamanho_bytes=123,
            sha256="b" * 64,
            arquivo="privado/nunca-publicar.csv",
            status_validacao=ArquivoImportado.Status.IMPORTADO,
            total_linhas=2,
            mensagem_validacao="Detalhe interno confidencial",
            colunas=["email", "observacao_privada"],
        )
        execution = ExecucaoETL.objects.create(
            arquivo=document,
            usuario=owner,
            status=ExecucaoETL.Status.CONCLUIDO,
            finalizado_em=timezone.now(),
            total_linhas=2,
            erro_resumido="password=nao-publicar; pessoa@example.invalid",
            metricas={"conteudo_interno": "nao-publicar"},
        )
        return document, execution

    return make


def canonical_event(execution, *, initiator=None, origin="usuario", document=None):
    return EventoAuditoria.objects.create(
        operacao=(
            EventoAuditoria.Operacao.TRATAMENTO_INICIADO
            if execution.tipo == ExecucaoETL.Tipo.TRATAMENTO
            else EventoAuditoria.Operacao.IMPORTACAO_CONFIRMADA
        ),
        resultado=(
            EventoAuditoria.Resultado.INICIADO
            if execution.tipo == ExecucaoETL.Tipo.TRATAMENTO
            else EventoAuditoria.Resultado.SUCESSO
        ),
        origem=origin,
        usuario_iniciador=initiator,
        arquivo=document or execution.arquivo,
        execucao=execution,
    )


def test_health_is_public_minimal_and_does_not_query_database(client, django_assert_num_queries):
    with django_assert_num_queries(0):
        response = client.get(reverse("api:health"))
    assert json_response(response) == {"status": "ok"}
    assert "no-store" in response.headers["Cache-Control"]


def test_existing_login_session_authenticates_rest_and_logout_revokes_it(client, user):
    response = client.post(
        reverse("core:login"),
        {"username": user.username, "password": "senha-sintetica-teste-123"},
    )
    assert response.status_code == 302
    assert json_response(client.get(api_url("importacao")))["count"] == 0
    assert client.post(reverse("core:logout")).status_code == 302
    json_response(client.get(api_url("importacao")), 403)


@pytest.mark.parametrize(
    "resource,detail", [(r, d) for r in ("importacao", "execucao") for d in (False, True)]
)
def test_protected_routes_require_a_session_without_redirecting_to_html(
    client, api_record_factory, resource, detail
):
    document, execution = api_record_factory()
    record = document if resource == "importacao" else execution
    response = client.get(api_url(resource, record if detail else None))
    payload = json_response(response, 403)
    assert set(payload) == {"detail"}
    assert "Location" not in response.headers


@pytest.mark.parametrize("resource", ["importacao", "execucao"])
def test_empty_lists_have_a_stable_pagination_contract(authenticated_client, resource):
    assert json_response(authenticated_client.get(api_url(resource))) == {
        "count": 0,
        "next": None,
        "previous": None,
        "results": [],
    }


def test_importation_detail_and_list_expose_only_the_documented_fields(
    authenticated_client, api_record_factory, user
):
    document, _ = api_record_factory()
    payload = json_response(authenticated_client.get(api_url("importacao", document)))
    assert set(payload) == IMPORT_FIELDS | {"abas", "aba_selecionada", "mensagem_validacao"}
    assert payload == {
        "id": str(document.pk),
        "nome_original": document.nome_original,
        "formato": "csv",
        "status_validacao": "importado",
        "enviado_em": payload["enviado_em"],
        "responsavel": person(user),
        "total_linhas": 2,
        "abas": [],
        "aba_selecionada": "",
        "mensagem_validacao": "Importação concluída. O original e os registros brutos foram preservados, sem limpeza ou enriquecimento.",
    }
    assert parse_datetime(payload["enviado_em"]) == document.enviado_em
    assert timezone.is_aware(parse_datetime(payload["enviado_em"]))
    listing = json_response(authenticated_client.get(api_url("importacao")))
    assert listing["results"] == [{key: payload[key] for key in IMPORT_FIELDS}]
    encoded = json.dumps(payload)
    for private in (
        document.sha256,
        document.arquivo.name,
        document.mensagem_validacao,
        "observacao_privada",
    ):
        assert private not in encoded


def test_execution_contract_separates_authenticated_requester_from_automatic_executor(
    authenticated_client, imported_factory, user
):
    document, source = imported_factory()
    execution = process_import(arquivo_id=document.pk, user=user)
    payload = json_response(authenticated_client.get(api_url("execucao", execution)))
    assert set(payload) == EXECUTION_FIELDS
    assert payload == {
        "id": str(execution.pk),
        "arquivo": {"id": str(document.pk), "nome_original": document.nome_original},
        "tipo": "tratamento",
        "status": execution.status,
        "iniciado_em": payload["iniciado_em"],
        "finalizado_em": payload["finalizado_em"],
        "usuario_solicitante": person(user),
        "executor": {"tipo": "sistema", "nome_exibicao": "Sistema ETL"},
        "total_linhas": 1,
        "versao_regras": execution.versao_regras,
    }
    assert parse_datetime(payload["iniciado_em"]) == execution.iniciado_em
    assert parse_datetime(payload["finalizado_em"]) == execution.finalizado_em
    source_payload = json_response(authenticated_client.get(api_url("execucao", source)))
    assert source_payload["usuario_solicitante"] == person(user)
    assert source_payload["executor"] == {"tipo": "usuario", "nome_exibicao": user.username}
    assert source_payload["versao_regras"] == ""
    listed = json_response(authenticated_client.get(api_url("execucao")))["results"]
    assert {item["id"] for item in listed} == {str(execution.pk), str(source.pk)}
    assert all(set(item) == EXECUTION_FIELDS for item in listed)


@pytest.mark.parametrize(
    "first,last,display",
    [
        ("Ana", "Silva", "Ana Silva"),
        ("Ana", "", "Ana"),
        ("", "", "importador"),
        (" ", " ", "importador"),
    ],
)
def test_responsible_display_name_prefers_real_name_then_username(
    authenticated_client, api_record_factory, user, first, last, display
):
    user.first_name, user.last_name = first, last
    user.save(update_fields=["first_name", "last_name"])
    document, execution = api_record_factory()
    canonical_event(execution, initiator=user)
    imported = json_response(authenticated_client.get(api_url("importacao", document)))
    executed = json_response(authenticated_client.get(api_url("execucao", execution)))
    assert imported["responsavel"] == {"id": user.pk, "nome_exibicao": display}
    assert executed["usuario_solicitante"] == imported["responsavel"]
    assert executed["executor"] == {"tipo": "usuario", "nome_exibicao": display}


@pytest.mark.parametrize("privilege", ["ordinary", "staff", "superuser", "global_auditor"])
def test_lists_and_details_never_bypass_file_ownership(
    authenticated_client, api_record_factory, user, other_user, privilege
):
    if privilege == "staff":
        user.is_staff = True
        user.save(update_fields=["is_staff"])
    elif privilege == "superuser":
        user.is_superuser = True
        user.save(update_fields=["is_superuser"])
    elif privilege == "global_auditor":
        user.user_permissions.add(
            Permission.objects.get(codename="view_all_audit", content_type__app_label="etl")
        )
    own_file, own_execution = api_record_factory()
    foreign_file, foreign_execution = api_record_factory(owner=other_user)
    foreign_file.nome_original = "arquivo-confidencial-terceiro.csv"
    foreign_file.save(update_fields=["nome_original"])
    for resource, own, foreign in (
        ("importacao", own_file, foreign_file),
        ("execucao", own_execution, foreign_execution),
    ):
        response = authenticated_client.get(
            api_url(resource), {"usuario": other_user.pk, "arquivo": str(foreign_file.pk)}
        )
        payload = json_response(response)
        assert payload["count"] == 1
        assert [item["id"] for item in payload["results"]] == [str(own.pk)]
        assert str(foreign.pk) not in response.content.decode()
        assert foreign_file.nome_original not in response.content.decode()
        json_response(authenticated_client.get(api_url(resource, foreign)), 404)
        json_response(authenticated_client.get(api_url(resource, own)))


def test_execution_authorization_uses_file_owner_even_if_legacy_user_differs(
    authenticated_client, api_record_factory, user, other_user
):
    _, foreign_execution = api_record_factory(owner=other_user)
    foreign_execution.usuario = user
    foreign_execution.save(update_fields=["usuario"])
    assert json_response(authenticated_client.get(api_url("execucao")))["results"] == []
    json_response(authenticated_client.get(api_url("execucao", foreign_execution)), 404)


@pytest.mark.parametrize("resource", ["importacao", "execucao"])
@pytest.mark.parametrize("identifier", ["not-a-uuid", "1", "00000000-0000-0000-0000-000000000000"])
def test_missing_and_malformed_identifiers_return_json_404(
    authenticated_client, resource, identifier
):
    url = reverse(f"api:{resource}-detail", kwargs={"pk": identifier})
    assert set(json_response(authenticated_client.get(url), 404)) == {"detail"}


@pytest.mark.parametrize("resource", ["importacao", "execucao"])
def test_pagination_is_fixed_bounded_and_deterministic_for_equal_timestamps(
    authenticated_client, api_record_factory, resource
):
    records = [api_record_factory() for _ in range(27)]
    same_instant = timezone.now()
    ArquivoImportado.objects.update(enviado_em=same_instant)
    ExecucaoETL.objects.update(iniciado_em=same_instant)
    index = 0 if resource == "importacao" else 1
    expected = [
        str(record[index].pk)
        for record in sorted(records, key=lambda record: record[index].pk, reverse=True)
    ]
    params = {"page_size": "999", "ordering": "id"}
    first = json_response(authenticated_client.get(api_url(resource), params))
    assert set(first) == {"count", "next", "previous", "results"}
    assert first["count"] == 27
    assert first["previous"] is None
    assert first["next"] is not None
    assert [record["id"] for record in first["results"]] == expected[:25]
    second = json_response(authenticated_client.get(api_url(resource), {**params, "page": 2}))
    assert second["count"] == 27
    assert second["next"] is None
    assert second["previous"] is not None
    assert [record["id"] for record in second["results"]] == expected[25:]
    assert first == json_response(authenticated_client.get(api_url(resource), params))


@pytest.mark.parametrize("resource", ["importacao", "execucao"])
@pytest.mark.parametrize("page", ["0", "not-a-page", "999"])
def test_invalid_or_out_of_range_pages_return_json_404(
    authenticated_client, api_record_factory, resource, page
):
    api_record_factory()
    json_response(authenticated_client.get(api_url(resource), {"page": page}), 404)


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
@pytest.mark.parametrize(
    "route", ["health", "importacao-list", "importacao-detail", "execucao-list", "execucao-detail"]
)
def test_rest_endpoints_reject_mutations(authenticated_client, api_record_factory, method, route):
    document, execution = api_record_factory()
    kwargs = None
    if route.endswith("-detail"):
        record = document if route.startswith("importacao") else execution
        kwargs = {"pk": str(record.pk)}
    before = (
        ArquivoImportado.objects.count(),
        ExecucaoETL.objects.count(),
        EventoAuditoria.objects.count(),
    )
    response = getattr(authenticated_client, method)(
        reverse(f"api:{route}", kwargs=kwargs),
        data=json.dumps({"usuario": 999, "status": "alterado"}),
        content_type="application/json",
    )
    json_response(response, 405)
    assert before == (
        ArquivoImportado.objects.count(),
        ExecucaoETL.objects.count(),
        EventoAuditoria.objects.count(),
    )


def test_real_csrf_validation_is_not_disabled_for_existing_login_or_session_api(
    user, api_record_factory
):
    document, _ = api_record_factory()
    client = Client(enforce_csrf_checks=True)
    assert (
        client.post(
            reverse("core:login"),
            {"username": user.username, "password": "senha-sintetica-teste-123"},
        ).status_code
        == 403
    )
    client.force_login(user)
    json_response(client.post(api_url("importacao", document), {"status": "alterado"}), 403)
    client.get(reverse("core:login"))
    token = client.cookies["csrftoken"].value
    json_response(
        client.post(
            api_url("importacao", document),
            {"status": "alterado"},
            HTTP_X_CSRFTOKEN=token,
        ),
        405,
    )
    document.refresh_from_db()
    assert document.status_validacao == "importado"


def test_historical_execution_does_not_invent_a_requester_or_executor(
    authenticated_client, api_record_factory, user
):
    _, execution = api_record_factory()
    assert execution.usuario == user
    payload = json_response(authenticated_client.get(api_url("execucao", execution)))
    assert payload["usuario_solicitante"] is None
    assert payload["executor"] is None


def test_command_treatment_has_system_executor_and_no_fictitious_human_requester(
    authenticated_client, imported_factory, user
):
    document, _ = imported_factory()
    execution = process_import(
        arquivo_id=document.pk, user=user, audit_context=AuditContext.system()
    )
    payload = json_response(authenticated_client.get(api_url("execucao", execution)))
    assert payload["usuario_solicitante"] is None
    assert payload["executor"] == {"tipo": "sistema", "nome_exibicao": "Sistema ETL"}


def test_reprocessing_request_does_not_replace_the_automatic_treatment_executor(
    authenticated_client, imported_factory, user
):
    document, _ = imported_factory()
    first = process_import(arquivo_id=document.pk, user=user)
    reprocessed = process_import(
        arquivo_id=document.pk, user=user, reprocess=True, expected_execution_id=first.pk
    )
    payload = json_response(authenticated_client.get(api_url("execucao", reprocessed)))
    assert payload["usuario_solicitante"] == person(user)
    assert payload["executor"] == {"tipo": "sistema", "nome_exibicao": "Sistema ETL"}


def test_execution_requester_comes_from_evidence_instead_of_legacy_owner(
    authenticated_client, api_record_factory, other_user
):
    _, execution = api_record_factory()
    canonical_event(execution, initiator=other_user, origin="sistema")
    payload = json_response(authenticated_client.get(api_url("execucao", execution)))
    assert payload["usuario_solicitante"] == person(other_user)
    assert payload["executor"] == {"tipo": "sistema", "nome_exibicao": "Sistema ETL"}


@pytest.mark.parametrize("conflicting_initiator", ["another_user", "unknown"])
def test_conflicting_evidence_does_not_choose_an_arbitrary_requester(
    authenticated_client, api_record_factory, user, other_user, conflicting_initiator
):
    _, execution = api_record_factory()
    canonical_event(execution, initiator=user, origin="sistema")
    canonical_event(
        execution,
        initiator=other_user if conflicting_initiator == "another_user" else None,
        origin="sistema",
    )
    payload = json_response(authenticated_client.get(api_url("execucao", execution)))
    assert payload["usuario_solicitante"] is None
    assert payload["executor"] == {"tipo": "sistema", "nome_exibicao": "Sistema ETL"}


def test_conflicting_executor_origins_preserve_requester_without_inventing_executor(
    authenticated_client, api_record_factory, user
):
    _, execution = api_record_factory()
    canonical_event(execution, initiator=user, origin="usuario")
    canonical_event(execution, initiator=user, origin="sistema")
    payload = json_response(authenticated_client.get(api_url("execucao", execution)))
    assert payload["usuario_solicitante"] == person(user)
    assert payload["executor"] is None


def test_event_from_another_file_or_noncanonical_operation_is_not_requester_evidence(
    authenticated_client, api_record_factory, user
):
    document, execution = api_record_factory()
    unrelated_file, _ = api_record_factory()
    canonical_event(execution, initiator=user, document=unrelated_file)
    record_event(
        operacao=EventoAuditoria.Operacao.CONSULTA_CEP_SOLICITADA,
        context=AuditContext.for_user(user),
        resultado=EventoAuditoria.Resultado.SOLICITADO,
        arquivo=document,
        execucao=execution,
    )
    payload = json_response(authenticated_client.get(api_url("execucao", execution)))
    assert payload["usuario_solicitante"] is None
    assert payload["executor"] is None


def test_pending_execution_keeps_missing_completion_and_rule_version(
    authenticated_client, api_record_factory
):
    _, execution = api_record_factory()
    execution.finalizado_em = None
    execution.status = ExecucaoETL.Status.EXECUTANDO
    execution.save(update_fields=["finalizado_em", "status"])
    payload = json_response(authenticated_client.get(api_url("execucao", execution)))
    assert payload["finalizado_em"] is None
    assert payload["versao_regras"] == ""
    assert payload["status"] == "executando"


def test_gets_never_modify_etl_data_events_or_original_bytes(
    authenticated_client, imported_factory, user
):
    document, source = imported_factory()
    execution = process_import(arquivo_id=document.pk, user=user)
    snapshots = {
        model: list(model.objects.order_by("pk").values())
        for model in (
            ArquivoImportado,
            ExecucaoETL,
            RegistroBruto,
            ClienteTratado,
            AlteracaoAuditada,
            ResultadoValidacao,
            ConsultaCEP,
            EventoAuditoria,
        )
    }
    with document.arquivo.open("rb") as original:
        before = original.read()
    for resource, record in (("importacao", document), ("execucao", execution)):
        for url in (api_url(resource), api_url(resource, record)):
            response = authenticated_client.get(url)
            json_response(response)
            assert "private" in response.headers["Cache-Control"]
            assert "no-store" in response.headers["Cache-Control"]
    for model, expected in snapshots.items():
        assert list(model.objects.order_by("pk").values()) == expected
    with document.arquivo.open("rb") as original:
        assert original.read() == before
    assert source.registros.count() == 1


def test_execution_json_omits_errors_metrics_private_files_and_customer_rows(
    authenticated_client, api_record_factory
):
    document, execution = api_record_factory()
    RegistroBruto.objects.create(
        execucao=execution,
        numero_linha=1,
        dados_originais={"email": "cadastro-secreto@example.invalid"},
    )
    for url in (api_url("execucao"), api_url("execucao", execution)):
        response = authenticated_client.get(url)
        payload = json_response(response)
        encoded = response.content.decode()
        for private in (
            document.arquivo.name,
            document.sha256,
            execution.erro_resumido,
            "cadastro-secreto@example.invalid",
            "conteudo_interno",
            "dados_originais",
            "metricas",
        ):
            assert private not in encoded
        if "results" not in payload:
            assert set(payload) == EXECUTION_FIELDS


@pytest.mark.parametrize("resource", ["importacao", "execucao"])
def test_list_query_count_does_not_grow_with_each_related_user_or_audit_event(
    authenticated_client, api_record_factory, resource, user
):
    _, execution = api_record_factory()
    canonical_event(execution, initiator=user)
    with CaptureQueriesContext(connection) as small:
        json_response(authenticated_client.get(api_url(resource)))
    for _ in range(24):
        _, execution = api_record_factory()
        canonical_event(execution, initiator=user)
    with CaptureQueriesContext(connection) as full:
        payload = json_response(authenticated_client.get(api_url(resource)))
    assert len(payload["results"]) == 25
    assert len(full) <= len(small)


@pytest.mark.parametrize("exception,status", [(DatabaseError, 503), (RuntimeError, 500)])
def test_api_errors_are_json_and_do_not_leak_exception_messages(
    authenticated_client, monkeypatch, settings, exception, status
):
    settings.DEBUG = True

    def fail(*args, **kwargs):
        raise exception("password=segredo; pessoa@example.invalid; C:/private/original.csv")

    monkeypatch.setattr(ArquivoImportado.objects, "get_queryset", fail)
    response = authenticated_client.get(api_url("importacao"))
    assert set(json_response(response, status)) == {"detail"}
    for private in ("segredo", "pessoa@example.invalid", "original.csv", exception.__name__):
        assert private not in response.content.decode()


def test_existing_url_names_and_html_pages_remain_compatible(client, authenticated_client):
    expected = {
        "core:home": "/",
        "core:login": "/conta/entrar/",
        "core:logout": "/conta/sair/",
        "etl:upload": "/importacoes/",
        "etl:audit_history": "/importacoes/auditoria/",
        "admin:index": "/admin/",
    }
    for name, path in expected.items():
        assert reverse(name) == path
        assert resolve(path).view_name == name
    for name in (
        "etl:detail",
        "etl:confirm",
        "etl:download",
        "etl:process",
        "etl:processing",
        "etl:audit_execution",
    ):
        path = reverse(name, args=[uuid.uuid4()])
        assert resolve(path).view_name == name
        assert not path.startswith("/api/")
    assert client.get(reverse("core:home")).status_code == 200
    assert client.get(reverse("core:login")).status_code == 200
    assert authenticated_client.get(reverse("etl:upload")).status_code == 200
    assert authenticated_client.get(reverse("etl:audit_history")).status_code == 200


def test_import_confirmation_in_system_context_does_not_promote_owner_to_requester(
    authenticated_client, user, upload_file
):
    document = receive_upload(
        user=user, uploaded_file=upload_file(), audit_context=AuditContext.system()
    )
    execution = confirm_import(
        arquivo_id=document.pk, user=user, audit_context=AuditContext.system()
    )
    payload = json_response(authenticated_client.get(api_url("execucao", execution)))
    assert payload["usuario_solicitante"] is None
    assert payload["executor"] == {"tipo": "sistema", "nome_exibicao": "Sistema ETL"}


def test_export_endpoint_refuses_csv_when_gold_has_blocking_records(
    authenticated_client, gold_factory, gold_row
):
    execution = gold_factory(
        rows=[
            gold_row,
            {**gold_row, "id_cliente": "outro-cliente", "cnpj": "11111111111111"},
        ]
    )
    projection = json_response(
        authenticated_client.get(reverse("api:execucao-gold", kwargs={"pk": execution.pk}))
    )
    assert projection["indicadores"]["nao_elegiveis"] == 1

    response = authenticated_client.post(
        reverse("api:execucao-exportacoes", kwargs={"pk": execution.pk}),
        data=json.dumps(
            {
                "formato": "csv",
                "sha256_gold": projection["sha256_gold"],
                "somente_elegiveis": False,
            }
        ),
        content_type="application/json",
    )

    payload = json_response(response, 409)
    assert payload["erro"]["codigo"] == "pendencias_bloqueantes"
    assert payload["erro"]["registros_bloqueados"] == 1
    assert not EventoAuditoria.objects.filter(
        execucao=execution,
        operacao=EventoAuditoria.Operacao.EXPORTACAO_GERADA,
    ).exists()
