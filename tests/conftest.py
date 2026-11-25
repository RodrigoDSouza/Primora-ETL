"""Synthetic fixtures: no customer data or credentials are committed."""

import csv
import io
import json
from ipaddress import ip_network
from uuid import uuid4

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

COLUMNS = (
    "id_cliente",
    "razao_social",
    "cnpj",
    "telefone",
    "email",
    "bairro_informado",
    "cep",
    "cidade",
    "uf",
    "data_cadastro",
    "vendedor_responsavel",
)


@pytest.fixture(autouse=True)
def private_uploads(settings, tmp_path):
    settings.PRIVATE_UPLOAD_ROOT = tmp_path / "private"
    settings.MEDIA_ROOT = tmp_path / "public"


@pytest.fixture(autouse=True)
def local_authentication_policy(settings):
    settings.LOGIN_RATE_LIMIT_LOCAL = True
    settings.LOGIN_TRUSTED_PROXY_NETWORKS = ()
    settings.ADMIN_ENABLED = True
    settings.ADMIN_ALLOWED_NETWORKS = (ip_network("127.0.0.1/32"), ip_network("::1/128"))
    settings.CACHES = {
        **settings.CACHES,
        "login_attempts": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": f"test-login-{uuid4()}",
        },
    }


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(
        username="importador", password="senha-sintetica-teste-123"
    )


@pytest.fixture
def other_user(django_user_model):
    return django_user_model.objects.create_user(
        username="outro-importador", password="outra-senha-sintetica-123"
    )


@pytest.fixture
def authenticated_client(client, user):
    client.force_login(user)
    return client


@pytest.fixture
def sample_row():
    return {
        "id_cliente": "00017",
        "razao_social": "  Empresa Sintética Ltda.  ",
        "cnpj": "00AB123400015Z",
        "telefone": "+55 (11) 90000-0000",
        "email": "teste@example.invalid",
        "bairro_informado": "Centro",
        "cep": "00123000",
        "cidade": "São Paulo",
        "uf": "SP",
        "data_cadastro": "01/02/2026",
        "vendedor_responsavel": "Pessoa de Teste",
    }


@pytest.fixture
def upload_file(sample_row):
    """Build real CSV, JSON, XLS, or XLSX documents entirely in memory."""

    def build(extension="csv", *, rows=None, columns=None, delimiter=";", filename=None):
        selected_rows = [sample_row.copy()] if rows is None else rows
        selected_columns = list(COLUMNS) if columns is None else list(columns)
        if extension == "csv":
            stream = io.StringIO(newline="")
            writer = csv.writer(stream, delimiter=delimiter)
            writer.writerow(selected_columns)
            for row in selected_rows:
                writer.writerow([row.get(column, "") for column in selected_columns])
            payload = stream.getvalue().encode("utf-8-sig")
        elif extension == "json":
            payload = json.dumps(selected_rows, ensure_ascii=False).encode("utf-8")
        elif extension == "xlsx":
            from openpyxl import Workbook

            workbook = Workbook()
            worksheet = workbook.active
            worksheet.title = "Clientes"
            worksheet.append(selected_columns)
            for row in selected_rows:
                worksheet.append([row.get(column) for column in selected_columns])
            stream = io.BytesIO()
            workbook.save(stream)
            workbook.close()
            payload = stream.getvalue()
        elif extension == "xls":
            import xlwt

            workbook = xlwt.Workbook()
            worksheet = workbook.add_sheet("Clientes")
            for column_number, column in enumerate(selected_columns):
                worksheet.write(0, column_number, column)
            for row_number, row in enumerate(selected_rows, start=1):
                for column_number, column in enumerate(selected_columns):
                    worksheet.write(row_number, column_number, row.get(column, ""))
            stream = io.BytesIO()
            workbook.save(stream)
            payload = stream.getvalue()
        else:
            raise ValueError(f"Unsupported synthetic fixture: {extension}")
        return SimpleUploadedFile(
            filename or f"clientes-sinteticos.{extension}",
            payload,
            content_type="application/octet-stream",
        )

    return build
