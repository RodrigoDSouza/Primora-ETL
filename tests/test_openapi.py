import json
from html.parser import HTMLParser
from threading import Thread
from types import SimpleNamespace
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4
from wsgiref.simple_server import make_server

import pytest
import yaml
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application
from django.db import connection
from django.test import Client
from django.utils import timezone
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.validation import validate_schema
from jsonschema import ValidationError
from openapi_schema_validator import OAS30ReadValidator
from rest_framework.renderers import JSONRenderer

from apps.api.serializers.execucoes import ExecucaoSerializer
from apps.api.serializers.gold import GoldFilterSerializer
from apps.api.serializers.processamento import AlteracaoSerializer, RegistroResultadoSerializer
from apps.api.urls import urlpatterns
from apps.api.views.auditoria import AuditApiFilterForm
from apps.etl.models import ClienteTratado, EventoAuditoria, ExecucaoETL

DOCS = ("/api/docs/", "/api/schema/", "/api/schema/?format=json")
HTTP_OPERATIONS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}


@pytest.fixture(scope="module")
def spec():
    def forbid_sql(*args):
        pytest.fail("A geração do OpenAPI executou SQL")

    with connection.execute_wrapper(forbid_sql):
        return SchemaGenerator(urlconf="apps.api.schema_urls").get_schema(public=True)


def operation(spec, path, method="get"):
    return spec["paths"]["/api/v1/" + path][method]


def schema_validator(spec, component, field):
    return OAS30ReadValidator(
        {
            "components": spec["components"],
            "allOf": [spec["components"]["schemas"][component]["properties"][field]],
        }
    )


def test_schema_has_exclusively_29_real_operations_and_valid_oas(spec):
    assert spec["openapi"] == "3.0.3"
    validate_schema(spec)
    expected = {
        (
            "/api/v1/"
            + str(pattern.pattern)
            .replace("<str:pk>", "{pk}")
            .replace("<int:cliente_id>", "{cliente_id}"),
            method,
        )
        for pattern in urlpatterns
        for method in pattern.callback.cls.http_method_names
        if method not in {"head", "options"} and hasattr(pattern.callback.cls, method)
    }
    actual = {
        (path, method)
        for path, item in spec["paths"].items()
        for method in item.keys() & HTTP_OPERATIONS
    }
    assert len(actual) == len(expected) == 29
    assert actual == expected
    assert {
        item["tags"][0] for path, method in actual for item in [spec["paths"][path][method]]
    } == {
        "Autenticação",
        "Importações",
        "Processamento ETL",
        "Execuções",
        "Camada Gold",
        "Exportações",
        "Auditoria",
        "Monitoramento",
    }
    assert len({spec["paths"][path][method]["operationId"] for path, method in actual}) == 29


@pytest.mark.parametrize("value", [None, "original", 42, 0.25, False])
def test_change_scalar_matches_real_serializer(spec, value):
    example = SimpleNamespace(valor_original=value)
    output = AlteracaoSerializer().get_valor_original(example)
    assert output == value
    validator = schema_validator(spec, "Alteracao", "valor_original")
    validator.validate(output)
    for invalid in ([], {}):
        with pytest.raises(ValidationError):
            validator.validate(invalid)


@pytest.mark.parametrize("has_client", [False, True])
def test_result_nullable_treated_matches_real_serializer(spec, has_client):
    client = ClienteTratado(
        id=4,
        execucao_id=uuid4(),
        registro_bruto_id=7,
        id_cliente="00017",
        processado_em=timezone.now(),
        status_cnpj=ClienteTratado.StatusCNPJ.AUSENTE,
        status_cep=ClienteTratado.StatusCEP.AUSENTE,
        status_qualidade=ClienteTratado.Qualidade.INVALIDO,
    )
    client._prefetched_objects_cache = {"alteracoes": [], "validacoes": []}
    result = SimpleNamespace(api_tratados=[client] if has_client else [])
    output = RegistroResultadoSerializer().get_tratado(result)
    assert (output is not None) == has_client
    validator = schema_validator(spec, "RegistroResultado", "tratado")
    validator.validate(json.loads(JSONRenderer().render({"tratado": output}))["tratado"])
    for invalid in ({}, "cliente"):
        with pytest.raises(ValidationError):
            validator.validate(invalid)


@pytest.mark.parametrize("has_requester", [False, True])
def test_execution_nullable_requester_matches_real_serializer(spec, has_requester):
    requester = User(id=4, username="sintetico")
    execution = SimpleNamespace(
        tipo=ExecucaoETL.Tipo.TRATAMENTO,
        arquivo_id=uuid4(),
        api_identity_events=[],
    )
    if has_requester:
        execution.api_identity_events.append(
            SimpleNamespace(
                arquivo_id=execution.arquivo_id,
                operacao=EventoAuditoria.Operacao.TRATAMENTO_INICIADO,
                usuario_iniciador_id=requester.pk,
                usuario_iniciador=requester,
            )
        )
    output = ExecucaoSerializer().get_usuario_solicitante(execution)
    assert output == ({"id": 4, "nome_exibicao": "sintetico"} if has_requester else None)
    validator = schema_validator(spec, "Execucao", "usuario_solicitante")
    validator.validate(output)
    for invalid in ({}, 4):
        with pytest.raises(ValidationError):
            validator.validate(invalid)


