"""Vinculação autenticada de uma importação temporária à conta do usuário."""

from uuid import UUID

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.db import DatabaseError
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.views.importacao_commands import import_payload
from apps.etl.services.temporary_import_access import claim_temporary_import


class ImportacaoVincularTemporariaView(APIView):
    """Reivindica uma importação anônima após autenticação do proprietário."""

    permission_classes = [IsAuthenticated]
    http_method_names = ["post", "options"]

    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def post(self, request, pk):
        try:
            identifier = UUID(str(pk))
        except (ValueError, TypeError, AttributeError):
            raise NotFound() from None

        secret = request.headers.get("X-Import-Access", "")
        try:
            arquivo = claim_temporary_import(
                arquivo_id=identifier,
                secret=secret,
                user=request.user,
            )
        except DjangoPermissionDenied:
            raise PermissionDenied(
                "Credencial temporária inválida, expirada ou já vinculada a outra conta."
            ) from None
        except DatabaseError:
            return Response(
                {"detail": "Não foi possível vincular a importação. Tente novamente."},
                status=503,
            )

        response = Response({**import_payload(arquivo), "vinculada": True})
        response["Cache-Control"] = "no-store, private"
        response["Pragma"] = "no-cache"
        return response
