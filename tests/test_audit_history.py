"""Authenticated audit history reads real evidence without creating new facts."""

from datetime import datetime
from html import unescape
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth.models import Permission
from django.db import DatabaseError
from django.urls import reverse

from apps.etl.models import (
    AlteracaoAuditada,
    ArquivoImportado,
    ClienteTratado,
    EventoAuditoria,
    ExecucaoETL,
    RegistroBruto,
)
from apps.etl.services import processing
from apps.etl.services.imports import receive_upload
from apps.etl.services.processing import process_import

from . import test_cep_processing as postal_fixtures
from . import test_processing as processing_fixtures

imported_factory = processing_fixtures.imported_factory
treatment_row = processing_fixtures.treatment_row
enabled_cep = postal_fixtures.enabled_cep
postal_row = postal_fixtures.postal_row
postal_import = postal_fixtures.postal_import
no_real_postal_queries = postal_fixtures.no_real_postal_queries

pytestmark = pytest.mark.django_db


def history_url():
    return reverse("etl:audit_history")


def execution_url(execution):
    return reverse("etl:audit_execution", args=[execution.pk])


def event_ids(response):
    return {event.pk for event in response.context["page_obj"].object_list}


def grant_global_audit(user):
    user.user_permissions.add(
        Permission.objects.get(content_type__app_label="etl", codename="view_all_audit")
    )


@pytest.mark.parametrize("route", ["history", "execution"])
def test_audit_pages_require_authentication(client, imported_factory, route):
    _, source = imported_factory()
    url = history_url() if route == "history" else execution_url(source)
    response = client.get(url)
    assert response.status_code == 302
    assert reverse("core:login") in response.url


@pytest.mark.parametrize("route", ["history", "execution"])
def test_audit_pages_are_read_only_and_never_cached(authenticated_client, imported_factory, route):
    _, source = imported_factory()
    url = history_url() if route == "history" else execution_url(source)
    response = authenticated_client.get(url)
    assert response.status_code == 200
    assert "no-store" in response.headers["Cache-Control"]
    assert "private" in response.headers["Cache-Control"]
    assert authenticated_client.post(url, {"usuario": "999"}).status_code == 405


def test_owner_history_and_filter_choices_do_not_expose_another_owner(
    authenticated_client, imported_factory, user, other_user
):
    own, _ = imported_factory()
    foreign, source = imported_factory(owner=other_user)
    foreign.nome_original = "arquivo-confidencial-de-outro-usuario.json"
    foreign.save(update_fields=["nome_original"])
    foreign_treatment = process_import(arquivo_id=foreign.pk, user=other_user)
    response = authenticated_client.get(history_url())
    assert response.status_code == 200
    assert not response.context["can_view_all"]
    assert event_ids(response) == set(own.eventos_auditoria.values_list("pk", flat=True))
    html = response.content.decode()
    assert foreign.nome_original not in html
    assert str(foreign.pk) not in html
    assert str(source.pk) not in html
    assert other_user.get_username() not in html
    assert authenticated_client.get(execution_url(source)).status_code == 404
    assert authenticated_client.get(execution_url(foreign_treatment)).status_code == 404


def test_admin_view_permission_and_staff_do_not_grant_global_audit_access(
    authenticated_client, imported_factory, user, other_user
):
    own, _ = imported_factory()
    foreign, source = imported_factory(owner=other_user)
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    user.user_permissions.add(
        Permission.objects.get(content_type__app_label="etl", codename="view_eventoauditoria")
    )
    response = authenticated_client.get(history_url())
    assert not response.context["can_view_all"]
    assert event_ids(response) == set(own.eventos_auditoria.values_list("pk", flat=True))
    assert str(foreign.pk) not in response.content.decode()
    assert authenticated_client.get(execution_url(source)).status_code == 404


def test_explicit_global_permission_opens_history_and_execution_to_authorized_user(
    authenticated_client, imported_factory, user, other_user
):
    own, _ = imported_factory()
    foreign, source = imported_factory(owner=other_user)
    grant_global_audit(user)
    response = authenticated_client.get(history_url())
    assert response.context["can_view_all"]
    assert event_ids(response) == set(EventoAuditoria.objects.values_list("pk", flat=True))
    assert {own.pk, foreign.pk} == {
        event.arquivo_id for event in response.context["page_obj"].object_list
    }
    assert authenticated_client.get(execution_url(source)).status_code == 200
    filtered = authenticated_client.get(history_url(), {"usuario": other_user.pk})
    assert filtered.context["form"].is_valid()
    assert event_ids(filtered) == set(foreign.eventos_auditoria.values_list("pk", flat=True))


