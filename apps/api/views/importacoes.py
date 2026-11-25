from rest_framework import generics

from apps.api.serializers.importacoes import ImportacaoDetailSerializer, ImportacaoSerializer
from apps.etl.models import ArquivoImportado

from .base import OwnedReadOnlyMixin, UUIDLookupMixin


class ImportacaoQuerysetMixin:
    serializer_class = ImportacaoSerializer

    def get_queryset(self):
        return (
            ArquivoImportado.objects.filter(usuario=self.request.user)
            .select_related("usuario")
            .order_by("-enviado_em", "-pk")
        )


class ImportacaoListView(OwnedReadOnlyMixin, ImportacaoQuerysetMixin, generics.ListAPIView):
    pass


class ImportacaoDetailView(
    OwnedReadOnlyMixin, ImportacaoQuerysetMixin, UUIDLookupMixin, generics.RetrieveAPIView
):
    serializer_class = ImportacaoDetailSerializer
