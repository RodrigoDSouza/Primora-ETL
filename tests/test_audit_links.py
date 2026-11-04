"""Causal event links preserve existing evidence instead of copying customer values."""

import uuid

import pytest
from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models.deletion import ProtectedError

from apps.etl.models import ArquivoImportado, EventoAuditoria, ExecucaoETL, RegistroBruto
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


def test_import_and_treatment_link_real_operations_without_extra_per_field_events(
    imported_factory, user
):
    document, source = imported_factory()
    received = document.eventos_auditoria.get(operacao=Operation.ARQUIVO_RECEBIDO)
    confirmed = source.eventos_auditoria.get(operacao=Operation.IMPORTACAO_CONFIRMADA)
    assert received.evento_origem_id is None
    assert confirmed.evento_origem == received

    execution = process_import(arquivo_id=document.pk, user=user)
    started = execution.eventos_auditoria.get(operacao=Operation.TRATAMENTO_INICIADO)
    completed = execution.eventos_auditoria.get(operacao=Operation.TRATAMENTO_CONCLUIDO)
    assert started.evento_origem == confirmed
    assert completed.evento_origem == started
    assert completed.metadados["campos_normalizados"] == execution.metricas["campos_normalizados"]
    assert completed.metadados["campos_normalizados"] > 0
    assert execution.alteracoes.exists()
    assert execution.eventos_auditoria.count() == 2
    assert all(
        event.origem == "sistema" and event.usuario_iniciador == user
        for event in execution.eventos_auditoria.all()
    )
    assert not EventoAuditoria.objects.filter(
        operacao__in=(
            Operation.REGISTRO_INSERIDO,
            Operation.VALOR_ALTERADO,
            Operation.EXCLUSAO_LOGICA,
        )
    ).exists()


def test_postal_result_points_to_request_and_request_to_treatment_start(
    enabled_cep, postal_import, user
):
    document, _ = postal_import()
    execution = process_import(
        arquivo_id=document.pk,
        user=user,
        consult_cep=True,
        cep_lookup_factory=postal_fixtures.mock_lookup_factory(),
    )
    events = execution.eventos_auditoria
    started = events.get(operacao=Operation.TRATAMENTO_INICIADO)
    requested = events.get(operacao=Operation.CONSULTA_CEP_SOLICITADA)
    aggregate = events.get(operacao=Operation.ENRIQUECIMENTO_CEP_CONCLUIDO)
    completed = events.get(operacao=Operation.TRATAMENTO_CONCLUIDO)
    assert requested.evento_origem == started
    assert aggregate.evento_origem == requested
    assert completed.evento_origem == started
    assert aggregate.metadados["requisicoes"] == 1
    assert events.count() == 4


def test_reprocessing_traces_previous_terminal_and_replay_does_not_rewrite_history(
    imported_factory, user
):
    document, _ = imported_factory()
    first = process_import(arquivo_id=document.pk, user=user)
    previous = first.eventos_auditoria.get(operacao=Operation.TRATAMENTO_CONCLUIDO)
    before = list(first.eventos_auditoria.order_by("pk").values())
    second = process_import(
        arquivo_id=document.pk, user=user, reprocess=True, expected_execution_id=first.pk
    )
    requested = second.eventos_auditoria.get(operacao=Operation.REPROCESSAMENTO_SOLICITADO)
    started = second.eventos_auditoria.get(operacao=Operation.TRATAMENTO_INICIADO)
    assert requested.evento_origem == previous
    assert requested.metadados["execucao_anterior"] == str(first.pk)
    assert started.evento_origem == requested
    all_events = list(document.eventos_auditoria.order_by("pk").values())
    assert (
        process_import(
            arquivo_id=document.pk, user=user, reprocess=True, expected_execution_id=first.pk
        ).pk
        == second.pk
    )
    assert list(document.eventos_auditoria.order_by("pk").values()) == all_events
    assert list(first.eventos_auditoria.order_by("pk").values()) == before


def test_legacy_execution_without_individual_events_is_not_backfilled(user, treatment_row):
    document = ArquivoImportado.objects.create(
        usuario=user,
        nome_original="legado.json",
        formato="json",
        tamanho_bytes=2,
        sha256="a" * 64,
        arquivo="privado/sintetico-legado.json",
        status_validacao="importado",
        total_linhas=1,
    )
    source = ExecucaoETL.objects.create(
        arquivo=document, usuario=user, tipo="importacao", status="concluido", total_linhas=1
    )
    RegistroBruto.objects.create(execucao=source, numero_linha=1, dados_originais=treatment_row)
    execution = process_import(arquivo_id=document.pk, user=user)
    started = execution.eventos_auditoria.get(operacao=Operation.TRATAMENTO_INICIADO)
    assert started.evento_origem_id is None
    assert started.usuario_iniciador == user
    assert not source.eventos_auditoria.exists()
    assert document.eventos_auditoria.count() == 2


def test_reprocessing_without_previous_terminal_falls_back_to_real_import_confirmation(
    imported_factory, user
):
    document, source = imported_factory()
    previous = ExecucaoETL.objects.create(
        arquivo=document,
        usuario=user,
        tipo="tratamento",
        status="concluido",
        execucao_origem=source,
        versao_regras="2.0.1",
        total_linhas=1,
    )
    execution = process_import(
        arquivo_id=document.pk, user=user, reprocess=True, expected_execution_id=previous.pk
    )
    requested = execution.eventos_auditoria.get(operacao=Operation.REPROCESSAMENTO_SOLICITADO)
    assert requested.evento_origem == source.eventos_auditoria.get(
        operacao=Operation.IMPORTACAO_CONFIRMADA
    )
    assert not previous.eventos_auditoria.exists()


