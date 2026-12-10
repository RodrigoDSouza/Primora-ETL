"""Testes da nova consulta paginada da revisão direta na Carga."""

import json

import pytest
from django.urls import reverse

from apps.etl.models import ResultadoValidacao, RevisaoRegistro
from apps.etl.services.direct_corrections import registrar_correcao_direta
from apps.etl.services.processing import process_import

from . import test_processing as processing_fixtures

imported_factory = processing_fixtures.imported_factory
treatment_row = processing_fixtures.treatment_row

pytestmark = pytest.mark.django_db


def endpoint(execution_id):
    return reverse(
        "api:execucao-carga-registros-diretos",
        kwargs={"pk": str(execution_id)},
    )


def test_direct_load_lists_all_records_and_counters(
    authenticated_client, imported_factory, treatment_row, user
):
    rows = [{**treatment_row, "id_cliente": f"{index:05d}"} for index in range(27)]
    document, _ = imported_factory(rows=rows)
    execution = process_import(arquivo_id=document.pk, user=user)

    response = authenticated_client.get(endpoint(execution.pk))
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["count"] == 27
    assert len(body["results"]) == 25
    assert body["contadores"]["todos"] == 27
    assert body["contadores"]["pendentes"] + body["contadores"]["resolvidos"] == 27
    assert body["situacao_selecionada"] == "todos"
    first = body["results"][0]
    assert first["numero_linha"] == 1
    assert first["dados_originais"]
    assert first["valores_tratados"]
    assert first["valores_efetivos"] == first["valores_tratados"]
    assert first["situacao"] in {"pendente", "resolvido"}


def test_direct_load_filters_original_errors_as_pending(
    authenticated_client, imported_factory, treatment_row, user
):
    document, _ = imported_factory(rows=[treatment_row])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()
    ResultadoValidacao.objects.create(
        cliente=client,
        execucao=execution,
        campo="email",
        codigo_regra="ERRO_SINTETICO",
        resultado="invalido",
        severidade=ResultadoValidacao.Severidade.ERRO,
        mensagem="Erro sintético",
    )

    response = authenticated_client.get(endpoint(execution.pk) + "?situacao=pendente")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["count"] == 1
    assert body["contadores"] == {"todos": 1, "pendentes": 1, "resolvidos": 0}
    assert body["results"][0]["situacao"] == "pendente"
    assert body["results"][0]["ocorrencias"][0]["codigo"] == "ERRO_SINTETICO"


def test_direct_load_keeps_revision_pending_until_matching_assessment(
    authenticated_client, imported_factory, treatment_row, user
):
    document, _ = imported_factory(rows=[treatment_row])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()
    revision = registrar_correcao_direta(
        cliente_id=client.pk,
        user=user,
        valores={"razao_social": "Empresa revisada"},
    )
    response = authenticated_client.get(endpoint(execution.pk) + "?situacao=pendente")
    assert response.status_code == 200, response.content
    assert response.json()["count"] == 1
    record = response.json()["results"][0]
    assert record["situacao"] == "pendente"
    assert record["revisao_direta_id"] == str(revision.pk)
    assert record["valores_efetivos"]["razao_social"] == "Empresa revisada"


def test_direct_load_rejects_invalid_filters_and_hides_other_owner(
    authenticated_client, imported_factory, treatment_row, user, other_user
):
    document, _ = imported_factory(rows=[treatment_row], owner=other_user)
    execution = process_import(arquivo_id=document.pk, user=other_user)
    assert authenticated_client.get(endpoint(execution.pk)).status_code == 404
    own_document, _ = imported_factory(rows=[treatment_row], owner=user)
    own_execution = process_import(arquivo_id=own_document.pk, user=user)
    assert (
        authenticated_client.get(endpoint(own_execution.pk) + "?situacao=desconhecido").status_code
        == 400
    )
    assert (
        authenticated_client.get(endpoint(own_execution.pk) + "?page=1&page=2").status_code == 400
    )
    assert authenticated_client.get(endpoint("invalido")).status_code == 404


def test_direct_load_does_not_expose_assessment_from_previous_revision(
    authenticated_client, imported_factory, treatment_row, user
):
    from apps.etl.services.direct_validation import revalidar_lote_correcao_direta

    document, _ = imported_factory(rows=[treatment_row])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()
    first_revision = registrar_correcao_direta(
        cliente_id=client.pk,
        user=user,
        valores={"razao_social": "Primeira versão"},
    )
    revalidar_lote_correcao_direta(
        execucao_id=execution.pk,
        user=user,
        revisao_id=first_revision.pk,
    )

    latest_revision = registrar_correcao_direta(
        cliente_id=client.pk,
        user=user,
        valores={"razao_social": "Segunda versão"},
    )
    response = authenticated_client.get(endpoint(execution.pk))
    assert response.status_code == 200, response.content
    record = response.json()["results"][0]

    assert record["situacao"] == "pendente"
    assert record["revisao_direta_id"] == str(latest_revision.pk)
    assert record["avaliacao_direta_id"] is None
    assert record["valores_efetivos"]["razao_social"] == "Segunda versão"


