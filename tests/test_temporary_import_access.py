from datetime import timedelta

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from apps.etl.models import AcessoTemporarioImportacao, ArquivoImportado, ExecucaoETL
from apps.etl.services.temporary_import_access import (
    claim_temporary_import,
    get_temporary_import,
    issue_temporary_access,
    revoke_temporary_access,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def temporary_file():
    return ArquivoImportado.objects.create(
        usuario=None,
        nome_original="clientes-temporarios.csv",
        formato="csv",
        tamanho_bytes=10,
        sha256="a" * 64,
        arquivo="privado/temporario.csv",
    )


def test_issue_stores_only_a_hash_and_grants_access_to_the_matching_file(temporary_file):
    secret = issue_temporary_access(temporary_file)
    access = AcessoTemporarioImportacao.objects.get(arquivo=temporary_file)

    assert len(secret) >= 40
    assert access.segredo_hash != secret
    assert len(access.segredo_hash) == 64
    assert access.expira_em > timezone.now()
    assert get_temporary_import(temporary_file.pk, secret) == temporary_file


def test_uuid_without_secret_and_wrong_secret_do_not_authorize(temporary_file):
    secret = issue_temporary_access(temporary_file)

    with pytest.raises(PermissionDenied):
        get_temporary_import(temporary_file.pk, "")
    with pytest.raises(PermissionDenied):
        get_temporary_import(temporary_file.pk, "segredo-incorreto")
    with pytest.raises(PermissionDenied):
        get_temporary_import("00000000-0000-0000-0000-000000000000", secret)


def test_expired_temporary_access_is_rejected(temporary_file):
    secret = issue_temporary_access(temporary_file)
    AcessoTemporarioImportacao.objects.filter(arquivo=temporary_file).update(
        expira_em=timezone.now() - timedelta(seconds=1)
    )

    with pytest.raises(PermissionDenied):
        get_temporary_import(temporary_file.pk, secret)


def test_claim_assigns_file_and_existing_anonymous_executions_to_authenticated_owner(
    temporary_file, user
):
    secret = issue_temporary_access(temporary_file)
    execution = ExecucaoETL.objects.create(arquivo=temporary_file, usuario=None)

    claimed = claim_temporary_import(temporary_file.pk, secret, user)

    temporary_file.refresh_from_db()
    execution.refresh_from_db()
    access = AcessoTemporarioImportacao.objects.get(arquivo=temporary_file)

    assert claimed.pk == temporary_file.pk
    assert temporary_file.usuario_id == user.pk
    assert execution.usuario_id == user.pk
    assert access.vinculado_por_id == user.pk
    assert access.vinculado_em is not None
    with pytest.raises(PermissionDenied):
        get_temporary_import(temporary_file.pk, secret)


def test_claim_is_idempotent_for_the_same_user_but_not_transferable(
    temporary_file, user, other_user
):
    secret = issue_temporary_access(temporary_file)

    first = claim_temporary_import(temporary_file.pk, secret, user)
    second = claim_temporary_import(temporary_file.pk, secret, user)

    assert first.pk == second.pk
    with pytest.raises(PermissionDenied):
        claim_temporary_import(temporary_file.pk, secret, other_user)


def test_invalid_secret_does_not_claim_or_change_owner(temporary_file, user):
    secret = issue_temporary_access(temporary_file)

    with pytest.raises(PermissionDenied):
        claim_temporary_import(temporary_file.pk, f"{secret}-alterado", user)

    temporary_file.refresh_from_db()
    assert temporary_file.usuario_id is None
    assert AcessoTemporarioImportacao.objects.get(arquivo=temporary_file).vinculado_em is None


def test_revocation_invalidates_access_without_deleting_the_file(temporary_file):
    secret = issue_temporary_access(temporary_file)

    assert revoke_temporary_access(temporary_file.pk) is True
    assert revoke_temporary_access(temporary_file.pk) is False
    assert ArquivoImportado.objects.filter(pk=temporary_file.pk).exists()
    with pytest.raises(PermissionDenied):
        get_temporary_import(temporary_file.pk, secret)


def test_owned_file_cannot_receive_an_anonymous_temporary_credential(user, upload_file):
    from apps.etl.services.imports import receive_upload

    document = receive_upload(user=user, uploaded_file=upload_file())

    with pytest.raises(PermissionDenied):
        issue_temporary_access(document)


def test_temporary_credential_lifetime_is_bounded(temporary_file):
    with pytest.raises(ValidationError):
        issue_temporary_access(temporary_file, ttl=timedelta(days=8))
