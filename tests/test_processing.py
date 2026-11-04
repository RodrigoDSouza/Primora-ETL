"""Persistence, immutable inputs, and isolated snapshots for the treatment stage."""

import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

import pytest
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, IntegrityError, close_old_connections, transaction

from apps.etl.models import (
    AlteracaoAuditada,
    ClienteTratado,
    EventoAuditoria,
    ExecucaoETL,
    RegistroBruto,
    ResultadoValidacao,
)
from apps.etl.services.imports import confirm_import, receive_upload
from apps.etl.services.normalization import RULE_VERSION
from apps.etl.services.processing import process_import
from apps.etl.services.readers import ImportValidationError

pytestmark = pytest.mark.django_db


@pytest.fixture
def treatment_row(sample_row):
    return {
        **sample_row,
        "razao_social": "  Empresa   Sintética  ",
        "cnpj": "12.ABC.345/01DE-35",
        "telefone": "+55 (11) 91234-5678",
        "email": "Contato@EXAMPLE.COM",
        "bairro_informado": "  guara ii  ",
        "cep": "71.926-750",
        "cidade": "brasilia",
        "uf": " df ",
        "data_cadastro": "02/03/2026",
        "vendedor_responsavel": "  Pessoa   Nova  ",
    }


@pytest.fixture
def imported_factory(user, upload_file, treatment_row):
    def build(*, rows=None, owner=None, extension="json"):
        owner = owner or user
        rows = [copy.deepcopy(treatment_row)] if rows is None else rows
        document = upload_file(extension, rows=rows)
        arquivo = receive_upload(user=owner, uploaded_file=document)
        source = confirm_import(arquivo_id=arquivo.pk, user=owner)
        assert source.status == "concluido"
        return arquivo, source

    return build


def test_treatment_persists_typed_results_and_preserves_every_original(
    imported_factory, treatment_row, user
):
    rows = [
        {**treatment_row, "origem_extra": {"codigo": "0002", "ativo": False}},
        {
            **treatment_row,
            "id_cliente": "00018",
            "cnpj": "12ABC34501DE36",
            "cep": "00000-000",
            "data_cadastro": "31/02/2026",
            "email": "email invalido",
            "origem_extra": None,
        },
        {
            **treatment_row,
            "id_cliente": "00019",
            "cnpj": None,
            "cep": None,
            "origem_extra": None,
        },
    ]
    arquivo, source = imported_factory(rows=rows)
    raw_before = list(
        source.registros.order_by("numero_linha").values(
            "id", "execucao_id", "numero_linha", "dados_originais", "status_leitura"
        )
    )
    with arquivo.arquivo.open("rb") as original:
        original_bytes = original.read()
    original_hash = arquivo.sha256

    execution = process_import(arquivo_id=arquivo.pk, user=user)

    assert execution.tipo == "tratamento"
    assert execution.execucao_origem == source
    assert execution.usuario == user
    assert execution.status == "concluido_com_alertas"
    assert execution.versao_regras == RULE_VERSION
    assert execution.total_linhas == 3
    assert execution.finalizado_em >= execution.iniciado_em
    clients = list(execution.clientes_tratados.order_by("registro_bruto__numero_linha"))
    assert len(clients) == 3
    assert clients[0].id_cliente == "00017"
    assert clients[0].razao_social == "Empresa Sintética"
    assert clients[0].cnpj == "12ABC34501DE35"
    assert clients[0].status_cnpj == "valido"
    assert clients[0].bairro_padronizado == "Guará II"
    assert clients[0].bairro_agrupamento == "Guará"
    assert clients[0].cep == "71926750"
    assert clients[0].uf == "DF"
    assert clients[0].cidade == "Brasília"
    assert clients[0].data_cadastro == date(2026, 3, 2)
    assert clients[0].vendedor_responsavel == "Pessoa Nova"
    assert clients[1].cnpj == "12ABC34501DE36"
    assert clients[1].status_cnpj == "verificador_invalido"
    assert clients[1].status_cep == "valor_zerado"
    assert clients[1].data_cadastro is None
    assert clients[2].cnpj is None
    assert clients[2].status_cnpj == "ausente"
    assert all(client.processado_em is not None for client in clients)
    assert all(client.registro_bruto.execucao_id == source.pk for client in clients)

    assert (
        list(
            source.registros.order_by("numero_linha").values(
                "id", "execucao_id", "numero_linha", "dados_originais", "status_leitura"
            )
        )
        == raw_before
    )
    assert [row["dados_originais"] for row in raw_before] == rows
    assert RegistroBruto.objects.count() == 3
    assert not execution.registros.exists()
    source.refresh_from_db()
    arquivo.refresh_from_db()
    assert source.tipo == "importacao"
    assert source.status == "concluido"
    assert arquivo.status_validacao == "importado"
    assert arquivo.sha256 == original_hash
    with arquivo.arquivo.open("rb") as original:
        assert original.read() == original_bytes


