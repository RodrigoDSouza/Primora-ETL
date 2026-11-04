"""HTTP, persistence, and security checks for the first import stage."""

import hashlib
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, connection
from django.test import Client
from django.urls import reverse

from apps.etl.models import ArquivoImportado, ExecucaoETL, RegistroBruto

from .conftest import COLUMNS

pytestmark = pytest.mark.django_db


def submit(client, document, **options):
    return client.post(
        reverse("etl:upload"),
        {"arquivo": document, "delimitador": ";", **options},
    )


def confirm(client, arquivo, *, follow=False):
    return client.post(reverse("etl:confirm", args=[arquivo.pk]), follow=follow)


def test_home_is_public(client):
    response = client.get(reverse("core:home"))
    assert response.status_code == 200
    assert "Primora" in response.content.decode()


def test_upload_requires_login(client):
    response = client.get(reverse("etl:upload"))
    assert response.status_code == 302
    assert reverse("core:login") in response.url
    assert "next=" in response.url


def test_native_login_and_post_logout(client, user):
    response = client.post(
        reverse("core:login"),
        {"username": user.username, "password": "senha-sintetica-teste-123"},
    )
    assert response.status_code == 302
    assert client.get(reverse("etl:upload")).status_code == 200
    assert client.get(reverse("core:logout")).status_code == 405
    assert client.post(reverse("core:logout")).status_code == 302
    assert client.get(reverse("etl:upload")).status_code == 302


@pytest.mark.parametrize("extension", ["csv", "xls", "xlsx", "json"])
def test_upload_prevalidation_and_confirm_preserve_originals(
    authenticated_client, user, upload_file, sample_row, extension
):
    document = upload_file(extension)
    original = document.read()
    document.seek(0)
    response = submit(authenticated_client, document)
    assert response.status_code == 302
    arquivo = ArquivoImportado.objects.get()
    assert arquivo.usuario == user
    assert arquivo.status_validacao == "valido"
    assert arquivo.formato == extension
    assert arquivo.total_linhas == 1
    assert set(arquivo.colunas) == set(COLUMNS)
    assert arquivo.tamanho_bytes == len(original)
    assert arquivo.sha256 == hashlib.sha256(original).hexdigest()
    with arquivo.arquivo.open("rb") as saved:
        assert saved.read() == original
    assert not RegistroBruto.objects.exists()
    assert not ExecucaoETL.objects.exists()

    detail = authenticated_client.get(reverse("etl:detail", args=[arquivo.pk]))
    assert detail.status_code == 200
    assert detail.context["can_confirm"] is True

    response = confirm(authenticated_client, arquivo)
    assert response.status_code == 302
    arquivo.refresh_from_db()
    assert arquivo.status_validacao == "importado"
    execution = ExecucaoETL.objects.get(arquivo=arquivo)
    assert execution.usuario == user
    assert execution.status == "concluido"
    assert execution.total_linhas == 1
    assert execution.finalizado_em >= execution.iniciado_em
    raw = RegistroBruto.objects.get(execucao=execution)
    assert raw.numero_linha == 1
    assert raw.status_leitura == "lido"
    assert raw.dados_originais == sample_row

    detail = authenticated_client.get(reverse("etl:detail", args=[arquivo.pk]))
    assert detail.status_code == 200
    assert detail.context["can_confirm"] is False
    assert len(detail.context["preview_rows"]) == 1


def test_column_order_and_additional_columns_are_preserved(
    authenticated_client, upload_file, sample_row
):
    row = {**sample_row, "observacao_origem": "  NA  "}
    columns = ["observacao_origem", *reversed(COLUMNS)]
    assert submit(authenticated_client, upload_file(rows=[row], columns=columns)).status_code == 302
    arquivo = ArquivoImportado.objects.get()
    assert arquivo.colunas == columns
    confirm(authenticated_client, arquivo)
    assert RegistroBruto.objects.get().dados_originais == row


