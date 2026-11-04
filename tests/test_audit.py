"""User attribution, safe aggregate events, access control and transaction semantics."""

import io
import json

import pytest
from django.contrib.auth.models import AnonymousUser, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.db import DatabaseError, connection, transaction
from django.urls import reverse
from django.utils import timezone

from apps.etl.models import (
    AlteracaoAuditada,
    ArquivoImportado,
    EventoAuditoria,
    ExecucaoETL,
    RegistroBruto,
)
from apps.etl.services import processing
from apps.etl.services.audit import AuditContext, record_event
from apps.etl.services.imports import confirm_import, receive_upload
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
Operation = EventoAuditoria.Operacao


def test_receive_and_confirm_record_the_authenticated_user_and_relations(user, upload_file):
    before = timezone.now()
    document = receive_upload(user=user, uploaded_file=upload_file())
    received = EventoAuditoria.objects.get(operacao=Operation.ARQUIVO_RECEBIDO)
    assert received.usuario_iniciador == user
    assert received.usuario_decisor_id is None
    assert received.origem == "usuario"
    assert received.resultado == "sucesso"
    assert received.arquivo == document
    assert received.execucao_id is None
    assert timezone.is_aware(received.criado_em)
    assert received.criado_em >= before

    execution = confirm_import(arquivo_id=document.pk, user=user)
    confirmed = EventoAuditoria.objects.get(operacao=Operation.IMPORTACAO_CONFIRMADA)
    assert confirmed.usuario_iniciador == user
    assert confirmed.usuario_decisor_id is None
    assert confirmed.origem == "usuario"
    assert confirmed.resultado == "sucesso"
    assert confirmed.arquivo == document
    assert confirmed.execucao == execution
    assert confirm_import(arquivo_id=document.pk, user=user).pk == execution.pk
    assert EventoAuditoria.objects.filter(operacao=Operation.IMPORTACAO_CONFIRMADA).count() == 1


def test_automatic_treatment_retains_requester_without_claiming_a_human_decision(
    imported_factory, user
):
    document, source = imported_factory()
    execution = process_import(arquivo_id=document.pk, user=user)
    events = EventoAuditoria.objects.filter(execucao=execution)
    assert set(events.values_list("operacao", flat=True)) == {
        Operation.TRATAMENTO_INICIADO,
        Operation.TRATAMENTO_CONCLUIDO,
    }
    for event in events:
        assert event.origem == "sistema"
        assert event.usuario_iniciador == user
        assert event.usuario_decisor_id is None
        assert event.arquivo == document
        assert event.execucao.execucao_origem == source
        assert event.versao_regra == execution.versao_regras
    assert events.get(operacao=Operation.TRATAMENTO_INICIADO).resultado == "iniciado"
    assert events.get(operacao=Operation.TRATAMENTO_CONCLUIDO).resultado in {
        "sucesso",
        "com_alertas",
    }
    changes_before = list(AlteracaoAuditada.objects.filter(execucao=execution).values())
    assert changes_before
    assert process_import(arquivo_id=document.pk, user=user).pk == execution.pk
    assert events.count() == 2
    assert list(AlteracaoAuditada.objects.filter(execucao=execution).values()) == changes_before


def test_reprocessing_links_the_new_attempt_and_replayed_form_adds_no_events(
    imported_factory, user
):
    document, source = imported_factory()
    first = process_import(arquivo_id=document.pk, user=user)
    old_events = list(EventoAuditoria.objects.filter(execucao=first).order_by("pk").values())
    second = process_import(
        arquivo_id=document.pk, user=user, reprocess=True, expected_execution_id=first.pk
    )
    assert second.pk != first.pk
    assert second.execucao_origem == source
    request = EventoAuditoria.objects.get(operacao=Operation.REPROCESSAMENTO_SOLICITADO)
    assert request.origem == "usuario"
    assert request.resultado == "solicitado"
    assert request.usuario_iniciador == user
    assert request.usuario_decisor_id is None
    assert request.execucao == second
    assert request.arquivo == document
    assert request.metadados["execucao_anterior"] == str(first.pk)
    count = EventoAuditoria.objects.count()
    assert (
        process_import(
            arquivo_id=document.pk, user=user, reprocess=True, expected_execution_id=first.pk
        ).pk
        == second.pk
    )
    assert EventoAuditoria.objects.count() == count
    assert (
        list(EventoAuditoria.objects.filter(execucao=first).order_by("pk").values()) == old_events
    )


