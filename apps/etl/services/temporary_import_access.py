"""Credenciais efêmeras para acessar uma importação antes do login.

O segredo em texto claro é entregue uma única vez ao chamador e nunca persistido.
"""

import hashlib
import hmac
import secrets
from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.etl.models import AcessoTemporarioImportacao, ArquivoImportado, ExecucaoETL

DEFAULT_ACCESS_TTL = timedelta(hours=24)


def _digest_secret(secret):
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _authenticated_user(user):
    if user is None or not getattr(user, "is_authenticated", False) or user.pk is None:
        raise PermissionDenied
    return user


@transaction.atomic
def issue_temporary_access(arquivo, *, ttl=DEFAULT_ACCESS_TTL):
    """Emite ou substitui a credencial de um arquivo ainda sem proprietário."""
    arquivo = ArquivoImportado.objects.select_for_update().get(pk=arquivo.pk)
    if arquivo.usuario_id is not None:
        raise PermissionDenied
    if not isinstance(ttl, timedelta) or ttl <= timedelta(0) or ttl > timedelta(days=7):
        raise ValidationError("A validade do acesso temporário deve ser de até sete dias.")

    secret = secrets.token_urlsafe(32)
    access, _ = AcessoTemporarioImportacao.objects.select_for_update().get_or_create(
        arquivo=arquivo,
        defaults={
            "segredo_hash": _digest_secret(secret),
            "expira_em": timezone.now() + ttl,
        },
    )
    if access.segredo_hash != _digest_secret(secret):
        if access.vinculado_em is not None:
            raise PermissionDenied
        access.segredo_hash = _digest_secret(secret)
        access.expira_em = timezone.now() + ttl
        access.revogado_em = None
        access.vinculado_por = None
        access.vinculado_em = None
        access.save(
            update_fields=[
                "segredo_hash",
                "expira_em",
                "revogado_em",
                "vinculado_por",
                "vinculado_em",
            ]
        )
    return secret


def get_temporary_import(arquivo_id, secret):
    """Autoriza somente o recurso cujo segredo temporário válido foi apresentado."""
    if not isinstance(secret, str) or not secret or len(secret) > 128:
        raise PermissionDenied
    access = (
        AcessoTemporarioImportacao.objects.select_related("arquivo")
        .filter(arquivo_id=arquivo_id)
        .first()
    )
    if access is None:
        raise PermissionDenied
    if (
        access.revogado_em is not None
        or access.vinculado_em is not None
        or access.expira_em <= timezone.now()
        or not hmac.compare_digest(access.segredo_hash, _digest_secret(secret))
    ):
        raise PermissionDenied
    if access.arquivo.usuario_id is not None:
        raise PermissionDenied
    return access.arquivo


@transaction.atomic
def claim_temporary_import(arquivo_id, secret, user):
    """Vincula a importação ao usuário autenticado e invalida o segredo atomicamente."""
    user = _authenticated_user(user)
    access = (
        AcessoTemporarioImportacao.objects.select_for_update()
        .select_related("arquivo")
        .filter(arquivo_id=arquivo_id)
        .first()
    )
    if access is None:
        raise PermissionDenied

    arquivo = access.arquivo
    if access.vinculado_em is not None:
        if access.vinculado_por_id == user.pk and arquivo.usuario_id == user.pk:
            return arquivo
        raise PermissionDenied

    if (
        access.revogado_em is not None
        or access.expira_em <= timezone.now()
        or not isinstance(secret, str)
        or not secret
        or len(secret) > 128
        or not hmac.compare_digest(access.segredo_hash, _digest_secret(secret))
        or arquivo.usuario_id not in (None, user.pk)
    ):
        raise PermissionDenied

    if arquivo.usuario_id is None:
        arquivo.usuario = user
        arquivo.save(update_fields=["usuario"])

    # Execuções temporárias passam a ter o mesmo proprietário do arquivo.
    ExecucaoETL.objects.filter(arquivo=arquivo, usuario__isnull=True).update(usuario=user)

    access.vinculado_por = user
    access.vinculado_em = timezone.now()
    access.save(update_fields=["vinculado_por", "vinculado_em"])
    return arquivo


@transaction.atomic
def revoke_temporary_access(arquivo_id):
    """Revoga o acesso temporário sem apagar a trilha ou o arquivo original."""
    access = (
        AcessoTemporarioImportacao.objects.select_for_update()
        .filter(arquivo_id=arquivo_id)
        .first()
    )
    if access is None or access.vinculado_em is not None or access.revogado_em is not None:
        return False
    access.revogado_em = timezone.now()
    access.save(update_fields=["revogado_em"])
    return True