def test_comma_delimiter_can_be_selected(authenticated_client, upload_file, sample_row):
    response = submit(authenticated_client, upload_file(delimiter=","), delimitador=",")
    assert response.status_code == 302
    arquivo = ArquivoImportado.objects.get()
    assert arquivo.status_validacao == "valido"
    confirm(authenticated_client, arquivo)
    assert RegistroBruto.objects.get().dados_originais == sample_row


def test_csv_empty_values_and_na_tokens_are_not_discarded(
    authenticated_client, upload_file, sample_row
):
    row = {**sample_row, "email": "", "bairro_informado": "NA"}
    all_empty = {column: "" for column in COLUMNS}
    submit(authenticated_client, upload_file(rows=[row, all_empty]))
    arquivo = ArquivoImportado.objects.get()
    assert arquivo.total_linhas == 2
    confirm(authenticated_client, arquivo)
    assert list(
        RegistroBruto.objects.order_by("numero_linha").values_list("dados_originais", flat=True)
    ) == [row, all_empty]


def test_json_null_empty_and_nested_additional_data_are_preserved(
    authenticated_client, upload_file, sample_row
):
    row = {
        **sample_row,
        "email": None,
        "bairro_informado": "",
        "origem": {"codigo": "0002", "ativo": False, "marcas": ["NA", None]},
    }
    submit(authenticated_client, upload_file("json", rows=[row]))
    arquivo = ArquivoImportado.objects.get()
    assert arquivo.status_validacao == "valido"
    confirm(authenticated_client, arquivo)
    assert RegistroBruto.objects.get().dados_originais == row


def test_missing_required_column_blocks_confirmation(authenticated_client, upload_file):
    submit(authenticated_client, upload_file(columns=COLUMNS[:-1]))
    arquivo = ArquivoImportado.objects.get()
    assert arquivo.status_validacao == "invalido"
    assert "vendedor_responsavel" in arquivo.mensagem_validacao
    confirm(authenticated_client, arquivo)
    assert not RegistroBruto.objects.exists()
    assert not ExecucaoETL.objects.filter(status="concluido").exists()


def test_duplicate_header_blocks_confirmation(authenticated_client, upload_file):
    submit(authenticated_client, upload_file(columns=[*COLUMNS, "cnpj"]))
    arquivo = ArquivoImportado.objects.get()
    assert arquivo.status_validacao == "invalido"
    assert "cnpj" in arquivo.mensagem_validacao
    confirm(authenticated_client, arquivo)
    assert not RegistroBruto.objects.exists()


@pytest.mark.parametrize("extension", ["csv", "xls", "xlsx", "json"])
def test_corrupt_files_are_rejected_without_leaking_internal_errors(
    authenticated_client, extension
):
    response = submit(
        authenticated_client,
        SimpleUploadedFile(f"corrompido.{extension}", b"\x00\xffinvalid\x00"),
    )
    assert response.status_code in (200, 302)
    if response.status_code == 302:
        response = authenticated_client.get(response.url)
    assert response.status_code == 200
    assert not RegistroBruto.objects.exists()
    assert not ArquivoImportado.objects.filter(status_validacao="valido").exists()
    html = response.content.decode()
    assert "Traceback" not in html
    assert "site-packages" not in html


def test_false_extension_is_rejected(authenticated_client, upload_file):
    document = upload_file("xlsx", filename="planilha.csv")
    response = submit(authenticated_client, document)
    assert response.status_code in (200, 302)
    assert not ArquivoImportado.objects.filter(status_validacao="valido").exists()
    assert not RegistroBruto.objects.exists()


def test_disallowed_extension_is_rejected_before_storage(authenticated_client, settings):
    response = submit(
        authenticated_client,
        SimpleUploadedFile("executavel.exe", b"not an import"),
    )
    assert response.status_code == 200
    assert not ArquivoImportado.objects.exists()
    assert not list(settings.PRIVATE_UPLOAD_ROOT.glob("**/*.*"))


def test_configurable_upload_size_limit_is_enforced(authenticated_client, upload_file, settings):
    settings.ETL_MAX_UPLOAD_BYTES = 32
    response = submit(authenticated_client, upload_file())
    assert response.status_code == 200
    assert not ArquivoImportado.objects.exists()
    assert not list(settings.PRIVATE_UPLOAD_ROOT.glob("**/*.*"))


