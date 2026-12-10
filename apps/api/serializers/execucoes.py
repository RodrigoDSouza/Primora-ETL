from rest_framework import serializers

from apps.etl.models import EventoAuditoria, ExecucaoETL

from .common import UserSummarySerializer
from .importacoes import ImportacaoReferenceSerializer


def canonical_events(execution):
    """Somente evidências da operação inicial, nunca o proprietário como palpite."""
    operations = (
        {
            EventoAuditoria.Operacao.IMPORTACAO_CONFIRMADA,
            EventoAuditoria.Operacao.EXECUCAO_FALHOU,
        }
        if execution.tipo == ExecucaoETL.Tipo.IMPORTACAO
        else {EventoAuditoria.Operacao.TRATAMENTO_INICIADO}
    )
    return [
        event
        for event in execution.api_identity_events
        if event.arquivo_id == execution.arquivo_id and event.operacao in operations
    ]


def known_requester(events):
    # Evidências conflitantes ou sem iniciador não autorizam preencher lacunas.
    identities = {event.usuario_iniciador_id for event in events}
    if len(identities) == 1 and None not in identities:
        return events[0].usuario_iniciador
    return None


class ExecucaoSerializer(serializers.Serializer):
    id = serializers.UUIDField(read_only=True)
    arquivo = ImportacaoReferenceSerializer(read_only=True)
    tipo = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)
    iniciado_em = serializers.DateTimeField(read_only=True)
    finalizado_em = serializers.DateTimeField(read_only=True, allow_null=True)
    usuario_solicitante = serializers.SerializerMethodField()
    executor = serializers.SerializerMethodField()
    total_linhas = serializers.IntegerField(read_only=True)
    versao_regras = serializers.CharField(read_only=True)

    def get_usuario_solicitante(self, execution):
        requester = known_requester(canonical_events(execution))
        return UserSummarySerializer(requester).data if requester is not None else None

    def get_executor(self, execution):
        events = canonical_events(execution)
        origins = {event.origem for event in events}
        if origins == {EventoAuditoria.Origem.SISTEMA}:
            return {"tipo": "sistema", "nome_exibicao": "Sistema ETL"}
        if origins == {EventoAuditoria.Origem.USUARIO}:
            requester = known_requester(events)
            if requester is not None:
                return {
                    "tipo": "usuario",
                    "nome_exibicao": requester.get_full_name().strip() or requester.get_username(),
                }
        return None
