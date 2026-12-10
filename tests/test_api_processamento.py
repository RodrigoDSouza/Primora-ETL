"""Integração REST com persistência real e isolamento por snapshot."""

import json
from uuid import uuid4

import pytest
from django.db import DatabaseError
from django.test import Client
from django.urls import reverse

from apps.etl.models import ClienteTratado, EventoAuditoria, ExecucaoETL, RegistroBruto
from apps.etl.services.imports import confirm_import, receive_upload
from apps.etl.services.processing import process_import

pytestmark = pytest.mark.django_db


def command(pk):
    return reverse("api:importacao-processar", kwargs={"pk": pk})


def results(pk):
    return reverse("api:execucao-resultados", kwargs={"pk": pk})


def post(client, pk, data=None):
    return client.post(command(pk), data=json.dumps(data or {}), content_type="application/json")


@pytest.fixture
def imported(user, upload_file):
    file = receive_upload(user=user, uploaded_file=upload_file())
    source = confirm_import(arquivo_id=file.pk, user=user)
    return file, source


def test_processing_idempotence_history_and_no_external_cep(
    authenticated_client, imported, user, monkeypatch, settings
):
    settings.ETL_CEP_ENABLED = True

    def forbidden(*args, **kwargs):
        pytest.fail("Consulta externa não autorizada")

    monkeypatch.setattr("apps.etl.services.processing.CepLookup", forbidden)
    file, source = imported
    originals = list(source.registros.values())
    first = post(authenticated_client, file.pk)
    assert first.status_code == 200
    payload = first.json()
    assert payload["tipo"] == "tratamento"
    assert payload["execucao_origem_id"] == str(source.pk)
    execution = ExecucaoETL.objects.get(pk=payload["id"])
    assert payload["metricas"] == execution.metricas
    assert payload["metricas"]["tratados"] == 1
    events = EventoAuditoria.objects.count()
    assert post(authenticated_client, file.pk).json() == payload
    assert EventoAuditoria.objects.count() == events
    second = post(
        authenticated_client,
        file.pk,
        {
            "reprocessar": True,
            "execucao_anterior_id": payload["id"],
        },
    )
    assert second.status_code == 200
    assert second.json()["id"] != payload["id"]
    assert (
        post(
            authenticated_client,
            file.pk,
            {
                "reprocessar": True,
                "execucao_anterior_id": payload["id"],
            },
        ).json()
        == second.json()
    )
    assert list(source.registros.values()) == originals
    assert ClienteTratado.objects.filter(execucao=execution).count() == 1
    assert authenticated_client.get(results(execution.pk)).json()["execucao"] == payload
    assert ExecucaoETL.objects.filter(arquivo=file, tipo="tratamento").count() == 2


@pytest.mark.parametrize(
    "data",
    [
        {"reprocessar": True},
        {"execucao_anterior_id": str(uuid4())},
        {"reprocessar": "true"},
        {"reprocessar": 1},
        {"reprocessar": None},
        {"consultar_cep": True},
        {"unknown": False},
        [],
        {"reprocessar": True, "execucao_anterior_id": "invalid"},
    ],
)
def test_invalid_commands(authenticated_client, imported, data):
    file, _ = imported
    count = ExecucaoETL.objects.count()
    response = authenticated_client.post(
        command(file.pk), data=json.dumps(data), content_type="application/json"
    )
    assert response.status_code == 400
    assert ExecucaoETL.objects.count() == count


def test_parser_and_methods(authenticated_client, imported):
    file, _ = imported
    assert (
        authenticated_client.post(
            command(file.pk),
            data='{"reprocessar":false,"reprocessar":true}',
            content_type="application/json",
        ).status_code
        == 400
    )
    assert (
        authenticated_client.post(
            command(file.pk), data="{", content_type="application/json"
        ).status_code
        == 400
    )
    assert authenticated_client.get(command(file.pk)).status_code == 405
    assert authenticated_client.post(results(uuid4()), data={}).status_code == 405


