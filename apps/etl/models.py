import uuid

from django.conf import settings
from django.db import models

from .storage import private_storage, private_upload_path


class ArquivoImportado(models.Model):
    class Status(models.TextChoices):
        PENDENTE = "pendente", "Escolha a aba"
        VALIDO = "valido", "Pronto para importar"
        INVALIDO = "invalido", "Pré-validação recusada"
        IMPORTADO = "importado", "Importado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    nome_original = models.CharField(max_length=255)
    formato = models.CharField(
        max_length=4, choices=[(ext, ext.upper()) for ext in ("csv", "xls", "xlsx", "json")]
    )
    tamanho_bytes = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64, db_index=True)
    arquivo = models.FileField(
        storage=private_storage, upload_to=private_upload_path, max_length=255
    )
    enviado_em = models.DateTimeField(auto_now_add=True)
    status_validacao = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDENTE
    )
    mensagem_validacao = models.TextField(blank=True)
    colunas = models.JSONField(default=list)
    total_linhas = models.PositiveIntegerField(default=0)
    abas = models.JSONField(default=list)
    aba_selecionada = models.CharField(max_length=255, blank=True)
    delimitador = models.CharField(max_length=1, default=";")

    class Meta:
        ordering = ["-enviado_em"]
        verbose_name = "arquivo importado"
        verbose_name_plural = "arquivos importados"

    @property
    def total_colunas(self):
        return len(self.colunas)

    def __str__(self):
        return self.nome_original


class ExecucaoETL(models.Model):
    class Status(models.TextChoices):
        EXECUTANDO = "executando", "Importando dados brutos"
        CONCLUIDO = "concluido", "Concluída"
        FALHOU = "falhou", "Falhou"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    arquivo = models.ForeignKey(
        ArquivoImportado, on_delete=models.PROTECT, related_name="execucoes"
    )
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    iniciado_em = models.DateTimeField(auto_now_add=True)
    finalizado_em = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.EXECUTANDO)
    total_linhas = models.PositiveIntegerField(default=0)
    erro_resumido = models.TextField(blank=True)

    class Meta:
        ordering = ["-iniciado_em"]
        verbose_name = "execução de importação"
        verbose_name_plural = "execuções de importação"
        constraints = [
            models.UniqueConstraint(
                fields=["arquivo"],
                condition=models.Q(status__in=["executando", "concluido"]),
                name="uma_importacao_ativa_por_arquivo",
            ),
        ]

    def __str__(self):
        return f"{self.arquivo.nome_original} — {self.get_status_display()}"


class RegistroBruto(models.Model):
    class Status(models.TextChoices):
        LIDO = "lido", "Lido sem transformação"

    execucao = models.ForeignKey(ExecucaoETL, on_delete=models.PROTECT, related_name="registros")
    numero_linha = models.PositiveIntegerField()
    dados_originais = models.JSONField()
    status_leitura = models.CharField(max_length=12, choices=Status.choices, default=Status.LIDO)

    class Meta:
        ordering = ["numero_linha"]
        verbose_name = "registro bruto"
        verbose_name_plural = "registros brutos"
        constraints = [
            models.UniqueConstraint(
                fields=["execucao", "numero_linha"], name="linha_unica_por_execucao"
            ),
            models.CheckConstraint(
                condition=models.Q(numero_linha__gte=1), name="numero_linha_positivo"
            ),
        ]

    def __str__(self):
        return f"Linha {self.numero_linha} — {self.execucao_id}"
