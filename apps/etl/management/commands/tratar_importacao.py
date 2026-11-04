"""Comando administrativo local; a interface web continua exigindo proprietário."""

import json
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from apps.etl.models import ArquivoImportado, ExecucaoETL
from apps.etl.services.audit import AuditContext
from apps.etl.services.processing import process_import
from apps.etl.services.readers import ImportValidationError


class Command(BaseCommand):
    help = "Trata uma importação pelo UUID; consultas de CEP exigem habilitação explícita."

    def add_arguments(self, parser):
        parser.add_argument("arquivo_id", type=UUID)
        parser.add_argument(
            "--reprocessar",
            action="store_true",
            help="Cria nova execução preservando os resultados anteriores.",
        )
        parser.add_argument(
            "--consultar-cep",
            action="store_true",
            help="Consulta CEPs com limites, se ETL_CEP_ENABLED=True; envia somente o CEP.",
        )
        parser.add_argument(
            "--verificar-fontes",
            action="store_true",
            help="Coteja ViaCEP e BrasilAPI dentro dos limites; exige --consultar-cep.",
        )

    def handle(self, *args, **options):
        try:
            arquivo = ArquivoImportado.objects.select_related("usuario").get(
                pk=options["arquivo_id"]
            )
        except ArquivoImportado.DoesNotExist as exc:
            raise CommandError("Importação não encontrada.") from exc
        latest = (
            arquivo.execucoes.filter(tipo=ExecucaoETL.Tipo.TRATAMENTO)
            .order_by("-iniciado_em", "-pk")
            .first()
        )
        try:
            execucao = process_import(
                arquivo_id=arquivo.pk,
                user=arquivo.usuario,
                reprocess=options["reprocessar"],
                expected_execution_id=latest.pk if latest else None,
                consult_cep=options["consultar_cep"],
                verify_sources=options["verificar_fontes"],
                audit_context=AuditContext.system(),
            )
        except ImportValidationError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"Execução: {execucao.pk}")
        self.stdout.write(f"Status: {execucao.get_status_display()}")
        self.stdout.write(f"Regras: {execucao.versao_regras}")
        self.stdout.write(json.dumps(execucao.metricas, ensure_ascii=False, indent=2))
        if execucao.status == ExecucaoETL.Status.FALHOU:
            raise CommandError(execucao.erro_resumido)
