"""A migration 0006 acrescenta tabelas sem gerar propostas/decisões históricas."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


@pytest.mark.django_db(transaction=True)
def test_review_migration_preserves_history_without_backfill():
    previous = [("etl", "0005_detalhes_auditoria")]
    current = [("etl", "0006_revisao_humana")]
    executor = MigrationExecutor(connection)
    executor.migrate(previous)
    try:
        old = executor.loader.project_state(previous).apps
        owner = old.get_model("auth", "User").objects.create(username="historico-revisao")
        document = old.get_model("etl", "ArquivoImportado").objects.create(
            usuario_id=owner.pk,
            nome_original="historico.json",
            formato="json",
            tamanho_bytes=2,
            sha256="a" * 64,
            arquivo="privado/historico.json",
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
            status="concluido_com_alertas",
            execucao_origem_id=source.pk,
            total_linhas=1,
            versao_regras="3a.1+local2.0.1",
            metricas={"tratados": 1},
        )
        raw = old.get_model("etl", "RegistroBruto").objects.create(
            execucao_id=source.pk, numero_linha=1, dados_originais={"bairro_informado": "Original"}
        )
        client = old.get_model("etl", "ClienteTratado").objects.create(
            execucao_id=execution.pk,
            registro_bruto_id=raw.pk,
            bairro_informado="Original",
            status_cnpj="ausente",
            status_cep="consulta_indisponivel",
            status_qualidade="com_alertas",
        )
        old.get_model("etl", "ResultadoValidacao").objects.create(
            cliente_id=client.pk,
            execucao_id=execution.pk,
            campo="bairro_informado",
            codigo_regra="BAIRRO_API_DIVERGENTE",
            resultado="BAIRRO_API_DIVERGENTE",
            severidade="alerta",
            mensagem="Histórica",
            detalhes={"decisao": "pendente_revisao", "valor_proposto": "Outra referência"},
        )
        old.get_model("etl", "EventoAuditoria").objects.create(
            execucao_id=execution.pk,
            arquivo_id=document.pk,
            usuario_iniciador_id=owner.pk,
            operacao="tratamento_concluido",
            origem="sistema",
            resultado="com_alertas",
        )
        names = (
            "ArquivoImportado",
            "ExecucaoETL",
            "RegistroBruto",
            "ClienteTratado",
            "ConsultaCEP",
            "ResultadoValidacao",
            "AlteracaoAuditada",
            "EventoAuditoria",
        )
        before = {
            name: list(old.get_model("etl", name).objects.order_by("pk").values()) for name in names
        }
        executor = MigrationExecutor(connection)
        executor.migrate(current)
        new = executor.loader.project_state(current).apps
        for name, rows in before.items():
            assert list(new.get_model("etl", name).objects.order_by("pk").values()) == rows
        assert not new.get_model("etl", "PendenciaRevisao").objects.exists()
        assert not new.get_model("etl", "DecisaoRevisao").objects.exists()
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
