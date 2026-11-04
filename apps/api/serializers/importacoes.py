from rest_framework import serializers

from .common import UserSummarySerializer


class ImportacaoReferenceSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    nome_original = serializers.CharField(read_only=True)


class ImportacaoSerializer(ImportacaoReferenceSerializer):
    formato = serializers.CharField(read_only=True)
    status_validacao = serializers.CharField(read_only=True)
    enviado_em = serializers.DateTimeField(read_only=True)
    responsavel = UserSummarySerializer(source="usuario", read_only=True)
    total_linhas = serializers.IntegerField(read_only=True)
