"""Authorized HTTP flow, history selection, and escaped treatment comparisons."""

import uuid

import pytest
from django.test import Client
from django.urls import reverse

from apps.etl.models import ClienteTratado, ExecucaoETL
from apps.etl.services.imports import receive_upload
from apps.etl.services.processing import process_import

from . import test_processing as processing_fixtures

imported_factory = processing_fixtures.imported_factory
treatment_row = processing_fixtures.treatment_row

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("route,method", [("etl:processing", "get"), ("etl:process", "post")])
def test_processing_endpoints_require_authentication(client, imported_factory, route, method):
    arquivo, _ = imported_factory()
    response = getattr(client, method)(reverse(route, args=[arquivo.pk]))
    assert response.status_code == 302
    assert reverse("core:login") in response.url


@pytest.mark.parametrize("route,method", [("etl:processing", "get"), ("etl:process", "post")])
def test_processing_endpoints_hide_another_users_import(
    authenticated_client, imported_factory, other_user, route, method
):
    arquivo, _ = imported_factory(owner=other_user)
    response = getattr(authenticated_client, method)(reverse(route, args=[arquivo.pk]))
    assert response.status_code == 404
    assert not ClienteTratado.objects.exists()


def test_processing_is_post_only_and_csrf_protected(user, imported_factory):
    arquivo, _ = imported_factory()
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    assert client.get(reverse("etl:process", args=[arquivo.pk])).status_code == 405
    assert client.post(reverse("etl:process", args=[arquivo.pk])).status_code == 403
    response = client.get(reverse("etl:processing", args=[arquivo.pk]))
    assert response.status_code == 200
    token = client.cookies["csrftoken"].value
    response = client.post(
        reverse("etl:process", args=[arquivo.pk]), {"csrfmiddlewaretoken": token}
    )
    assert response.status_code == 302
    assert ClienteTratado.objects.count() == 1


def test_processing_page_exposes_results_metrics_and_audited_comparison(
    authenticated_client, imported_factory
):
    arquivo, source = imported_factory()
    before = authenticated_client.get(reverse("etl:processing", args=[arquivo.pk]))
    assert before.status_code == 200
    assert before.context["source_execucao"] == source
    assert before.context["execucao"] is None
    response = authenticated_client.post(reverse("etl:process", args=[arquivo.pk]))
    assert response.status_code == 302
    result = authenticated_client.get(response.url)
    assert result.status_code == 200
    execution = result.context["execucao"]
    assert execution.tipo == "tratamento"
    assert result.context["metricas"] == execution.metricas
    assert result.context["metricas"]["tratados"] == 1
    row = list(result.context["page_obj"])[0]
    fields = {field["name"]: field for field in row["fields"]}
    assert fields["razao_social"]["original"] == "  Empresa   Sintética  "
    assert fields["razao_social"]["treated"] == "Empresa Sintética"
    assert fields["razao_social"]["changes"]

    original_detail = authenticated_client.get(reverse("etl:detail", args=[arquivo.pk]))
    assert original_detail.status_code == 200
    assert original_detail.context["execucao"] == source
    assert len(original_detail.context["preview_rows"]) == 1


def test_reprocessing_form_replayed_from_same_snapshot_is_idempotent(
    authenticated_client, imported_factory, user
):
    arquivo, _ = imported_factory()
    first = process_import(arquivo_id=arquivo.pk, user=user)
    data = {"reprocessar": "True", "execucao_anterior": str(first.pk)}
    response = authenticated_client.post(reverse("etl:process", args=[arquivo.pk]), data)
    assert response.status_code == 302
    second = ExecucaoETL.objects.filter(arquivo=arquivo, tipo="tratamento").latest("iniciado_em")
    assert second.pk != first.pk
    repeated = authenticated_client.post(reverse("etl:process", args=[arquivo.pk]), data)
    assert repeated.status_code == 302
    assert ExecucaoETL.objects.filter(arquivo=arquivo, tipo="tratamento").count() == 2
    assert str(second.pk) in repeated.url