def test_postal_request_and_aggregate_result_are_audited_once_per_execution(
    enabled_cep, postal_import, postal_row, user
):
    document, _ = postal_import([postal_row, {**postal_row, "id_cliente": "00018"}])
    factory = postal_fixtures.mock_lookup_factory()
    execution = process_import(
        arquivo_id=document.pk, user=user, consult_cep=True, cep_lookup_factory=factory
    )
    requested = EventoAuditoria.objects.get(operacao=Operation.CONSULTA_CEP_SOLICITADA)
    completed = EventoAuditoria.objects.get(operacao=Operation.ENRIQUECIMENTO_CEP_CONCLUIDO)
    assert requested.origem == "usuario"
    assert requested.resultado == "solicitado"
    assert completed.origem == "sistema"
    for event in (requested, completed):
        assert event.usuario_iniciador == user
        assert event.usuario_decisor_id is None
        assert event.execucao == execution
        assert event.arquivo == document
    assert completed.metadados["requisicoes"] == 1
    assert completed.metadados["ceps_distintos"] == 1
    assert factory.viacep.query.call_count == 1
    assert execution.consultas_cep.count() == 1
    count = EventoAuditoria.objects.count()
    assert (
        process_import(
            arquivo_id=document.pk, user=user, consult_cep=True, cep_lookup_factory=factory
        ).pk
        == execution.pk
    )
    assert EventoAuditoria.objects.count() == count


def test_command_has_system_origin_and_does_not_invent_an_authenticated_operator(
    imported_factory, user
):
    document, _ = imported_factory()
    call_command("tratar_importacao", str(document.pk), stdout=io.StringIO())
    execution = document.execucoes.get(tipo="tratamento")
    assert execution.usuario == user
    events = EventoAuditoria.objects.filter(execucao=execution)
    assert events.count() == 2
    assert all(event.origem == "sistema" for event in events)
    assert all(event.usuario_iniciador_id is None for event in events)
    assert all(event.usuario_decisor_id is None for event in events)


def test_processing_failure_rolls_back_partial_rows_but_keeps_failure_event(
    imported_factory, user, monkeypatch
):
    document, source = imported_factory()
    first = process_import(arquivo_id=document.pk, user=user)
    snapshot = list(first.clientes_tratados.values())
    real_save_rows = processing._save_rows

    def save_then_fail(*args, **kwargs):
        real_save_rows(*args, **kwargs)
        raise DatabaseError("password=secret; contato@example.invalid; payload privado")

    monkeypatch.setattr(processing, "_save_rows", save_then_fail)
    failed = process_import(
        arquivo_id=document.pk, user=user, reprocess=True, expected_execution_id=first.pk
    )
    assert failed.status == "falhou"
    assert not failed.clientes_tratados.exists()
    assert not failed.alteracoes.exists()
    assert not failed.validacoes.exists()
    assert list(first.clientes_tratados.values()) == snapshot
    assert source.registros.count() == 1
    failure = EventoAuditoria.objects.get(execucao=failed, operacao=Operation.EXECUCAO_FALHOU)
    assert failure.resultado == "falha"
    assert failure.origem == "sistema"
    assert failure.usuario_iniciador == user
    assert failure.usuario_decisor_id is None
    assert failure.arquivo == document
    assert not EventoAuditoria.objects.filter(
        execucao=failed, operacao=Operation.TRATAMENTO_CONCLUIDO
    ).exists()
    serialized = json.dumps(failure.metadados)
    assert "secret" not in serialized
    assert "contato@" not in serialized
    assert "payload" not in serialized


def test_failed_import_keeps_failure_event_and_retry_has_separate_success(
    user, upload_file, monkeypatch
):
    document = receive_upload(user=user, uploaded_file=upload_file())
    real_insert = RegistroBruto.objects.bulk_create

    def insert_then_fail(objects, **kwargs):
        real_insert(objects, **kwargs)
        raise DatabaseError("Erro privado que não deve ser copiado para os metadados.")

    with monkeypatch.context() as patch:
        patch.setattr(RegistroBruto.objects, "bulk_create", insert_then_fail)
        failed = confirm_import(arquivo_id=document.pk, user=user)
    assert failed.status == "falhou"
    assert not failed.registros.exists()
    event = EventoAuditoria.objects.get(execucao=failed, operacao=Operation.EXECUCAO_FALHOU)
    assert event.resultado == "falha"
    assert event.origem == "sistema"
    assert event.usuario_iniciador == user
    assert event.arquivo == document
    assert not EventoAuditoria.objects.filter(
        execucao=failed, operacao=Operation.IMPORTACAO_CONFIRMADA, resultado="sucesso"
    ).exists()
    completed = confirm_import(arquivo_id=document.pk, user=user)
    assert completed.status == "concluido"
    assert completed.pk != failed.pk
    assert EventoAuditoria.objects.filter(execucao=failed, resultado="falha").count() == 1
    assert EventoAuditoria.objects.get(execucao=completed).resultado == "sucesso"


