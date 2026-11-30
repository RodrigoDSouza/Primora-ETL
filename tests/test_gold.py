"""Gold lógica com PostgreSQL, revisão real e fontes postais simuladas."""

import copy
import json
import socket
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import close_old_connections, connection
from django.test.utils import CaptureQueriesContext

from apps.etl.models import (
    AlteracaoAuditada,
    ArquivoImportado,
    AvaliacaoRegistro,
    ClienteTratado,
    ConsultaCEP,
    DecisaoRevisao,
    EventoAuditoria,
    ExecucaoETL,
    PendenciaRevisao,
    RegistroBruto,
    ResultadoValidacao,
)
from apps.etl.services import gold
from apps.etl.services.direct_corrections import registrar_correcao_direta
from apps.etl.services.direct_validation import revalidar_lote_correcao_direta
from apps.etl.services.gold import project_gold
from apps.etl.services.imports import confirm_import, receive_upload
from apps.etl.services.processing import process_import
from apps.etl.services.review import decide_pending, propose_correction

from . import test_review as fixtures

enabled_cep = fixtures.enabled_cep
postal_row = fixtures.postal_row
postal_import = fixtures.postal_import
no_real_postal_queries = fixtures.no_real_postal_queries
pending_factory = fixtures.pending_factory

pytestmark = pytest.mark.django_db


@pytest.fixture
def gold_row(sample_row):
    # Replica os dados-base postais sem depender de uma fixture declarada
    # em outro módulo de testes (pytest não compartilha fixtures por import).
    return {
        **sample_row,
        "cnpj": "12ABC34501DE35",
        "telefone": "+55 (11) 91234-5678",
        "email": "contato@example.com",
        "bairro_informado": "Sé",
        "cep": "01001-000",
    }


@pytest.fixture
def gold_factory(user, upload_file, gold_row, settings):
    def build(*, rows=None, owner=None, external=False, lookup=None):
        actor = owner or user
        document = receive_upload(
            user=actor,
            uploaded_file=upload_file("json", rows=rows if rows is not None else [gold_row]),
        )
        confirm_import(arquivo_id=document.pk, user=actor)
        kwargs = {}
        if external:
            settings.ETL_CEP_ENABLED = True
            kwargs = {
                "consult_cep": True,
                "cep_lookup_factory": lookup or fixtures.postal.mock_lookup_factory(),
            }
        execution = process_import(arquivo_id=document.pk, user=actor, **kwargs)
        assert execution.status in gold.review.COMPLETE
        return execution

    return build


def run(execution, user, **kwargs):
    return project_gold(execucao_id=execution.pk, user=user, **kwargs)


def decide(pending, user, result="aprovada"):
    return decide_pending(
        pendencia_id=pending.pk,
        user=user,
        resultado=result,
        justificativa="Conferido no cadastro sintético.",
    )


def propose(execution, user, code, field, value):
    validation = execution.validacoes.get(codigo_regra=code)
    return propose_correction(
        validacao_id=validation.pk, user=user, valores_propostos={field: value}
    )


def codes(record):
    return {item["codigo"] for item in record["motivos_nao_elegibilidade"]}


def history():
    return {
        model.__name__: list(model.objects.order_by("pk").values())
        for model in (
            ArquivoImportado,
            ExecucaoETL,
            RegistroBruto,
            ClienteTratado,
            ConsultaCEP,
            ResultadoValidacao,
            AlteracaoAuditada,
            EventoAuditoria,
            PendenciaRevisao,
            DecisaoRevisao,
        )
    }


