from rest_framework import serializers

from apps.etl.models import EventoAuditoria

from .common import UserSummarySerializer


class PublicAuditChoiceField(serializers.Field):
    """Legacy free text must not become a public operation or result."""

    def __init__(self, choices, **kwargs):
        self.allowed = frozenset(choices)
        super().__init__(read_only=True, **kwargs)

    def to_representation(self, value):
        return value if value in self.allowed else None


class EventoAuditoriaSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    criado_em = serializers.DateTimeField(read_only=True)
    operacao = PublicAuditChoiceField(EventoAuditoria.Operacao.values)
    origem = PublicAuditChoiceField(EventoAuditoria.Origem.values)
    resultado = PublicAuditChoiceField(EventoAuditoria.Resultado.values)
    arquivo_id = serializers.UUIDField(read_only=True, allow_null=True)
    execucao_id = serializers.SerializerMethodField()
    usuario_iniciador = UserSummarySerializer(read_only=True, allow_null=True)
    usuario_decisor = UserSummarySerializer(read_only=True, allow_null=True)
    evento_origem_id = serializers.SerializerMethodField()

    def get_execucao_id(self, event):
        # Even globally authorized readers do not receive inconsistent references.
        if event.execucao_id and event.execucao.arquivo_id == event.arquivo_id:
            return str(event.execucao_id)
        return None

    def get_evento_origem_id(self, event):
        return str(event.evento_origem_id) if event.api_origin_visible else None