def test_requires_confirmation(authenticated_client, user, upload_file):
    file = receive_upload(user=user, uploaded_file=upload_file())
    assert post(authenticated_client, file.pk).status_code == 409
    assert not file.execucoes.exists()


def test_authentication_and_owner(client, authenticated_client, imported, other_user, user):
    file, source = imported
    for path in (command(file.pk), results(source.pk)):
        method = client.post if path == command(file.pk) else client.get
        # authenticated_client shares the client fixture; explicitly log out.
        client.logout()
        assert method(path, data={}, content_type="application/json").status_code == 403
    client.force_login(other_user)
    assert post(client, file.pk).status_code == 404
    assert client.get(results(source.pk)).status_code == 404
    assert post(client, "invalid").status_code == 404
    assert client.get(results("invalid")).status_code == 404
    assert post(client, uuid4()).status_code == 404


def test_session_csrf(imported, user):
    file, _ = imported
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    assert post(client, file.pk).status_code == 403
    token = "a" * 32
    client.cookies["csrftoken"] = token
    response = client.post(
        command(file.pk), data="{}", content_type="application/json", HTTP_X_CSRFTOKEN=token
    )
    assert response.status_code == 200


def test_results_persisted_evidence_and_read_only(
    authenticated_client, imported, user, django_assert_num_queries
):
    file, source = imported
    execution = process_import(arquivo_id=file.pk, user=user)
    counts = (
        ExecucaoETL.objects.count(),
        EventoAuditoria.objects.count(),
        ClienteTratado.objects.count(),
        RegistroBruto.objects.count(),
    )
    with django_assert_num_queries(8) as queries:
        response = authenticated_client.get(results(execution.pk))
    assert all(query["sql"].lstrip().upper().startswith("SELECT") for query in queries)
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["execucao"]["metricas"] == execution.metricas
    assert data["execucao"]["versao_regras"] == execution.versao_regras
    raw = source.registros.get()
    row = data["results"][0]
    assert row["dados_originais"] == raw.dados_originais
    assert row["id"] == raw.pk
    treated = execution.clientes_tratados.get()
    assert row["tratado"]["registro_bruto_id"] == raw.pk
    assert row["tratado"]["razao_social"] == treated.razao_social
    assert row["tratado"]["alteracoes"]
    assert len(row["tratado"]["alteracoes"]) == treated.alteracoes.count()
    assert len(row["tratado"]["validacoes"]) == treated.validacoes.count()
    assert row["tratado"]["validacoes"]
    for evidence in row["tratado"]["validacoes"]:
        stored = treated.validacoes.get(pk=evidence["id"])
        for field in ("campo", "codigo_regra", "resultado", "severidade", "mensagem", "detalhes"):
            if field == "detalhes":
                # O contrato público não expõe JSON técnico livre das regras.
                assert evidence[field] == {}
            else:
                assert evidence[field] == getattr(stored, field)
    for change in row["tratado"]["alteracoes"]:
        stored = treated.alteracoes.get(pk=change["id"])
        for field in ("campo", "valor_original", "valor_tratado", "codigo_regra", "versao_regra"):
            assert change[field] == getattr(stored, field)
    assert "no-store" in response["Cache-Control"]
    assert authenticated_client.get(results(source.pk)).json()["results"][0]["tratado"] is None
    assert counts == (
        ExecucaoETL.objects.count(),
        EventoAuditoria.objects.count(),
        ClienteTratado.objects.count(),
        RegistroBruto.objects.count(),
    )


