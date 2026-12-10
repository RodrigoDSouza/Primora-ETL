# Generated for the direct record-correction domain.
import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("etl", "0008_merge_20261128_1133"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="eventoauditoria",
            name="operacao",
            field=models.CharField(
                max_length=40,
                choices=[
                    ("arquivo_recebido", "Arquivo recebido"),
                    ("importacao_confirmada", "Importação confirmada"),
                    ("tratamento_iniciado", "Tratamento iniciado"),
                    ("tratamento_concluido", "Tratamento concluído"),
                    ("reprocessamento_solicitado", "Reprocessamento solicitado"),
                    ("execucao_falhou", "Execução falhou"),
                    ("consulta_cep_solicitada", "Consulta de CEP solicitada"),
                    ("enriquecimento_cep_concluido", "Enriquecimento de CEP concluído"),
                    ("correcao_aprovada", "Correção aprovada"),
                    ("correcao_rejeitada", "Correção rejeitada"),
                    ("correcao_manual", "Correção manual"),
                    ("analise_ia_solicitada", "Análise por IA solicitada"),
                    ("sugestao_ia_registrada", "Sugestão de IA registrada"),
                    ("registro_inserido", "Registro inserido"),
                    ("valor_alterado", "Valor alterado"),
                    ("exclusao_logica", "Exclusão lógica"),
                    ("exportacao_gerada", "Exportação Gold gerada"),
                ],
            ),
        ),
        migrations.CreateModel(
            name="RevisaoRegistro",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("versao", models.PositiveIntegerField()),
                ("valores_anteriores", models.JSONField()),
                ("valores_efetivos", models.JSONField()),
                ("campos_alterados", models.JSONField()),
                ("ocorrencias_validacao", models.JSONField(blank=True, default=list)),
                (
                    "situacao",
                    models.CharField(
                        choices=[
                            ("aguardando_validacao", "Aguardando validação completa"),
                            ("pendente", "Pendente"),
                            ("resolvido", "Resolvido"),
                            ("resolvido_com_alertas", "Resolvido com alertas"),
                        ],
                        default="aguardando_validacao",
                        max_length=24,
                    ),
                ),
                ("versao_regras", models.CharField(max_length=32)),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                (
                    "cliente",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="revisoes_diretas",
                        to="etl.clientetratado",
                    ),
                ),
                (
                    "evento",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="revisao_direta",
                        to="etl.eventoauditoria",
                    ),
                ),
                (
                    "execucao",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="revisoes_diretas",
                        to="etl.execucaoetl",
                    ),
                ),
                (
                    "usuario",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="revisoes_diretas_registros",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={"ordering": ["cliente_id", "versao"], "default_permissions": ("view",)},
        ),
        migrations.AddConstraint(
            model_name="revisaoregistro",
            constraint=models.UniqueConstraint(fields=("cliente", "versao"), name="revisao_direta_versao_unica"),
        ),
        migrations.AddConstraint(
            model_name="revisaoregistro",
            constraint=models.CheckConstraint(condition=models.Q(("versao__gte", 1)), name="revisao_direta_versao_positiva"),
        ),
    ]