def test_original_filename_is_metadata_and_storage_name_is_random(
    authenticated_client, upload_file
):
    submit(
        authenticated_client,
        upload_file(filename="arquivo-original-muito-identificavel.csv"),
    )
    arquivo = ArquivoImportado.objects.get()
    assert arquivo.nome_original == "arquivo-original-muito-identificavel.csv"
    assert "arquivo-original-muito-identificavel" not in arquivo.arquivo.name
    assert ".." not in arquivo.arquivo.name
    assert not arquivo.arquivo.name.startswith(("/", "\\"))


def test_original_download_is_identical_and_attachment(authenticated_client, upload_file):
    document = upload_file()
    original = document.read()
    document.seek(0)
    submit(authenticated_client, document)
    arquivo = ArquivoImportado.objects.get()
    response = authenticated_client.get(reverse("etl:download", args=[arquivo.pk]))
    try:
        assert response.status_code == 200
        assert b"".join(response.streaming_content) == original
        assert response.headers["Content-Disposition"].startswith("attachment;")
        assert response.headers["X-Content-Type-Options"] == "nosniff"
    finally:
        response.close()


@pytest.mark.parametrize(
    ("route", "method"),
    [
        ("etl:detail", "get"),
        ("etl:detail", "post"),
        ("etl:confirm", "post"),
        ("etl:download", "get"),
    ],
)
def test_other_users_cannot_access_imports(
    authenticated_client, other_user, upload_file, route, method
):
    submit(authenticated_client, upload_file())
    arquivo = ArquivoImportado.objects.get()
    authenticated_client.force_login(other_user)
    response = getattr(authenticated_client, method)(
        reverse(route, args=[arquivo.pk]), {"aba": "Clientes"}
    )
    assert response.status_code == 404
    assert not RegistroBruto.objects.exists()


@pytest.mark.parametrize("route", ["etl:detail", "etl:confirm", "etl:download"])
def test_anonymous_users_cannot_access_import_objects(
    authenticated_client, client, upload_file, route
):
    submit(authenticated_client, upload_file())
    arquivo = ArquivoImportado.objects.get()
    authenticated_client.logout()
    method = client.post if route == "etl:confirm" else client.get
    response = method(reverse(route, args=[arquivo.pk]))
    assert response.status_code == 302
    assert reverse("core:login") in response.url


def test_private_original_has_no_public_media_route(authenticated_client, upload_file):
    submit(authenticated_client, upload_file())
    arquivo = ArquivoImportado.objects.get()
    response = authenticated_client.get("/media/" + arquivo.arquivo.name)
    assert response.status_code == 404


def test_confirmation_is_post_only_and_idempotent(authenticated_client, upload_file):
    submit(authenticated_client, upload_file())
    arquivo = ArquivoImportado.objects.get()
    assert authenticated_client.get(reverse("etl:confirm", args=[arquivo.pk])).status_code == 405
    assert confirm(authenticated_client, arquivo).status_code == 302
    assert confirm(authenticated_client, arquivo).status_code == 302
    assert ExecucaoETL.objects.filter(arquivo=arquivo).count() == 1
    assert RegistroBruto.objects.count() == 1


def test_preview_escapes_untrusted_values_headers_and_filename(
    authenticated_client, upload_file, sample_row
):
    hostile = '<script>alert("teste")</script>'
    row = {**sample_row, "razao_social": hostile, hostile: hostile}
    submit(
        authenticated_client,
        upload_file(rows=[row], columns=[*COLUMNS, hostile], filename="<img>.csv"),
    )
    arquivo = ArquivoImportado.objects.get()
    confirm(authenticated_client, arquivo)
    response = authenticated_client.get(reverse("etl:detail", args=[arquivo.pk]))
    html = response.content.decode()
    assert hostile not in html
    assert "&lt;script&gt;" in html
    assert "<img>.csv" not in html
    assert "&lt;img&gt;.csv" in html
    assert RegistroBruto.objects.get().dados_originais == row


