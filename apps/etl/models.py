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
    class Tipo(models.TextChoices):
        IMPORTACAO = "importacao", "Importação bruta"
        TRATAMENTO = "tratamento", "Tratamento local"

    class Status(models.TextChoices):
        EXECUTANDO = "executando", "Em processamento"
        CONCLUIDO = "concluido", "Concluída"
        CONCLUIDO_COM_ALERTAS = "concluido_com_alertas", "Concluída com alertas"
        FALHOU = "falhou", "Falhou"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    arquivo = models.ForeignKey(
        ArquivoImportado, on_delete=models.PROTECT, related_name="execucoes"
    )
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    iniciado_em = models.DateTimeField(auto_now_add=True)
    finalizado_em = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.EXECUTANDO)
    total_linhas = models.PositiveIntegerField(default=0)
    erro_resumido = models.TextField(blank=True)
    tipo = models.CharField(max_length=12, choices=Tipo.choices, default=Tipo.IMPORTACAO)
    execucao_origem = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="tratamentos"
    )
    versao_regras = models.CharField(max_length=32, blank=True)
    metricas = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-iniciado_em"]
        verbose_name = "execução ETL"
        verbose_name_plural = "execuções ETL"
        constraints = [
            models.UniqueConstraint(
                fields=["arquivo"],
                condition=models.Q(tipo="importacao", status__in=["executando", "concluido"]),
                name="uma_importacao_ativa_por_arquivo",
            ),
            models.UniqueConstraint(
                fields=["execucao_origem"],
                condition=models.Q(tipo="tratamento", status="executando"),
                name="um_tratamento_ativo_por_origem",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(tipo="importacao", execucao_origem__isnull=True)
                    | models.Q(tipo="tratamento", execucao_origem__isnull=False)
                ),
                name="tipo_execucao_origem_coerente",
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


class ConsultaCEP(models.Model):
    """Evidência postal sanitizada, isolada por snapshot de tratamento."""

    execucao = models.ForeignKey(
        ExecucaoETL, on_delete=models.PROTECT, related_name="consultas_cep"
    )
    cep = models.CharField(max_length=8)
    resultado = models.CharField(max_length=32)
    consultado_em = models.DateTimeField(null=True, blank=True)
    tentativas = models.JSONField(default=list)
    endereco = models.JSONField(null=True, blank=True)
    versao_regra = models.CharField(max_length=32)

    class Meta:
        ordering = ["cep"]
        verbose_name = "consulta de CEP"
        verbose_name_plural = "consultas de CEP"
        constraints = [
            models.UniqueConstraint(
                fields=["execucao", "cep"], name="consulta_cep_unica_por_execucao"
            ),
        ]


class ClienteTratado(models.Model):
    class Qualidade(models.TextChoices):
        VALIDO = "valido", "Sem alertas locais"
        COM_ALERTAS = "com_alertas", "Com alertas"
        INVALIDO = "invalido", "Com dados inválidos"

    class StatusCNPJ(models.TextChoices):
        VALIDO = "valido", "Matematicamente válido"
        ESTRUTURA_INVALIDA = "estrutura_invalida", "Estrutura inválida"
        VERIFICADOR_INVALIDO = "verificador_invalido", "Verificador inválido"
        AUSENTE = "ausente", "Ausente"

    class StatusCEP(models.TextChoices):
        VALIDO_NAO_CONSULTADO = "formato_valido_nao_consultado", "Formato válido, não consultado"
        FORMATO_INVALIDO = "formato_invalido", "Formato inválido"
        VALOR_ZERADO = "valor_zerado", "Zerado"
        AUSENTE = "ausente", "Ausente"
        CONFIRMADO_API = "confirmado_api", "Confirmado pela API"
        NAO_ENCONTRADO_API = "nao_encontrado_api", "Não encontrado pela API"
        CONSULTA_INDISPONIVEL = "consulta_indisponivel", "Consulta indisponível"
        CONFLITO_GEOGRAFICO = "conflito_geografico", "Conflito geográfico"
        FONTES_DIVERGENTES = "fontes_divergentes", "Fontes divergentes"
        LIMITE_CONSULTA = "limite_consulta", "Limite de consultas atingido"

    execucao = models.ForeignKey(
        ExecucaoETL, on_delete=models.PROTECT, related_name="clientes_tratados"
    )
    registro_bruto = models.ForeignKey(
        RegistroBruto, on_delete=models.PROTECT, related_name="clientes_tratados"
    )
    consulta_cep = models.ForeignKey(
        ConsultaCEP,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="clientes_tratados",
    )
    id_cliente = models.TextField(null=True, blank=True)
    razao_social = models.TextField(null=True, blank=True)
    cnpj = models.CharField(max_length=14, null=True, blank=True)
    telefone = models.TextField(null=True, blank=True)
    email = models.TextField(null=True, blank=True)
    bairro_informado = models.TextField(null=True, blank=True, verbose_name="bairro padronizado")
    bairro_agrupamento = models.TextField(null=True, blank=True)
    cep = models.TextField(null=True, blank=True)
    cidade = models.TextField(null=True, blank=True)
    uf = models.TextField(null=True, blank=True)
    data_cadastro = models.DateField(null=True, blank=True)
    vendedor_responsavel = models.TextField(null=True, blank=True)
    status_cnpj = models.CharField(max_length=24, choices=StatusCNPJ.choices)
    status_cep = models.CharField(max_length=32, choices=StatusCEP.choices)
    status_qualidade = models.CharField(max_length=12, choices=Qualidade.choices)
    processado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["registro_bruto__numero_linha"]
        verbose_name = "cliente tratado"
        verbose_name_plural = "clientes tratados"
        constraints = [
            models.UniqueConstraint(
                fields=["execucao", "registro_bruto"], name="cliente_unico_por_execucao_bruto"
            ),
        ]

    @property
    def bairro_padronizado(self):
        return self.bairro_informado

    def __str__(self):
        return f"{self.id_cliente or 'Sem identificação'} — {self.execucao_id}"


class AlteracaoAuditada(models.Model):
    cliente = models.ForeignKey(ClienteTratado, on_delete=models.PROTECT, related_name="alteracoes")
    execucao = models.ForeignKey(ExecucaoETL, on_delete=models.PROTECT, related_name="alteracoes")
    registro_bruto = models.ForeignKey(
        RegistroBruto, on_delete=models.PROTECT, related_name="alteracoes"
    )
    campo = models.CharField(max_length=64)
    valor_original = models.JSONField(null=True, blank=True)
    valor_tratado = models.JSONField(null=True, blank=True)
    codigo_regra = models.CharField(max_length=64)
    versao_regra = models.CharField(max_length=32)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["registro_bruto__numero_linha", "id"]
        verbose_name = "alteração auditada"
        verbose_name_plural = "alterações auditadas"
        constraints = [
            models.UniqueConstraint(
                fields=["cliente", "campo", "codigo_regra", "versao_regra"],
                name="alteracao_unica_por_cliente_regra",
            ),
        ]


class ResultadoValidacao(models.Model):
    class Severidade(models.TextChoices):
        ERRO = "erro", "Erro de qualidade"
        ALERTA = "alerta", "Alerta"
        INFO = "info", "Informação"

    cliente = models.ForeignKey(ClienteTratado, on_delete=models.PROTECT, related_name="validacoes")
    execucao = models.ForeignKey(ExecucaoETL, on_delete=models.PROTECT, related_name="validacoes")
    campo = models.CharField(max_length=64)
    codigo_regra = models.CharField(max_length=64)
    resultado = models.CharField(max_length=64)
    severidade = models.CharField(max_length=8, choices=Severidade.choices)
    mensagem = models.TextField()
    detalhes = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["cliente__registro_bruto__numero_linha", "campo", "id"]
        verbose_name = "resultado de validação"
        verbose_name_plural = "resultados de validação"
        constraints = [
            models.UniqueConstraint(
                fields=["cliente", "campo", "codigo_regra"],
                name="validacao_unica_por_cliente_regra",
            ),
        ]


class EventoAuditoria(models.Model):
    """Contexto operacional; não substitui as evidências de alterações por campo."""

    class Operacao(models.TextChoices):
        ARQUIVO_RECEBIDO = "arquivo_recebido", "Arquivo recebido"
        IMPORTACAO_CONFIRMADA = "importacao_confirmada", "Importação confirmada"
        TRATAMENTO_INICIADO = "tratamento_iniciado", "Tratamento iniciado"
        TRATAMENTO_CONCLUIDO = "tratamento_concluido", "Tratamento concluído"
        REPROCESSAMENTO_SOLICITADO = "reprocessamento_solicitado", "Reprocessamento solicitado"
        EXECUCAO_FALHOU = "execucao_falhou", "Execução falhou"
        CONSULTA_CEP_SOLICITADA = "consulta_cep_solicitada", "Consulta de CEP solicitada"
        ENRIQUECIMENTO_CEP_CONCLUIDO = (
            "enriquecimento_cep_concluido",
            "Enriquecimento de CEP concluído",
        )
        CORRECAO_APROVADA = "correcao_aprovada", "Correção aprovada"
        CORRECAO_REJEITADA = "correcao_rejeitada", "Correção rejeitada"
        ANALISE_IA_SOLICITADA = "analise_ia_solicitada", "Análise por IA solicitada"
        SUGESTAO_IA_REGISTRADA = "sugestao_ia_registrada", "Sugestão de IA registrada"
        REGISTRO_INSERIDO = "registro_inserido", "Registro inserido"
        VALOR_ALTERADO = "valor_alterado", "Valor alterado"
        EXCLUSAO_LOGICA = "exclusao_logica", "Exclusão lógica"

    class Origem(models.TextChoices):
        USUARIO = "usuario", "Usuário"
        SISTEMA = "sistema", "Sistema"
        IA = "ia", "IA"

    class Resultado(models.TextChoices):
        SOLICITADO = "solicitado", "Solicitado"
        INICIADO = "iniciado", "Iniciado"
        SUCESSO = "sucesso", "Sucesso"
        COM_ALERTAS = "com_alertas", "Com alertas"
        FALHA = "falha", "Falha"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    operacao = models.CharField(max_length=40, choices=Operacao.choices)
    origem = models.CharField(max_length=8, choices=Origem.choices)
    usuario_iniciador = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eventos_auditoria_iniciados",
    )
    usuario_decisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eventos_auditoria_decididos",
    )
    arquivo = models.ForeignKey(
        ArquivoImportado,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eventos_auditoria",
    )
    execucao = models.ForeignKey(
        ExecucaoETL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eventos_auditoria",
    )
    evento_origem = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eventos_derivados",
    )
    entidade = models.CharField(
        max_length=24,
        blank=True,
        choices=[
            ("arquivo_importado", "Arquivo importado"),
            ("execucao_etl", "Execução ETL"),
            ("cliente_tratado", "Cliente tratado"),
        ],
    )
    registro_id = models.CharField(max_length=64, blank=True)
    resultado = models.CharField(max_length=12, choices=Resultado.choices)
    codigo_regra = models.CharField(max_length=64, blank=True)
    versao_regra = models.CharField(max_length=32, blank=True)
    metadados = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-criado_em", "-id"]
        verbose_name = "evento de auditoria"
        verbose_name_plural = "eventos de auditoria"
        default_permissions = ("view",)
        permissions = [
            ("view_all_audit", "Pode consultar auditoria de todos os proprietários"),
        ]
        indexes = [
            models.Index(fields=["operacao", "-criado_em"], name="auditoria_operacao_data_idx"),
            models.Index(
                fields=["usuario_iniciador", "-criado_em"], name="auditoria_iniciador_data_idx"
            ),
        ]

    def __str__(self):
        return f"{self.get_operacao_display()} — {self.pk}"