@pytest.mark.django_db(transaction=True)
def test_success_events_follow_the_outer_transaction_rollback(imported_factory, user):
    document, _ = imported_factory()
    count = EventoAuditoria.objects.count()
    with pytest.raises(RuntimeError, match="rollback externo"):
        with transaction.atomic():
            execution = process_import(arquivo_id=document.pk, user=user)
            assert EventoAuditoria.objects.filter(execucao=execution).exists()
            raise RuntimeError("rollback externo")
    assert not ExecucaoETL.objects.filter(pk=execution.pk).exists()
    assert EventoAuditoria.objects.count() == count


@pytest.mark.django_db(transaction=True)
def test_failure_audit_survives_rollback_of_the_processing_savepoint(
    imported_factory, user, monkeypatch
):
    document, _ = imported_factory()

    def fail(*args, **kwargs):
        raise DatabaseError("Falha sintética")

    monkeypatch.setattr(processing, "_save_rows", fail)
    execution = process_import(arquivo_id=document.pk, user=user)
    assert execution.status == "falhou"
    assert (
        EventoAuditoria.objects.get(
            execucao=execution, operacao=Operation.EXECUCAO_FALHOU
        ).resultado
        == "falha"
    )
    assert not execution.clientes_tratados.exists()
    assert not connection.in_atomic_block
    verification = connection.copy(alias="audit_verification")
    try:
        with verification.cursor() as cursor:
            cursor.execute(
                "SELECT resultado FROM etl_eventoauditoria WHERE execucao_id = %s AND operacao = %s",
                [execution.pk, Operation.EXECUCAO_FALHOU],
            )
            assert cursor.fetchall() == [("falha",)]
    finally:
        verification.close()


@pytest.mark.parametrize("operation", ["import", "process"])
def test_failure_to_write_success_event_rolls_back_the_entire_operation(
    user, upload_file, monkeypatch, operation
):
    document = receive_upload(user=user, uploaded_file=upload_file())
    if operation == "process":
        confirm_import(arquivo_id=document.pk, user=user)
    executions_before = list(document.execucoes.order_by("pk").values())
    events_before = list(EventoAuditoria.objects.order_by("pk").values())
    document.refresh_from_db()
    status_before = document.status_validacao
    real_save = EventoAuditoria.save
    terminal_operation = (
        Operation.IMPORTACAO_CONFIRMADA if operation == "import" else Operation.TRATAMENTO_CONCLUIDO
    )

    def save_then_fail(event, *args, **kwargs):
        result = real_save(event, *args, **kwargs)
        if event.operacao == terminal_operation:
            raise DatabaseError("Falha sintética ao persistir evento de sucesso.")
        return result

    monkeypatch.setattr(EventoAuditoria, "save", save_then_fail)
    service = confirm_import if operation == "import" else process_import
    with pytest.raises(DatabaseError, match="evento de sucesso"):
        service(arquivo_id=document.pk, user=user)
    document.refresh_from_db()
    assert document.status_validacao == status_before
    assert list(document.execucoes.order_by("pk").values()) == executions_before
    assert list(EventoAuditoria.objects.order_by("pk").values()) == events_before
    assert not AlteracaoAuditada.objects.exists()
    assert not document.execucoes.filter(tipo="tratamento").exists()
    if operation == "import":
        assert not RegistroBruto.objects.exists()


def test_receipt_audit_failure_removes_the_uncommitted_file(
    user, upload_file, settings, monkeypatch
):
    real_save = EventoAuditoria.save

    def save_then_fail(event, *args, **kwargs):
        real_save(event, *args, **kwargs)
        raise DatabaseError("Falha sintética ao registrar recebimento.")

    monkeypatch.setattr(EventoAuditoria, "save", save_then_fail)
    with pytest.raises(DatabaseError):
        receive_upload(user=user, uploaded_file=upload_file())
    assert not ArquivoImportado.objects.exists()
    assert not EventoAuditoria.objects.exists()
    assert not any(path.is_file() for path in settings.PRIVATE_UPLOAD_ROOT.rglob("*"))


@pytest.mark.parametrize("operation", ["import", "process"])
def test_service_denies_another_owner_without_creating_events(
    imported_factory, user, other_user, operation
):
    document, _ = imported_factory()
    count = EventoAuditoria.objects.count()
    service = confirm_import if operation == "import" else process_import
    with pytest.raises(PermissionDenied):
        service(arquivo_id=document.pk, user=other_user)
    assert EventoAuditoria.objects.count() == count


