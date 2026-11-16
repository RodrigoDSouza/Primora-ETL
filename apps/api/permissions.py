from rest_framework.permissions import BasePermission

from apps.etl.models import ArquivoImportado, ExecucaoETL, PendenciaRevisao, ResultadoValidacao


class IsResourceOwner(BasePermission):
    """A permissão global de auditoria não amplia esta API de importações."""

    def has_object_permission(self, request, view, obj):
        if isinstance(obj, ArquivoImportado):
            owner_id = obj.usuario_id
        elif isinstance(obj, ExecucaoETL):
            owner_id = obj.arquivo.usuario_id
        elif isinstance(obj, (PendenciaRevisao, ResultadoValidacao)):
            owner_id = obj.execucao.arquivo.usuario_id
        else:
            return False
        return owner_id == request.user.pk
