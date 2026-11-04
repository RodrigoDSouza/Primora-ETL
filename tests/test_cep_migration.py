"""Exercise the additive migration against real stage-2 historical rows."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


@pytest.mark.django_db(transaction=True)
def test_stage3_migration_preserves_stage2_snapshots():
    previous = [("etl", "0002_tratamento_auditoria")]
    current = [("etl", "0003_consultas_cep")]
    executor = MigrationExecutor(connection)
    executor.migrate(previous)
    try:
        old = executor.loader.project_state(previous).apps
        owner = old.get_model("auth", "User").objects.create(username="historico-sintetico")
        document = old.get_model("etl", "ArquivoImportado").objects.create(
            usuario_id=owner.pk,
            nome_original="historico.json",
            formato="json",
            tamanho_bytes=2,
            sha256="a" * 64,
            arquivo="privado/sintetico.json",
            status_validacao="importado",
            total_linhas=1,
        )
        executions = old.get_model("etl", "ExecucaoETL")
        source = executions.objects.create(
            arquivo_id=document.pk,
            usuario_id=owner.pk,
            tipo="importacao",
            status="concluido",
            total_linhas=1,
        )
        execution = executions.objects.create(
            arquivo_id=document.pk,
            usuario_id=owner.pk,
            tipo="tratamento",
            execucao_origem_id=source.pk,
            status="concluido_com_alertas",
            total_linhas=1,
            versao_regras="2.0.1",
            metricas={"tratados": 1, "ceps_com_problemas": 0},
        )
        raw = old.get_model("etl", "RegistroBruto").objects.create(
            execucao_id=source.pk,
            numero_linha=1,
            dados_originais={"cep": "01001-000", "bairro_informado": " Sé "},
        )
        client = old.get_model("etl", "ClienteTratado").objects.create(
            execucao_id=execution.pk,
            registro_bruto_id=raw.pk,
            cep="01001000",
            bairro_informado="Sé",
            status_cnpj="ausente",
            status_cep="formato_valido_nao_consultado",
            status_qualidade="com_alertas",
        )
        validation = old.get_model("etl", "ResultadoValidacao").objects.create(
            cliente_id=client.pk,
            execucao_id=execution.pk,
            campo="cnpj",
            codigo_regra="CNPJ_AUSENTE",
            resultado="CNPJ_AUSENTE",
            severidade="alerta",
            mensagem="CNPJ não informado.",
        )
        audit = old.get_model("etl", "AlteracaoAuditada").objects.create(
            cliente_id=client.pk,
            execucao_id=execution.pk,
            registro_bruto_id=raw.pk,
            campo="cep",
            valor_original="01001-000",
            valor_tratado="01001000",
            codigo_regra="CEP_NORMALIZAR",
            versao_regra="2.0.1",
        )
        snapshots = {
            name: list(old.get_model("etl", name).objects.values())
            for name in (
                "ExecucaoETL",
                "RegistroBruto",
                "ClienteTratado",
                "ResultadoValidacao",
                "AlteracaoAuditada",
            )
        }
        executor = MigrationExecutor(connection)
        executor.migrate(current)
        new = executor.loader.project_state(current).apps
        for name, before in snapshots.items():
            # Only the newly added columns may differ from the historical rows.
            fields = tuple(before[0])
            assert list(new.get_model("etl", name).objects.values(*fields)) == before
        assert (
            new.get_model("etl", "ClienteTratado").objects.get(pk=client.pk).consulta_cep_id is None
        )
        assert (
            new.get_model("etl", "ResultadoValidacao").objects.get(pk=validation.pk).detalhes == {}
        )
        assert (
            new.get_model("etl", "AlteracaoAuditada").objects.get(pk=audit.pk).versao_regra
            == "2.0.1"
        )
        assert not new.get_model("etl", "ConsultaCEP").objects.exists()
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
