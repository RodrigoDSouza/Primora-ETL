"""Explicit public Gold projection; internal evidence and messages stay private."""

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.api.serializers.processamento import StrictBooleanField
from apps.api.serializers.revisao import StrictSerializer
from apps.etl.services import exports, gold
from apps.etl.services.readers import REQUIRED_COLUMNS

VALUE_FIELDS = (*REQUIRED_COLUMNS, "bairro_agrupamento")
INDICATOR_FIELDS = (
    "total_registros",
    "elegiveis",
    "nao_elegiveis",
    "registros_com_erros",
    "registros_com_alertas",
    "pendencias_abertas",
    "decisoes_consideradas",
    "decisoes_aprovadas_aplicadas",
    "decisoes_rejeitadas",
    "decisoes_inaplicaveis",
)
PUBLIC_CODES = (
    gold.LOCAL_CODES
    | gold.POSTAL_CODES
    | {
        "GOLD_PREENCHIMENTO_NAO_APLICADO",
        "GOLD_EVIDENCIA_POSTAL_INVALIDA",
        "GOLD_EVIDENCIA_POSTAL_AUSENTE",
        "GOLD_DECISAO_INAPLICAVEL",
        "GOLD_PENDENCIA_ABERTA",
    }
)


class GoldFilterSerializer(StrictSerializer):
    cliente = serializers.CharField(max_length=255, trim_whitespace=False, required=False)
    elegivel = serializers.ChoiceField(choices=("true", "false"), required=False)
    page = serializers.RegexField(
        r"\A[0-9]+\Z", max_length=10, trim_whitespace=False, required=False
    )

    def validate_page(self, value):
        if int(value) < 1:
            raise serializers.ValidationError("Informe uma pagina inteira positiva.")
        return int(value)


class ExportInputSerializer(StrictSerializer):
    formato = serializers.ChoiceField(choices=tuple(exports.CONTENT_TYPES))
    sha256_gold = serializers.RegexField(r"\A[0-9a-f]{64}\Z", trim_whitespace=False)
    somente_elegiveis = StrictBooleanField()


class GoldValuesSerializer(serializers.Serializer):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in VALUE_FIELDS:
            self.fields[field] = serializers.CharField(read_only=True, allow_null=True)


class GoldReasonSerializer(serializers.Serializer):
    campo = serializers.SerializerMethodField()
    codigo = serializers.SerializerMethodField()

    def get_campo(self, issue):
        field = issue.get("campo")
        return field if field in (*VALUE_FIELDS, "revisao") else None

    def get_codigo(self, issue):
        code = issue.get("codigo")
        return code if code in PUBLIC_CODES else "REGRA_NAO_PUBLICADA"


class GoldRecordSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(read_only=True)
    numero_linha = serializers.IntegerField(read_only=True)
    valores_efetivos = GoldValuesSerializer(read_only=True)
    status_cnpj = serializers.CharField(read_only=True)
    status_cep = serializers.CharField(read_only=True)
    elegivel = serializers.BooleanField(read_only=True)
    motivos_nao_elegibilidade = GoldReasonSerializer(many=True, read_only=True)


def public_export_projection(projection, *, expected_sha256):
    """Project identifiers, never cadastral values; preserve the validated source cut."""
    if projection["sha256_projecao"] != expected_sha256:
        raise DjangoValidationError("A referencia Gold mudou durante a exportacao.")
    return {
        **projection,
        "registros": [
            {
                **record,
                "motivos_nao_elegibilidade": list(
                    GoldReasonSerializer(record["motivos_nao_elegibilidade"], many=True).data
                ),
            }
            for record in projection["registros"]
        ],
    }