def test_clean_execution_without_decisions_is_eligible_json_safe_and_deterministic(
    gold_factory, user
):
    execution = gold_factory()
    first = run(execution, user)
    assert first == run(execution, user)
    assert first == run(execution, user, referencia=copy.deepcopy(first["referencia"]))
    assert json.loads(json.dumps(first, ensure_ascii=False, allow_nan=False)) == first
    record = first["registros"][0]
    assert record["elegivel"]
    assert record["valores_snapshot"] == record["valores_efetivos"]
    assert record["status_cnpj"] == "valido"
    assert record["status_cep"] == "formato_valido_nao_consultado"
    assert record["motivos_nao_elegibilidade"] == []
    assert first["indicadores"]["total_registros"] == first["indicadores"]["elegiveis"] == 1
    assert first["indicadores"]["nao_elegiveis"] == 0
    assert first["indicadores"]["decisoes_consideradas"] == 0
    assert first["versao_politica"] == gold.POLICY_VERSION
    assert len(first["sha256_projecao"]) == 64
    assert record["execucao_id"] == str(execution.pk)
    assert record["registro_bruto_id"] == execution.clientes_tratados.get().registro_bruto_id


def test_open_postal_pending_blocks_without_excluding_record(pending_factory, user):
    pending = pending_factory()
    result = run(pending.execucao, user)
    record = result["registros"][0]
    assert not record["elegivel"]
    assert {"GOLD_PENDENCIA_ABERTA", "BAIRRO_API_DIVERGENTE"} <= codes(record)
    assert result["indicadores"]["total_registros"] == 1
    assert result["indicadores"]["pendencias_abertas"] == 1


def test_postal_approval_resolves_divergence_without_snapshot_updates(pending_factory, user):
    pending = pending_factory()
    decision = decide(pending, user)
    before = history()
    result = run(pending.execucao, user)
    record = result["registros"][0]
    assert record["elegivel"]
    assert record["valores_snapshot"]["bairro_informado"] == "Bairro informado"
    assert record["valores_efetivos"]["bairro_informado"] == "Sé"
    assert record["valores_efetivos"]["bairro_agrupamento"] == "Sé"
    assert record["decisoes_aplicadas"] == [str(decision.pk)]
    assert result["indicadores"]["decisoes_aprovadas_aplicadas"] == 1
    assert result["indicadores"]["pendencias_abertas"] == 0
    assert history() == before


def test_rejection_closes_pending_but_keeps_postal_conflict_blocking(pending_factory, user):
    pending = pending_factory()
    decision = decide(pending, user, "rejeitada")
    result = run(pending.execucao, user)
    record = result["registros"][0]
    assert not record["elegivel"]
    assert "BAIRRO_API_DIVERGENTE" in codes(record)
    assert "GOLD_PENDENCIA_ABERTA" not in codes(record)
    assert record["valores_efetivos"] == record["valores_snapshot"]
    assert record["decisoes_rejeitadas"] == [str(decision.pk)]
    assert result["indicadores"]["decisoes_rejeitadas"] == 1


def test_manual_approval_recalculates_technical_eligibility(gold_factory, gold_row, user):
    execution = gold_factory(rows=[{**gold_row, "cnpj": None}])
    assert "CNPJ_AUSENTE" in codes(run(execution, user)["registros"][0])
    pending = propose(execution, user, "CNPJ_AUSENTE", "cnpj", "12.ABC.345/01DE-35")
    decide(pending, user)
    record = run(execution, user)["registros"][0]
    assert record["elegivel"]
    assert record["status_cnpj"] == "valido"
    assert record["valores_efetivos"]["cnpj"] == "12ABC34501DE35"
    assert execution.clientes_tratados.get().cnpj is None
    assert execution.validacoes.filter(codigo_regra="CNPJ_AUSENTE").exists()


def test_rejected_manual_correction_does_not_resolve_missing_value(gold_factory, gold_row, user):
    execution = gold_factory(rows=[{**gold_row, "cnpj": None}])
    pending = propose(execution, user, "CNPJ_AUSENTE", "cnpj", "12ABC34501DE35")
    decide(pending, user, "rejeitada")
    record = run(execution, user)["registros"][0]
    assert not record["elegivel"] and "CNPJ_AUSENTE" in codes(record)



