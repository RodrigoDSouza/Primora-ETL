"""Domínio de correções diretas versionadas, sem alterar snapshots ETL."""

import pytest
from django.core.exceptions import PermissionDenied, ValidationError

from apps.etl.models import AvaliacaoRegistro, ClienteTratado, EventoAuditoria, RevisaoRegistro
from apps.etl.services.direct_corrections import registrar_correcao_direta
from apps.etl.services.direct_validation import revalidar_lote_correcao_direta
from apps.etl.services.imports import confirm_import, receive_upload
from apps.etl.services.processing import process_import

pytestmark = pytest.mark.django_db


@pytest.fixture
def treated_record(user, upload_file):
    arquivo = receive_upload(user=user, uploaded_file=upload_file("json"))
    confirm_import(arquivo_id=arquivo.pk, user=user)
    execution = process_import(arquivo_id=arquivo.pk, user=user)
    assert execution.status in {"concluido", "concluido_com_alertas"}
    return execution.clientes_tratados.get()


def test_direct_correction_creates_version_without_mutating_etl_snapshot(
    treated_record, user
):
    before = {
        "cliente": list(ClienteTratado.objects.filter(pk=treated_record.pk).values()),
        "bruto": treated_record.registro_bruto.dados_originais.copy(),
    }

    revision = registrar_correcao_direta(
        cliente_id=treated_record.pk,
        user=user,
        valores={"razao_social": "Empresa Corrigida Ltda."},
    )

    treated_record.refresh_from_db()
    assert revision.versao == 1
    assert revision.campos_alterados == ["razao_social"]
    assert revision.valores_anteriores["razao_social"] == treated_record.razao_social
    assert revision.valores_efetivos["razao_social"] == "Empresa Corrigida Ltda."
    assert revision.situacao == RevisaoRegistro.Situacao.AGUARDANDO_VALIDACAO
    assert list(ClienteTratado.objects.filter(pk=treated_record.pk).values()) == before["cliente"]
    assert treated_record.registro_bruto.dados_originais == before["bruto"]
    assert revision.evento.operacao == EventoAuditoria.Operacao.CORRECAO_MANUAL
    assert revision.evento.usuario_iniciador_id == user.pk


def test_direct_corrections_are_versioned_and_use_latest_effective_values(
    treated_record, user
):
    first = registrar_correcao_direta(
        cliente_id=treated_record.pk,
        user=user,
        valores={"razao_social": "Primeira razão"},
    )
    second = registrar_correcao_direta(
        cliente_id=treated_record.pk,
        user=user,
        valores={"razao_social": "Segunda razão", "cidade": "Brasília"},
    )

    assert (first.versao, second.versao) == (1, 2)
    assert second.valores_anteriores["razao_social"] == "Primeira razão"
    assert second.valores_efetivos["razao_social"] == "Segunda razão"
    assert second.valores_efetivos["cidade"] == "Brasília"
    assert RevisaoRegistro.objects.filter(cliente=treated_record).count() == 2


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"campo_inexistente": "valor"},
        {"bairro_agrupamento": "Não editável"},
        {"razao_social": 123},
        {"razao_social": None},
        {"razao_social": ""},
        {"razao_social": "   "},
        {"cnpj": None},
        {"cnpj": ""},
        {"cnpj": "   "},
        {"razao_social": "x" * 10001},
    ],
)
def test_direct_correction_rejects_invalid_patch(treated_record, user, values):
    with pytest.raises(ValidationError):
        registrar_correcao_direta(
            cliente_id=treated_record.pk,
            user=user,
            valores=values,
        )
    assert not RevisaoRegistro.objects.filter(cliente=treated_record).exists()


def test_direct_correction_rejects_non_owner(treated_record, other_user):
    with pytest.raises(PermissionDenied):
        registrar_correcao_direta(
            cliente_id=treated_record.pk,
            user=other_user,
            valores={"razao_social": "Tentativa indevida"},
        )
    assert not RevisaoRegistro.objects.filter(cliente=treated_record).exists()


