"""Resumption contracts over real imports, real REST login and enforced CSRF."""

import io
from uuid import uuid4

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client
from django.urls import reverse
from openpyxl import Workbook

from apps.etl.models import ArquivoImportado

pytestmark = pytest.mark.django_db(transaction=True)
PASSWORD = "senha-sintetica-teste-123"
BASE_FIELDS = {
    "id",
    "nome_original",
    "formato",
    "status_validacao",
    "enviado_em",
    "responsavel",
    "total_linhas",
}
DETAIL_FIELDS = BASE_FIELDS | {"abas", "aba_selecionada", "mensagem_validacao"}


def endpoint(name, pk=None):
    return reverse("api:" + name, kwargs={"pk": str(pk)} if pk is not None else {})


def post_json(browser, name, payload, pk=None):
    return browser.post(
        endpoint(name, pk),
        payload,
        content_type="application/json",
        HTTP_X_CSRFTOKEN=browser.cookies["csrftoken"].value,
    )


@pytest.fixture
def rest_browser(user, settings):
    # Each test has its own throttle cache; never clear a shared cache.
    settings.CACHES = {
        **settings.CACHES,
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "b05-rest-" + uuid4().hex,
        },
    }
    browser = Client(enforce_csrf_checks=True)
    csrf = browser.get(endpoint("auth-csrf"))
    assert csrf.status_code == 200
    old_token = browser.cookies["csrftoken"].value
    login = browser.post(
        endpoint("auth-login"),
        {"username": user.username, "password": PASSWORD},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf.json()["csrf_token"],
    )
    assert login.status_code == 200
    assert browser.cookies["csrftoken"].value != old_token
    assert browser.post(endpoint("auth-logout"), HTTP_X_CSRFTOKEN=old_token).status_code == 403
    assert browser.get(endpoint("auth-me")).json()["usuario"]["id"] == user.pk
    return browser


def fresh_browser(browser):
    fresh = Client(enforce_csrf_checks=True)
    for name, value in browser.cookies.items():
        fresh.cookies[name] = value.value
    return fresh


def workbook_upload(row, *, invalid=False):
    book = Workbook()
    columns = [key for key in row if not invalid or key != "cnpj"]
    for index, name in enumerate(("Primeira", "Escolhida")):
        sheet = book.active if index == 0 else book.create_sheet()
        sheet.title = name
        sheet.append(columns)
        sheet.append([row[key] for key in columns])
    stream = io.BytesIO()
    book.save(stream)
    book.close()
    return SimpleUploadedFile("retomada-sintetica.xlsx", stream.getvalue())


def upload(browser, document):
    response = browser.post(
        endpoint("importacao-upload"),
        {"arquivo": document, "delimitador": ";"},
        HTTP_X_CSRFTOKEN=browser.cookies["csrftoken"].value,
    )
    assert response.status_code == 201
    return response.json()


