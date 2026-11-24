"""Contratos públicos seguros, classificação e política REST de retentativas."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from django.db import DatabaseError, OperationalError, close_old_connections, transaction
from django.test import Client
from psycopg.errors import AdminShutdown, LockNotAvailable, UniqueViolation

from apps.etl.models import ArquivoImportado, EventoAuditoria, ExecucaoETL
from apps.etl.services.failures import FAILURE_KEY, classify_failure
from apps.etl.services.imports import confirm_import, receive_upload
from apps.etl.services.processing import process_import

from .test_api_processamento import command, post, results
from .test_api_processamento import imported as imported

pytestmark = pytest.mark.django_db


def db_error(cause):
    error = DatabaseError("synthetic-private-sql")
    error.__cause__ = cause
    return error


def test_legacy_sensitive_json_is_not_published(authenticated_client, imported, user):
    file, source = imported
    execution = process_import(arquivo_id=file.pk, user=user)
    marker = "password=synthetic-private-marker; C:/internal/file.sql; SELECT secret"
    execution.status = "falhou"
    execution.erro_resumido = marker
    execution.metricas = {
        "recebidos": 1,
        "tratados": {"internal": marker},
        "campos_normalizados": True,
        "cnpj_validos": -1,
        "unknown": marker,
        "cep": {"requisicoes": 3, "configuracao": {"password": marker}},
    }
    execution.save()
    raw = source.registros.get()
    raw.dados_originais["internal"] = {"trace": marker}
    raw.dados_originais["cidade"] = {"internal": marker}
    raw.save()
    client = execution.clientes_tratados.get()
    client.validacoes.update(detalhes={"internal": marker})
    client.alteracoes.update(valor_original={"internal": marker})
    for response in (
        authenticated_client.get(results(execution.pk)),
        post(authenticated_client, file.pk),
    ):
        assert marker not in response.content.decode()
        data = response.json()
        summary = data.get("execucao", data)
        assert "erro_resumido" not in summary
        assert summary["metricas"] == {"recebidos": 1, "cep": {"requisicoes": 3}}
        assert summary["erro"]["codigo"] in {"falha_tecnica", "reprocessamento_exigido"}
    execution.refresh_from_db()
    raw.refresh_from_db()
    assert execution.erro_resumido == marker
    assert execution.metricas["unknown"] == marker
    assert raw.dados_originais["internal"] == {"trace": marker}
    assert client.validacoes.first().detalhes == {"internal": marker}


@pytest.mark.parametrize(
    "cause,expected",
    [
        (RuntimeError("private"), "falha_tecnica"),
        (OperationalError("private connection text is not proof"), "falha_tecnica"),
        (db_error(UniqueViolation("private")), "falha_tecnica"),
        (db_error(AdminShutdown("private")), "dependencia_indisponivel"),
    ],
)
def test_classification_uses_type_and_sqlstate(cause, expected):
    assert classify_failure(cause) == expected


@pytest.mark.parametrize(
    "error,status_code,public_code",
    [
        (RuntimeError("private"), 500, "falha_tecnica"),
        (db_error(UniqueViolation("private")), 500, "falha_tecnica"),
        (db_error(AdminShutdown("private")), 503, "dependencia_indisponivel"),
    ],
)
def test_persisted_failure_and_explicit_retry(
    authenticated_client, imported, monkeypatch, error, status_code, public_code
):
    file, source = imported
    originals = list(source.registros.values())

    def fail(*args, **kwargs):
        raise error

    with monkeypatch.context() as patch:
        patch.setattr("apps.etl.services.processing.normalization.normalize_records", fail)
        failed = post(authenticated_client, file.pk)
    assert failed.status_code == status_code
    payload = failed.json()
    failed_execution = ExecucaoETL.objects.get(pk=payload["id"])
    assert payload["erro"]["codigo"] == public_code
    assert failed_execution.metricas[FAILURE_KEY] == public_code
    assert payload["metricas"] == {"recebidos": 1, "tratados": 0}
    assert "private" not in failed.content.decode()
    assert (
        failed_execution.eventos_auditoria.filter(
            operacao="execucao_falhou", resultado="falha"
        ).count()
        == 1
    )
    events = EventoAuditoria.objects.count()
    repeated = post(authenticated_client, file.pk)
    assert repeated.status_code == 409
    assert repeated.json()["id"] == payload["id"]
    assert repeated.json()["erro"]["codigo"] == "reprocessamento_exigido"
    assert EventoAuditoria.objects.count() == events
    assert file.execucoes.filter(tipo="tratamento").count() == 1
    retry_body = {"reprocessar": True, "execucao_anterior_id": payload["id"]}
    retried = post(authenticated_client, file.pk, retry_body)
    assert retried.status_code == 200
    assert retried.json()["id"] != payload["id"]
    assert post(authenticated_client, file.pk, retry_body).json() == retried.json()
    assert post(authenticated_client, file.pk).json() == retried.json()
    failed_execution.refresh_from_db()
    assert failed_execution.status == "falhou"
    assert list(source.registros.values()) == originals
    latest = ExecucaoETL.objects.get(pk=retried.json()["id"])
    assert (
        latest.eventos_auditoria.filter(
            operacao="reprocessamento_solicitado", metadados__execucao_anterior=payload["id"]
        ).count()
        == 1
    )


def test_old_request_after_multiple_rounds_is_conflict(authenticated_client, imported):
    file, _ = imported
    first = post(authenticated_client, file.pk).json()
    old_body = {"reprocessar": True, "execucao_anterior_id": first["id"]}
    second = post(authenticated_client, file.pk, old_body).json()
    third = post(
        authenticated_client, file.pk, {"reprocessar": True, "execucao_anterior_id": second["id"]}
    ).json()
    events = EventoAuditoria.objects.count()
    response = post(authenticated_client, file.pk, old_body)
    assert response.status_code == 409
    assert response.json()["erro"]["codigo"] == "referencia_desatualizada"
    assert response.json()["id"] == third["id"]
    assert file.execucoes.filter(tipo="tratamento").count() == 3
    assert EventoAuditoria.objects.count() == events


def test_unknown_and_cross_owner_previous_are_404(
    authenticated_client, imported, other_user, upload_file
):
    file, _ = imported
    other = receive_upload(user=other_user, uploaded_file=upload_file())
    confirm_import(arquivo_id=other.pk, user=other_user)
    execution = process_import(arquivo_id=other.pk, user=other_user)
    for identifier in (uuid4(), execution.pk):
        response = post(
            authenticated_client,
            file.pk,
            {"reprocessar": True, "execucao_anterior_id": str(identifier)},
        )
        assert response.status_code == 404


@pytest.mark.parametrize("mode", ["token", "origin"])
def test_csrf_rejects_invalid_token_and_origin(imported, user, mode):
    file, _ = imported
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    client.cookies["csrftoken"] = "a" * 32
    kwargs = {"HTTP_X_CSRFTOKEN": "b" * 32 if mode == "token" else "a" * 32}
    if mode == "origin":
        kwargs["HTTP_ORIGIN"] = "https://rejected.example.invalid"
    assert (
        client.post(
            command(file.pk), data="{}", content_type="application/json", **kwargs
        ).status_code
        == 403
    )
    assert not file.execucoes.filter(tipo="tratamento").exists()


@pytest.mark.parametrize(
    "error,expected,code",
    [
        (DatabaseError("private"), 500, "falha_tecnica"),
        (db_error(AdminShutdown("private")), 503, "dependencia_indisponivel"),
        (db_error(LockNotAvailable("private")), 409, "processamento_em_andamento"),
    ],
)
def test_uncaught_database_errors_have_public_codes(
    authenticated_client, imported, monkeypatch, error, expected, code
):
    file, _ = imported

    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr("apps.api.views.processamento.process_import", fail)
    response = post(authenticated_client, file.pk)
    assert response.status_code == expected
    assert response.json()["erro"]["codigo"] == code
    assert "private" not in response.content.decode()
    assert not file.execucoes.filter(tipo="tratamento").exists()


def test_business_exception_does_not_publish_arbitrary_text(
    authenticated_client, imported, monkeypatch
):
    from apps.etl.services.readers import ImportValidationError

    file, _ = imported

    def fail(*args, **kwargs):
        raise ImportValidationError("synthetic-private-marker")

    monkeypatch.setattr("apps.api.views.processamento.process_import", fail)
    response = post(authenticated_client, file.pk)
    assert response.status_code == 409
    assert response.json()["erro"]["codigo"] == "estado_incompativel"
    assert "synthetic-private-marker" not in response.content.decode()


def test_unexpected_adapter_failure_is_public_500(authenticated_client, imported, monkeypatch):
    file, _ = imported

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic-private-marker")

    monkeypatch.setattr("apps.api.views.processamento.process_import", fail)
    response = post(authenticated_client, file.pk)
    assert response.status_code == 500
    assert response.json() == {
        "erro": {
            "codigo": "falha_tecnica",
            "mensagem": "Não foi possível concluir o processamento.",
        }
    }
    assert not file.execucoes.filter(tipo="tratamento").exists()


@pytest.mark.parametrize(
    "metrics", [[], None, "synthetic-private-marker", {"recebidos": "synthetic-private-marker"}]
)
def test_invalid_historical_metrics_are_not_published(imported, metrics):
    from apps.api.serializers.processamento import ResultadoExecucaoSerializer

    _, source = imported
    # Em memória: inclusive null, incompatível com a restrição NOT NULL do banco.
    source.metricas = metrics
    data = ResultadoExecucaoSerializer(source).data
    assert data["metricas"] == {}


def test_repeated_failed_reprocess_does_not_retry_again(
    authenticated_client, imported, monkeypatch
):
    file, _ = imported
    first = post(authenticated_client, file.pk).json()

    def fail(*args, **kwargs):
        raise RuntimeError("private")

    body = {"reprocessar": True, "execucao_anterior_id": first["id"]}
    with monkeypatch.context() as patch:
        patch.setattr("apps.etl.services.processing.normalization.normalize_records", fail)
        failed = post(authenticated_client, file.pk, body)
    assert failed.status_code == 500
    events = EventoAuditoria.objects.count()
    assert post(authenticated_client, file.pk, body).json() == failed.json()
    assert file.execucoes.filter(tipo="tratamento").count() == 2
    assert EventoAuditoria.objects.count() == events


def test_partial_persistence_rolls_back_only_new_snapshot(
    authenticated_client, imported, monkeypatch
):
    from apps.etl.services import processing

    file, source = imported
    first = post(authenticated_client, file.pk).json()
    previous = ExecucaoETL.objects.get(pk=first["id"])
    snapshots = {
        "clients": list(previous.clientes_tratados.values()),
        "changes": list(previous.alteracoes.values()),
        "validations": list(previous.validacoes.values()),
        "events": list(previous.eventos_auditoria.values()),
        "raw": list(source.registros.values()),
    }
    save_rows = processing._save_rows

    def partially_fail(execution, *args, **kwargs):
        save_rows(execution, *args, **kwargs)
        assert execution.clientes_tratados.exists()
        raise DatabaseError("synthetic-private-sql")

    monkeypatch.setattr(processing, "_save_rows", partially_fail)
    response = post(
        authenticated_client, file.pk, {"reprocessar": True, "execucao_anterior_id": first["id"]}
    )
    assert response.status_code == 500
    failed = ExecucaoETL.objects.get(pk=response.json()["id"])
    assert not failed.clientes_tratados.exists()
    assert not failed.alteracoes.exists()
    assert not failed.validacoes.exists()
    assert failed.eventos_auditoria.filter(operacao="execucao_falhou").exists()
    assert snapshots == {
        "clients": list(previous.clientes_tratados.values()),
        "changes": list(previous.alteracoes.values()),
        "validations": list(previous.validacoes.values()),
        "events": list(previous.eventos_auditoria.values()),
        "raw": list(source.registros.values()),
    }


@pytest.mark.django_db(transaction=True)
def test_busy_file_does_not_wait_or_create_execution(imported, user):
    file, _ = imported
    client = Client()
    client.force_login(user)

    def request_in_separate_connection():
        close_old_connections()
        try:
            return post(client, file.pk)
        finally:
            close_old_connections()

    with transaction.atomic():
        ArquivoImportado.objects.select_for_update().get(pk=file.pk)
        with ThreadPoolExecutor(max_workers=1) as pool:
            response = pool.submit(request_in_separate_connection).result(timeout=10)
    assert response.status_code == 409
    assert response.json()["erro"]["codigo"] == "processamento_em_andamento"
    assert not file.execucoes.filter(tipo="tratamento").exists()


def test_initial_request_reuses_other_rules_version(authenticated_client, imported):
    file, _ = imported
    first = post(authenticated_client, file.pk).json()
    ExecucaoETL.objects.filter(pk=first["id"]).update(versao_regras="legacy")
    response = post(authenticated_client, file.pk)
    assert response.status_code == 200
    assert response.json()["id"] == first["id"]
    assert file.execucoes.filter(tipo="tratamento").count() == 1