def test_audit_records_exact_original_values_and_rule_versions(imported_factory, user):
    arquivo, source = imported_factory()
    execution = process_import(arquivo_id=arquivo.pk, user=user)
    client = execution.clientes_tratados.get()
    changes = AlteracaoAuditada.objects.filter(execucao=execution)
    reason = changes.get(campo="razao_social")
    assert reason.valor_original == "  Empresa   Sintética  "
    assert reason.valor_tratado == "Empresa Sintética"
    assert reason.cliente == client
    assert reason.registro_bruto == source.registros.get()
    assert reason.codigo_regra
    assert reason.versao_regra == execution.versao_regras
    assert reason.criado_em is not None
    cnpj = changes.get(campo="cnpj")
    assert cnpj.valor_original == "12.ABC.345/01DE-35"
    assert cnpj.valor_tratado == "12ABC34501DE35"
    parsed_date = changes.get(campo="data_cadastro")
    assert parsed_date.valor_original == "02/03/2026"
    assert parsed_date.valor_tratado == "2026-03-02"
    assert changes.exclude(versao_regra=execution.versao_regras).count() == 0
    assert all(change.valor_original != change.valor_tratado for change in changes)


def test_quality_metrics_count_only_the_selected_execution(imported_factory, treatment_row, user):
    arquivo, _ = imported_factory(
        rows=[
            treatment_row,
            {
                **treatment_row,
                "id_cliente": "00018",
                "cnpj": "12ABC34501DE36",
                "cep": "00000-000",
                "data_cadastro": "31/02/2026",
            },
            {**treatment_row, "id_cliente": "00019", "cnpj": None, "cep": None},
        ]
    )
    first = process_import(arquivo_id=arquivo.pk, user=user)
    expected = {
        "recebidos": 3,
        "tratados": 3,
        "cnpj_validos": 1,
        "cnpj_invalidos": 1,
        "cnpj_ausentes": 1,
        "ceps_com_problemas": 2,
        "datas_inconsistentes": 1,
    }
    assert {key: first.metricas[key] for key in expected} == expected
    assert first.metricas["registros_com_alertas"] >= 2
    assert first.metricas["campos_normalizados"] > 0
    first_metrics = copy.deepcopy(first.metricas)

    other, _ = imported_factory(rows=[{**treatment_row, "id_cliente": "OUTRO"}])
    unrelated = process_import(arquivo_id=other.pk, user=user)
    second = process_import(
        arquivo_id=arquivo.pk, user=user, reprocess=True, expected_execution_id=first.pk
    )
    assert second.pk != first.pk
    assert second.metricas == first_metrics
    assert unrelated.metricas["recebidos"] == unrelated.metricas["tratados"] == 1
    first.refresh_from_db()
    assert first.metricas == first_metrics


