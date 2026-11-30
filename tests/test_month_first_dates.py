"""Month-first date persistence and preservation of prior treatment snapshots."""

import copy
from datetime import date

import pytest
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from apps.etl.models import (
    AlteracaoAuditada,
    ClienteTratado,
    ExecucaoETL,
    ResultadoValidacao,
)
from apps.etl.services.normalization import RULE_VERSION
from apps.etl.services.processing import process_import

from . import test_processing as processing_fixtures

imported_factory = processing_fixtures.imported_factory
treatment_row = processing_fixtures.treatment_row

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("original_date", "expected"),
    [
        ("Aug 18, 2022", date(2022, 8, 18)),
        ("Dec 24, 2023", date(2023, 12, 24)),
        ("jul 21, 2022", date(2022, 7, 21)),
    ],
)
def test_month_first_dates_keep_original_and_persist_as_postgresql_date(
    imported_factory, treatment_row, user, original_date, expected
):
    record = {**treatment_row, "id_cliente": "CLI0008", "data_cadastro": original_date}
    arquivo, source = imported_factory(rows=[record])
    raw = source.registros.get()
    raw_before = copy.deepcopy(raw.dados_originais)
    with arquivo.arquivo.open("rb") as document:
        file_before = document.read()

    execution = process_import(arquivo_id=arquivo.pk, user=user)

    assert RULE_VERSION == execution.versao_regras == "2.0.2"
    client = execution.clientes_tratados.get()
    assert client.data_cadastro == expected
    assert type(client.data_cadastro) is date
    assert not client.validacoes.filter(campo="data_cadastro").exists()
    assert execution.metricas["datas_inconsistentes"] == 0
    change = client.alteracoes.get(campo="data_cadastro")
    assert change.valor_original == original_date
    assert change.valor_tratado == expected.isoformat()
    assert change.codigo_regra == "DATA_MES_NOME_INICIAL"
    assert change.versao_regra == "2.0.2"
    assert change.execucao == execution
    assert change.registro_bruto == raw
    assert change.criado_em is not None

    assert connection.vendor == "postgresql"
    table = connection.ops.quote_name(ClienteTratado._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT data_cadastro, pg_typeof(data_cadastro)::text FROM {table} WHERE id = %s",
            [client.pk],
        )
        assert cursor.fetchone() == (expected, "date")

    raw.refresh_from_db()
    assert raw.dados_originais == raw_before == record
    assert raw.dados_originais["data_cadastro"] == original_date
    with arquivo.arquivo.open("rb") as document:
        assert document.read() == file_before


def historical_snapshot(execution):
    return {
        "execution": ExecucaoETL.objects.filter(pk=execution.pk).values().get(),
        "clients": list(execution.clientes_tratados.order_by("id").values()),
        "changes": list(execution.alteracoes.order_by("id").values()),
        "issues": list(execution.validacoes.order_by("id").values()),
    }


def test_explicit_date_reprocessing_preserves_history_and_displays_brazilian_date(
    authenticated_client, imported_factory, treatment_row, user
):
    original_date = "Aug 18, 2022"
    arquivo, source = imported_factory(
        rows=[{**treatment_row, "id_cliente": "CLI0008", "data_cadastro": original_date}]
    )
    raw = source.registros.get()
    raw_before = copy.deepcopy(raw.dados_originais)
    # A persisted historical result is a fixture, independent of the new parser.
    previous = ExecucaoETL.objects.create(
        arquivo=arquivo,
        usuario=user,
        tipo="tratamento",
        execucao_origem=source,
        versao_regras="2.0.0",
        status="concluido_com_alertas",
        total_linhas=1,
        metricas={"recebidos": 1, "tratados": 1, "datas_inconsistentes": 1},
        finalizado_em=timezone.now(),
    )
    historical_client = ClienteTratado.objects.create(
        execucao=previous,
        registro_bruto=raw,
        id_cliente="CLI0008",
        razao_social="Empresa Sintética",
        cnpj="12ABC34501DE35",
        bairro_informado="Guará II",
        bairro_agrupamento="Guará",
        data_cadastro=None,
        status_cnpj="valido",
        status_cep="formato_valido_nao_consultado",
        status_qualidade="invalido",
    )
    AlteracaoAuditada.objects.create(
        cliente=historical_client,
        execucao=previous,
        registro_bruto=raw,
        campo="data_cadastro",
        valor_original=original_date,
        valor_tratado=None,
        codigo_regra="DATA_FORMATO_EXPLICITO",
        versao_regra="2.0.0",
    )
    ResultadoValidacao.objects.create(
        cliente=historical_client,
        execucao=previous,
        campo="data_cadastro",
        codigo_regra="DATA_FORMATO_NAO_SUPORTADO",
        resultado="DATA_FORMATO_NAO_SUPORTADO",
        severidade="erro",
        mensagem="Formato não suportado nas regras 2.0.0.",
    )
    before = historical_snapshot(previous)

    current = process_import(
        arquivo_id=arquivo.pk,
        user=user,
        reprocess=True,
        expected_execution_id=previous.pk,
    )

    assert current.pk != previous.pk
    assert current.versao_regras == "2.0.2"
    assert current.execucao_origem == previous.execucao_origem == source
    assert current.clientes_tratados.get().data_cadastro == date(2022, 8, 18)
    assert current.metricas["datas_inconsistentes"] == 0
    assert historical_snapshot(previous) == before
    raw.refresh_from_db()
    assert raw.dados_originais == raw_before
    assert source.registros.count() == 1
    assert process_import(arquivo_id=arquivo.pk, user=user).pk == current.pk
    assert source.tratamentos.count() == 2

    url = reverse("etl:processing", args=[arquivo.pk])
    response = authenticated_client.get(url, {"execucao": str(current.pk)})
    assert response.status_code == 200
    field = next(
        item
        for item in list(response.context["page_obj"])[0]["fields"]
        if item["name"] == "data_cadastro"
    )
    assert field["original"] == original_date
    assert field["treated"] == "18/08/2022"
    assert "18/08/2022" in response.content.decode()
    assert {item.pk for item in response.context["execucoes"]} == {previous.pk, current.pk}

    old_response = authenticated_client.get(url, {"execucao": str(previous.pk)})
    assert old_response.status_code == 200
    old_field = next(
        item
        for item in list(old_response.context["page_obj"])[0]["fields"]
        if item["name"] == "data_cadastro"
    )
    assert old_field["original"] == original_date
    assert old_field["treated"] is None
    assert old_response.context["metricas"]["datas_inconsistentes"] == 1
    assert historical_snapshot(previous) == before