def test_invalid_cnpj_check_digit_is_non_blocking_but_remains_visible_in_gold(
    gold_factory, gold_row, user
):
    execution = gold_factory(rows=[{**gold_row, "cnpj": "11444777000162"}])
    record = run(execution, user)["registros"][0]
    assert record["elegivel"]
    assert record["status_cnpj"] == "verificador_invalido"
    assert record["valores_efetivos"]["cnpj"] == "11444777000162"
    assert any(
        item["codigo"] == "CNPJ_VERIFICADOR_INVALIDO"
        and item["severidade"] == "alerta"
        and not item["bloqueante"]
        for item in record["ocorrencias"]
    )
    assert record["motivos_nao_elegibilidade"] == []


def test_approval_does_not_waive_another_fields_mathematical_error(pending_factory, user):
    pending = pending_factory(cnpj="11111111111111")
    decide(pending, user)
    record = run(pending.execucao, user)["registros"][0]
    assert not record["elegivel"]
    assert "CNPJ_SEQUENCIA_REPETIDA" in codes(record)
    assert record["status_cnpj"] == "verificador_invalido"
    assert record["valores_efetivos"]["bairro_informado"] == "Sé"


@pytest.mark.parametrize(
    "field,value,expected",
    [
        ("email", {"incompativel": True}, "TIPO_INVALIDO"),
        ("cnpj", "X" * 30, "CNPJ_EXCEDE_LIMITE"),
    ],
)
def test_errors_with_null_typed_value_remain_blocking(
    gold_factory, gold_row, user, field, value, expected
):
    execution = gold_factory(rows=[{**gold_row, field: value}])
    assert getattr(execution.clientes_tratados.get(), field) is None
    record = run(execution, user)["registros"][0]
    assert expected in codes(record)
    expected_origin = "local_reavaliado" if field == "cnpj" else "historico_preservado"
    assert any(
        item["codigo"] == expected and item["origem"] == expected_origin
        for item in record["motivos_nao_elegibilidade"]
    )


def test_geographic_approval_rechecks_city_uf_and_postal_reference(pending_factory, user):
    pending = pending_factory(uf="RJ", cidade="Rio de Janeiro", bairro_informado="Sé")
    decide(pending, user)
    record = run(pending.execucao, user)["registros"][0]
    assert record["elegivel"]
    assert record["valores_efetivos"]["uf"] == "SP"
    assert record["valores_efetivos"]["cidade"] == "São Paulo"
    assert record["status_cep"] == "confirmado_api"
    assert pending.execucao.clientes_tratados.get().uf == "RJ"


def test_approved_geography_can_reveal_another_unresolved_postal_conflict(pending_factory, user):
    pending = pending_factory(uf="RJ", cidade="Rio de Janeiro")
    decide(pending, user)
    record = run(pending.execucao, user)["registros"][0]
    assert not record["elegivel"]
    assert "BAIRRO_API_DIVERGENTE" in codes(record)
    assert "CEP_CONFLITO_GEOGRAFICO" not in codes(record)


def test_df_city_approval_updates_neighborhood_and_grouping(gold_factory, gold_row, user):
    factory = fixtures.postal.mock_lookup_factory(
        primary=lambda cep, **_: fixtures.postal.found(
            "viacep", cep, uf="DF", cidade="Brasília", bairro="Guará II"
        )
    )
    execution = gold_factory(
        rows=[{**gold_row, "uf": "DF", "cidade": "Taguatinga", "bairro_informado": "guara ii"}],
        external=True,
        lookup=factory,
    )
    decide(execution.pendencias_revisao.get(), user)
    record = run(execution, user)["registros"][0]
    assert record["elegivel"]
    assert record["valores_efetivos"]["bairro_informado"] == "Guará II"
    assert record["valores_efetivos"]["bairro_agrupamento"] == "Guará"
    assert record["valores_snapshot"]["bairro_informado"] == "guara ii"


def test_gold_does_not_apply_new_automatic_fill_during_revalidation(gold_factory, gold_row, user):
    execution = gold_factory(
        rows=[{**gold_row, "cidade": None, "bairro_informado": None}], external=True
    )
    pending = propose(execution, user, "CIDADE_AUSENTE", "cidade", "São Paulo")
    decide(pending, user)
    record = run(execution, user)["registros"][0]
    assert record["valores_efetivos"]["bairro_informado"] is None
    assert not record["elegivel"]
    assert {"BAIRRO_AUSENTE", "GOLD_PREENCHIMENTO_NAO_APLICADO"} <= codes(record)