def test_same_request_is_idempotent_and_explicit_reprocess_creates_snapshot(imported_factory, user):
    arquivo, source = imported_factory()
    first = process_import(arquivo_id=arquivo.pk, user=user)
    original_changes = list(first.clientes_tratados.get().alteracoes.values())
    assert process_import(arquivo_id=arquivo.pk, user=user).pk == first.pk
    assert ExecucaoETL.objects.filter(tipo="tratamento").count() == 1
    second = process_import(
        arquivo_id=arquivo.pk, user=user, reprocess=True, expected_execution_id=first.pk
    )
    repeated = process_import(
        arquivo_id=arquivo.pk, user=user, reprocess=True, expected_execution_id=first.pk
    )
    assert second.pk != first.pk
    assert repeated.pk == second.pk
    assert ExecucaoETL.objects.filter(tipo="tratamento").count() == 2
    assert ClienteTratado.objects.count() == 2
    assert RegistroBruto.objects.count() == 1
    assert second.execucao_origem == first.execucao_origem == source
    assert list(first.clientes_tratados.get().alteracoes.values()) == original_changes
    assert process_import(arquivo_id=arquivo.pk, user=user).pk == second.pk


@pytest.mark.parametrize("failing_model", [ClienteTratado, AlteracaoAuditada, ResultadoValidacao])
def test_partial_persistence_failure_rolls_back_clients_audits_and_alerts(
    imported_factory, treatment_row, user, failing_model, monkeypatch
):
    arquivo, source = imported_factory(rows=[{**treatment_row, "cnpj": "12ABC34501DE36"}])
    original_bulk_create = failing_model.objects.bulk_create
    inserted = []

    def insert_part_then_fail(objects, **kwargs):
        objects = list(objects)
        assert objects, "The injected failure must follow a real insertion."
        inserted.extend(original_bulk_create(objects[:1], **kwargs))
        raise DatabaseError("segredo-tecnico-C:/private/clientes.csv")

    with monkeypatch.context() as patch:
        patch.setattr(failing_model.objects, "bulk_create", insert_part_then_fail)
        failed = process_import(arquivo_id=arquivo.pk, user=user)

    assert len(inserted) == 1
    assert failed.status == "falhou"
    assert failed.finalizado_em is not None
    assert failed.erro_resumido
    assert "segredo-tecnico" not in failed.erro_resumido
    assert not ClienteTratado.objects.filter(execucao=failed).exists()
    assert not AlteracaoAuditada.objects.filter(execucao=failed).exists()
    assert not ResultadoValidacao.objects.filter(execucao=failed).exists()
    assert source.registros.count() == 1
    retry = process_import(arquivo_id=arquivo.pk, user=user)
    assert retry.pk != failed.pk
    assert retry.status in {"concluido", "concluido_com_alertas"}
    assert retry.clientes_tratados.count() == 1
    assert process_import(arquivo_id=arquivo.pk, user=user).pk == retry.pk


def test_treatment_requires_a_confirmed_import(user, upload_file):
    arquivo = receive_upload(user=user, uploaded_file=upload_file())
    with pytest.raises(ImportValidationError):
        process_import(arquivo_id=arquivo.pk, user=user)
    assert not ExecucaoETL.objects.filter(tipo="tratamento").exists()
    assert not ClienteTratado.objects.exists()


def test_processing_service_checks_owner(imported_factory, other_user):
    arquivo, _ = imported_factory()
    with pytest.raises(PermissionDenied):
        process_import(arquivo_id=arquivo.pk, user=other_user)
    assert not ExecucaoETL.objects.filter(tipo="tratamento").exists()


def test_import_confirmation_remains_idempotent_after_treatment(imported_factory, user):
    arquivo, source = imported_factory()
    process_import(arquivo_id=arquivo.pk, user=user)
    assert confirm_import(arquivo_id=arquivo.pk, user=user).pk == source.pk
    assert ExecucaoETL.objects.filter(tipo="importacao").count() == 1
    assert RegistroBruto.objects.count() == 1


def test_database_prevents_duplicate_treated_row_in_the_same_execution(imported_factory, user):
    arquivo, _ = imported_factory()
    execution = process_import(arquivo_id=arquivo.pk, user=user)
    client = execution.clientes_tratados.get()
    with pytest.raises(IntegrityError), transaction.atomic():
        ClienteTratado.objects.create(execucao=execution, registro_bruto=client.registro_bruto)
    assert execution.clientes_tratados.count() == 1


