"""The event migration preserves stage-3A history without inventing authors."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


@pytest.mark.django_db(transaction=True)
def test_event_migration_preserves_history_without_backfilling_events():
    previous = [("etl", "0003_consultas_cep")]
    current = [("etl", "0004_evento_auditoria")]
    executor = MigrationExecutor(connection)
    executor.migrate(previous)
    try:
        old = executor.loader.project_state(previous).apps
        user_model = old.get_model("auth", "User")
        owner = user_model.objects.create(username="proprietario-historico")
        initiator = user_model.objects.create(username="executor-historico")
        document = old.get_model("etl", "ArquivoImportado").objects.create(
            usuario_id=owner.pk,
            nome_original="historico-sintetico.json",
            formato="json",
            tamanho_bytes=2,
            sha256="a" * 64,
            arquivo="privado/historico-sintetico.json",
            status_validacao="importado",
            total_linhas=1,
        )
        execution_model = old.get_model("etl", "ExecucaoETL")
        source = execution_model.objects.create(
            arquivo_id=document.pk,
            usuario_id=owner.pk,
            tipo="importacao",
            status="concluido",
            total_linhas=1,
        )
        execution = execution_model.objects.create(
            arquivo_id=document.pk,
            usuario_id=initiator.pk,
            tipo="tratamento",
            execucao_origem_id=source.pk,
            status="concluido_com_alertas",
            total_linhas=1,
            versao_regras="3a.0.0",
            metricas={"tratados": 1, "cep": {"requisicoes": 1}},
        )
        raw = old.get_model("etl", "RegistroBruto").objects.create(
            execucao_id=source.pk,
            numero_linha=1,
            dados_originais={"cep": "01001-000", "bairro_informado": " Sé "},
        )
        consultation = old.get_model("etl", "ConsultaCEP").objects.create(
            execucao_id=execution.pk,
            cep="01001000",
            resultado="encontrado",
            tentativas=[],
            endereco={"bairro": "Sé", "uf": "SP"},
            versao_regra="3a.0.0",
        )
        client = old.get_model("etl", "ClienteTratado").objects.create(
            execucao_id=execution.pk,
            registro_bruto_id=raw.pk,
            consulta_cep_id=consultation.pk,
            cep="01001000",
            bairro_informado="Sé",
            status_cnpj="ausente",
            status_cep="confirmado_api",
            status_qualidade="com_alertas",
        )
        old.get_model("etl", "AlteracaoAuditada").objects.create(
            cliente_id=client.pk,
            execucao_id=execution.pk,
            registro_bruto_id=raw.pk,
            campo="cep",
            valor_original="01001-000",
            valor_tratado="01001000",
            codigo_regra="CEP_NORMALIZAR",
            versao_regra="3a.0.0",
        )
        old.get_model("etl", "ResultadoValidacao").objects.create(
            cliente_id=client.pk,
            execucao_id=execution.pk,
            campo="cnpj",
            codigo_regra="CNPJ_AUSENTE",
            resultado="CNPJ_AUSENTE",
            severidade="alerta",
            mensagem="CNPJ não informado.",
            detalhes={"origem": "regra_local"},
        )
        model_names = (
            "ArquivoImportado",
            "ExecucaoETL",
            "RegistroBruto",
            "ConsultaCEP",
            "ClienteTratado",
            "AlteracaoAuditada",
            "ResultadoValidacao",
        )
        snapshots = {
            name: list(old.get_model("etl", name).objects.order_by("pk").values())
            for name in model_names
        }
        executor = MigrationExecutor(connection)
        executor.migrate(current)
        new = executor.loader.project_state(current).apps
        for name, rows in snapshots.items():
            assert list(new.get_model("etl", name).objects.order_by("pk").values()) == rows
        assert new.get_model("etl", "ArquivoImportado").objects.get().usuario_id == owner.pk
        assert (
            new.get_model("etl", "ExecucaoETL").objects.get(pk=execution.pk).usuario_id
            == initiator.pk
        )
        assert not new.get_model("etl", "EventoAuditoria").objects.exists()
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