@pytest.mark.parametrize(
    "duplicate_field,eligible,code",
    [("id_cliente", False, "ID_DUPLICADO"), ("email", True, "EMAIL_DUPLICADO")],
)
def test_batch_duplicates_do_not_remove_lines_and_follow_explicit_policy(
    gold_factory, gold_row, user, duplicate_field, eligible, code
):
    second = {**gold_row, "id_cliente": "outro-id", "email": "outro@example.com"}
    second[duplicate_field] = gold_row[duplicate_field]
    result = run(gold_factory(rows=[gold_row, second]), user)
    assert len(result["registros"]) == 2
    assert all(record["elegivel"] == eligible for record in result["registros"])
    assert all(
        any(item["codigo"] == code for item in record["ocorrencias"])
        for record in result["registros"]
    )
    assert result["indicadores"]["registros_com_alertas"] == 2
    if not eligible:
        assert result["indicadores"]["registros_bloqueados_por_codigo"][code] == 2


def test_duplicates_are_recomputed_after_manual_approval(gold_factory, gold_row, user):
    execution = gold_factory(rows=[gold_row, {**gold_row, "id_cliente": None}])
    decide(propose(execution, user, "ID_AUSENTE", "id_cliente", gold_row["id_cliente"]), user)
    result = run(execution, user)
    assert all("ID_DUPLICADO" in codes(record) for record in result["registros"])
    assert result["indicadores"]["nao_elegiveis"] == 2


@pytest.mark.parametrize(
    "postal_result,blocking", [("indisponivel", False), ("nao_encontrado", True)]
)
def test_postal_unavailability_and_absence_have_different_policies(
    gold_factory, user, postal_result, blocking
):
    lookup = fixtures.postal.mock_lookup_factory(
        primary=lambda cep, **_: fixtures.postal.Attempt(
            "viacep", postal_result, fixtures.postal.QUERIED_AT
        ),
        secondary=lambda cep, **_: fixtures.postal.Attempt(
            "brasilapi", "indisponivel", fixtures.postal.QUERIED_AT
        ),
    )
    record = run(gold_factory(external=True, lookup=lookup), user)["registros"][0]
    assert record["elegivel"] != blocking
    assert any(
        item["codigo"] == "CEP_CONSULTA_EXTERNA" and item["bloqueante"] == blocking
        for item in record["ocorrencias"]
    )


@pytest.mark.parametrize("severity,blocked", [("erro", True), ("alerta", True), ("info", False)])
def test_unknown_historical_rules_are_not_implicitly_resolved(
    gold_factory, user, severity, blocked
):
    execution = gold_factory()
    ResultadoValidacao.objects.create(
        execucao=execution,
        cliente=execution.clientes_tratados.get(),
        campo="email",
        codigo_regra="REGRA_FUTURA",
        resultado="REGRA_FUTURA",
        severidade=severity,
        mensagem="Exige política própria.",
    )
    record = run(execution, user)["registros"][0]
    assert record["elegivel"] != blocked
    assert any(item["codigo"] == "REGRA_FUTURA" for item in record["ocorrencias"])


@pytest.mark.parametrize(
    "corruption", ["values", "before", "event", "actor", "version", "validation", "justification"]
)
def test_only_valid_approved_decisions_are_applied(
    gold_factory, gold_row, user, other_user, corruption
):
    execution = gold_factory(rows=[{**gold_row, "cnpj": None}])
    decision = decide(propose(execution, user, "CNPJ_AUSENTE", "cnpj", "12ABC34501DE35"), user)
    query = DecisaoRevisao.objects.filter(pk=decision.pk)
    if corruption == "values":
        query.update(valores_aprovados={"cnpj": "11111111111111"})
    elif corruption == "before":
        query.update(valores_anteriores={"cnpj": "outro"})
    elif corruption == "event":
        EventoAuditoria.objects.filter(pk=decision.evento_id).update(operacao="correcao_rejeitada")
    elif corruption == "actor":
        query.update(usuario=other_user)
    elif corruption == "version":
        query.update(versao_regras="9.9")
    elif corruption == "validation":
        query.update(validacao_aprovacao={})
    else:
        query.update(justificativa="   ")
    result = run(execution, user)
    record = result["registros"][0]
    assert record["valores_efetivos"]["cnpj"] is None
    assert not record["elegivel"]
    assert "GOLD_DECISAO_INAPLICAVEL" in codes(record)
    assert result["indicadores"]["decisoes_inaplicaveis"] == 1
    assert record["decisoes_aplicadas"] == []


