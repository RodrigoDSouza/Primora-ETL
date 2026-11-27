"""Revisão com dados sintéticos, PostgreSQL e provedores postais simulados."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, close_old_connections, transaction

from apps.etl.models import (
    AlteracaoAuditada,
    ClienteTratado,
    ConsultaCEP,
    DecisaoRevisao,
    EventoAuditoria,
    ExecucaoETL,
    PendenciaRevisao,
    RegistroBruto,
    ResultadoValidacao,
)
from apps.etl.services import review
from apps.etl.services.processing import process_import
from apps.etl.services.review import ReviewConflict, decide_pending, propose_correction

from . import test_cep_processing as postal

enabled_cep = postal.enabled_cep
postal_row = postal.postal_row
postal_import = postal.postal_import
no_real_postal_queries = postal.no_real_postal_queries

pytestmark = pytest.mark.django_db


@pytest.fixture
def pending_factory(enabled_cep, postal_import, postal_row, user):
    def build(**overrides):
        document, _ = postal_import(
            [{**postal_row, "bairro_informado": "Bairro informado", **overrides}]
        )
        execution = process_import(
            arquivo_id=document.pk,
            user=user,
            consult_cep=True,
            cep_lookup_factory=postal.mock_lookup_factory(),
        )
        assert execution.status in review.COMPLETE
        return execution.pendencias_revisao.get()

    return build


def decide(pending, user, resultado="aprovada", justificativa="Conferido com o cadastro."):
    return decide_pending(
        pendencia_id=pending.pk, user=user, resultado=resultado, justificativa=justificativa
    )


def snapshot():
    return {
        model.__name__: list(model.objects.order_by("pk").values())
        for model in (
            RegistroBruto,
            ClienteTratado,
            ConsultaCEP,
            AlteracaoAuditada,
            ResultadoValidacao,
            ExecucaoETL,
        )
    }


def test_postal_pending_uses_real_evidence_and_is_not_a_decision(pending_factory, user):
    pending = pending_factory()
    assert pending.origem == "postal"
    assert pending.situacao == "aberta"
    assert pending.campos == ["bairro_informado"]
    assert pending.valores_propostos == {"bairro_informado": "Sé"}
    assert pending.valores_anteriores["bairro_informado"] == "Bairro informado"
    assert pending.validacao_origem.codigo_regra == "BAIRRO_API_DIVERGENTE"
    assert pending.consulta_cep == pending.cliente.consulta_cep
    assert pending.registro_bruto == pending.cliente.registro_bruto
    assert pending.proposta_por_id is None
    assert not DecisaoRevisao.objects.exists()
    # O replay do processamento não produz novas pendências/eventos.
    before = EventoAuditoria.objects.count()
    replay = process_import(arquivo_id=pending.execucao.arquivo_id, user=user, consult_cep=True)
    assert replay.pk == pending.execucao_id
    assert PendenciaRevisao.objects.count() == 1
    assert EventoAuditoria.objects.count() == before


@pytest.mark.parametrize(
    "overrides,fields",
    [
        ({"uf": "RJ", "cidade": "Rio de Janeiro"}, ["cidade", "uf"]),
        ({"uf": "RJ"}, ["uf"]),
    ],
)
def test_geographic_conflict_becomes_one_atomic_proposal(pending_factory, user, overrides, fields):
    pending = pending_factory(**overrides)
    assert pending.validacao_origem.codigo_regra == "CEP_CONFLITO_GEOGRAFICO"
    assert pending.campos == fields
    decision = decide(pending, user)
    assert decision.valores_aprovados["uf"] == "SP"
    if "cidade" in fields:
        assert decision.valores_aprovados["cidade"] == "São Paulo"
    pending.cliente.refresh_from_db()
    assert pending.cliente.uf == "RJ"
    assert pending.cliente.status_cep == "conflito_geografico"


def test_df_locality_proposal_is_preserved_without_overwriting_snapshot(
    enabled_cep, postal_import, postal_row, user
):
    document, _ = postal_import(
        [{**postal_row, "uf": "DF", "cidade": "Taguatinga", "bairro_informado": "Taguatinga Sul"}]
    )
    execution = process_import(
        arquivo_id=document.pk,
        user=user,
        consult_cep=True,
        cep_lookup_factory=postal.mock_lookup_factory(
            primary=lambda cep, **_: postal.found(
                "viacep", cep, uf="DF", cidade="Brasília", bairro="Taguatinga Sul"
            )
        ),
    )
    pending = execution.pendencias_revisao.get()
    assert pending.campos == ["cidade"]
    before = snapshot()
    decision = decide(pending, user)
    assert decision.valores_aprovados["cidade"] == "Brasília"
    assert decision.valores_aprovados["bairro_agrupamento"] == "Taguatinga"
    assert snapshot() == before


@pytest.mark.parametrize(
    "row_change,primary,secondary",
    [
        ({"bairro_informado": None}, None, None),  # preenchimento automático
        ({"bairro_informado": "Sé"}, None, None),  # equivalente
        ({"cidade": None}, None, None),  # contexto incompleto
        ({"cep": "00000000"}, None, None),  # formato inválido
        (
            {},
            lambda cep, **_: postal.Attempt("viacep", "nao_encontrado", postal.QUERIED_AT),
            lambda cep, **_: postal.Attempt("brasilapi", "indisponivel", postal.QUERIED_AT),
        ),
        (
            {},
            lambda cep, **_: postal.found("viacep", cep, bairro="Sé"),
            lambda cep, **_: postal.found("brasilapi", cep, bairro="Outro bairro"),
        ),
    ],
)
def test_alerts_without_safe_contract_are_not_correction_proposals(
    enabled_cep, postal_import, postal_row, user, row_change, primary, secondary
):
    document, _ = postal_import(
        [{**postal_row, "bairro_informado": "Bairro informado", **row_change}]
    )
    execution = process_import(
        arquivo_id=document.pk,
        user=user,
        consult_cep=True,
        verify_sources=secondary is not None,
        cep_lookup_factory=postal.mock_lookup_factory(primary=primary, secondary=secondary),
    )
    assert execution.status in review.COMPLETE
    assert not execution.pendencias_revisao.exists()
    assert not DecisaoRevisao.objects.exists()


def test_approval_records_before_after_actor_and_event_without_snapshot_writes(
    pending_factory, user
):
    pending = pending_factory(cnpj="11111111111111")
    before = snapshot()
    original = pending.execucao.arquivo
    with original.arquivo.open("rb") as stream:
        original_bytes = stream.read()
    decision = decide(pending, user)
    assert decision.usuario == user
    assert decision.resultado == "aprovada"
    assert decision.justificativa == "Conferido com o cadastro."
    assert decision.decidido_em is not None
    assert decision.valores_anteriores == {
        "bairro_informado": "Bairro informado",
        "bairro_agrupamento": "Bairro informado",
    }
    assert decision.valores_aprovados == {"bairro_informado": "Sé", "bairro_agrupamento": "Sé"}
    assert decision.validacao_aprovacao["versao_regras"] == review.normalization.RULE_VERSION
    event = decision.evento
    assert event.operacao == "correcao_aprovada"
    assert event.usuario_iniciador == event.usuario_decisor == user
    assert event.origem == "usuario"
    assert event.entidade == "cliente_tratado"
    assert event.registro_id == str(pending.cliente_id)
    assert event.execucao_id == pending.execucao_id
    assert event.evento_origem.operacao == "tratamento_concluido"
    assert event.metadados == {"canal": "web"}
    pending.refresh_from_db()
    assert pending.situacao == "aprovada"
    assert snapshot() == before
    assert pending.cliente.status_cnpj == "verificador_invalido"
    assert pending.cliente.status_qualidade == "invalido"
    with original.arquivo.open("rb") as stream:
        assert stream.read() == original_bytes


def test_rejection_keeps_value_and_inconsistency(pending_factory, user):
    pending = pending_factory()
    before = snapshot()
    decision = decide(pending, user, "rejeitada", "O endereço foi confirmado pelo proprietário.")
    assert decision.valores_aprovados == {}
    assert decision.validacao_aprovacao == {}
    assert decision.valores_anteriores == {"bairro_informado": "Bairro informado"}
    assert decision.evento.operacao == "correcao_rejeitada"
    pending.refresh_from_db()
    assert pending.situacao == "rejeitada"
    assert snapshot() == before
    assert pending.validacao_origem.detalhes["decisao"] == "pendente_revisao"


@pytest.mark.parametrize("reason", [None, "", " \t\n", 17, "a" * 2001, "x\x00y", "\ud800"])
def test_justification_is_required_and_bounded(pending_factory, user, reason):
    pending = pending_factory()
    before = EventoAuditoria.objects.count()
    with pytest.raises(ValidationError):
        decide(pending, user, justificativa=reason)
    assert not DecisaoRevisao.objects.exists()
    pending.refresh_from_db()
    assert pending.situacao == "aberta"
    assert EventoAuditoria.objects.count() == before


@pytest.mark.parametrize("identity", ["anonymous", "none", "other", "staff", "inactive"])
def test_only_active_authenticated_owner_can_decide(pending_factory, user, other_user, identity):
    pending = pending_factory()
    actor = other_user
    if identity == "anonymous":
        actor = AnonymousUser()
    elif identity == "none":
        actor = None
    elif identity == "staff":
        other_user.is_staff = other_user.is_superuser = True
        other_user.save()
    elif identity == "inactive":
        user.is_active = False
        user.save()
        actor = user
    with pytest.raises(PermissionDenied):
        decide(pending, actor)
    assert not DecisaoRevisao.objects.exists()


@pytest.mark.parametrize("result", ["aprovada", "rejeitada"])
def test_identical_decision_replay_is_idempotent_and_conflict_is_rejected(
    pending_factory, user, result
):
    pending = pending_factory()
    first = decide(pending, user, result)
    event_count = EventoAuditoria.objects.count()
    assert decide(pending, user, result).pk == first.pk
    with pytest.raises(ReviewConflict):
        decide(pending, user, result, "Outra justificativa.")
    with pytest.raises(ReviewConflict):
        decide(pending, user, "rejeitada" if result == "aprovada" else "aprovada")
    assert DecisaoRevisao.objects.count() == 1
    assert EventoAuditoria.objects.count() == event_count


@pytest.mark.parametrize("failure", ["audit", "decision", "pending", "outer"])
def test_failure_rolls_back_event_decision_and_pending(pending_factory, user, monkeypatch, failure):
    pending = pending_factory()
    before = snapshot()
    event_count = EventoAuditoria.objects.count()

    def fail(*args, **kwargs):
        raise DatabaseError("synthetic")

    if failure == "audit":
        monkeypatch.setattr(review, "record_event", fail)
    elif failure == "decision":
        monkeypatch.setattr(DecisaoRevisao.objects, "create", fail)
    elif failure == "pending":
        monkeypatch.setattr(PendenciaRevisao, "save", fail)
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            decide(pending, user)
            if failure == "outer":
                raise DatabaseError("outer")
    pending.refresh_from_db()
    assert pending.situacao == "aberta"
    assert not DecisaoRevisao.objects.exists()
    assert EventoAuditoria.objects.count() == event_count
    assert snapshot() == before


def test_pending_creation_failure_rolls_back_treatment_results(
    enabled_cep, postal_import, postal_row, user, monkeypatch
):
    document, source = postal_import([{**postal_row, "bairro_informado": "Bairro informado"}])

    def fail(*args, **kwargs):
        raise DatabaseError("synthetic pending failure")

    monkeypatch.setattr(PendenciaRevisao.objects, "create", fail)
    execution = process_import(
        arquivo_id=document.pk,
        user=user,
        consult_cep=True,
        cep_lookup_factory=postal.mock_lookup_factory(),
    )
    assert execution.status == "falhou"
    assert not execution.clientes_tratados.exists()
    assert not execution.consultas_cep.exists()
    assert not execution.pendencias_revisao.exists()
    assert not execution.alteracoes.exists()
    assert not execution.validacoes.exists()
    assert source.registros.count() == 1
    assert execution.eventos_auditoria.filter(operacao="execucao_falhou").exists()


def test_reprocessing_does_not_reapply_prior_decision(pending_factory, user):
    pending = pending_factory()
    decision = decide(pending, user)
    before = snapshot()
    new = process_import(
        arquivo_id=pending.execucao.arquivo_id,
        user=user,
        reprocess=True,
        expected_execution_id=pending.execucao_id,
        consult_cep=True,
        cep_lookup_factory=postal.mock_lookup_factory(),
    )
    assert new.pk != pending.execucao_id
    next_pending = new.pendencias_revisao.get()
    assert next_pending.situacao == "aberta"
    assert next_pending.cliente.bairro_informado == "Bairro informado"
    assert not DecisaoRevisao.objects.filter(pendencia=next_pending).exists()
    assert DecisaoRevisao.objects.get().pk == decision.pk
    for model in (
        RegistroBruto,
        ClienteTratado,
        ConsultaCEP,
        AlteracaoAuditada,
        ResultadoValidacao,
        ExecucaoETL,
    ):
        original = before[model.__name__]
        assert (
            list(
                model.objects.filter(pk__in=[row["id"] for row in original]).order_by("pk").values()
            )
            == original
        )


def test_manual_missing_field_proposal_uses_local_rules_and_is_idempotent(
    enabled_cep, postal_import, user
):
    document, _ = postal_import()
    # A amostra padrão tem bairro ausente; sem perfil postal ele permanece ausente.
    execution = process_import(arquivo_id=document.pk, user=user)
    validation = execution.validacoes.get(codigo_regra="BAIRRO_AUSENTE")
    kwargs = dict(
        validacao_id=validation.pk,
        user=user,
        valores_propostos={"bairro_informado": "  Novo   Bairro  "},
    )
    pending = propose_correction(**kwargs)
    assert pending.proposta_por == user
    assert pending.origem == "usuario"
    assert propose_correction(**kwargs).pk == pending.pk
    with pytest.raises(ReviewConflict):
        propose_correction(
            **{**kwargs, "valores_propostos": {"bairro_informado": "Outra proposta"}}
        )
    before = snapshot()
    decision = decide(pending, user)
    assert decision.valores_aprovados == {
        "bairro_informado": "Novo Bairro",
        "bairro_agrupamento": "Novo Bairro",
    }
    assert snapshot() == before


@pytest.mark.parametrize(
    ("field", "invalid_value", "code", "correction"),
    [
        ("cnpj", "bad", "CNPJ_ESTRUTURA_INVALIDA", "12ABC34501DE35"),
        ("cnpj", "1234567890123456", "CNPJ_EXCEDE_LIMITE", "12ABC34501DE35"),
        ("cnpj", "11111111111111", "CNPJ_SEQUENCIA_REPETIDA", "12ABC34501DE35"),
        ("cnpj", "12ABC34501DE36", "CNPJ_VERIFICADOR_INVALIDO", "12ABC34501DE35"),
        ("telefone", "ramal 2", "TELEFONE_FORMATO_INVALIDO", "+5511987654321"),
        ("email", "sem-arroba", "EMAIL_SINTAXE_INVALIDA", "correto@example.org"),
        ("cep", "7192675", "CEP_FORMATO_INVALIDO", "01001000"),
        ("uf", "XX", "UF_INVALIDA", "SP"),
        ("data_cadastro", "31/02/2026", "DATA_INVALIDA", "2026-03-01"),
        ("data_cadastro", "02/03/04", "DATA_AMBIGUA", "2004-03-02"),
        (
            "data_cadastro",
            "2026/02/01",
            "DATA_FORMATO_NAO_SUPORTADO",
            "2026-02-01",
        ),
    ],
)
def test_allowlisted_existing_invalid_values_can_be_proposed_and_approved(
    enabled_cep, postal_import, postal_row, user, field, invalid_value, code, correction
):
    document, _ = postal_import([{**postal_row, field: invalid_value}])
    execution = process_import(arquivo_id=document.pk, user=user)
    validation = execution.validacoes.get(campo=field, codigo_regra=code)
    client = validation.cliente
    before_field = getattr(client, field)
    before_snapshot = snapshot()

    pending = propose_correction(
        validacao_id=validation.pk,
        user=user,
        valores_propostos={field: correction},
    )
    assert pending.valores_anteriores[field] == before_field
    assert pending.validacao_origem_id == validation.pk
    assert pending.proposta_por_id == user.pk
    decision = decide(pending, user)
    assert decision.valores_aprovados[field] is not None
    assert snapshot() == before_snapshot


def test_correction_allowlist_rejects_zero_cep_and_does_not_create_pending(
    enabled_cep, postal_import, postal_row, user
):
    document, _ = postal_import([{**postal_row, "cep": "00000000"}])
    execution = process_import(arquivo_id=document.pk, user=user)
    validation = execution.validacoes.get(campo="cep", codigo_regra="CEP_ZERADO")
    with pytest.raises(ValidationError):
        propose_correction(
            validacao_id=validation.pk,
            user=user,
            valores_propostos={"cep": "01001000"},
        )
    assert not PendenciaRevisao.objects.exists()


def test_second_validation_for_same_field_conflicts_with_existing_proposal(
    enabled_cep, postal_import, postal_row, user
):
    document, _ = postal_import([{**postal_row, "cnpj": "1234567890123456"}])
    execution = process_import(arquivo_id=document.pk, user=user)
    structure = execution.validacoes.get(campo="cnpj", codigo_regra="CNPJ_ESTRUTURA_INVALIDA")
    limit = execution.validacoes.get(campo="cnpj", codigo_regra="CNPJ_EXCEDE_LIMITE")
    propose_correction(
        validacao_id=structure.pk,
        user=user,
        valores_propostos={"cnpj": "12ABC34501DE35"},
    )
    with pytest.raises(ReviewConflict):
        propose_correction(
            validacao_id=limit.pk,
            user=user,
            valores_propostos={"cnpj": "12ABC34501DE35"},
        )
    assert PendenciaRevisao.objects.count() == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("cnpj", "11111111111111"),
        ("cep", "00000000"),
        ("data_cadastro", "31/02/2026"),
        ("uf", "XX"),
    ],
)
def test_manual_proposal_cannot_approve_invalid_values(
    enabled_cep, postal_import, postal_row, user, field, value
):
    document, _ = postal_import([{**postal_row, field: None}])
    execution = process_import(arquivo_id=document.pk, user=user)
    validation = execution.validacoes.get(campo=field, codigo_regra__endswith="_AUSENTE")
    with pytest.raises(ValidationError):
        propose_correction(validacao_id=validation.pk, user=user, valores_propostos={field: value})
    assert not PendenciaRevisao.objects.exists()


def test_manual_proposal_checks_actor_field_evidence_and_payload(
    enabled_cep, postal_import, user, other_user
):
    document, _ = postal_import()
    execution = process_import(arquivo_id=document.pk, user=user)
    validation = execution.validacoes.get(codigo_regra="BAIRRO_AUSENTE")
    for actor in (None, AnonymousUser(), other_user):
        with pytest.raises(PermissionDenied):
            propose_correction(
                validacao_id=validation.pk, user=actor, valores_propostos={"bairro_informado": "Sé"}
            )
    for payload in (
        {},
        [],
        {"status_qualidade": "valido"},
        {"cidade": "São Paulo"},
        {"bairro_informado": None},
        {"bairro_informado": " "},
        {"bairro_informado": "x\x00y"},
    ):
        with pytest.raises(ValidationError):
            propose_correction(validacao_id=validation.pk, user=user, valores_propostos=payload)
    assert not PendenciaRevisao.objects.exists()


def test_approval_revalidates_proposal_and_checks_execution_state(
    enabled_cep, postal_import, postal_row, user
):
    document, _ = postal_import([{**postal_row, "cnpj": None}])
    execution = process_import(arquivo_id=document.pk, user=user)
    validation = execution.validacoes.get(codigo_regra="CNPJ_AUSENTE")
    pending = propose_correction(
        validacao_id=validation.pk, user=user, valores_propostos={"cnpj": "12.ABC.345/01DE-35"}
    )
    # Simula corrupção fora do serviço, sem confiar cegamente no JSON persistido.
    PendenciaRevisao.objects.filter(pk=pending.pk).update(
        valores_propostos={"cnpj": "11111111111111"}
    )
    with pytest.raises(ValidationError):
        decide(pending, user)
    PendenciaRevisao.objects.filter(pk=pending.pk).update(
        valores_propostos={"cnpj": "12.ABC.345/01DE-35"}
    )
    ExecucaoETL.objects.filter(pk=execution.pk).update(status="falhou")
    with pytest.raises(ValidationError):
        decide(pending, user)
    assert not DecisaoRevisao.objects.exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("conflicting", [False, True])
def test_concurrent_decisions_are_serialized_by_postgresql(pending_factory, user, conflicting):
    pending = pending_factory()
    barrier = Barrier(2)

    def worker(result):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            try:
                decision = decide(pending, user, result)
                return str(decision.pk)
            except ReviewConflict:
                return "conflict"
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, ["aprovada", "rejeitada" if conflicting else "aprovada"]))
    assert DecisaoRevisao.objects.count() == 1
    assert (
        EventoAuditoria.objects.filter(
            operacao__in=["correcao_aprovada", "correcao_rejeitada"]
        ).count()
        == 1
    )
    if conflicting:
        assert results.count("conflict") == 1
    else:
        assert results[0] == results[1]


def test_database_prevents_two_decisions_for_one_pending(pending_factory, user):
    decision = decide(pending_factory(), user)
    with pytest.raises(IntegrityError), transaction.atomic():
        DecisaoRevisao.objects.create(
            pendencia=decision.pendencia,
            usuario=user,
            resultado="aprovada",
            justificativa="Duplicada",
            valores_anteriores={},
            evento=decision.evento,
            versao_regras=decision.versao_regras,
        )


def test_stale_geographic_proposal_cannot_overwrite_an_approved_context(
    enabled_cep, postal_import, postal_row, user
):
    document, _ = postal_import([{**postal_row, "uf": None, "bairro_informado": None}])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()
    uf_pending = propose_correction(
        validacao_id=client.validacoes.get(codigo_regra="UF_AUSENTE").pk,
        user=user,
        valores_propostos={"uf": "SP"},
    )
    neighborhood_pending = propose_correction(
        validacao_id=client.validacoes.get(codigo_regra="BAIRRO_AUSENTE").pk,
        user=user,
        valores_propostos={"bairro_informado": "Sé"},
    )
    decide(uf_pending, user)
    with pytest.raises(ReviewConflict):
        decide(neighborhood_pending, user)
    # Uma proposta obsoleta ainda pode ser rejeitada, sem aplicar seu valor.
    decision = decide(neighborhood_pending, user, "rejeitada")
    assert decision.valores_aprovados == {}
    client.refresh_from_db()
    assert client.uf is None and client.bairro_informado is None


def test_independent_missing_field_proposals_can_both_be_approved(
    enabled_cep, postal_import, postal_row, user
):
    document, _ = postal_import([{**postal_row, "cnpj": None, "data_cadastro": None}])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()
    cnpj = propose_correction(
        validacao_id=client.validacoes.get(codigo_regra="CNPJ_AUSENTE").pk,
        user=user,
        valores_propostos={"cnpj": "12.ABC.345/01DE-35"},
    )
    registration = propose_correction(
        validacao_id=client.validacoes.get(codigo_regra="DATA_AUSENTE").pk,
        user=user,
        valores_propostos={"data_cadastro": "01/02/2026"},
    )
    assert decide(cnpj, user).valores_aprovados == {"cnpj": "12ABC34501DE35"}
    assert decide(registration, user).valores_aprovados == {"data_cadastro": "2026-02-01"}
    client.refresh_from_db()
    assert client.cnpj is None and client.data_cadastro is None


@pytest.mark.parametrize(
    "corruption", ["proposal", "evidence", "consultation", "fields", "raw", "version", "state"]
)
def test_invalid_pending_or_evidence_cannot_be_decided(pending_factory, user, corruption):
    pending = pending_factory()
    if corruption == "proposal":
        PendenciaRevisao.objects.filter(pk=pending.pk).update(
            valores_propostos={"bairro_informado": "Sem evidência"}
        )
    elif corruption == "evidence":
        ResultadoValidacao.objects.filter(pk=pending.validacao_origem_id).update(detalhes={})
    elif corruption == "consultation":
        ConsultaCEP.objects.filter(pk=pending.consulta_cep_id).update(
            resultado="consulta_indisponivel"
        )
    elif corruption == "fields":
        PendenciaRevisao.objects.filter(pk=pending.pk).update(campos=["cnpj"])
    elif corruption == "raw":
        other = pending_factory()
        PendenciaRevisao.objects.filter(pk=pending.pk).update(
            registro_bruto_id=other.registro_bruto_id
        )
    elif corruption == "version":
        PendenciaRevisao.objects.filter(pk=pending.pk).update(versao_contrato="0.0")
    else:
        PendenciaRevisao.objects.filter(pk=pending.pk).update(situacao="rejeitada")
    with pytest.raises(ValidationError):
        decide(pending, user)
    assert not DecisaoRevisao.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_concurrent_manual_proposal_replay_creates_one_pending(enabled_cep, postal_import, user):
    document, _ = postal_import()
    execution = process_import(arquivo_id=document.pk, user=user)
    validation = execution.validacoes.get(codigo_regra="BAIRRO_AUSENTE")
    barrier = Barrier(2)

    def worker(_):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return propose_correction(
                validacao_id=validation.pk, user=user, valores_propostos={"bairro_informado": "Sé"}
            ).pk
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, range(2)))
    assert results[0] == results[1]
    assert PendenciaRevisao.objects.count() == 1