def test_history_combines_file_execution_operation_and_result_filters(
    authenticated_client, imported_factory, user
):
    document, _ = imported_factory()
    execution = process_import(arquivo_id=document.pk, user=user)
    completed = EventoAuditoria.objects.get(execucao=execution, operacao="tratamento_concluido")
    another, _ = imported_factory()
    process_import(arquivo_id=another.pk, user=user)
    response = authenticated_client.get(
        history_url(),
        {
            "arquivo": str(document.pk),
            "execucao": str(execution.pk),
            "usuario": user.pk,
            "operacao": "tratamento_concluido",
            "resultado": completed.resultado,
        },
    )
    assert response.context["form"].is_valid()
    assert event_ids(response) == {completed.pk}


def test_history_client_filter_selects_only_real_matching_records(
    authenticated_client, imported_factory, treatment_row, user
):
    matching, _ = imported_factory(rows=[{**treatment_row, "id_cliente": "ALVO-001"}])
    other, _ = imported_factory(rows=[{**treatment_row, "id_cliente": "OUTRO-002"}])
    process_import(arquivo_id=matching.pk, user=user)
    process_import(arquivo_id=other.pk, user=user)
    response = authenticated_client.get(history_url(), {"cliente": "ALVO-001"})
    assert response.context["form"].is_valid()
    assert event_ids(response)
    assert all(
        event.arquivo_id == matching.pk for event in response.context["page_obj"].object_list
    )
    assert str(other.pk) not in response.content.decode()
    missing = authenticated_client.get(history_url(), {"cliente": "CLIENTE-INEXISTENTE"})
    assert missing.context["page_obj"].paginator.count == 0


def test_history_period_is_inclusive_in_the_django_local_timezone(
    authenticated_client, imported_factory
):
    document, source = imported_factory()
    zone = ZoneInfo("America/Sao_Paulo")
    confirmed = document.eventos_auditoria.get(execucao=source)
    received = document.eventos_auditoria.get(operacao="arquivo_recebido")
    EventoAuditoria.objects.filter(pk=received.pk).update(
        criado_em=datetime(2026, 11, 3, 23, 59, 59, tzinfo=zone)
    )
    EventoAuditoria.objects.filter(pk=confirmed.pk).update(
        criado_em=datetime(2026, 11, 4, 23, 59, 59, tzinfo=zone)
    )
    response = authenticated_client.get(
        history_url(), {"inicio": "2026-11-04", "fim": "2026-11-04"}
    )
    assert response.context["form"].is_valid()
    assert event_ids(response) == {confirmed.pk}


@pytest.mark.parametrize(
    "filters",
    [
        {"inicio": "data-invalida"},
        {"fim": "2026-02-30"},
        {"fim": "9999-12-31"},
        {"inicio": "2026-11-05", "fim": "2026-11-04"},
        {"arquivo": "uuid-invalido"},
        {"execucao": "uuid-invalido"},
        {"operacao": "operacao-inventada"},
        {"resultado": "resultado-inventado"},
    ],
)
def test_invalid_history_filters_show_errors_and_no_unfiltered_results(
    authenticated_client, imported_factory, filters
):
    imported_factory()
    response = authenticated_client.get(history_url(), filters)
    assert response.status_code == 200
    assert response.context["form"].errors
    assert response.context["page_obj"].paginator.count == 0
    assert response.context["execution_page"].paginator.count == 0


@pytest.mark.parametrize("foreign_filter", ["arquivo", "execucao", "usuario"])
def test_foreign_filter_identifiers_cannot_bypass_owner_scope(
    authenticated_client, imported_factory, other_user, foreign_filter
):
    imported_factory()
    foreign, source = imported_factory(owner=other_user)
    foreign.nome_original = "somente-outro-proprietario.json"
    foreign.save(update_fields=["nome_original"])
    identifiers = {"arquivo": str(foreign.pk), "execucao": str(source.pk), "usuario": other_user.pk}
    response = authenticated_client.get(
        history_url(), {foreign_filter: identifiers[foreign_filter]}
    )
    assert response.status_code == 200
    assert response.context["page_obj"].paginator.count == 0
    assert foreign.nome_original not in response.content.decode()
    assert f'href="{execution_url(source)}"' not in response.content.decode()


