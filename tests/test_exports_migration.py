"""0007 só acrescenta a operação; histórico e schema de dados permanecem."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from apps.etl.models import EventoAuditoria
from apps.etl.services.review import decide_pending

from . import test_gold as fixtures

enabled_cep = fixtures.enabled_cep
postal_row = fixtures.postal_row
postal_import = fixtures.postal_import
no_real_postal_queries = fixtures.no_real_postal_queries
pending_factory = fixtures.pending_factory


@pytest.mark.django_db(transaction=True)
def test_export_operation_migration_preserves_history_without_new_tables(pending_factory, user):
    pending = pending_factory()
    decide_pending(
        pendencia_id=pending.pk,
        user=user,
        resultado="aprovada",
        justificativa="Histórico sintético real do serviço.",
    )
    previous = [("etl", "0006_revisao_humana")]
    current = [("etl", "0007_evento_exportacao_gold")]
    executor = MigrationExecutor(connection)
    executor.migrate(previous)
    try:
        before = fixtures.history()
        tables = connection.introspection.table_names()
        old = executor.loader.project_state(previous).apps.get_model("etl", "EventoAuditoria")
        assert "exportacao_gerada" not in dict(old._meta.get_field("operacao").choices)
        executor = MigrationExecutor(connection)
        executor.migrate(current)
        new = executor.loader.project_state(current).apps.get_model("etl", "EventoAuditoria")
        assert "exportacao_gerada" in dict(new._meta.get_field("operacao").choices)
        assert connection.introspection.table_names() == tables
        assert fixtures.history() == before
        assert not EventoAuditoria.objects.filter(operacao="exportacao_gerada").exists()
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