def test_pagination(authenticated_client, user, upload_file, sample_row, django_assert_num_queries):
    rows = [{**sample_row, "id_cliente": str(i)} for i in range(26)]
    file = receive_upload(user=user, uploaded_file=upload_file(rows=rows))
    confirm_import(arquivo_id=file.pk, user=user)
    execution = process_import(arquivo_id=file.pk, user=user)
    with django_assert_num_queries(8):
        first = authenticated_client.get(results(execution.pk)).json()
    assert first["count"] == 26
    assert len(first["results"]) == 25
    second = authenticated_client.get(results(execution.pk), {"page": 2}).json()
    assert len(second["results"]) == 1
    assert second["results"][0]["numero_linha"] > first["results"][-1]["numero_linha"]
    assert second["next"] is None
    assert authenticated_client.get(results(execution.pk), {"page": 3}).status_code == 404
    assert authenticated_client.get(results(execution.pk) + "?page=1&page=2").status_code == 400
    assert authenticated_client.get(results(execution.pk), {"page_size": 100}).status_code == 400


def test_failure_preserves_previous_snapshot(authenticated_client, imported, monkeypatch):
    file, source = imported
    first = post(authenticated_client, file.pk).json()

    def fail(*args, **kwargs):
        raise RuntimeError("private failure information")

    monkeypatch.setattr("apps.etl.services.processing.normalization.normalize_records", fail)
    failed = post(
        authenticated_client, file.pk, {"reprocessar": True, "execucao_anterior_id": first["id"]}
    )
    assert failed.status_code == 500
    data = failed.json()
    assert data["status"] == "falhou"
    assert data["metricas"] == {"recebidos": 1, "tratados": 0}
    assert "private failure" not in failed.content.decode()
    assert source.registros.count() == 1
    assert ClienteTratado.objects.filter(execucao_id=first["id"]).count() == 1
    assert not ClienteTratado.objects.filter(execucao_id=data["id"]).exists()
    row = authenticated_client.get(results(data["id"])).json()["results"][0]
    assert row["tratado"] is None


def test_database_error_sanitized(authenticated_client, imported, monkeypatch):
    file, _ = imported

    def fail(*args, **kwargs):
        file.status_validacao = "invalido"
        file.save(update_fields=["status_validacao"])
        raise DatabaseError("secret SQL")

    monkeypatch.setattr("apps.api.views.processamento.process_import", fail)
    response = post(authenticated_client, file.pk)
    assert response.status_code == 500
    assert "secret SQL" not in response.content.decode()
    file.refresh_from_db()
    assert file.status_validacao == "importado"


def test_reprocess_reference_must_belong_to_file(authenticated_client, imported, user, upload_file):
    file, source = imported
    other_file = receive_upload(user=user, uploaded_file=upload_file())
    confirm_import(arquivo_id=other_file.pk, user=user)
    other_execution = process_import(arquivo_id=other_file.pk, user=user)
    for identifier in (source.pk, other_execution.pk):
        assert (
            post(
                authenticated_client,
                file.pk,
                {
                    "reprocessar": True,
                    "execucao_anterior_id": str(identifier),
                },
            ).status_code
            == 400
        )
    assert not file.execucoes.filter(tipo="tratamento").exists()


def test_in_progress_returns_existing_execution(authenticated_client, imported, user):
    file, source = imported
    active = ExecucaoETL.objects.create(
        arquivo=file,
        usuario=user,
        tipo="tratamento",
        execucao_origem=source,
    )
    response = post(authenticated_client, file.pk)
    assert response.status_code == 202
    assert response.json()["id"] == str(active.pk)
    assert file.execucoes.filter(tipo="tratamento").count() == 1


def test_results_reject_cross_owner_links(
    authenticated_client, imported, user, other_user, upload_file
):
    file, _ = imported
    execution = process_import(arquivo_id=file.pk, user=user)
    other_file = receive_upload(user=other_user, uploaded_file=upload_file())
    other_source = confirm_import(arquivo_id=other_file.pk, user=other_user)
    other_execution = process_import(arquivo_id=other_file.pk, user=other_user)
    # Simular escrita privilegiada incoerente fora dos serviços.
    ExecucaoETL.objects.filter(pk=execution.pk).update(execucao_origem=other_source)
    assert authenticated_client.get(results(execution.pk)).json()["results"] == []
    assert authenticated_client.get(results(other_execution.pk)).status_code == 404