def test_service_rejects_a_context_attributing_another_requester(
    imported_factory, user, other_user
):
    document, _ = imported_factory()
    count = EventoAuditoria.objects.count()
    with pytest.raises(PermissionDenied):
        process_import(
            arquivo_id=document.pk, user=user, audit_context=AuditContext.for_user(other_user)
        )
    assert EventoAuditoria.objects.count() == count


def test_forged_http_authorship_fields_are_ignored(
    authenticated_client, user, other_user, upload_file
):
    forged = {
        "usuario": other_user.pk,
        "usuario_iniciador": other_user.pk,
        "usuario_decisor": other_user.pk,
        "origem": "ia",
    }
    response = authenticated_client.post(
        reverse("etl:upload"), {**forged, "arquivo": upload_file(), "delimitador": ";"}
    )
    assert response.status_code == 302
    document = user.arquivoimportado_set.get()
    assert (
        authenticated_client.post(reverse("etl:confirm", args=[document.pk]), forged).status_code
        == 302
    )
    assert (
        authenticated_client.post(reverse("etl:process", args=[document.pk]), forged).status_code
        == 302
    )
    events = EventoAuditoria.objects.filter(arquivo=document)
    assert events.count() == 4
    assert all(event.usuario_iniciador == user for event in events)
    assert all(event.usuario_decisor_id is None for event in events)
    assert not events.filter(origem="ia").exists()


def test_customer_values_and_storage_details_are_absent_from_event_metadata(
    imported_factory, treatment_row, user
):
    document, _ = imported_factory()
    process_import(arquivo_id=document.pk, user=user)
    metadata = json.dumps(
        list(EventoAuditoria.objects.values_list("metadados", flat=True)), ensure_ascii=False
    )
    for sensitive in (
        treatment_row["cnpj"],
        treatment_row["telefone"],
        treatment_row["email"],
        treatment_row["razao_social"],
        document.nome_original,
        document.arquivo.name,
        document.sha256,
    ):
        assert sensitive not in metadata


@pytest.mark.parametrize(
    "metadata",
    [
        {"email": "contato@example.invalid"},
        {"payload": {"cnpj": "12345678901234"}},
        {"total_linhas": "12345678901234"},
        {"total_linhas": -1},
        {"total_linhas": True},
        {"canal": "web"},
        {"motivo": "senha privada"},
        {"execucao_anterior": "contato@example.invalid"},
    ],
)
def test_central_service_rejects_unapproved_or_sensitive_metadata(metadata):
    with pytest.raises(ValidationError):
        record_event(
            operacao=Operation.EXECUCAO_FALHOU,
            context=AuditContext.system(),
            origem="sistema",
            resultado="falha",
            metadados=metadata,
        )
    assert not EventoAuditoria.objects.exists()


def test_anonymous_user_is_not_an_authenticated_audit_identity():
    with pytest.raises(PermissionDenied):
        AuditContext.for_user(AnonymousUser())


def test_staff_needs_explicit_view_permission_to_inspect_events(client, user, upload_file):
    receive_upload(user=user, uploaded_file=upload_file())
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    client.force_login(user)
    url = reverse("admin:etl_eventoauditoria_changelist")
    assert client.get(url).status_code == 403
    user.user_permissions.add(
        Permission.objects.get(content_type__app_label="etl", codename="view_eventoauditoria")
    )
    assert client.get(url).status_code == 200


def test_admin_events_are_read_only_even_for_a_superuser(
    client, django_user_model, user, upload_file
):
    receive_upload(user=user, uploaded_file=upload_file())
    event = EventoAuditoria.objects.get()
    before = EventoAuditoria.objects.values().get(pk=event.pk)
    admin = django_user_model.objects.create_superuser(username="auditor-sintetico", password=None)
    client.force_login(admin)
    detail_url = reverse("admin:etl_eventoauditoria_change", args=[event.pk])
    response = client.get(detail_url)
    assert response.status_code == 200
    assert b'name="_save"' not in response.content
    assert client.post(detail_url, {"origem": "ia"}).status_code == 403
    assert client.get(reverse("admin:etl_eventoauditoria_add")).status_code == 403
    assert (
        client.post(
            reverse("admin:etl_eventoauditoria_delete", args=[event.pk]), {"post": "yes"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            reverse("admin:etl_eventoauditoria_changelist"),
            {"action": "delete_selected", "_selected_action": str(event.pk)},
        ).status_code
        == 200
    )
    assert EventoAuditoria.objects.values().get(pk=event.pk) == before