def test_history_paginates_events_on_the_server_and_preserves_filters(
    authenticated_client, user, upload_file
):
    for _ in range(27):
        receive_upload(user=user, uploaded_file=upload_file())
    response = authenticated_client.get(history_url(), {"operacao": "arquivo_recebido"})
    assert response.context["page_obj"].paginator.count == 27
    assert len(response.context["page_obj"].object_list) == 25
    html = unescape(response.content.decode())
    assert "operacao=arquivo_recebido" in html
    assert "page=2" in html
    second = authenticated_client.get(history_url(), {"operacao": "arquivo_recebido", "page": "2"})
    assert len(second.context["page_obj"].object_list) == 2
    assert event_ids(response).isdisjoint(event_ids(second))


def test_execution_displays_insertions_changes_rules_and_automatic_executor(
    authenticated_client, imported_factory, treatment_row, user
):
    document, source = imported_factory()
    execution = process_import(arquivo_id=document.pk, user=user)
    response = authenticated_client.get(execution_url(execution))
    assert response.status_code == 200
    assert response.context["execucao"] == execution
    assert response.context["requester"] == user
    assert response.context["page_obj"].paginator.count == 1
    html = response.content.decode()
    assert "Sistema ETL" in html
    assert "<details" in html
    assert treatment_row["razao_social"] in html
    assert "Empresa Sintética" in html
    assert "Razão social" in html
    change = execution.alteracoes.filter(campo="razao_social").get()
    assert change.codigo_regra in html
    assert change.versao_regra in html
    assert str(source.pk) in html
    assert not execution.eventos_auditoria.filter(usuario_decisor__isnull=False).exists()


def test_raw_insertion_detail_reads_original_values_without_changing_the_original(
    authenticated_client, imported_factory, treatment_row
):
    private_extra = "token-sintetico-fora-do-contrato-nao-exibir"
    document, source = imported_factory(
        rows=[{**treatment_row, "coluna_extra_privada": {"token": private_extra}}]
    )
    before_rows = list(source.registros.values())
    before_events = list(document.eventos_auditoria.order_by("pk").values())
    with document.arquivo.open("rb") as stream:
        before_bytes = stream.read()
    response = authenticated_client.get(execution_url(source))
    assert response.status_code == 200
    assert (
        response.context["page_obj"].object_list[0].dados_originais
        == before_rows[0]["dados_originais"]
    )
    html = response.content.decode()
    assert treatment_row["razao_social"] in html
    assert private_extra not in html
    assert document.arquivo.name not in html
    assert list(source.registros.values()) == before_rows
    assert list(document.eventos_auditoria.order_by("pk").values()) == before_events
    with document.arquivo.open("rb") as stream:
        assert stream.read() == before_bytes


def test_execution_record_pagination_and_client_filter_keep_snapshots_separate(
    authenticated_client, imported_factory, treatment_row, user
):
    rows = [{**treatment_row, "id_cliente": f"CLI-{index:03d}"} for index in range(31)]
    document, _ = imported_factory(rows=rows)
    first = process_import(arquivo_id=document.pk, user=user)
    second = process_import(
        arquivo_id=document.pk, user=user, reprocess=True, expected_execution_id=first.pk
    )
    response = authenticated_client.get(execution_url(first))
    assert response.context["page_obj"].paginator.count == 31
    assert len(response.context["page_obj"].object_list) == 25
    next_page = authenticated_client.get(execution_url(first), {"page": "2"})
    assert len(next_page.context["page_obj"].object_list) == 6
    assert all(record.execucao_id == first.pk for record in next_page.context["page_obj"])
    filtered = authenticated_client.get(execution_url(second), {"cliente": "CLI-030"})
    assert filtered.context["page_obj"].paginator.count == 1
    assert filtered.context["page_obj"].object_list[0].id_cliente == "CLI-030"
    assert filtered.context["page_obj"].object_list[0].execucao_id == second.pk