@pytest.mark.parametrize(
    "format,state",
    [("xlsx", state) for state in ("pendente", "valido", "invalido", "importado")]
    + [("csv", state) for state in ("valido", "invalido", "importado")],
)
def test_resume_real_persisted_states(rest_browser, upload_file, sample_row, format, state):
    document = (
        workbook_upload(sample_row, invalid=state == "invalido")
        if format == "xlsx"
        else upload_file(
            columns=[key for key in sample_row if state != "invalido" or key != "cnpj"]
        )
    )
    uploaded = upload(rest_browser, document)
    pk = uploaded["id"]
    # Discard all navigation/upload metadata: recover from UUID using a fresh HTTP client.
    browser = fresh_browser(rest_browser)
    pending = browser.get(endpoint("importacao-detail", pk))
    assert pending.status_code == 200
    if format == "xlsx":
        assert pending.json()["abas"] == ["Primeira", "Escolhida"]
        assert pending.json()["status_validacao"] == "pendente"
        if state != "pendente":
            result = post_json(
                browser, "importacao-prevalidar", {"aba": pending.json()["abas"][1]}, pk
            )
            assert result.status_code == 200
    if state == "importado":
        assert post_json(browser, "importacao-confirmar", {}, pk).status_code == 200
    persisted = ArquivoImportado.objects.get(pk=pk)
    before = list(ArquivoImportado.objects.values())

    def readonly(execute, sql, params, many, context):
        assert (
            not sql.lstrip()
            .upper()
            .startswith(("INSERT", "UPDATE", "DELETE", "ALTER", "CREATE", "DROP"))
        )
        return execute(sql, params, many, context)

    with connection.execute_wrapper(readonly):
        response = fresh_browser(browser).get(endpoint("importacao-detail", pk))
    assert response.status_code == 200
    data = response.json()
    assert set(data) == DETAIL_FIELDS
    assert data["id"] == str(persisted.pk)
    assert data["status_validacao"] == persisted.status_validacao == state
    assert data["abas"] == persisted.abas
    assert data["aba_selecionada"] == persisted.aba_selecionada
    assert data["total_linhas"] == persisted.total_linhas
    assert data["nome_original"] == persisted.nome_original
    assert data["mensagem_validacao"]
    if state != "invalido":
        assert data["mensagem_validacao"] == persisted.mensagem_validacao
    else:
        assert (
            data["mensagem_validacao"]
            == "Pré-validação recusada. Revise o arquivo e envie novamente."
        )
    assert list(ArquivoImportado.objects.values()) == before
    assert "no-store" in response.headers["Cache-Control"]
    listing = browser.get(endpoint("importacao-list")).json()
    assert set(listing["results"][0]) == BASE_FIELDS
    if state == "valido":
        confirmed = post_json(browser, "importacao-confirmar", {}, pk)
        assert confirmed.status_code == 200
        assert confirmed.json()["arquivo_id"] == pk
        assert ArquivoImportado.objects.get(pk=pk).status_validacao == "importado"


@pytest.mark.parametrize("access", ["anonymous", "other", "invalid_uuid", "missing_uuid"])
def test_resume_authorization_and_identifiers(rest_browser, upload_file, other_user, access):
    pk = upload(rest_browser, upload_file())["id"]
    browser = rest_browser
    if access == "anonymous":
        browser = Client(enforce_csrf_checks=True)
    elif access == "other":
        login = post_json(
            browser,
            "auth-login",
            {"username": other_user.username, "password": "outra-senha-sintetica-123"},
        )
        assert login.status_code == 200
    elif access == "invalid_uuid":
        pk = "invalid"
    else:
        pk = uuid4()
    response = browser.get(endpoint("importacao-detail", pk))
    assert response.status_code == (403 if access == "anonymous" else 404)
    assert "abas" not in response.json()


@pytest.mark.parametrize("state", ["pendente", "valido", "invalido", "importado", "legacy"])
def test_detail_does_not_echo_legacy_technical_messages(rest_browser, upload_file, state):
    pk = upload(rest_browser, upload_file())["id"]
    marker = "password=private-marker C:/internal/file.sql SELECT secret"
    ArquivoImportado.objects.filter(pk=pk).update(status_validacao=state, mensagem_validacao=marker)
    before = ArquivoImportado.objects.get(pk=pk).mensagem_validacao
    response = rest_browser.get(endpoint("importacao-detail", pk))
    assert response.status_code == 200
    assert marker not in response.content.decode()
    assert "arquivo" not in response.json() and "sha256" not in response.json()
    assert response.json()["status_validacao"] == state
    assert (response.json()["mensagem_validacao"] is None) == (state == "legacy")
    assert ArquivoImportado.objects.get(pk=pk).mensagem_validacao == before


def test_detail_projects_sheet_names_without_free_json(rest_browser, upload_file):
    pk = upload(rest_browser, upload_file())["id"]
    ArquivoImportado.objects.filter(pk=pk).update(
        abas=["Legitima", {"token": "private-marker"}, "C:/internal/private-marker", "bad\x01name"],
        aba_selecionada="C:/internal/private-marker",
    )
    response = rest_browser.get(endpoint("importacao-detail", pk))
    assert response.status_code == 200
    assert response.json()["abas"] == ["Legitima"]
    assert response.json()["aba_selecionada"] == ""
    assert "private-marker" not in response.content.decode()
