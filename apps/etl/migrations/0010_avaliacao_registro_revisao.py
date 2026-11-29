# Generated for immutable full-batch direct-review evaluations.
import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("etl", "0009_revisao_direta_registro"),
    ]

    operations = [
        migrations.CreateModel(
            name="AvaliacaoRegistro",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("lote_id", models.UUIDField(db_index=True)),
                ("valores_efetivos", models.JSONField()),
                ("ocorrencias", models.JSONField(default=list)),
                (
                    "situacao",
                    models.CharField(
                        choices=[
                            ("pendente", "Pendente"),
                            ("resolvido", "Resolvido"),
                            ("resolvido_com_alertas", "Resolvido com alertas"),
                        ],
                        max_length=24,
                    ),
                ),
                ("versao_regras", models.CharField(max_length=32)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                (
                    "cliente",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="avaliacoes_revisao",
                        to="etl.clientetratado",
                    ),
                ),
                (
                    "execucao",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="avaliacoes_registros",
                        to="etl.execucaoetl",
                    ),
                ),
                (
                    "revisao",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="avaliacoes",
                        to="etl.revisaoregistro",
                    ),
                ),
            ],
            options={
                "ordering": ["lote_id", "cliente_id"],
                "default_permissions": ("view",),
            },
        ),
        migrations.AddConstraint(
            model_name="avaliacaoregistro",
            constraint=models.UniqueConstraint(
                fields=("lote_id", "cliente"),
                name="avaliacao_revisao_lote_cliente_unico",
            ),
        ),
    ]
