"""Contexto explícito de autorização para operações sobre uma importação.

Este módulo centraliza a decisão entre propriedade autenticada e credencial
temporária. Não altera permissões REST nem regras de negócio dos serviços ETL.
"""

from dataclasses import dataclass, field
from typing import Literal

from django.core.exceptions import PermissionDenied

from apps.etl.models import ArquivoImportado
from apps.etl.services.temporary_import_access import get_temporary_import


@dataclass(frozen=True)
class ImportAccessContext:
    """Representa uma autorização validada para um único arquivo e uma operação."""

    arquivo: ArquivoImportado
    usuario: object | None
    modalidade: Literal["autenticada", "temporaria"]
    _secret: str | None = field(default=None, repr=False, compare=False)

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
        return cls(
            arquivo=arquivo,
            usuario=None,
            modalidade="temporaria",
            _secret=secret,
        )

    def assert_file(self, arquivo):
        """Revalida a autorização e impede reutilizar o contexto em outro arquivo."""
        if arquivo is None or arquivo.pk != self.arquivo.pk:
            raise PermissionDenied

        if self.modalidade == "autenticada":
            if (
                self.usuario is None
                or not getattr(self.usuario, "is_authenticated", False)
                or self.usuario.pk is None
                or arquivo.usuario_id != self.usuario.pk
            ):
                raise PermissionDenied
        elif self.modalidade == "temporaria":
            # Revalida expiração, revogação, reivindicação e segredo em cada operação.
            if not self._secret:
                raise PermissionDenied
            authorized_file = get_temporary_import(arquivo.pk, self._secret)
            if authorized_file.pk != arquivo.pk or arquivo.usuario_id is not None:
                raise PermissionDenied
        else:
            raise PermissionDenied

        return arquivo
