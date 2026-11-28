import pytest
from django.core.exceptions import PermissionDenied

from apps.etl.models import ArquivoImportado
from apps.etl.services.import_access import ImportAccessContext
from apps.etl.services.temporary_import_access import (
    issue_temporary_access,
    revoke_temporary_access,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def anonymous_file():
    return ArquivoImportado.objects.create(
        usuario=None,
        nome_original="clientes-temporarios.csv",
        formato="csv",
        tamanho_bytes=10,
        sha256="b" * 64,
        arquivo="privado/contexto-temporario.csv",
    )


def test_authenticated_context_requires_the_resource_owner(user, upload_file):
    from apps.etl.services.imports import receive_upload

    arquivo = receive_upload(user=user, uploaded_file=upload_file())

    context = ImportAccessContext.for_authenticated_user(arquivo=arquivo, user=user)

    assert context.modalidade == "autenticada"
    assert context.usuario == user
    assert context.assert_file(arquivo) == arquivo


def test_authenticated_context_rejects_non_owner(user, other_user, upload_file):
    from apps.etl.services.imports import receive_upload

    arquivo = receive_upload(user=user, uploaded_file=upload_file())

    with pytest.raises(PermissionDenied):
        ImportAccessContext.for_authenticated_user(arquivo=arquivo, user=other_user)


def test_authenticated_context_rejects_anonymous_user(anonymous_file):
    with pytest.raises(PermissionDenied):
        ImportAccessContext.for_authenticated_user(arquivo=anonymous_file, user=None)


def test_temporary_context_is_scoped_to_the_secret_file(anonymous_file):
    secret = issue_temporary_access(anonymous_file)

    context = ImportAccessContext.for_temporary_secret(
        arquivo_id=anonymous_file.pk,
        secret=secret,
    )

    assert context.modalidade == "temporaria"
    assert context.usuario is None
    assert context.arquivo.pk == anonymous_file.pk
    assert context.assert_file(anonymous_file) == anonymous_file


def test_temporary_context_rejects_invalid_secret(anonymous_file):
    issue_temporary_access(anonymous_file)

    with pytest.raises(PermissionDenied):
        ImportAccessContext.for_temporary_secret(
            arquivo_id=anonymous_file.pk,
            secret="credencial-invalida",
        )


def test_context_cannot_be_reused_for_another_file(anonymous_file):
    secret = issue_temporary_access(anonymous_file)
    context = ImportAccessContext.for_temporary_secret(
        arquivo_id=anonymous_file.pk,
        secret=secret,
    )
    another_file = ArquivoImportado.objects.create(
        usuario=None,
        nome_original="outro.csv",
        formato="csv",
        tamanho_bytes=10,
        sha256="c" * 64,
        arquivo="privado/outro.csv",
    )

    with pytest.raises(PermissionDenied):
        context.assert_file(another_file)


def test_temporary_context_stops_authorizing_after_file_is_claimed(
    anonymous_file, user
):
    secret = issue_temporary_access(anonymous_file)
    context = ImportAccessContext.for_temporary_secret(
        arquivo_id=anonymous_file.pk,
        secret=secret,
    )

    ArquivoImportado.objects.filter(pk=anonymous_file.pk).update(usuario=user)
    anonymous_file.refresh_from_db()

    with pytest.raises(PermissionDenied):
        context.assert_file(anonymous_file)



def test_temporary_context_can_prevalidate_its_own_anonymous_file(user, upload_file):
    from apps.etl.services.imports import prevalidate, receive_upload

    arquivo = receive_upload(user=user, uploaded_file=upload_file())
    ArquivoImportado.objects.filter(pk=arquivo.pk).update(usuario=None)
    arquivo.refresh_from_db()
    secret = issue_temporary_access(arquivo)
    context = ImportAccessContext.for_temporary_secret(
        arquivo_id=arquivo.pk,
        secret=secret,
    )

    validated = prevalidate(arquivo_id=arquivo.pk, access_context=context)

    assert validated.usuario_id is None
    assert validated.status_validacao == ArquivoImportado.Status.VALIDO


def test_temporary_context_rechecks_revocation_before_prevalidation(
    user, upload_file
):
    from apps.etl.services.imports import prevalidate, receive_upload

    arquivo = receive_upload(user=user, uploaded_file=upload_file())
    ArquivoImportado.objects.filter(pk=arquivo.pk).update(usuario=None)
    arquivo.refresh_from_db()
    secret = issue_temporary_access(arquivo)
    context = ImportAccessContext.for_temporary_secret(
        arquivo_id=arquivo.pk,
        secret=secret,
    )
    assert revoke_temporary_access(arquivo.pk) is True

    with pytest.raises(PermissionDenied):
        prevalidate(arquivo_id=arquivo.pk, access_context=context)
