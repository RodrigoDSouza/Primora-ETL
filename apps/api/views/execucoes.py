from django.db.models import F, Prefetch
from rest_framework import generics

from apps.api.serializers.execucoes import ExecucaoSerializer
from apps.etl.models import EventoAuditoria, ExecucaoETL

from .base import OwnedReadOnlyMixin, UUIDLookupMixin


class ExecucaoQuerysetMixin:
    serializer_class = ExecucaoSerializer

    def get_base_queryset(self):
        return ExecucaoETL.objects.filter(arquivo__usuario=self.request.user)

    def get_identity_events(self):
        return (
            EventoAuditoria.objects.filter(
                arquivo_id=F("execucao__arquivo_id"),
                operacao__in=[
                    EventoAuditoria.Operacao.IMPORTACAO_CONFIRMADA,
                    EventoAuditoria.Operacao.EXECUCAO_FALHOU,
                    EventoAuditoria.Operacao.TRATAMENTO_INICIADO,
                ],
            )
            .select_related("usuario_iniciador")
            .order_by("criado_em", "pk")
        )

    def get_queryset(self):
        return (
            self.get_base_queryset()
            .select_related("arquivo")
            .prefetch_related(
                Prefetch(
                    "eventos_auditoria",
                    queryset=self.get_identity_events(),
                    to_attr="api_identity_events",
                )
            )
            .order_by("-iniciado_em", "-pk")
        )


class ExecucaoListView(OwnedReadOnlyMixin, ExecucaoQuerysetMixin, generics.ListAPIView):
    pass


class ExecucaoDetailView(
    OwnedReadOnlyMixin, ExecucaoQuerysetMixin, UUIDLookupMixin, generics.RetrieveAPIView
):
    pass