def test_execution_history_selection_keeps_counts_separate(
    authenticated_client, imported_factory, user
):
    arquivo, _ = imported_factory()
    first = process_import(arquivo_id=arquivo.pk, user=user)
    second = process_import(
        arquivo_id=arquivo.pk, user=user, reprocess=True, expected_execution_id=first.pk
    )
    response = authenticated_client.get(
        reverse("etl:processing", args=[arquivo.pk]), {"execucao": str(first.pk)}
    )
    assert response.status_code == 200
    assert response.context["execucao"] == first
    assert response.context["metricas"]["tratados"] == 1
    assert len(response.context["page_obj"]) == 1
    assert {execution.pk for execution in response.context["execucoes"]} == {first.pk, second.pk}


@pytest.mark.parametrize("selected", ["foreign", "source", "missing", "malformed"])
def test_execution_selection_rejects_foreign_source_missing_and_malformed_ids(
    authenticated_client, imported_factory, user, other_user, selected
):
    arquivo, source = imported_factory()
    process_import(arquivo_id=arquivo.pk, user=user)
    foreign, _ = imported_factory(owner=other_user)
    foreign_execution = process_import(arquivo_id=foreign.pk, user=other_user)
    selection = {
        "foreign": str(foreign_execution.pk),
        "source": str(source.pk),
        "missing": str(uuid.uuid4()),
        "malformed": "../../segredo",
    }[selected]
    response = authenticated_client.get(
        reverse("etl:processing", args=[arquivo.pk]), {"execucao": selection}
    )
    assert response.status_code == 404


def test_comparisons_and_audits_escape_untrusted_values(
    authenticated_client, imported_factory, treatment_row, user
):
    hostile = '<script>alert("segredo")</script>'
    arquivo, _ = imported_factory(
        rows=[
            {
                **treatment_row,
                "razao_social": f"  {hostile}  ",
                "email": hostile,
            }
        ]
    )
    process_import(arquivo_id=arquivo.pk, user=user)
    response = authenticated_client.get(reverse("etl:processing", args=[arquivo.pk]))
    html = response.content.decode()
    assert response.status_code == 200
    assert hostile not in html
    assert "&lt;script&gt;" in html
    assert "Traceback" not in html


def test_processing_results_are_paginated_without_dropping_data(
    authenticated_client, imported_factory, treatment_row, user
):
    rows = [{**treatment_row, "id_cliente": f"{index:05d}"} for index in range(31)]
    arquivo, _ = imported_factory(rows=rows)
    execution = process_import(arquivo_id=arquivo.pk, user=user)
    response = authenticated_client.get(reverse("etl:processing", args=[arquivo.pk]))
    assert response.status_code == 200
    assert response.context["page_obj"].paginator.count == 31
    assert len(response.context["page_obj"]) == 25
    second = authenticated_client.get(
        reverse("etl:processing", args=[arquivo.pk]),
        {"page": "2", "execucao": str(execution.pk)},
    )
    assert second.status_code == 200
    assert len(second.context["page_obj"]) == 6
    assert execution.clientes_tratados.count() == 31


def test_unconfirmed_import_cannot_be_processed_from_interface(
    authenticated_client, user, upload_file
):
    arquivo = receive_upload(user=user, uploaded_file=upload_file())
    response = authenticated_client.post(reverse("etl:process", args=[arquivo.pk]), follow=True)
    assert response.status_code == 200
    assert not ClienteTratado.objects.exists()
    assert not ExecucaoETL.objects.filter(tipo="tratamento").exists()


def test_malformed_reprocessing_form_is_safe_and_does_not_create_snapshot(
    authenticated_client, imported_factory, user
):
    arquivo, _ = imported_factory()
    first = process_import(arquivo_id=arquivo.pk, user=user)
    response = authenticated_client.post(
        reverse("etl:process", args=[arquivo.pk]),
        {"reprocessar": "True", "execucao_anterior": "../segredo"},
        follow=True,
    )
    assert response.status_code == 200
    assert ExecucaoETL.objects.filter(tipo="tratamento").count() == 1
    assert response.context["execucao"] == first
    assert "Traceback" not in response.content.decode()