def test_duplicate_identifiers_and_email_do_not_discard_rows_or_leak_across_imports(
    imported_factory, treatment_row, user
):
    arquivo, _ = imported_factory(rows=[treatment_row, {**treatment_row, "id_cliente": " 00017 "}])
    execution = process_import(arquivo_id=arquivo.pk, user=user)
    assert execution.clientes_tratados.count() == 2
    clients = list(execution.clientes_tratados.all())
    assert all(client.id_cliente == "00017" for client in clients)
    assert all(client.validacoes.filter(campo="id_cliente").exists() for client in clients)
    assert all(client.validacoes.filter(campo="email").exists() for client in clients)
    other, _ = imported_factory(rows=[treatment_row])
    separate = process_import(arquivo_id=other.pk, user=user)
    separate_client = separate.clientes_tratados.get()
    assert not separate_client.validacoes.filter(campo="id_cliente").exists()
    assert not separate_client.validacoes.filter(campo="email").exists()


def test_processing_never_queries_dns_or_external_services(imported_factory, user, monkeypatch):
    import socket

    import dns.resolver

    arquivo, _ = imported_factory()

    def reject_network(*args, **kwargs):
        raise AssertionError("O tratamento local não deve consultar rede ou DNS.")

    monkeypatch.setattr(socket, "create_connection", reject_network)
    monkeypatch.setattr(dns.resolver, "resolve", reject_network)
    monkeypatch.setattr(dns.resolver.Resolver, "resolve", reject_network)
    execution = process_import(arquivo_id=arquivo.pk, user=user)
    assert execution.status in {"concluido", "concluido_com_alertas"}
    assert execution.clientes_tratados.count() == 1


def test_failed_reprocessing_keeps_previous_snapshot_and_audit(imported_factory, user, monkeypatch):
    arquivo, source = imported_factory()
    first = process_import(arquivo_id=arquivo.pk, user=user)
    previous_clients = list(first.clientes_tratados.values())
    previous_changes = list(AlteracaoAuditada.objects.filter(execucao=first).values())
    previous_validations = list(ResultadoValidacao.objects.filter(execucao=first).values())

    def fail_audit(*args, **kwargs):
        raise DatabaseError("technical fault during the new snapshot")

    monkeypatch.setattr(AlteracaoAuditada.objects, "bulk_create", fail_audit)
    failed = process_import(
        arquivo_id=arquivo.pk, user=user, reprocess=True, expected_execution_id=first.pk
    )
    assert failed.status == "falhou"
    assert not failed.clientes_tratados.exists()
    first.refresh_from_db()
    assert first.status in {"concluido", "concluido_com_alertas"}
    assert list(first.clientes_tratados.values()) == previous_clients
    assert list(AlteracaoAuditada.objects.filter(execucao=first).values()) == previous_changes
    assert list(ResultadoValidacao.objects.filter(execucao=first).values()) == previous_validations
    assert source.registros.count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("reprocess", [False, True])
def test_concurrent_duplicate_requests_create_only_one_snapshot(imported_factory, user, reprocess):
    arquivo, _ = imported_factory()
    first = process_import(arquivo_id=arquivo.pk, user=user) if reprocess else None
    barrier = Barrier(2)

    def process_in_separate_connection():
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            execution = process_import(
                arquivo_id=arquivo.pk,
                user=user,
                reprocess=reprocess,
                expected_execution_id=first.pk if first else None,
            )
            return execution.pk
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(process_in_separate_connection) for _ in range(2)]
        ids = [future.result(timeout=15) for future in futures]
    assert ids[0] == ids[1]
    assert ExecucaoETL.objects.filter(tipo="tratamento").count() == (2 if reprocess else 1)
    assert ClienteTratado.objects.filter(execucao_id=ids[0]).count() == 1
    events = EventoAuditoria.objects.filter(execucao_id=ids[0])
    assert events.filter(operacao="tratamento_iniciado").count() == 1
    assert events.filter(operacao="tratamento_concluido").count() == 1
    assert events.filter(operacao="reprocessamento_solicitado").count() == int(reprocess)
    assert events.count() == (3 if reprocess else 2)