def test_legacy_execution_without_events_shows_unknown_requester_and_real_changes(
    authenticated_client, user, other_user
):
    document = ArquivoImportado.objects.create(
        usuario=user,
        nome_original="historico-legado.json",
        formato="json",
        tamanho_bytes=2,
        sha256="a" * 64,
        arquivo="privado/sintetico.json",
        status_validacao="importado",
        total_linhas=1,
    )
    source = ExecucaoETL.objects.create(
        arquivo=document, usuario=user, tipo="importacao", status="concluido", total_linhas=1
    )
    execution = ExecucaoETL.objects.create(
        arquivo=document,
        usuario=other_user,
        tipo="tratamento",
        execucao_origem=source,
        status="concluido",
        total_linhas=1,
        versao_regras="2.0.1",
    )
    raw = RegistroBruto.objects.create(
        execucao=source, numero_linha=1, dados_originais={"bairro_informado": " V. Pires "}
    )
    client = ClienteTratado.objects.create(
        execucao=execution,
        registro_bruto=raw,
        id_cliente="LEGADO-001",
        bairro_informado="Vicente Pires",
        status_cnpj="ausente",
        status_cep="ausente",
        status_qualidade="com_alertas",
    )
    AlteracaoAuditada.objects.create(
        execucao=execution,
        cliente=client,
        registro_bruto=raw,
        campo="bairro_informado",
        valor_original=" V. Pires ",
        valor_tratado="Vicente Pires",
        codigo_regra="BAIRRO_NORMALIZAR",
        versao_regra="2.0.1",
    )
    response = authenticated_client.get(execution_url(execution))
    assert response.status_code == 200
    assert response.context["requester"] is None
    html = response.content.decode()
    assert other_user.get_username() not in html
    assert " V. Pires " in html
    assert "Vicente Pires" in html
    assert "<span>Campos normalizados</span><strong>Não registrado</strong>" in html
    raw_response = authenticated_client.get(execution_url(source))
    assert raw_response.status_code == 200
    missing_email = next(
        item
        for item in raw_response.context["record_rows"][0]["inserted_values"]
        if item["field"] == "email"
    )
    assert missing_email["value"] == "Não registrado"
    assert "email" not in raw.dados_originais
    history = authenticated_client.get(history_url())
    assert execution in history.context["execution_page"].object_list
    assert not EventoAuditoria.objects.exists()


def test_failed_execution_shows_failure_without_claiming_uncommitted_changes(
    authenticated_client, imported_factory, user, monkeypatch
):
    document, source = imported_factory()

    def fail(*args, **kwargs):
        raise DatabaseError("password=private-secret")

    monkeypatch.setattr(processing, "_save_rows", fail)
    execution = process_import(arquivo_id=document.pk, user=user)
    response = authenticated_client.get(execution_url(execution))
    assert response.status_code == 200
    assert response.context["execucao"].status == "falhou"
    assert response.context["page_obj"].paginator.count == 0
    assert "private-secret" not in response.content.decode()
    assert source.registros.count() == 1
    assert not execution.alteracoes.exists()
    assert not execution.eventos_auditoria.filter(operacao="tratamento_concluido").exists()


def test_audit_detail_escapes_untrusted_values_and_does_not_write_audit_data(
    authenticated_client, imported_factory, treatment_row, user
):
    hostile = '<script>alert("segredo")</script>'
    document, _ = imported_factory(
        rows=[{**treatment_row, "razao_social": f"  {hostile}  ", "email": None, "telefone": ""}]
    )
    execution = process_import(arquivo_id=document.pk, user=user)
    before_events = list(EventoAuditoria.objects.order_by("pk").values())
    before_changes = list(execution.alteracoes.values())
    response = authenticated_client.get(execution_url(execution))
    html = response.content.decode()
    assert response.status_code == 200
    assert hostile not in html
    assert "&lt;script&gt;" in html
    assert "∅" in html
    assert "Texto vazio" in html
    assert list(EventoAuditoria.objects.order_by("pk").values()) == before_events
    assert list(execution.alteracoes.values()) == before_changes


def test_postal_execution_detail_uses_the_persisted_external_evidence(
    authenticated_client, enabled_cep, postal_import, user
):
    document, _ = postal_import()
    factory = postal_fixtures.mock_lookup_factory()
    execution = process_import(
        arquivo_id=document.pk, user=user, consult_cep=True, cep_lookup_factory=factory
    )
    consultation = execution.consultas_cep.get()
    count_before = EventoAuditoria.objects.count()
    response = authenticated_client.get(execution_url(execution))
    assert response.status_code == 200
    row = response.context["record_rows"][0]
    assert row["consultation"].pk == consultation.pk
    assert row["consultation"].tentativas == consultation.tentativas
    assert {item.pk for item in row["validations"]} == set(
        execution.validacoes.values_list("pk", flat=True)
    )
    assert row["validations"]
    html = response.content.decode()
    assert "viacep" in html.lower()
    for validation in row["validations"]:
        assert validation.codigo_regra in html
    assert consultation.versao_regra in html
    assert EventoAuditoria.objects.count() == count_before
    assert factory.viacep.query.call_count == 1
