import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def _temporary_upload(client, upload_file):
    response = client.post(
        reverse("api:importacao-upload-temporario"),
        {"arquivo": upload_file(), "delimitador": ";"},
    )
    assert response.status_code == 201
    return response.json()


def test_temporary_import_claim_requires_authentication(client, upload_file):
    payload = _temporary_upload(client, upload_file)
    response = client.post(
        reverse("api:importacao-vincular-temporaria", kwargs={"pk": payload["id"]}),
        HTTP_X_IMPORT_ACCESS=payload["access_token"],
    )
    assert response.status_code in (401, 403)


def test_authenticated_owner_can_claim_temporary_import(
    client, user, upload_file, sample_row
):
    from apps.etl.models import AcessoTemporarioImportacao, ArquivoImportado

    payload = _temporary_upload(client, upload_file)
    arquivo = ArquivoImportado.objects.get(pk=payload["id"])
    access = AcessoTemporarioImportacao.objects.get(arquivo=arquivo)
    assert arquivo.usuario_id is None

    client.force_login(user)
    url = reverse("api:importacao-vincular-temporaria", kwargs={"pk": payload["id"]})
    response = client.post(url, HTTP_X_IMPORT_ACCESS=payload["access_token"])

    assert response.status_code == 200
    assert response.json()["id"] == payload["id"]
    assert response.json()["vinculada"] is True
    assert arquivo.__class__.objects.get(pk=arquivo.pk).usuario_id == user.pk
    access.refresh_from_db()
    assert access.vinculado_por_id == user.pk
    assert access.vinculado_em is not None

    # O segredo temporário deixa de autorizar o acesso público após a vinculação.
    temporary_preview = client.get(
        reverse("api:importacao-previa-temporaria", kwargs={"pk": payload["id"]}),
        HTTP_X_IMPORT_ACCESS=payload["access_token"],
    )
    assert temporary_preview.status_code == 403

    # O usuário proprietário passa a usar os endpoints autenticados existentes.
    prevalidation = client.post(
        reverse("api:importacao-prevalidar", kwargs={"pk": payload["id"]}),
        data='{"aba":"Clientes"}',
        content_type="application/json",
    )
    assert prevalidation.status_code == 200
    assert prevalidation.json()["status_validacao"] == "valido"

    # A repetição da mesma reivindicação é idempotente para o mesmo proprietário.
    repeated = client.post(url, HTTP_X_IMPORT_ACCESS=payload["access_token"])
    assert repeated.status_code == 200
    assert repeated.json()["vinculada"] is True


def test_temporary_import_cannot_be_claimed_by_another_user(
    client, user, other_user, upload_file
):
    from apps.etl.models import ArquivoImportado

    payload = _temporary_upload(client, upload_file)
    client.force_login(user)
    first = client.post(
        reverse("api:importacao-vincular-temporaria", kwargs={"pk": payload["id"]}),
        HTTP_X_IMPORT_ACCESS=payload["access_token"],
    )
    assert first.status_code == 200

    client.force_login(other_user)
    denied = client.post(
        reverse("api:importacao-vincular-temporaria", kwargs={"pk": payload["id"]}),
        HTTP_X_IMPORT_ACCESS=payload["access_token"],
    )
    assert denied.status_code == 403
    assert ArquivoImportado.objects.get(pk=payload["id"]).usuario_id == user.pk


def test_temporary_import_claim_rejects_invalid_secret(client, user, upload_file):
    payload = _temporary_upload(client, upload_file)
    client.force_login(user)
    response = client.post(
        reverse("api:importacao-vincular-temporaria", kwargs={"pk": payload["id"]}),
        HTTP_X_IMPORT_ACCESS="invalid-secret",
    )
    assert response.status_code == 403