def test_reference_reproduces_open_cut_after_approval(pending_factory, user):
    pending = pending_factory()
    old = run(pending.execucao, user)
    decide(pending, user)
    new = run(pending.execucao, user)
    assert new["registros"][0]["elegivel"]
    assert old["sha256_projecao"] != new["sha256_projecao"]
    assert run(pending.execucao, user, referencia=old["referencia"]) == old
    assert run(pending.execucao, user, referencia=new["referencia"]) == new


def test_reference_excludes_later_proposals_and_decisions(gold_factory, gold_row, user):
    execution = gold_factory(rows=[{**gold_row, "cnpj": None}])
    old = run(execution, user)
    pending = propose(execution, user, "CNPJ_AUSENTE", "cnpj", "12ABC34501DE35")
    open_cut = run(execution, user)
    decide(pending, user)
    assert run(execution, user, referencia=old["referencia"]) == old
    assert run(execution, user, referencia=open_cut["referencia"]) == open_cut
    assert run(execution, user)["registros"][0]["elegivel"]


@pytest.mark.parametrize(
    "part",
    [
        "base",
        "revisions",
        "policy",
        "foreign",
        "duplicates",
        "decision_without_pending",
        "shape",
        "dependencies",
    ],
)
def test_invalid_reference_is_refused(pending_factory, user, part):
    pending = pending_factory()
    decide(pending, user)
    reference = run(pending.execucao, user)["referencia"]
    if part == "base":
        reference["sha256_base"] = "0" * 64
    elif part == "revisions":
        reference["sha256_revisoes"] = "0" * 64
    elif part == "policy":
        reference["versao_politica"] = "gold.99"
    elif part == "foreign":
        reference["decisoes_ids"] = [str(uuid.uuid4())]
    elif part == "duplicates":
        reference["pendencias_ids"] *= 2
    elif part == "decision_without_pending":
        reference["pendencias_ids"] = []
    elif part == "dependencies":
        reference["dependencias"]["phonenumbers"] = "0"
    else:
        reference["extra"] = "não aceito"
    with pytest.raises(ValidationError):
        run(pending.execucao, user, referencia=reference)


def test_reference_detects_changed_historical_evidence(gold_factory, user):
    execution = gold_factory()
    reference = run(execution, user)["referencia"]
    RegistroBruto.objects.filter(execucao_id=execution.execucao_origem_id).update(
        dados_originais={"alterado_fora_do_servico": True}
    )
    with pytest.raises(ValidationError):
        run(execution, user, referencia=reference)


@pytest.mark.parametrize("actor", ["none", "anonymous", "inactive", "unsaved"])
def test_gold_requires_active_authenticated_persisted_user(
    gold_factory, user, django_user_model, actor
):
    execution = gold_factory()
    if actor == "none":
        user = None
    elif actor == "anonymous":
        user = AnonymousUser()
    elif actor == "inactive":
        user.is_active = False
    else:
        user = django_user_model(username="nao-persistido")
    with pytest.raises(PermissionDenied):
        run(execution, user)


def test_gold_is_scoped_to_owner_and_never_mixes_executions(gold_factory, user, other_user):
    first = gold_factory()
    second = gold_factory()
    foreign = gold_factory(owner=other_user)
    other_user.is_superuser = True
    other_user.save()
    with pytest.raises(ExecucaoETL.DoesNotExist):
        run(first, other_user)
    with pytest.raises(ExecucaoETL.DoesNotExist):
        run(foreign, user)
    for execution in (first, second):
        result = run(execution, user)
        assert len(result["registros"]) == 1 and result["registros"][0]["elegivel"]
        assert result["registros"][0]["execucao_id"] == str(execution.pk)