def test_multipart_downloads_pagination_and_path_contracts(spec):
    upload = operation(spec, "importacoes/upload/", "post")
    assert {"201", "400", "403", "413", "415", "503"} <= upload["responses"].keys()
    content = upload["requestBody"]["content"]
    assert upload["requestBody"]["required"]
    assert set(content) == {"multipart/form-data"}
    multipart = content["multipart/form-data"]["schema"]
    assert multipart["required"] == ["arquivo"]
    assert multipart["properties"]["arquivo"]["format"] == "binary"
    assert set(multipart["properties"]) == {"arquivo", "delimitador", "aba"}

    download = operation(spec, "execucoes/{pk}/exportacoes/", "post")["responses"]["200"]
    assert set(download["content"]) == {
        "text/csv",
        "application/json",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    assert download["content"]["text/csv"]["schema"]["format"] == "binary"
    assert set(download["headers"]) == {
        "Content-Disposition",
        "Content-Length",
        "Content-Security-Policy",
        "X-Exportacao-Id",
        "X-Conteudo-SHA256",
        "X-Gold-SHA256",
        "X-Registros-Exportados",
        "X-Registros-Excluidos",
    }
    for path, expected in (
        ("execucoes/{pk}/resultados/", {"pk": "string"}),
        (
            "execucoes/{pk}/carga/registros/{cliente_id}/",
            {"pk": "string", "cliente_id": "integer"},
        ),
    ):
        params = operation(spec, path)["parameters"]
        path_parameters = {item["name"]: item for item in params if item["in"] == "path"}
        assert set(path_parameters) == set(expected)
        for name, schema_type in expected.items():
            assert path_parameters[name]["required"]
            assert path_parameters[name]["schema"]["type"] == schema_type
    for component, extras in (
        ("PaginaResultados", {"execucao"}),
        (
            "PaginaGold",
            {"execucao_id", "arquivo_id", "versao_politica", "sha256_gold", "indicadores"},
        ),
    ):
        assert set(spec["components"]["schemas"][component]["properties"]) == {
            "count",
            "next",
            "previous",
            "results",
            *extras,
        }


def test_session_csrf_and_absence_of_secrets(spec, settings):
    schemes = spec["components"]["securitySchemes"]
    assert schemes["cookieAuth"]["in"] == "cookie"
    assert schemes["cookieAuth"]["name"] == settings.SESSION_COOKIE_NAME
    assert schemes["csrfToken"]["in"] == "header"
    assert schemes["csrfToken"]["name"] == "X-CSRFToken"
    login = operation(spec, "auth/login/", "post")
    assert login["security"] == [{"cookieAuth": [], "csrfToken": []}, {"csrfToken": []}]
    assert operation(spec, "auth/me/")["security"] == [{"cookieAuth": []}]
    assert "security" not in operation(spec, "health/")
    for item in spec["paths"].values():
        if "post" in item:
            assert all("csrfToken" in requirement for requirement in item["post"]["security"])
    password = spec["components"]["schemas"]["LoginInputRequest"]["properties"]["password"]
    assert password["writeOnly"]
    assert not {"example", "examples", "default"} & password.keys()
    rendered = yaml.safe_dump(spec, allow_unicode=True)
    for secret in (settings.SECRET_KEY, settings.DATABASES["default"]["PASSWORD"]):
        if secret and len(secret) >= 8 and secret in rendered:
            pytest.fail("O schema expõe um segredo do ambiente")


def test_only_real_filters_and_pagination_are_exposed(spec):
    for path, fields in (
        ("auditoria/eventos/", AuditApiFilterForm.base_fields),
        ("auditoria/execucoes/", AuditApiFilterForm.base_fields),
        ("execucoes/{pk}/gold/", GoldFilterSerializer().fields),
        ("execucoes/{pk}/carga/registros/", {"situacao", "page"}),
        ("execucoes/{pk}/resultados/", {"page"}),
    ):
        assert {
            param["name"] for param in operation(spec, path)["parameters"] if param["in"] == "query"
        } == set(fields)


def test_docs_public_disabled_and_json_yaml_parity(client, settings, spec):
    settings.DEBUG = False
    settings.API_DOCS_ENABLED = False
    settings.API_DOCS_PUBLIC = True
    for route in DOCS:
        assert client.get(route).status_code == 404
    settings.API_DOCS_ENABLED = True
    for route in DOCS:
        response = client.get(route)
        assert response.status_code == 200
        assert "no-store" in response["Cache-Control"]
    yaml_response, json_response = (client.get(route) for route in DOCS[1:])
    assert yaml_response["Content-Type"].split(";")[0] == "application/vnd.oai.openapi"
    assert json_response["Content-Type"].split(";")[0] == "application/vnd.oai.openapi+json"
    assert yaml.safe_load(yaml_response.content) == json_response.json() == spec


@pytest.mark.django_db
def test_docs_restricted_to_active_staff_without_changing_api(client, user, settings):
    settings.DEBUG = False
    settings.API_DOCS_ENABLED = True
    settings.API_DOCS_PUBLIC = False
    for route in DOCS:
        assert client.get(route, secure=True).status_code == 403
    client.force_login(user)
    for is_staff, is_active, expected in (
        (False, True, 403),
        (True, False, 403),
        (True, True, 200),
    ):
        user.is_staff, user.is_active = is_staff, is_active
        user.save(update_fields=["is_staff", "is_active"])
        for route in DOCS:
            assert client.get(route, secure=True).status_code == expected
    assert client.get("/api/v1/auth/me/", secure=True).json()["usuario"]["id"] == user.pk


@pytest.mark.django_db
def test_public_swagger_preserves_django_csrf(settings, user):
    settings.API_DOCS_ENABLED = settings.API_DOCS_PUBLIC = True
    browser = Client(enforce_csrf_checks=True)
    assert browser.get("/api/docs/", secure=True).status_code == 200
    path = "/api/v1/auth/login/"
    data = {"username": user.username, "password": "senha-sintetica-teste-123"}
    request = {
        "content_type": "application/json",
        "secure": True,
        "HTTP_ORIGIN": "https://testserver",
    }
    assert browser.post(path, data, **request).status_code == 403
    token = browser.get("/api/v1/auth/csrf/", secure=True).json()["csrf_token"]
    assert browser.post(path, data, **request, HTTP_X_CSRFTOKEN=token).status_code == 200
    assert (
        browser.post("/api/v1/auth/logout/", **request, HTTP_X_CSRFTOKEN=token).status_code == 403
    )
    current = browser.get("/api/v1/auth/csrf/", secure=True).json()["csrf_token"]
    assert (
        browser.post("/api/v1/auth/logout/", **request, HTTP_X_CSRFTOKEN=current).status_code == 204
    )


class AssetParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script":
            self.assets.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.assets.append(attrs["href"])


def test_swagger_assets_are_http_responses_under_production_middleware(tmp_path, settings):
    settings.DEBUG = False
    settings.API_DOCS_ENABLED = settings.API_DOCS_PUBLIC = True
    settings.STATIC_ROOT = tmp_path / "collected"
    call_command("collectstatic", interactive=False, verbosity=0)
    settings.ALLOWED_HOSTS = ["127.0.0.1"]
    with make_server("127.0.0.1", 0, get_wsgi_application()) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            browser = build_opener(ProxyHandler({}))
            with browser.open(base + "/api/docs/", timeout=5) as response:
                assert response.status == 200
                assert "connect-src 'self'" in response.headers["Content-Security-Policy"]
                parser = AssetParser()
                parser.feed(response.read().decode())
            assert len(parser.assets) == 3
            for url in parser.assets:
                assert url.startswith("/static/")
                with browser.open(base + url, timeout=5) as asset:
                    assert asset.status == 200
                    assert (
                        "css" in asset.headers["Content-Type"]
                        or "javascript" in asset.headers["Content-Type"]
                    )
                    assert int(asset.headers["Content-Length"]) == len(asset.read()) > 0
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.django_db(transaction=True)
def test_real_upload_processing_and_download_match_response_contracts(spec, user, upload_file):
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(user)
    token = browser.get("/api/v1/auth/csrf/").json()["csrf_token"]

    def checked(response, path, method, status=200):
        assert response.status_code == status
        media = response["Content-Type"].split(";")[0]
        contract = operation(spec, path, method)["responses"][str(status)]
        for header in contract.get("headers", {}):
            assert header in response.headers
        body = contract["content"][media]["schema"]
        if media == "application/json":
            value = response.json()
            OAS30ReadValidator({"components": spec["components"], "allOf": [body]}).validate(value)
            return value
        assert body["format"] == "binary"
        assert response.content

    upload = "importacoes/upload/"
    document = checked(
        browser.post("/api/v1/" + upload, {"arquivo": upload_file()}, HTTP_X_CSRFTOKEN=token),
        upload,
        "post",
        201,
    )

    def post(path, pk, data):
        return checked(
            browser.post(
                "/api/v1/" + path.format(pk=pk),
                data,
                content_type="application/json",
                HTTP_X_CSRFTOKEN=token,
            ),
            path,
            "post",
        )

    post("importacoes/{pk}/confirmar/", document["id"], {})
    execution = post("importacoes/{pk}/processar/", document["id"], {})["id"]
    results = "execucoes/{pk}/resultados/"
    checked(browser.get("/api/v1/" + results.format(pk=execution)), results, "get")
    gold = "execucoes/{pk}/gold/"
    gold_hash = checked(browser.get("/api/v1/" + gold.format(pk=execution)), gold, "get")[
        "sha256_gold"
    ]
    for formato in ("csv", "xlsx", "json"):
        post(
            "execucoes/{pk}/exportacoes/",
            execution,
            {"formato": formato, "sha256_gold": gold_hash, "somente_elegiveis": True},
        )
