"""Postal enrichment snapshots with synthetic data and fully simulated providers."""

import copy
import io
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, IntegrityError, transaction
from django.urls import reverse

from apps.etl.models import (
    AlteracaoAuditada,
    ClienteTratado,
    ConsultaCEP,
    ExecucaoETL,
    ResultadoValidacao,
)
from apps.etl.services import processing
from apps.etl.services.cep import Address, Attempt, CepLookup
from apps.etl.services.cep.clients import BrasilAPIClient, ViaCEPClient
from apps.etl.services.cep_enrichment import RULE_VERSION
from apps.etl.services.imports import confirm_import, receive_upload
from apps.etl.services.processing import process_import
from apps.etl.services.readers import ImportValidationError

pytestmark = pytest.mark.django_db
QUERIED_AT = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.value = 0

    def monotonic(self):
        return self.value

    def sleep(self, duration):
        self.value += duration


def found(source, cep, *, bairro="Sé", cidade="São Paulo", uf="SP", street="Praça da Sé"):
    return Attempt(source, "encontrado", QUERIED_AT, Address(cep, uf, cidade, bairro, street))


def mock_lookup_factory(*, primary=None, secondary=None):
    """Create fresh per-execution caches while retaining provider call history."""
    viacep = Mock()
    viacep.query.side_effect = primary or (lambda cep, **_: found("viacep", cep))
    brasilapi = Mock()
    brasilapi.query.side_effect = secondary or (lambda cep, **_: found("brasilapi", cep))
    created = []

    def factory(policy):
        clock = Clock()
        lookup = CepLookup(
            policy,
            viacep=viacep,
            brasilapi=brasilapi,
            monotonic=clock.monotonic,
            sleep=clock.sleep,
        )
        created.append(lookup)
        return lookup

    factory.viacep = viacep
    factory.brasilapi = brasilapi
    factory.created = created
    return factory