def detail_endpoint(execution_id, cliente_id):
    return reverse(
        "api:execucao-carga-registro-direto-detail",
        kwargs={"pk": str(execution_id), "cliente_id": cliente_id},
    )


def test_direct_load_detail_returns_snapshots_and_revision_history(
    authenticated_client, imported_factory, treatment_row, user
):
    document, _ = imported_factory(rows=[treatment_row])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()
    first = registrar_correcao_direta(
        cliente_id=client.pk, user=user, valores={"razao_social": "Primeira versão"}
    )
    second = registrar_correcao_direta(
        cliente_id=client.pk, user=user, valores={"razao_social": "Segunda versão"}
    )

    response = authenticated_client.get(detail_endpoint(execution.pk, client.pk))
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["cliente_id"] == client.pk
    assert body["dados_originais"]
    assert body["valores_tratados"]["razao_social"] != "Segunda versão"
    assert body["valores_efetivos"]["razao_social"] == "Segunda versão"
    assert body["situacao"] == "pendente"
    assert [item["id"] for item in body["historico"]] == [str(first.pk), str(second.pk)]
    assert body["historico"][0]["campos_alterados"] == ["razao_social"]
    assert body["ultima_avaliacao"] is None


def test_direct_load_detail_hides_records_from_other_owner(
    authenticated_client, imported_factory, treatment_row, user, other_user
):
    document, _ = imported_factory(rows=[treatment_row], owner=other_user)
    execution = process_import(arquivo_id=document.pk, user=other_user)
    client = execution.clientes_tratados.get()
    assert authenticated_client.get(detail_endpoint(execution.pk, client.pk)).status_code == 404


def test_direct_load_detail_returns_404_for_record_outside_execution(
    authenticated_client, imported_factory, treatment_row, user
):
    document, _ = imported_factory(rows=[treatment_row])
    execution = process_import(arquivo_id=document.pk, user=user)
    assert authenticated_client.get(detail_endpoint(execution.pk, 999999)).status_code == 404


def correction_endpoint(execution_id, cliente_id):
    return reverse(
        "api:execucao-carga-registro-direto-correcao",
        kwargs={"pk": str(execution_id), "cliente_id": cliente_id},
    )


def revalidate_endpoint(execution_id):
    return reverse(
        "api:execucao-carga-direta-revalidar",
        kwargs={"pk": str(execution_id)},
    )