def test_preview_is_limited_while_all_records_are_persisted(
    authenticated_client, upload_file, sample_row
):
    rows = [{**sample_row, "id_cliente": f"{i:05d}"} for i in range(35)]
    submit(authenticated_client, upload_file(rows=rows))
    arquivo = ArquivoImportado.objects.get()
    confirm(authenticated_client, arquivo)
    response = authenticated_client.get(reverse("etl:detail", args=[arquivo.pk]))
    assert arquivo.total_linhas == 35
    assert RegistroBruto.objects.count() == 35
    assert len(response.context["preview_rows"]) == 20
    assert response.context["preview_limit"] == 20


def test_multisheet_workbook_requires_explicit_sheet_choice(authenticated_client, sample_row):
    from openpyxl import Workbook

    workbook = Workbook()
    for index, name in enumerate(("Primeira", "Escolhida")):
        worksheet = workbook.active if index == 0 else workbook.create_sheet()
        worksheet.title = name
        worksheet.append(list(COLUMNS))
        row = {**sample_row, "id_cliente": "00001" if index == 0 else "00002"}
        worksheet.append([row[column] for column in COLUMNS])
    stream = io.BytesIO()
    workbook.save(stream)
    workbook.close()
    submit(
        authenticated_client,
        SimpleUploadedFile("duas-abas.xlsx", stream.getvalue()),
    )
    arquivo = ArquivoImportado.objects.get()
    assert arquivo.status_validacao == "pendente"
    assert set(arquivo.abas) == {"Primeira", "Escolhida"}
    confirm(authenticated_client, arquivo)
    assert not RegistroBruto.objects.exists()

    response = authenticated_client.post(
        reverse("etl:detail", args=[arquivo.pk]), {"aba": "Escolhida"}
    )
    assert response.status_code == 302
    arquivo.refresh_from_db()
    assert arquivo.aba_selecionada == "Escolhida"
    assert arquivo.status_validacao == "valido"
    confirm(authenticated_client, arquivo)
    assert RegistroBruto.objects.get().dados_originais["id_cliente"] == "00002"


def test_csrf_is_required_for_upload_confirmation_and_logout(user, upload_file):
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    assert submit(client, upload_file()).status_code == 403
    assert client.post(reverse("core:logout")).status_code == 403
    get_response = client.get(reverse("etl:upload"))
    assert get_response.status_code == 200
    token = client.cookies["csrftoken"].value
    response = submit(client, upload_file(), csrfmiddlewaretoken=token)
    assert response.status_code == 302
    arquivo = ArquivoImportado.objects.get()
    assert confirm(client, arquivo).status_code == 403
    response = client.post(
        reverse("etl:confirm", args=[arquivo.pk]),
        {"csrfmiddlewaretoken": token},
    )
    assert response.status_code == 302
    assert RegistroBruto.objects.count() == 1


def test_persistence_failure_rolls_back_partial_raw_data_and_hides_error(
    authenticated_client, upload_file, monkeypatch
):
    submit(authenticated_client, upload_file())
    arquivo = ArquivoImportado.objects.get()

    def fail_bulk_create(*args, **kwargs):
        raise DatabaseError("segredo-interno-C:/private/clientes.csv")

    monkeypatch.setattr(RegistroBruto.objects, "bulk_create", fail_bulk_create)
    response = confirm(authenticated_client, arquivo, follow=True)
    assert response.status_code == 200
    assert not RegistroBruto.objects.exists()
    assert not ExecucaoETL.objects.filter(status="concluido").exists()
    assert "segredo-interno" not in response.content.decode()
    arquivo.refresh_from_db()
    assert arquivo.status_validacao != "importado"


def test_postgresql_uses_jsonb_for_original_records():
    if connection.vendor != "postgresql":
        pytest.skip("A verificação física de JSONB requer PostgreSQL.")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT data_type FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = %s "
            "AND column_name = %s",
            [RegistroBruto._meta.db_table, "dados_originais"],
        )
        assert cursor.fetchone() == ("jsonb",)