def test_direct_correction_rejects_noop(treated_record, user):
    with pytest.raises(ValidationError, match="iguais"):
        registrar_correcao_direta(
            cliente_id=treated_record.pk,
            user=user,
            valores={"razao_social": treated_record.razao_social},
        )


def test_direct_validation_persists_resolved_assessment_without_mutating_snapshot(
    treated_record, user
):
    revision = registrar_correcao_direta(
        cliente_id=treated_record.pk,
        user=user,
        valores={
            "razao_social": "Empresa revisada Ltda.",
            "cnpj": "00AB1234000160",
            "email": "teste@example.com",
        },
    )
    original = treated_record.razao_social

    result = revalidar_lote_correcao_direta(
        execucao_id=revision.execucao_id,
        user=user,
        revisao_id=revision.pk,
    )

    assessment = AvaliacaoRegistro.objects.get(lote_id=result["lote_id"], cliente=treated_record)
    treated_record.refresh_from_db()
    assert result["total_registros"] == 1
    assert assessment.situacao == AvaliacaoRegistro.Situacao.RESOLVIDO
    assert assessment.revisao_id == revision.pk
    assert assessment.valores_efetivos["razao_social"] == "Empresa revisada Ltda."
    assert assessment.valores_efetivos["cnpj"] == "00AB1234000160"
    assert assessment.valores_efetivos["email"] == "teste@example.com"
    assert treated_record.razao_social == original


def test_direct_validation_keeps_invalid_record_pending(treated_record, user):
    revision = registrar_correcao_direta(
        cliente_id=treated_record.pk,
        user=user,
        valores={"cnpj": "11111111111111"},
    )

    result = revalidar_lote_correcao_direta(
        execucao_id=revision.execucao_id,
        user=user,
        revisao_id=revision.pk,
    )

    assessment = AvaliacaoRegistro.objects.get(lote_id=result["lote_id"], cliente=treated_record)
    assert assessment.situacao == AvaliacaoRegistro.Situacao.PENDENTE
    assert any(item["codigo"] == "CNPJ_SEQUENCIA_REPETIDA" for item in assessment.ocorrencias)


def test_direct_validation_rechecks_batch_duplicates_for_all_affected_records(
    user, upload_file
):
    rows = [
        {
            "id_cliente": "100",
            "razao_social": "Empresa A",
            "cnpj": "12ABC34501DE35",
            "telefone": "+5511900000000",
            "email": "a@example.invalid",
            "bairro_informado": "Centro",
            "cep": "01001000",
            "cidade": "São Paulo",
            "uf": "SP",
            "data_cadastro": "01/02/2026",
            "vendedor_responsavel": "Vendedor",
        },
        {
            "id_cliente": "200",
            "razao_social": "Empresa B",
            "cnpj": "12ABC34501DE35",
            "telefone": "+5511900000001",
            "email": "b@example.invalid",
            "bairro_informado": "Centro",
            "cep": "01001000",
            "cidade": "São Paulo",
            "uf": "SP",
            "data_cadastro": "01/02/2026",
            "vendedor_responsavel": "Vendedor",
        },
    ]
    arquivo = receive_upload(user=user, uploaded_file=upload_file("json", rows=rows))
    confirm_import(arquivo_id=arquivo.pk, user=user)
    execution = process_import(arquivo_id=arquivo.pk, user=user)
    first = execution.clientes_tratados.order_by("registro_bruto__numero_linha").first()
    revision = registrar_correcao_direta(
        cliente_id=first.pk,
        user=user,
        valores={"id_cliente": "200"},
    )

    result = revalidar_lote_correcao_direta(
        execucao_id=execution.pk,
        user=user,
        revisao_id=revision.pk,
    )

    assessments = list(
        AvaliacaoRegistro.objects.filter(lote_id=result["lote_id"]).order_by("cliente_id")
    )
    assert len(assessments) == 2
    assert all(item.situacao == AvaliacaoRegistro.Situacao.PENDENTE for item in assessments)
    assert all(
        any(issue["codigo"] == "ID_DUPLICADO" for issue in item.ocorrencias)
        for item in assessments
    )