def test_direct_correction_api_creates_revision_without_changing_treated_snapshot(
    authenticated_client, imported_factory, treatment_row, user
):
    document, _ = imported_factory(rows=[treatment_row])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()
    original_name = client.razao_social

    response = authenticated_client.post(
        correction_endpoint(execution.pk, client.pk),
        json.dumps({"valores": {"razao_social": "Correção pela API"}}),
        content_type="application/json",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["cliente_id"] == client.pk
    assert body["execucao_id"] == str(execution.pk)
    assert body["versao"] == 1
    assert body["valores_efetivos"]["razao_social"] == "Correção pela API"
    assert body["situacao"] == "aguardando_validacao"

    client.refresh_from_db()
    assert client.razao_social == original_name


def test_direct_correction_api_rejects_unknown_fields_and_other_owner(
    authenticated_client, imported_factory, treatment_row, user, other_user
):
    document, _ = imported_factory(rows=[treatment_row])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()
    invalid = authenticated_client.post(
        correction_endpoint(execution.pk, client.pk),
        json.dumps({"valores": {"campo_inexistente": "x"}}),
        content_type="application/json",
    )
    assert invalid.status_code == 400

    other_document, _ = imported_factory(rows=[treatment_row], owner=other_user)
    other_execution = process_import(arquivo_id=other_document.pk, user=other_user)
    other_client = other_execution.clientes_tratados.get()
    hidden = authenticated_client.post(
        correction_endpoint(other_execution.pk, other_client.pk),
        json.dumps({"valores": {"razao_social": "Tentativa"}}),
        content_type="application/json",
    )
    assert hidden.status_code == 404


def test_direct_correction_api_rejects_blank_values(
    authenticated_client, imported_factory, treatment_row, user
):
    document, _ = imported_factory(rows=[treatment_row])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()

    for value in ("", "   ", None):
        response = authenticated_client.post(
            correction_endpoint(execution.pk, client.pk),
            json.dumps({"valores": {"cnpj": value}}),
            content_type="application/json",
        )
        assert response.status_code == 400, response.content
        assert "vazio" in response.content.decode("utf-8").lower()

    assert RevisaoRegistro.objects.filter(cliente=client).count() == 0


def test_direct_revalidation_api_revalidates_latest_revision(
    authenticated_client, imported_factory, treatment_row, user
):
    document, _ = imported_factory(rows=[treatment_row])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()
    correction = authenticated_client.post(
        correction_endpoint(execution.pk, client.pk),
        json.dumps({"valores": {"razao_social": "Pronta para revalidar"}}),
        content_type="application/json",
    )
    assert correction.status_code == 201, correction.content
    revision_id = correction.json()["id"]

    response = authenticated_client.post(
        revalidate_endpoint(execution.pk),
        json.dumps({"revisao_id": revision_id}),
        content_type="application/json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["execucao_id"] == str(execution.pk)
    assert body["total_registros"] == 1
    assert body["pendentes"] + body["resolvidos"] == 1
    assert "avaliacoes" not in body


def test_invalid_cnpj_check_digit_is_resolved_with_alert_after_direct_revalidation(
    authenticated_client, imported_factory, treatment_row, user
):
    from apps.etl.services.direct_validation import revalidar_lote_correcao_direta

    document, _ = imported_factory(rows=[{**treatment_row, "cnpj": "11444777000162"}])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()

    original = authenticated_client.get(detail_endpoint(execution.pk, client.pk))
    assert original.status_code == 200, original.content
    issue = next(
        item
        for item in original.json()["ocorrencias"]
        if item["codigo"] == "CNPJ_VERIFICADOR_INVALIDO"
    )
    assert issue["severidade"] == "alerta"
    assert issue["bloqueante"] is False

    revision = registrar_correcao_direta(
        cliente_id=client.pk,
        user=user,
        valores={"razao_social": "Empresa com CNPJ em conferência"},
    )
    result = revalidar_lote_correcao_direta(
        execucao_id=execution.pk,
        user=user,
        revisao_id=revision.pk,
    )
    assert result["pendentes"] == 0
    assert result["resolvidos"] == 1
    assert result["resolvidos_com_alertas"] == 1

    response = authenticated_client.get(endpoint(execution.pk) + "?situacao=resolvido")
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["count"] == 1
    assert body["contadores"] == {"todos": 1, "pendentes": 0, "resolvidos": 1}
    record = body["results"][0]
    assert record["situacao"] == "resolvido"
    assert any(
        item["codigo"] == "CNPJ_VERIFICADOR_INVALIDO"
        and item["severidade"] == "alerta"
        and item["bloqueante"] is False
        for item in record["ocorrencias"]
    )


def test_missing_cnpj_blocks_until_a_non_empty_valid_value_is_revalidated(
    authenticated_client, imported_factory, treatment_row, user
):
    from apps.etl.services.direct_validation import revalidar_lote_correcao_direta

    document, _ = imported_factory(rows=[{**treatment_row, "cnpj": ""}])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()

    initial = authenticated_client.get(detail_endpoint(execution.pk, client.pk))
    assert initial.status_code == 200, initial.content
    missing = next(
        item for item in initial.json()["ocorrencias"] if item["codigo"] == "CNPJ_AUSENTE"
    )
    assert missing["severidade"] == "erro"
    assert missing["bloqueante"] is True

    name_revision = registrar_correcao_direta(
        cliente_id=client.pk, user=user, valores={"razao_social": "Empresa com CNPJ ausente"}
    )
    first = revalidar_lote_correcao_direta(
        execucao_id=execution.pk, user=user, revisao_id=name_revision.pk
    )
    assert first["pendentes"] == 1
    assert first["resolvidos"] == 0

    cnpj_revision = registrar_correcao_direta(
        cliente_id=client.pk, user=user, valores={"cnpj": "12ABC34501DE35"}
    )
    second = revalidar_lote_correcao_direta(
        execucao_id=execution.pk, user=user, revisao_id=cnpj_revision.pk
    )
    assert second["pendentes"] == 0
    assert second["resolvidos"] == 1


def test_direct_revalidation_api_rejects_revision_from_another_execution(
    authenticated_client, imported_factory, treatment_row, user
):
    document, _ = imported_factory(rows=[treatment_row])
    execution = process_import(arquivo_id=document.pk, user=user)
    client = execution.clientes_tratados.get()
    correction = authenticated_client.post(
        correction_endpoint(execution.pk, client.pk),
        json.dumps({"valores": {"razao_social": "Versão válida"}}),
        content_type="application/json",
    )
    assert correction.status_code == 201, correction.content
    response = authenticated_client.post(
        revalidate_endpoint(execution.pk),
        json.dumps({"revisao_id": "00000000-0000-0000-0000-000000000000"}),
        content_type="application/json",
    )
    assert response.status_code == 400
