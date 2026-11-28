# Migração da base de acesso temporário a importações.
import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("etl", "0005_detalhes_auditoria"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="arquivoimportado",
            name="usuario",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="execucaoetl",
            name="usuario",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.CreateModel(
            name="AcessoTemporarioImportacao",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("segredo_hash", models.CharField(max_length=64, unique=True)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("expira_em", models.DateTimeField()),
                ("revogado_em", models.DateTimeField(blank=True, null=True)),
                ("vinculado_em", models.DateTimeField(blank=True, null=True)),
                (
                    "arquivo",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="acesso_temporario",
                        to="etl.arquivoimportado",
                    ),
                ),
                (
                    "vinculado_por",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="importacoes_temporarias_vinculadas",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={"ordering": ["-criado_em"]},
        ),
        migrations.AddConstraint(
            model_name="acessotemporarioimportacao",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("vinculado_por__isnull", True), ("vinculado_em__isnull", True))
                    | models.Q(("vinculado_por__isnull", False), ("vinculado_em__isnull", False))
                ),
                name="acesso_temporario_vinculo_coerente",
            ),
        ),
    ]
