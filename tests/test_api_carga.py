"""Contratos REST da etapa Carga: resumo, escopo e paginação dos resultados."""

import pytest
from django.urls import reverse

from apps.etl.models import ResultadoValidacao
from apps.etl.services.processing import process_import
from apps.etl.services.review import decide_pending

from . import test_processing as processing_fixtures
from . import test_review as review_fixtures

imported_factory = processing_fixtures.imported_factory
treatment_row = processing_fixtures.treatment_row

# pending_factory foi definida em test_review.py e depende de fixtures
# declaradas em test_cep_processing.py. Reexponha as dependências neste
# módulo para que o pytest consiga resolvê-las ao preparar o teste.
enabled_cep = review_fixtures.enabled_cep
postal_import = review_fixtures.postal_import
postal_row = review_fixtures.postal_row
no_real_postal_queries = review_fixtures.no_real_postal_queries
pending_factory = review_fixtures.pending_factory

pytestmark = pytest.mark.django_db


def api_url(name, execution_id):
    return reverse(f"api:{name}", kwargs={"pk": str(execution_id)})


def test_load_summary_separates_treated_alerts_errors_and_review_pending(
    authenticated_client, pending_factory
):
    pending = pending_factory()
    execution = pending.execucao
    client = execution.clientes_tratados.get()
    # A fixture postal já cria um alerta que origina a pendência; somamos
    # outro alerta e um erro para verificar a contagem por severidade.
    ResultadoValidacao.objects.create(
        cliente=client,
        execucao=execution,
        campo="email",
        codigo_regra="SINTETICO_ALERTA",
        resultado="registrado",
        severidade="alerta",
        mensagem="Alerta sintético",
    )
    ResultadoValidacao.objects.create(
        cliente=client,
        execucao=execution,
        campo="cnpj",
        codigo_regra="SINTETICO_ERRO",
        resultado="registrado",
        severidade="erro",
        mensagem="Erro sintético",
    )

    response = authenticated_client.get(api_url("execucao-carga-resumo", execution.pk))
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["execucao_id"] == str(execution.pk)
    assert body["dados_tratados"] == {"total": 1}
    assert body["alertas"] == {
        "ocorrencias": 2,
        "registros_afetados": 1,
        "erros": {"ocorrencias": 1, "registros_afetados": 1},
    }
    assert body["pendencias"] == {
        "total": 1,
        "abertas": 1,
        "aprovadas": 0,
        "rejeitadas": 0,
    }


def test_load_summary_hides_another_owners_execution(
    authenticated_client, imported_factory, other_user
):
    document, _ = imported_factory(owner=other_user)
    execution = process_import(arquivo_id=document.pk, user=other_user)
    response = authenticated_client.get(api_url("execucao-carga-resumo", execution.pk))
    assert response.status_code == 404


def test_load_results_include_review_items_and_their_decisions(
    authenticated_client, pending_factory, user
):
    pending = pending_factory()
    path = api_url("execucao-resultados", pending.execucao_id)

    response = authenticated_client.get(path)
    assert response.status_code == 200, response.content
    record = response.json()["results"][0]
    treated = record["tratado"]
    assert treated["id"] == pending.cliente_id
    assert len(treated["pendencias_revisao"]) == 1

    review_item = treated["pendencias_revisao"][0]
    assert review_item["id"] == str(pending.pk)
    assert review_item["execucao_id"] == str(pending.execucao_id)
    assert review_item["validacao_origem"]["id"] == pending.validacao_origem_id
    assert review_item["origem"] == "postal"
    assert review_item["situacao"] == "aberta"
    assert review_item["campos"] == pending.campos
    assert review_item["valores_anteriores"] == {
        field: pending.valores_anteriores.get(field) for field in pending.campos
    }
    assert review_item["valores_propostos"] == pending.valores_propostos
    assert review_item["decisao"] is None

    decision = decide_pending(
        pendencia_id=pending.pk,
        user=user,
        resultado="aprovada",
        justificativa="Conferido no cadastro.",
    )
    refreshed = authenticated_client.get(path)
    assert refreshed.status_code == 200, refreshed.content
    review_item = refreshed.json()["results"][0]["tratado"]["pendencias_revisao"][0]
    assert review_item["situacao"] == "aprovada"
    assert review_item["decisao"]["id"] == str(decision.pk)
    assert review_item["decisao"]["resultado"] == "aprovada"
    assert review_item["decisao"]["justificativa"] == "Conferido no cadastro."


def test_load_results_api_returns_25_rows_per_page(
    authenticated_client, imported_factory, treatment_row, user
):
    rows = [{**treatment_row, "id_cliente": f"{index:05d}"} for index in range(27)]
    document, _ = imported_factory(rows=rows)
    execution = process_import(arquivo_id=document.pk, user=user)

    first = authenticated_client.get(api_url("execucao-resultados", execution.pk))
    assert first.status_code == 200, first.content
    assert first.json()["count"] == 27
    assert len(first.json()["results"]) == 25
    assert first.json()["next"]

    second = authenticated_client.get(
        api_url("execucao-resultados", execution.pk) + "?page=2"
    )
    assert second.status_code == 200, second.content
    assert len(second.json()["results"]) == 2
    assert second.json()["previous"]