@pytest.mark.parametrize("parent_kind", ["foreign", "unsaved", "missing", "tampered"])
def test_record_event_rejects_unpersisted_or_cross_file_parent(imported_factory, user, parent_kind):
    document, source = imported_factory()
    if parent_kind in {"foreign", "tampered"}:
        other_document, _ = imported_factory()
        parent = other_document.eventos_auditoria.get(operacao=Operation.ARQUIVO_RECEBIDO)
        if parent_kind == "tampered":
            parent.arquivo_id = document.pk
    else:
        parent = EventoAuditoria(
            id=uuid.uuid4(),
            arquivo=document,
            operacao=Operation.ARQUIVO_RECEBIDO,
            origem="usuario",
            resultado="sucesso",
            usuario_iniciador=user,
        )
        if parent_kind == "missing":
            parent._state.adding = False
    before = EventoAuditoria.objects.count()
    with pytest.raises(ValidationError):
        record_event(
            operacao=Operation.TRATAMENTO_INICIADO,
            context=AuditContext.for_user(user),
            origem="sistema",
            resultado="iniciado",
            arquivo=document,
            execucao=source,
            evento_origem=parent,
        )
    assert EventoAuditoria.objects.count() == before


def test_failed_processing_keeps_valid_links_after_partial_rollback(
    imported_factory, user, monkeypatch
):
    document, source = imported_factory()
    real_save = processing._save_rows

    def fail_after_persistence(*args, **kwargs):
        real_save(*args, **kwargs)
        raise DatabaseError("Falha sintética após persistir lote parcial.")

    monkeypatch.setattr(processing, "_save_rows", fail_after_persistence)
    failed = process_import(arquivo_id=document.pk, user=user)
    started = failed.eventos_auditoria.get(operacao=Operation.TRATAMENTO_INICIADO)
    failure = failed.eventos_auditoria.get(operacao=Operation.EXECUCAO_FALHOU)
    assert failure.evento_origem == started
    assert started.evento_origem == source.eventos_auditoria.get(
        operacao=Operation.IMPORTACAO_CONFIRMADA
    )
    assert failure.resultado == "falha"
    assert not failed.clientes_tratados.exists()
    assert not failed.alteracoes.exists()
    assert source.registros.count() == 1


def test_import_failure_is_linked_to_receipt_without_claiming_confirmation(
    user, upload_file, monkeypatch
):
    document = receive_upload(user=user, uploaded_file=upload_file())

    def fail(*args, **kwargs):
        raise DatabaseError("Falha sintética de inserção.")

    monkeypatch.setattr(RegistroBruto.objects, "bulk_create", fail)
    failed = confirm_import(arquivo_id=document.pk, user=user)
    failure = failed.eventos_auditoria.get()
    assert failure.operacao == Operation.EXECUCAO_FALHOU
    assert failure.evento_origem == document.eventos_auditoria.get(
        operacao=Operation.ARQUIVO_RECEBIDO
    )
    assert failure.resultado == "falha"
    assert not failed.registros.exists()


def test_origin_event_cannot_be_deleted_while_a_child_references_it(imported_factory):
    _, source = imported_factory()
    child = source.eventos_auditoria.get()
    parent = child.evento_origem
    with pytest.raises(ProtectedError), transaction.atomic():
        parent.delete()
    assert EventoAuditoria.objects.filter(pk=parent.pk).exists()
    assert EventoAuditoria.objects.get(pk=child.pk).evento_origem_id == parent.pk


@pytest.mark.django_db(transaction=True)
def test_detail_migration_preserves_old_events_and_leaves_origin_unknown():
    previous = [("etl", "0004_evento_auditoria")]
    current = [("etl", "0005_detalhes_auditoria")]
    executor = MigrationExecutor(connection)
    executor.migrate(previous)
    try:
        old = executor.loader.project_state(previous).apps
        user = old.get_model("auth", "User").objects.create(username="autor-historico-sintetico")
        document = old.get_model("etl", "ArquivoImportado").objects.create(
            usuario_id=user.pk,
            nome_original="historico.json",
            formato="json",
            tamanho_bytes=2,
            sha256="a" * 64,
            arquivo="privado/historico.json",
            status_validacao="importado",
            total_linhas=1,
        )
        source = old.get_model("etl", "ExecucaoETL").objects.create(
            arquivo_id=document.pk,
            usuario_id=user.pk,
            tipo="importacao",
            status="concluido",
            total_linhas=1,
        )
        old.get_model("etl", "RegistroBruto").objects.create(
            execucao_id=source.pk,
            numero_linha=1,
            dados_originais={"bairro_informado": " V. Pires "},
        )
        old.get_model("etl", "EventoAuditoria").objects.create(
            arquivo_id=document.pk,
            execucao_id=source.pk,
            operacao="importacao_confirmada",
            origem="usuario",
            resultado="sucesso",
            usuario_iniciador_id=user.pk,
            metadados={"canal": "web", "total_linhas": 1},
        )
        model_names = ("ArquivoImportado", "ExecucaoETL", "RegistroBruto", "EventoAuditoria")
        snapshots = {
            name: list(old.get_model("etl", name).objects.order_by("pk").values())
            for name in model_names
        }
        executor = MigrationExecutor(connection)
        executor.migrate(current)
        new = executor.loader.project_state(current).apps
        for name, rows in snapshots.items():
            assert list(new.get_model("etl", name).objects.order_by("pk").values(*rows[0])) == rows
        event = new.get_model("etl", "EventoAuditoria").objects.get()
        assert event.evento_origem_id is None
        assert event.usuario_iniciador_id == user.pk
        assert event.usuario_decisor_id is None
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
