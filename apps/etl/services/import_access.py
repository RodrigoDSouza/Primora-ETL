"""Contexto explícito de autorização para operações sobre uma importação.

Este módulo centraliza a decisão entre propriedade autenticada e credencial
temporária. Não altera permissões REST nem regras de negócio dos serviços ETL.
"""

from dataclasses import dataclass
from typing import Literal

from django.core.exceptions import PermissionDenied

from apps.etl.models import ArquivoImportado
from apps.etl.services.temporary_import_access import get_temporary_import


@dataclass(frozen=True)
class ImportAccessContext:
    """Representa uma autorização já validada para um único arquivo."""

    arquivo: ArquivoImportado
    usuario: object | None
    modalidade: Literal["autenticada", "temporaria"]

    @classmethod
    def for_authenticated_user(cls, *, arquivo, user):
        """Autoriza somente o proprietário autenticado do arquivo."""
        if (
            user is None
            or not getattr(user, "is_authenticated", False)
            or user.pk is None
            or arquivo.usuario_id != user.pk
        ):
            raise PermissionDenied
        return cls(arquivo=arquivo, usuario=user, modalidade="autenticada")

    @classmethod
    def for_temporary_secret(cls, *, arquivo_id, secret):
        """Resolve a credencial temporária e limita o contexto ao arquivo validado."""
        arquivo = get_temporary_import(arquivo_id, secret)
        if arquivo.usuario_id is not None:
            raise PermissionDenied
        return cls(arquivo=arquivo, usuario=None, modalidade="temporaria")

    def assert_file(self, arquivo):
        """Impede reutilizar o contexto para outro arquivo."""
        if arquivo is None or arquivo.pk != self.arquivo.pk:
            raise PermissionDenied
        if self.modalidade == "autenticada":
            if self.usuario is None or arquivo.usuario_id != self.usuario.pk:
                raise PermissionDenied
        elif arquivo.usuario_id is not None:
            # Uma credencial temporária deixa de autorizar após a reivindicação.
            raise PermissionDenied
        return arquivo