def test_reprocessing_does_not_apply_old_snapshot_decisions(pending_factory, user):
    pending = pending_factory()
    decide(pending, user)
    old = run(pending.execucao, user)
    execution = process_import(
        arquivo_id=pending.execucao.arquivo_id,
        user=user,
        reprocess=True,
        expected_execution_id=pending.execucao_id,
        consult_cep=True,
        cep_lookup_factory=fixtures.postal.mock_lookup_factory(),
    )
    new = run(execution, user)
    assert not new["registros"][0]["elegivel"]
    assert new["registros"][0]["valores_efetivos"]["bairro_informado"] == "Bairro informado"
    assert new["referencia"]["decisoes_ids"] == []
    with pytest.raises(ValidationError):
        run(execution, user, referencia=old["referencia"])
    assert run(pending.execucao, user, referencia=old["referencia"]) == old


@pytest.mark.parametrize("state", ["executando", "falhou"])
def test_nonterminal_snapshots_are_refused(gold_factory, user, state):
    execution = gold_factory()
    ExecucaoETL.objects.filter(pk=execution.pk).update(status=state)
    with pytest.raises(ValidationError):
        run(execution, user)


def test_source_and_unsupported_versions_are_refused(gold_factory, user):
    execution = gold_factory()
    with pytest.raises(ValidationError):
        project_gold(execucao_id=execution.execucao_origem_id, user=user)
    with pytest.raises(ValidationError):
        run(execution, user, versao_politica="gold.99")
    ExecucaoETL.objects.filter(pk=execution.pk).update(versao_regras="historica-desconhecida")
    with pytest.raises(ValidationError):
        run(execution, user)


def test_incomplete_snapshot_is_refused_instead_of_dropping_rows(gold_factory, user):
    execution = gold_factory()
    ExecucaoETL.objects.filter(pk=execution.pk).update(total_linhas=2)
    with pytest.raises(ValidationError, match="nenhuma linha foi omitida"):
        run(execution, user)


def test_cross_owner_relationship_corruption_fails_closed(pending_factory, user, other_user):
    pending = pending_factory()
    foreign = pending_factory()
    foreign.execucao.arquivo.usuario = other_user
    foreign.execucao.arquivo.save(update_fields=["usuario"])
    PendenciaRevisao.objects.filter(pk=pending.pk).update(cliente_id=foreign.cliente_id)
    with pytest.raises(ValidationError):
        run(pending.execucao, user)


def test_metrics_account_for_every_record(gold_factory, gold_row, user):
    execution = gold_factory(
        rows=[
            gold_row,
            {**gold_row, "id_cliente": "2", "cnpj": "11111111111111"},
            {**gold_row, "id_cliente": "3", "data_cadastro": None},
        ]
    )
    result = run(execution, user)
    indicators = result["indicadores"]
    assert (
        indicators["total_registros"] == indicators["elegiveis"] + indicators["nao_elegiveis"] == 3
    )
    assert indicators["elegiveis"] == 1 and indicators["nao_elegiveis"] == 2
    assert indicators["registros_com_erros"] == 1
    assert indicators["registros_com_alertas"] == 3  # e-mail duplicado em todo o lote
    assert indicators["registros_bloqueados_por_codigo"] == {
        "CNPJ_SEQUENCIA_REPETIDA": 1,
        "DATA_AUSENTE": 1,
    }
    assert [record["numero_linha"] for record in result["registros"]] == [1, 2, 3]


