"""Contratos HTTP; regras de domínio continuam em etl.services.review."""

from collections.abc import Mapping

from rest_framework import serializers

from apps.etl.models import DecisaoRevisao, PendenciaRevisao

from .common import UserSummarySerializer


class StrictSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if isinstance(data, Mapping) and set(data) - set(self.fields):
            raise serializers.ValidationError(
                {"non_field_errors": ["Campos não permitidos na requisição."]}
            )
        return super().to_internal_value(data)


class StrictTextField(serializers.CharField):
    def to_internal_value(self, data):
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class PropostaInputSerializer(StrictSerializer):
    valores_propostos = serializers.DictField(
        child=StrictTextField(max_length=10000, trim_whitespace=False), allow_empty=False
    )


class DecisaoInputSerializer(StrictSerializer):
    resultado = serializers.ChoiceField(choices=DecisaoRevisao.Resultado.choices)
    justificativa = StrictTextField(max_length=2000, trim_whitespace=False)


class PendenciaFilterSerializer(StrictSerializer):
    situacao = serializers.ChoiceField(choices=PendenciaRevisao.Situacao.choices, required=False)
    origem = serializers.ChoiceField(choices=PendenciaRevisao.Origem.choices, required=False)
    campo = serializers.CharField(max_length=64, required=False)
    # O paginator existente mantém a semântica 404 de páginas inválidas.
    page = serializers.CharField(required=False)


class EvidenciaSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    campo = serializers.CharField(read_only=True)
    codigo_regra = serializers.CharField(read_only=True)
    severidade = serializers.CharField(read_only=True)
    mensagem = serializers.CharField(read_only=True)


class DecisaoSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    pendencia_id = serializers.UUIDField(read_only=True)
    usuario = UserSummarySerializer(read_only=True)
    resultado = serializers.CharField(read_only=True)
    justificativa = serializers.CharField(read_only=True)
    decidido_em = serializers.DateTimeField(read_only=True)
    valores_anteriores = serializers.JSONField(read_only=True)
    valores_aprovados = serializers.JSONField(read_only=True)
    validacao_aprovacao = serializers.JSONField(read_only=True)
    versao_regras = serializers.CharField(read_only=True)
    evento_id = serializers.UUIDField(read_only=True)


class PendenciaSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    execucao_id = serializers.UUIDField(read_only=True)
    cliente_id = serializers.IntegerField(read_only=True)
    registro_bruto_id = serializers.IntegerField(read_only=True)
    validacao_origem = EvidenciaSerializer(read_only=True)
    consulta_cep_id = serializers.IntegerField(read_only=True, allow_null=True)
    origem = serializers.CharField(read_only=True)
    campos = serializers.JSONField(read_only=True)
    valores_anteriores = serializers.SerializerMethodField()
    valores_propostos = serializers.JSONField(read_only=True)
    proposta_por = UserSummarySerializer(read_only=True, allow_null=True)
    situacao = serializers.CharField(read_only=True)
    versao_contrato = serializers.CharField(read_only=True)
    criado_em = serializers.DateTimeField(read_only=True)
    decisao = DecisaoSerializer(read_only=True, allow_null=True)

    def get_valores_anteriores(self, pending):
        # A fila não precisa expor os demais campos do contexto interno do serviço.
        return {field: pending.valores_anteriores.get(field) for field in pending.campos}
