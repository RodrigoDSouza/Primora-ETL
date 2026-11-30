"""Contratos de processamento e snapshots persistidos."""

from rest_framework import serializers

from apps.etl.models import AlteracaoAuditada, ClienteTratado, ExecucaoETL, ResultadoValidacao
from apps.etl.services.failures import execution_failure_code
from apps.etl.services.readers import REQUIRED_COLUMNS

from .revisao import PendenciaSerializer, StrictSerializer

PUBLIC_ERRORS = {
    "falha_tecnica": "Não foi possível concluir o processamento.",
    "dependencia_indisponivel": "Serviço temporariamente indisponível.",
    "reprocessamento_exigido": "A tentativa anterior falhou. Solicite reprocessamento explícito.",
    "referencia_desatualizada": "A referência não corresponde à última rodada de processamento.",
    "estado_incompativel": "Confirme a importação antes de processar ou verifique seu estado atual.",
    "processamento_em_andamento": "Já existe uma operação em andamento para este arquivo.",
}
PUBLIC_METRICS = (
    "recebidos",
    "tratados",
    "registros_com_alertas",
    "cnpj_validos",
    "cnpj_invalidos",
    "cnpj_ausentes",
    "ceps_com_problemas",
    "datas_inconsistentes",
    "campos_normalizados",
)
PUBLIC_CEP_METRICS = (
    "requisicoes",
    "ceps_distintos",
    "consultas_com_tentativas",
    "bairros_preenchidos",
)


def public_error(code):
    return {"codigo": code, "mensagem": PUBLIC_ERRORS[code]}


def public_counts(data, fields):
    if not isinstance(data, dict):
        return {}
    return {key: data[key] for key in fields if type(data.get(key)) is int and data[key] >= 0}


class StrictBooleanField(serializers.BooleanField):
    def to_internal_value(self, data):
        if type(data) is not bool:
            self.fail("invalid", input=data)
        return data


class ProcessamentoInputSerializer(StrictSerializer):
    reprocessar = StrictBooleanField(default=False)
    execucao_anterior_id = serializers.UUIDField(required=False)

    def validate(self, attrs):
        if attrs["reprocessar"] != ("execucao_anterior_id" in attrs):
            raise serializers.ValidationError(
                "Reprocessar exige execucao_anterior_id; processamento inicial não aceita esse campo."
            )
        return attrs


class ResultadoExecucaoSerializer(serializers.ModelSerializer):
    metricas = serializers.SerializerMethodField()
    erro = serializers.SerializerMethodField()

    def get_metricas(self, execution):
        data = execution.metricas
        counts = public_counts(data, PUBLIC_METRICS)
        if isinstance(data, dict):
            cep = public_counts(data.get("cep"), PUBLIC_CEP_METRICS)
            if cep:
                counts["cep"] = cep
        return counts

    def get_erro(self, execution):
        if execution.status != ExecucaoETL.Status.FALHOU:
            return None
        return public_error(execution_failure_code(execution))

    class Meta:
        model = ExecucaoETL
        fields = (
            "id",
            "arquivo_id",
            "execucao_origem_id",
            "tipo",
            "status",
            "versao_regras",
            "iniciado_em",
            "finalizado_em",
            "total_linhas",
            "metricas",
            "erro",
        )
        read_only_fields = fields


class AlteracaoSerializer(serializers.ModelSerializer):
    valor_original = serializers.SerializerMethodField()
    valor_tratado = serializers.SerializerMethodField()

    def get_valor_original(self, change):
        return self.public_value(change.valor_original)

    def get_valor_tratado(self, change):
        return self.public_value(change.valor_tratado)

    @staticmethod
    def public_value(value):
        # Evidência de campo cadastral é escalar; JSON técnico arbitrário não sai.
        return value if value is None or type(value) in {str, int, float, bool} else None

    class Meta:
        model = AlteracaoAuditada
        fields = (
            "id",
            "campo",
            "valor_original",
            "valor_tratado",
            "codigo_regra",
            "versao_regra",
            "criado_em",
        )


class ValidacaoSerializer(serializers.ModelSerializer):
    detalhes = serializers.SerializerMethodField()

    def get_detalhes(self, validation):
        # Nenhum detalhe JSON livre tem contrato público nesta entrega.
        return {}

    class Meta:
        model = ResultadoValidacao
        fields = (
            "id",
            "campo",
            "codigo_regra",
            "resultado",
            "severidade",
            "mensagem",
            "detalhes",
        )


class ClienteResultadoSerializer(serializers.ModelSerializer):
    alteracoes = AlteracaoSerializer(many=True, read_only=True)
    validacoes = ValidacaoSerializer(many=True, read_only=True)
    pendencias_revisao = serializers.SerializerMethodField()

    def get_pendencias_revisao(self, client) -> list[dict]:
        # O queryset é pré-carregado e validado pelo endpoint de resultados.
        pendencies = getattr(client, "api_pendencias", [])
        return PendenciaSerializer(pendencies, many=True).data

    class Meta:
        model = ClienteTratado
        fields = (
            "id",
            "execucao_id",
            "registro_bruto_id",
            "id_cliente",
            "razao_social",
            "cnpj",
            "telefone",
            "email",
            "bairro_informado",
            "bairro_agrupamento",
            "cep",
            "cidade",
            "uf",
            "data_cadastro",
            "vendedor_responsavel",
            "status_cnpj",
            "status_cep",
            "status_qualidade",
            "processado_em",
            "alteracoes",
            "validacoes",
            "pendencias_revisao",
        )


class RegistroResultadoSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    execucao_id = serializers.UUIDField(read_only=True)
    numero_linha = serializers.IntegerField(read_only=True)
    dados_originais = serializers.SerializerMethodField()
    status_leitura = serializers.CharField(read_only=True)
    tratado = serializers.SerializerMethodField()

    def get_dados_originais(self, raw):
        if not isinstance(raw.dados_originais, dict):
            return {}
        return {
            key: value
            for key, value in raw.dados_originais.items()
            if key in REQUIRED_COLUMNS and (value is None or type(value) in {str, int, float, bool})
        }

    def get_tratado(self, raw):
        clients = raw.api_tratados
        return ClienteResultadoSerializer(clients[0]).data if clients else None