@pytest.fixture(autouse=True)
def no_real_postal_queries(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("An automated test attempted a real postal provider query.")

    monkeypatch.setattr(ViaCEPClient, "query", fail)
    monkeypatch.setattr(BrasilAPIClient, "query", fail)


@pytest.fixture
def enabled_cep(settings):
    settings.ETL_CEP_ENABLED = True
    return settings


@pytest.fixture
def postal_row(sample_row):
    return {
        **sample_row,
        "cnpj": "12ABC34501DE35",
        "telefone": "+55 (11) 91234-5678",
        "email": "contato@example.com",
        "bairro_informado": None,
        "cep": "01001-000",
    }


@pytest.fixture
def postal_import(user, upload_file, postal_row):
    def build(rows=None):
        rows = [copy.deepcopy(postal_row)] if rows is None else rows
        arquivo = receive_upload(user=user, uploaded_file=upload_file("json", rows=rows))
        source = confirm_import(arquivo_id=arquivo.pk, user=user)
        assert source.status == "concluido"
        return arquivo, source

    return build


def run_external(arquivo, user, factory, **kwargs):
    return process_import(
        arquivo_id=arquivo.pk,
        user=user,
        consult_cep=True,
        cep_lookup_factory=factory,
        **kwargs,
    )


def test_specific_address_enriches_with_evidence_and_preserves_original(
    enabled_cep,
    postal_import,
    postal_row,
    user,
):
    original = {**postal_row, "origem_extra": {"identificador": "00008", "ativo": False}}
    arquivo, source = postal_import([original])
    raw_before = list(source.registros.values())
    with arquivo.arquivo.open("rb") as stream:
        original_bytes = stream.read()
    original_hash = arquivo.sha256
    factory = mock_lookup_factory()

    execution = run_external(arquivo, user, factory)

    assert execution.status == "concluido"
    assert execution.versao_regras == RULE_VERSION
    assert execution.execucao_origem == source
    client = execution.clientes_tratados.get()
    assert client.cep == "01001000"
    assert client.status_cep == "confirmado_api"
    assert client.status_qualidade == "valido"
    assert client.bairro_informado == client.bairro_agrupamento == "Sé"
    assert client.uf == "SP"
    assert client.cidade == "São Paulo"
    consultation = execution.consultas_cep.get()
    assert client.consulta_cep == consultation
    assert consultation.cep == "01001000"
    assert consultation.resultado == "confirmado_api"
    assert consultation.consultado_em == QUERIED_AT
    assert consultation.versao_regra == RULE_VERSION
    assert consultation.endereco["bairro"] == "Sé"
    assert consultation.tentativas[0]["source"] == "viacep"
    assert consultation.tentativas[0]["queried_at"] == QUERIED_AT.isoformat()
    assert set(consultation.endereco) == {"cep", "uf", "cidade", "bairro", "logradouro"}
    factory.viacep.query.assert_called_once_with("01001000", timeout=3)
    factory.brasilapi.query.assert_not_called()
    audit = client.alteracoes.get(codigo_regra="BAIRRO_PREENCHIDO_API")
    assert audit.valor_original is None
    assert audit.valor_tratado == "Sé"
    assert audit.versao_regra == RULE_VERSION
    assert audit.registro_bruto == client.registro_bruto
    assert audit.execucao == execution
    decision = client.validacoes.get(codigo_regra="BAIRRO_PREENCHIDO_API")
    assert decision.detalhes["decisao"] == "preenchido_por_api"
    assert decision.detalhes["valor_proposto"] == decision.detalhes["valor_aplicado"] == "Sé"
    assert decision.detalhes["fontes"] == ["viacep"]
    assert decision.detalhes["horarios"] == [QUERIED_AT.isoformat()]
    assert not client.validacoes.filter(codigo_regra="BAIRRO_AUSENTE").exists()
    assert execution.metricas["ceps_com_problemas"] == 0
    assert execution.metricas["cep"]["requisicoes"] == 1
    assert execution.metricas["cep"]["bairros_preenchidos"] == 1
    assert execution.metricas["cep"]["configuracao"]["max_requests"] == 10
    assert list(source.registros.values()) == raw_before
    assert source.registros.get().dados_originais == original
    arquivo.refresh_from_db()
    assert arquivo.sha256 == original_hash
    with arquivo.arquivo.open("rb") as stream:
        assert stream.read() == original_bytes


def test_explicit_not_found_does_not_become_technical_failure(enabled_cep, postal_import, user):
    arquivo, _ = postal_import()
    factory = mock_lookup_factory(
        primary=lambda cep, **_: Attempt("viacep", "nao_encontrado", QUERIED_AT),
        secondary=lambda cep, **_: Attempt(
            "brasilapi",
            "indisponivel",
            QUERIED_AT,
            error="nao_encontrado_agregado",
            http_status=404,
        ),
    )
    execution = run_external(arquivo, user, factory)
    client = execution.clientes_tratados.get()
    assert execution.status == "concluido_com_alertas"
    assert client.status_cep == "nao_encontrado_api"
    assert client.bairro_informado is None
    assert len(execution.consultas_cep.get().tentativas) == 2


@pytest.mark.parametrize(
    ("cep", "status"),
    [
        (None, "ausente"),
        ("", "ausente"),
        ("00000-000", "valor_zerado"),
        ("0100A000", "formato_invalido"),
        ("0100100", "formato_invalido"),
    ],
)
def test_ineligible_cep_never_reaches_provider(
    enabled_cep,
    postal_import,
    postal_row,
    user,
    cep,
    status,
):
    arquivo, _ = postal_import([{**postal_row, "cep": cep}])
    factory = mock_lookup_factory()
    execution = run_external(arquivo, user, factory)
    assert execution.clientes_tratados.get().status_cep == status
    assert not execution.consultas_cep.exists()
    factory.viacep.query.assert_not_called()
    factory.brasilapi.query.assert_not_called()


def test_timeout_fallback_records_both_attempts(enabled_cep, postal_import, user):
    arquivo, _ = postal_import()
    factory = mock_lookup_factory(
        primary=lambda cep, **_: Attempt("viacep", "indisponivel", QUERIED_AT, error="timeout")
    )
    execution = run_external(arquivo, user, factory)
    client = execution.clientes_tratados.get()
    assert client.status_cep == "confirmado_api"
    assert client.bairro_informado == "Sé"
    attempts = execution.consultas_cep.get().tentativas
    assert [attempt["source"] for attempt in attempts] == ["viacep", "brasilapi"]
    assert attempts[0]["error"] == "timeout"
    assert attempts[1]["status"] == "encontrado"
    assert execution.metricas["cep"]["requisicoes"] == 2


def test_null_neighborhood_is_preserved_without_invention(enabled_cep, postal_import, user):
    arquivo, _ = postal_import()
    factory = mock_lookup_factory(
        primary=lambda cep, **_: found("viacep", cep, bairro=None),
        secondary=lambda cep, **_: found("brasilapi", cep, bairro=None),
    )
    execution = run_external(arquivo, user, factory)
    client = execution.clientes_tratados.get()
    assert client.status_cep == "confirmado_api"
    assert client.bairro_informado is client.bairro_agrupamento is None
    assert client.validacoes.filter(codigo_regra="BAIRRO_NAO_INFORMADO_API").exists()
    assert not client.alteracoes.filter(codigo_regra="BAIRRO_PREENCHIDO_API").exists()


def test_contradictory_sources_never_choose_or_apply_a_neighborhood(
    enabled_cep,
    postal_import,
    user,
):
    arquivo, _ = postal_import()
    factory = mock_lookup_factory(
        secondary=lambda cep, **_: found("brasilapi", cep, bairro="Liberdade")
    )
    execution = run_external(arquivo, user, factory, verify_sources=True)
    client = execution.clientes_tratados.get()
    assert execution.versao_regras == RULE_VERSION + "-2f"
    assert client.status_cep == "fontes_divergentes"
    assert client.bairro_informado is None
    consultation = execution.consultas_cep.get()
    assert consultation.resultado == "fontes_divergentes"
    assert consultation.endereco is None
    assert [item["address"]["bairro"] for item in consultation.tentativas] == ["Sé", "Liberdade"]
    assert not client.alteracoes.filter(codigo_regra="BAIRRO_PREENCHIDO_API").exists()


@pytest.mark.parametrize("changes", [{"uf": "RJ"}, {"cidade": "Campinas"}])
def test_geographic_conflict_preserves_all_existing_fields_and_saves_proposal(
    enabled_cep,
    postal_import,
    postal_row,
    user,
    changes,
):
    row = {**postal_row, "bairro_informado": "Bairro cadastrado", **changes}
    arquivo, _ = postal_import([row])
    execution = run_external(arquivo, user, mock_lookup_factory())
    client = execution.clientes_tratados.get()
    assert client.status_cep == "conflito_geografico"
    assert client.uf == row["uf"]
    assert client.cidade == row["cidade"]
    assert client.bairro_informado == row["bairro_informado"]
    conflict = client.validacoes.get(codigo_regra="CEP_CONFLITO_GEOGRAFICO")
    field = next(iter(changes))
    assert conflict.detalhes["decisao"] == "pendente_revisao"
    assert conflict.detalhes["propostas"][field]["valor_atual"] == changes[field]
    assert not client.alteracoes.filter(codigo_regra="BAIRRO_PREENCHIDO_API").exists()


@pytest.mark.parametrize("field", ["uf", "cidade"])
def test_missing_geographic_context_does_not_authorize_filling(
    enabled_cep,
    postal_import,
    postal_row,
    user,
    field,
):
    arquivo, _ = postal_import([{**postal_row, field: None}])
    execution = run_external(arquivo, user, mock_lookup_factory())
    client = execution.clientes_tratados.get()
    assert getattr(client, field) is None
    assert client.bairro_informado is None
    assert client.validacoes.filter(codigo_regra="BAIRRO_API_CONTEXTO_INCOMPLETO").exists()


def test_existing_neighborhood_only_receives_a_review_suggestion(
    enabled_cep,
    postal_import,
    postal_row,
    user,
):
    arquivo, _ = postal_import([{**postal_row, "bairro_informado": "  Liberdade  "}])
    execution = run_external(arquivo, user, mock_lookup_factory())
    client = execution.clientes_tratados.get()
    assert client.bairro_informado == "Liberdade"
    decision = client.validacoes.get(codigo_regra="BAIRRO_API_DIVERGENTE")
    assert decision.detalhes["decisao"] == "pendente_revisao"
    assert decision.detalhes["valor_atual"] == decision.detalhes["valor_aplicado"] == "Liberdade"
    assert decision.detalhes["valor_proposto"] == "Sé"
    assert not client.alteracoes.filter(codigo_regra="BAIRRO_PREENCHIDO_API").exists()


@pytest.mark.parametrize(
    ("registered", "parent", "canonical"),
    [
        ("guara i", "Guará", "Guará I"),
        ("guara ii", "Guará", "Guará II"),
        ("taguatinga norte", "Taguatinga", "Taguatinga Norte"),
        ("taguatinga sul", "Taguatinga", "Taguatinga Sul"),
        ("aguas claras norte", "Águas Claras", "Norte (Águas Claras)"),
        ("aguas claras sul", "Águas Claras", "Sul (Águas Claras)"),
    ],
)
def test_df_subdivisions_survive_a_broad_postal_response(
    enabled_cep,
    postal_import,
    postal_row,
    user,
    registered,
    parent,
    canonical,
):
    row = {
        **postal_row,
        "uf": "DF",
        "cidade": "Brasília",
        "cep": "71926750",
        "bairro_informado": registered,
    }
    arquivo, _ = postal_import([row])
    factory = mock_lookup_factory(
        primary=lambda cep, **_: found("viacep", cep, bairro=parent, uf="DF", cidade="Brasília"),
        secondary=lambda cep, **_: found(
            "brasilapi", cep, bairro=parent, uf="DF", cidade="Brasília"
        ),
    )
    execution = run_external(arquivo, user, factory)
    client = execution.clientes_tratados.get()
    assert client.bairro_informado == canonical
    assert client.bairro_agrupamento == parent
    assert client.validacoes.filter(codigo_regra="BAIRRO_API_PARCIAL", severidade="info").exists()
    assert not client.validacoes.filter(codigo_regra="BAIRRO_API_DIVERGENTE").exists()


@pytest.mark.parametrize("bairro", ["Centro", "Zona Rural"])
def test_generic_reference_cannot_fill_absent_neighborhood(
    enabled_cep,
    postal_import,
    user,
    bairro,
):
    arquivo, _ = postal_import()
    factory = mock_lookup_factory(
        primary=lambda cep, **_: found("viacep", cep, bairro=bairro),
        secondary=lambda cep, **_: found("brasilapi", cep, bairro=bairro),
    )
    execution = run_external(arquivo, user, factory)
    client = execution.clientes_tratados.get()
    assert client.bairro_informado is None
    assert client.validacoes.filter(codigo_regra="BAIRRO_API_SEM_EVIDENCIA_ESPECIFICA").exists()


def test_incompatible_original_type_remains_invalid_without_auto_filling(
    enabled_cep,
    postal_import,
    postal_row,
    user,
):
    original = {**postal_row, "bairro_informado": {"nome": "Sé"}}
    arquivo, source = postal_import([original])
    execution = run_external(arquivo, user, mock_lookup_factory())
    client = execution.clientes_tratados.get()
    assert client.bairro_informado is None
    assert client.status_qualidade == "invalido"
    assert client.validacoes.filter(campo="bairro_informado", codigo_regra="TIPO_INVALIDO").exists()
    assert source.registros.get().dados_originais == original


def test_repeated_cep_reuses_one_consultation_and_limits_include_skipped_rows(
    enabled_cep,
    postal_import,
    postal_row,
    user,
):
    enabled_cep.ETL_CEP_MAX_CEPS = 1
    enabled_cep.ETL_CEP_MAX_REQUESTS = 1
    rows = [
        {**postal_row, "id_cliente": "00001"},
        {**postal_row, "id_cliente": "00002", "cep": "01001000"},
        {**postal_row, "id_cliente": "00003", "cep": "01310930"},
    ]
    arquivo, _ = postal_import(rows)
    factory = mock_lookup_factory()
    execution = run_external(arquivo, user, factory)
    clients = list(execution.clientes_tratados.all())
    assert clients[0].consulta_cep_id == clients[1].consulta_cep_id
    assert clients[0].consulta_cep_id != clients[2].consulta_cep_id
    assert clients[2].status_cep == "limite_consulta"
    assert clients[2].bairro_informado is None
    assert clients[2].consulta_cep.tentativas == []
    assert execution.consultas_cep.count() == 2
    assert execution.metricas["cep"]["requisicoes"] == 1
    assert execution.metricas["cep"]["ceps_distintos"] == 2
    assert execution.metricas["cep"]["consultas_com_tentativas"] == 1
    factory.viacep.query.assert_called_once()
    factory.brasilapi.query.assert_not_called()


def test_local_snapshot_and_external_cache_remain_isolated_across_reprocessing(
    enabled_cep,
    postal_import,
    user,
):
    arquivo, source = postal_import()
    local = process_import(arquivo_id=arquivo.pk, user=user)
    old_metrics = copy.deepcopy(local.metricas)
    old_client = list(local.clientes_tratados.values())
    old_issues = list(local.validacoes.values())
    old_audits = list(local.alteracoes.values())
    factory = mock_lookup_factory()
    with pytest.raises(ImportValidationError, match="reprocessamento explícito"):
        run_external(arquivo, user, factory)
    assert not factory.created
    external = run_external(arquivo, user, factory, reprocess=True, expected_execution_id=local.pk)
    assert external.pk != local.pk
    assert external.execucao_origem == local.execucao_origem == source
    assert (
        process_import(
            arquivo_id=arquivo.pk,
            user=user,
            consult_cep=True,
            cep_lookup_factory=factory,
        ).pk
        == external.pk
    )
    assert len(factory.created) == 1
    assert (
        run_external(
            arquivo,
            user,
            factory,
            reprocess=True,
            expected_execution_id=local.pk,
        ).pk
        == external.pk
    )
    assert len(factory.created) == 1
    next_external = run_external(
        arquivo,
        user,
        factory,
        reprocess=True,
        expected_execution_id=external.pk,
    )
    assert next_external.pk != external.pk
    assert len(factory.created) == 2
    assert factory.viacep.query.call_count == 2
    assert ConsultaCEP.objects.count() == 2
    local.refresh_from_db()
    assert local.versao_regras == "2.0.1"
    assert local.metricas == old_metrics
    assert list(local.clientes_tratados.values()) == old_client
    assert list(local.validacoes.values()) == old_issues
    assert list(local.alteracoes.values()) == old_audits
    assert not local.consultas_cep.exists()
    assert source.registros.count() == 1


@pytest.mark.parametrize("enabled", [False, True])
def test_local_execution_stays_offline_even_with_global_permission(
    settings,
    postal_import,
    user,
    monkeypatch,
    enabled,
):
    settings.ETL_CEP_ENABLED = enabled
    arquivo, _ = postal_import()
    factory = Mock(side_effect=AssertionError("External lookup must not be constructed."))
    monkeypatch.setattr(processing, "CepLookup", factory)
    execution = process_import(arquivo_id=arquivo.pk, user=user)
    assert execution.versao_regras == "2.0.3"
    assert execution.clientes_tratados.get().status_cep == "formato_valido_nao_consultado"
    assert not execution.consultas_cep.exists()
    assert "cep" not in execution.metricas
    factory.assert_not_called()


def test_global_disable_refuses_opt_in_without_starting_execution(settings, postal_import, user):
    settings.ETL_CEP_ENABLED = False
    arquivo, _ = postal_import()
    factory = mock_lookup_factory()
    with pytest.raises(ImportValidationError, match="ETL_CEP_ENABLED"):
        run_external(arquivo, user, factory)
    assert not factory.created
    assert not ExecucaoETL.objects.filter(tipo="tratamento").exists()


@pytest.mark.parametrize("registered", [None, "Guará II"])
def test_df_locality_name_requires_contextual_review_without_inventing_a_municipal_conflict(
    enabled_cep,
    postal_import,
    postal_row,
    user,
    registered,
):
    row = {
        **postal_row,
        "uf": "DF",
        "cidade": "Guará",
        "cep": "71926750",
        "bairro_informado": registered,
    }
    arquivo, source = postal_import([row])
    factory = mock_lookup_factory(
        primary=lambda cep, **_: found(
            "viacep", cep, bairro="Guará II", cidade="Brasília", uf="DF"
        ),
    )
    execution = run_external(arquivo, user, factory)
    client = execution.clientes_tratados.get()
    assert client.status_cep == "confirmado_api"
    assert client.cidade == "Guará"
    assert client.bairro_informado == registered
    pending = client.validacoes.get(codigo_regra="CEP_LOCALIDADE_DF_PENDENTE")
    assert pending.campo == "cidade"
    assert pending.detalhes["decisao"] == "pendente_revisao"
    assert pending.detalhes["valor_atual"] == "Guará"
    assert pending.detalhes["valor_proposto"] == "Brasília"
    assert not client.validacoes.filter(codigo_regra="CEP_CONFLITO_GEOGRAFICO").exists()
    assert not client.alteracoes.filter(codigo_regra="BAIRRO_PREENCHIDO_API").exists()
    assert source.registros.get().dados_originais == row


@pytest.mark.parametrize(
    ("name", "value"),
    [("ETL_CEP_MAX_REQUESTS", 101), ("ETL_CEP_TIMEOUT", float("nan"))],
)
def test_invalid_external_configuration_is_rejected_before_creating_an_execution(
    enabled_cep,
    postal_import,
    user,
    name,
    value,
):
    setattr(enabled_cep, name, value)
    arquivo, _ = postal_import()
    factory = mock_lookup_factory()
    with pytest.raises(ImportValidationError, match="Configuração de consultas de CEP inválida"):
        run_external(arquivo, user, factory)
    assert not factory.created
    assert not ExecucaoETL.objects.filter(tipo="tratamento").exists()


def test_dependency_injection_and_verification_never_imply_opt_in(postal_import, user):
    arquivo, _ = postal_import()
    for options in ({"verify_sources": True}, {"cep_lookup_factory": mock_lookup_factory()}):
        with pytest.raises(ImportValidationError, match="explicitamente"):
            process_import(arquivo_id=arquivo.pk, user=user, **options)
    assert not ExecucaoETL.objects.filter(tipo="tratamento").exists()


def test_external_execution_checks_ownership_before_constructing_lookup(
    enabled_cep,
    postal_import,
    other_user,
):
    arquivo, _ = postal_import()
    factory = mock_lookup_factory()
    with pytest.raises(PermissionDenied):
        run_external(arquivo, other_user, factory)
    assert not factory.created
    assert not ExecucaoETL.objects.filter(tipo="tratamento").exists()


@pytest.mark.parametrize(
    "failing_model", [ConsultaCEP, ClienteTratado, AlteracaoAuditada, ResultadoValidacao]
)
def test_partial_external_persistence_failure_rolls_back_every_new_artifact(
    enabled_cep,
    postal_import,
    user,
    monkeypatch,
    failing_model,
    caplog,
    authenticated_client,
):
    arquivo, source = postal_import()
    previous = process_import(arquivo_id=arquivo.pk, user=user)
    previous_clients = list(previous.clientes_tratados.values())
    previous_audits = list(previous.alteracoes.values())
    original_bulk_create = failing_model.objects.bulk_create
    inserted = []

    def insert_then_fail(objects, **kwargs):
        objects = list(objects)
        assert objects
        inserted.extend(original_bulk_create(objects[:1], **kwargs))
        raise DatabaseError("segredo-tecnico-cep-C:/private/clientes.csv")

    with monkeypatch.context() as patch:
        patch.setattr(failing_model.objects, "bulk_create", insert_then_fail)
        failed = run_external(
            arquivo,
            user,
            mock_lookup_factory(),
            reprocess=True,
            expected_execution_id=previous.pk,
        )
    assert len(inserted) == 1
    assert failed.status == "falhou"
    assert failed.finalizado_em is not None
    assert failed.metricas["tratados"] == 0
    assert failed.metricas["cep"]["requisicoes"] == 1
    assert failed.metricas["cep"]["configuracao"]["enabled"] is True
    assert failed.metricas["cep"]["bairros_preenchidos"] == 0
    assert not failed.consultas_cep.exists()
    assert not failed.clientes_tratados.exists()
    assert not failed.alteracoes.exists()
    assert not failed.validacoes.exists()
    assert "segredo-tecnico" not in failed.erro_resumido
    assert "segredo-tecnico" not in caplog.text
    assert source.registros.count() == 1
    assert list(previous.clientes_tratados.values()) == previous_clients
    assert list(previous.alteracoes.values()) == previous_audits
    response = authenticated_client.get(
        reverse("etl:processing", args=[arquivo.pk]), {"execucao": str(failed.pk)}
    )
    assert response.status_code == 200
    html = response.content.decode()
    assert "Perfil com consulta postal habilitada" in html
    assert "Esta execução usa regras locais" not in html


def test_consultation_uniqueness_is_scoped_to_execution(enabled_cep, postal_import, user):
    arquivo, _ = postal_import()
    execution = run_external(arquivo, user, mock_lookup_factory())
    consultation = execution.consultas_cep.get()
    with pytest.raises(IntegrityError), transaction.atomic():
        ConsultaCEP.objects.create(
            execucao=execution,
            cep=consultation.cep,
            resultado=consultation.resultado,
            consultado_em=QUERIED_AT,
            versao_regra=RULE_VERSION,
        )
    assert execution.consultas_cep.count() == 1


def test_cli_exposes_explicit_flags_without_printing_personal_values(
    enabled_cep,
    postal_import,
    postal_row,
    monkeypatch,
):
    arquivo, _ = postal_import()
    factory = mock_lookup_factory()
    monkeypatch.setattr(processing, "CepLookup", factory)
    output = io.StringIO()
    call_command(
        "tratar_importacao", str(arquivo.pk), "--consultar-cep", "--verificar-fontes", stdout=output
    )
    execution = arquivo.execucoes.get(tipo="tratamento")
    assert execution.versao_regras == RULE_VERSION + "-2f"
    assert factory.viacep.query.call_count == factory.brasilapi.query.call_count == 1
    rendered = output.getvalue()
    assert "Regras: " + RULE_VERSION + "-2f" in rendered
    assert postal_row["email"] not in rendered
    assert postal_row["cnpj"] not in rendered
    assert postal_row["telefone"] not in rendered
    assert "01001000" not in rendered


def test_cli_refuses_verification_without_consultation(postal_import):
    arquivo, _ = postal_import()
    with pytest.raises(CommandError, match="explicitamente"):
        call_command(
            "tratar_importacao", str(arquivo.pk), "--verificar-fontes", stdout=io.StringIO()
        )
    assert not arquivo.execucoes.filter(tipo="tratamento").exists()


def test_external_history_and_untrusted_suggestion_are_escaped_in_owner_view(
    enabled_cep,
    postal_import,
    postal_row,
    user,
    authenticated_client,
):
    malicious = '<script>alert("postal")</script>'
    arquivo, _ = postal_import([{**postal_row, "bairro_informado": "Liberdade"}])
    factory = mock_lookup_factory(primary=lambda cep, **_: found("viacep", cep, bairro=malicious))
    execution = run_external(arquivo, user, factory)
    response = authenticated_client.get(reverse("etl:processing", args=[arquivo.pk]))
    assert response.status_code == 200
    assert response.context["execucao"] == execution
    assert malicious not in response.content.decode()
    assert response.context["page_obj"][0]["cliente"].bairro_informado == "Liberdade"