def test_gold_is_read_only_and_offline(pending_factory, user, monkeypatch):
    pending = pending_factory()
    decide(pending, user)
    before = history()
    with pending.execucao.arquivo.arquivo.open("rb") as source:
        original_bytes = source.read()

    def no_network(*args, **kwargs):
        pytest.fail("Gold attempted network access")

    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    with CaptureQueriesContext(connection) as queries:
        result = run(pending.execucao, user)
    assert not any(
        query["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
        for query in queries
    )
    assert history() == before
    with pending.execucao.arquivo.arquivo.open("rb") as source:
        assert source.read() == original_bytes
    assert run(pending.execucao, user, referencia=result["referencia"]) == result


def test_missing_postal_evidence_cannot_be_silently_downgraded_to_offline(gold_factory, user):
    execution = gold_factory(external=True)
    ClienteTratado.objects.filter(execucao=execution).update(consulta_cep=None)
    record = run(execution, user)["registros"][0]
    assert not record["elegivel"]
    assert "GOLD_EVIDENCIA_POSTAL_AUSENTE" in codes(record)


@pytest.mark.parametrize("corruption", ["severity", "details"])
def test_malformed_validation_contract_fails_closed(gold_factory, user, corruption):
    execution = gold_factory()
    ResultadoValidacao.objects.create(
        execucao=execution,
        cliente=execution.clientes_tratados.get(),
        campo="email",
        codigo_regra="REGRA_INCOMPATIVEL",
        resultado="REGRA_INCOMPATIVEL",
        severidade="outra" if corruption == "severity" else "alerta",
        detalhes=[] if corruption == "details" else {},
        mensagem="Contrato inválido.",
    )
    with pytest.raises(ValidationError):
        run(execution, user)


def test_multiple_independent_decisions_preserve_order_and_replay(gold_factory, gold_row, user):
    execution = gold_factory(rows=[{**gold_row, "cnpj": None, "data_cadastro": None}])
    first = decide(propose(execution, user, "CNPJ_AUSENTE", "cnpj", "12ABC34501DE35"), user)
    second = decide(propose(execution, user, "DATA_AUSENTE", "data_cadastro", "01/02/2026"), user)
    result = run(execution, user)
    assert result["registros"][0]["elegivel"]
    assert result["registros"][0]["decisoes_aplicadas"] == [str(first.pk), str(second.pk)]
    assert result["indicadores"]["decisoes_aprovadas_aplicadas"] == 2
    assert run(execution, user, referencia=result["referencia"]) == result


@pytest.mark.parametrize("corruption", ["version", "attempts"])
def test_approval_requires_compatible_postal_evidence(pending_factory, user, corruption):
    pending = pending_factory()
    decide(pending, user)
    changes = {"versao_regra": "desconhecida"} if corruption == "version" else {"tentativas": []}
    ConsultaCEP.objects.filter(pk=pending.consulta_cep_id).update(**changes)
    record = run(pending.execucao, user)["registros"][0]
    assert not record["elegivel"]
    assert record["valores_efetivos"]["bairro_informado"] == "Bairro informado"
    assert {"GOLD_DECISAO_INAPLICAVEL", "GOLD_EVIDENCIA_POSTAL_INVALIDA"} <= codes(record)




def correct_and_validate(execution, client, user, values):
    revision = registrar_correcao_direta(
        cliente_id=client.pk, user=user, valores=values
    )
    result = revalidar_lote_correcao_direta(
        execucao_id=execution.pk, user=user, revisao_id=revision.pk
    )
    return revision, result


def test_gold_consolidates_historical_overlong_cnpj_structure_issue(gold_factory, gold_row, user):
    execution = gold_factory(rows=[{**gold_row, "cnpj": "12345678901234567890"}])
    client = execution.clientes_tratados.get()
    ResultadoValidacao.objects.create(
        execucao=execution,
        cliente=client,
        campo="cnpj",
        codigo_regra="CNPJ_ESTRUTURA_INVALIDA",
        resultado="invalido",
        severidade=ResultadoValidacao.Severidade.ERRO,
        mensagem="Diagnóstico estrutural histórico redundante.",
    )

    record = run(execution, user)["registros"][0]
    cnpj_issues = [item for item in record["ocorrencias"] if item["campo"] == "cnpj"]

    assert len(cnpj_issues) == 1
    assert cnpj_issues[0]["codigo"] == "CNPJ_EXCEDE_LIMITE"
    assert cnpj_issues[0]["bloqueante"] is True
    assert record["status_cnpj"] == "estrutura_invalida"
    assert record["valores_efetivos"]["cnpj"] is None


def test_gold_uses_revalidated_direct_values_without_mutating_etl_snapshot(
    gold_factory, user
):
    execution = gold_factory()
    client = execution.clientes_tratados.get()
    snapshot_email = client.email
    revision, validation = correct_and_validate(
        execution, client, user, {"email": "revisado@example.com"}
    )

    projection = run(execution, user)
    record = projection["registros"][0]

    client.refresh_from_db()
    assessment = AvaliacaoRegistro.objects.get(
        lote_id=validation["lote_id"], cliente=client
    )
    assert assessment.revisao_id == revision.pk
    assert record["valores_snapshot"]["email"] == snapshot_email
    assert record["valores_efetivos"]["email"] == "revisado@example.com"
    assert record["revisao_direta_id"] == str(revision.pk)
    assert record["avaliacao_direta_id"] == str(assessment.pk)
    assert client.email == snapshot_email
    assert projection["referencia"]["versao_politica"] == "gold.2"


def test_gold_refuses_direct_correction_without_matching_assessment(gold_factory, user):
    execution = gold_factory()
    client = execution.clientes_tratados.get()
    registrar_correcao_direta(
        cliente_id=client.pk, user=user, valores={"email": "novo@example.com"}
    )

    with pytest.raises(ValidationError, match="sem avaliação correspondente"):
        run(execution, user)


def test_gold_refuses_assessment_for_older_direct_revision(gold_factory, user):
    execution = gold_factory()
    client = execution.clientes_tratados.get()
    first, _ = correct_and_validate(
        execution, client, user, {"email": "primeiro@example.com"}
    )
    registrar_correcao_direta(
        cliente_id=client.pk, user=user, valores={"email": "segundo@example.com"}
    )

    with pytest.raises(ValidationError, match="sem avaliação correspondente"):
        run(execution, user)


def test_gold_reference_replays_previous_direct_assessment(
    gold_factory, user
):
    execution = gold_factory()
    client = execution.clientes_tratados.get()
    correct_and_validate(execution, client, user, {"email": "primeiro@example.com"})
    first = run(execution, user)
    correct_and_validate(execution, client, user, {"email": "segundo@example.com"})

    replay = run(execution, user, referencia=first["referencia"])
    current = run(execution, user)
    assert replay == first
    assert current["registros"][0]["valores_efetivos"]["email"] == "segundo@example.com"


def test_direct_correction_overrides_legacy_decision_only_for_changed_fields(
    gold_factory, gold_row, user
):
    execution = gold_factory(rows=[{**gold_row, "cnpj": None}])
    pending = propose(execution, user, "CNPJ_AUSENTE", "cnpj", "12ABC34501DE35")
    decision = decide(pending, user)
    client = execution.clientes_tratados.get()
    correct_and_validate(execution, client, user, {"razao_social": "Razão revisada"})

    record = run(execution, user)["registros"][0]
    assert record["valores_efetivos"]["razao_social"] == "Razão revisada"
    assert record["valores_efetivos"]["cnpj"] == "12ABC34501DE35"
    assert record["decisoes_aplicadas"] == [str(decision.pk)]


@pytest.mark.django_db(transaction=True)
def test_capture_is_stable_if_decision_commits_before_calculation(
    pending_factory, user, monkeypatch
):
    pending = pending_factory()
    captured, decided = Event(), Event()
    capture = gold._capture

    def pause_capture(*args, **kwargs):
        result = capture(*args, **kwargs)
        captured.set()
        assert decided.wait(timeout=10)
        return result

    monkeypatch.setattr(gold, "_capture", pause_capture)

    def worker():
        close_old_connections()
        try:
            return run(pending.execucao, user)
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(worker)
        assert captured.wait(timeout=10)
        decide(pending, user)
        decided.set()
        result = future.result(timeout=15)
    assert not result["registros"][0]["elegivel"]
    assert result["referencia"]["decisoes_ids"] == []
    assert run(pending.execucao, user, referencia=result["referencia"]) == result
