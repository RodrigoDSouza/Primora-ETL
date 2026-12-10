import json
import os
import subprocess
import sys
from ipaddress import ip_network

import pytest
from django.test import Client

from apps.core.transport_security import VERIFIED_HTTPS_META

HEALTH = "/api/v1/health/"
CSRF = "/api/v1/auth/csrf/"
LOGIN = "/api/v1/auth/login/"
TRUSTED_PEER = "192.0.2.10"


def isolated_settings(**variables):
    env = {key: val for key, val in os.environ.items() if not key.startswith("DJANGO_")}
    env.update(DJANGO_SECRET_KEY="synthetic-test-only-https-settings", **variables)
    return subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            """
import json
from unittest.mock import patch
with patch("dotenv.load_dotenv"):
    from config import settings
keys = (
    "DEBUG", "ALLOWED_HOSTS", "SECURE_PROXY_SSL_HEADER", "HTTPS_PROXY_NETWORKS",
    "SECURE_SSL_REDIRECT", "SECURE_HSTS_SECONDS", "SECURE_HSTS_INCLUDE_SUBDOMAINS",
    "SECURE_HSTS_PRELOAD", "ADMIN_ENABLED", "API_DOCS_ENABLED", "API_DOCS_PUBLIC",
    "SESSION_COOKIE_SECURE", "SESSION_COOKIE_HTTPONLY", "SESSION_COOKIE_SAMESITE",
    "CSRF_COOKIE_SECURE", "CSRF_COOKIE_HTTPONLY", "CSRF_COOKIE_SAMESITE",
    "CORS_ALLOWED_ORIGINS", "CSRF_TRUSTED_ORIGINS",
)
print(json.dumps({key: getattr(settings, key) for key in keys}, default=str))
""",
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("debug", [False, True])
def test_default_transport_configuration_does_not_trust_proxy(debug):
    result = isolated_settings(DJANGO_DEBUG=str(debug))
    assert result.returncode == 0, result.stderr
    values = json.loads(result.stdout)
    assert values["DEBUG"] is debug
    assert values["ALLOWED_HOSTS"] == ["localhost", "127.0.0.1", "[::1]"]
    assert values["SECURE_PROXY_SSL_HEADER"] is None
    assert values["HTTPS_PROXY_NETWORKS"] == []
    assert values["SECURE_SSL_REDIRECT"] is False
    assert values["SECURE_HSTS_SECONDS"] == 0
    assert values["SECURE_HSTS_INCLUDE_SUBDOMAINS"] is False
    assert values["SECURE_HSTS_PRELOAD"] is False
    assert values["SESSION_COOKIE_SECURE"] is not debug
    assert values["CSRF_COOKIE_SECURE"] is not debug
    assert values["SESSION_COOKIE_HTTPONLY"] is True
    assert values["CSRF_COOKIE_HTTPONLY"] is False
    assert values["SESSION_COOKIE_SAMESITE"] == values["CSRF_COOKIE_SAMESITE"] == "Lax"
    assert (
        values["ADMIN_ENABLED"] is values["API_DOCS_ENABLED"] is values["API_DOCS_PUBLIC"] is debug
    )
    assert (
        values["CORS_ALLOWED_ORIGINS"]
        == values["CSRF_TRUSTED_ORIGINS"]
        == (["http://localhost:4200", "http://127.0.0.1:4200"] if debug else [])
    )


@pytest.mark.parametrize(
    "name,value",
    [
        ("DJANGO_ALLOWED_HOSTS", "*"),
        ("DJANGO_ALLOWED_HOSTS", ".example.invalid"),
        ("DJANGO_ALLOWED_HOSTS", "example.invalid:443"),
        ("DJANGO_ALLOWED_HOSTS", ""),
        ("DJANGO_CSRF_TRUSTED_ORIGINS", "https://*.example.invalid"),
        ("DJANGO_CSRF_TRUSTED_ORIGINS", "http://example.invalid"),
        ("DJANGO_CORS_ALLOWED_ORIGINS", "https://example.invalid/path"),
        ("DJANGO_CORS_ALLOWED_ORIGINS", "https://example.invalid:70000"),
        ("DJANGO_HTTPS_PROXY_NETWORKS", "0.0.0.0/0"),
        ("DJANGO_SECURE_HSTS_SECONDS", "-1"),
    ],
)
def test_reject_unrestricted_or_invalid_production_settings(name, value):
    result = isolated_settings(DJANGO_DEBUG="False", **{name: value})
    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert name in result.stderr


def test_opt_in_configuration_keeps_hsts_scoped_to_host():
    result = isolated_settings(
        DJANGO_DEBUG="False",
        DJANGO_ALLOWED_HOSTS="app.example.invalid",
        DJANGO_CSRF_TRUSTED_ORIGINS="https://ui.example.invalid:8443",
        DJANGO_CORS_ALLOWED_ORIGINS="https://ui.example.invalid:8443",
        DJANGO_HTTPS_PROXY_NETWORKS="192.0.2.10/32,2001:db8::1/128",
        DJANGO_SECURE_SSL_REDIRECT="True",
        DJANGO_SECURE_HSTS_SECONDS="300",
    )
    assert result.returncode == 0, result.stderr
    values = json.loads(result.stdout)
    assert values["SECURE_PROXY_SSL_HEADER"] == [VERIFIED_HTTPS_META, "https"]
    assert values["SECURE_SSL_REDIRECT"] is True
    assert values["SECURE_HSTS_SECONDS"] == 300
    assert not values["SECURE_HSTS_INCLUDE_SUBDOMAINS"] and not values["SECURE_HSTS_PRELOAD"]


def test_https_deployment_flags_do_not_change_local_debug_http():
    result = isolated_settings(
        DJANGO_DEBUG="True",
        DJANGO_HTTPS_PROXY_NETWORKS="192.0.2.10/32",
        DJANGO_SECURE_SSL_REDIRECT="True",
        DJANGO_SECURE_HSTS_SECONDS="300",
    )
    assert result.returncode == 0, result.stderr
    values = json.loads(result.stdout)
    assert values["HTTPS_PROXY_NETWORKS"] == []
    for key in ("SECURE_PROXY_SSL_HEADER", "SECURE_SSL_REDIRECT", "SECURE_HSTS_SECONDS"):
        assert not values[key]
    assert values["CSRF_TRUSTED_ORIGINS"] == ["http://localhost:4200", "http://127.0.0.1:4200"]


@pytest.fixture
def verified_https(settings):
    settings.DEBUG = False
    settings.ALLOWED_HOSTS = ["testserver"]
    settings.HTTPS_PROXY_NETWORKS = (ip_network("192.0.2.10/32"),)
    settings.SECURE_PROXY_SSL_HEADER = (VERIFIED_HTTPS_META, "https")
    settings.SECURE_SSL_REDIRECT = True
    settings.SECURE_HSTS_SECONDS = 300


def test_https_redirect_preserves_path_and_query_and_does_not_loop(verified_https):
    client = Client()
    response = client.get(HEALTH + "?probe=1", REMOTE_ADDR=TRUSTED_PEER)
    assert response.status_code == 301
    assert response["Location"] == "https://testserver" + HEALTH + "?probe=1"
    assert "Strict-Transport-Security" not in response.headers
    for attrs in (
        {"secure": True},
        {"REMOTE_ADDR": TRUSTED_PEER, "HTTP_X_FORWARDED_PROTO": "https"},
        {"REMOTE_ADDR": "::ffff:192.0.2.10", "HTTP_X_FORWARDED_PROTO": "https"},
    ):
        secure_response = client.get(HEALTH + "?probe=1", **attrs)
        assert secure_response.status_code == 200
        assert secure_response["Strict-Transport-Security"] == "max-age=300"


@pytest.mark.parametrize(
    "peer,proto",
    [("192.0.2.11", "https"), (TRUSTED_PEER, "https,http"), (TRUSTED_PEER, "http,https")],
)
def test_raw_forwarded_headers_cannot_mark_unverified_request_secure(verified_https, peer, proto):
    response = Client().get(
        HEALTH,
        REMOTE_ADDR=peer,
        HTTP_X_FORWARDED_PROTO=proto,
        HTTP_X_FORWARDED_HOST="other.example.invalid",
        HTTP_X_FORWARDED_PORT="8443",
        **{VERIFIED_HTTPS_META: "https"},
    )
    assert response.status_code == 301
    assert response["Location"] == "https://testserver" + HEALTH
    assert "Strict-Transport-Security" not in response.headers


@pytest.mark.parametrize("path", [HEALTH, "/static/api/swagger.js"])
def test_reject_host_outside_allowlist_before_redirect_and_static(verified_https, path):
    response = Client().get(
        path,
        secure=path.startswith("/static/"),
        HTTP_HOST="other.example.invalid",
        HTTP_X_FORWARDED_HOST="testserver",
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_proxy_https_csrf_cors_cookies_and_logout(verified_https, settings, user):
    settings.CSRF_COOKIE_SECURE = settings.SESSION_COOKIE_SECURE = True
    settings.CSRF_TRUSTED_ORIGINS = settings.CORS_ALLOWED_ORIGINS = ["https://ui.example.invalid"]
    browser = Client(enforce_csrf_checks=True)
    peer = {
        "REMOTE_ADDR": TRUSTED_PEER,
        "HTTP_X_FORWARDED_PROTO": "https",
        "HTTP_HOST": "testserver",
    }
    token = browser.get(CSRF, **peer).json()["csrf_token"]
    csrf_cookie = browser.cookies["csrftoken"]
    assert (
        csrf_cookie["secure"] and not csrf_cookie["httponly"] and csrf_cookie["samesite"] == "Lax"
    )
    payload = {"username": user.username, "password": "senha-sintetica-teste-123"}
    for origin in ("http://ui.example.invalid", "https://other.example.invalid"):
        refused = browser.post(
            LOGIN,
            payload,
            content_type="application/json",
            HTTP_ORIGIN=origin,
            HTTP_X_CSRFTOKEN=token,
            **peer,
        )
        assert refused.status_code == 403
        assert "Access-Control-Allow-Origin" not in refused.headers
    origin = "https://ui.example.invalid"
    assert (
        browser.post(
            LOGIN, payload, content_type="application/json", HTTP_ORIGIN=origin, **peer
        ).status_code
        == 403
    )
    accepted = browser.post(
        LOGIN,
        payload,
        content_type="application/json",
        HTTP_ORIGIN=origin,
        HTTP_X_CSRFTOKEN=token,
        **peer,
    )
    assert accepted.status_code == 200
    assert accepted["Access-Control-Allow-Origin"] == origin
    assert accepted["Access-Control-Allow-Credentials"] == "true"
    session = browser.cookies["sessionid"]
    assert session["secure"] and session["httponly"] and session["samesite"] == "Lax"
    assert browser.get("/api/v1/auth/me/", **peer).status_code == 200
    logout = {"HTTP_X_CSRFTOKEN": accepted.json()["csrf_token"], **peer}
    assert browser.post("/api/v1/auth/logout/", **logout).status_code == 403
    assert (
        browser.post(
            "/api/v1/auth/logout/", HTTP_REFERER="https://testserver/conta/", **logout
        ).status_code
        == 204
    )
    assert browser.get("/api/v1/auth/me/", **peer).status_code == 403


@pytest.mark.django_db
def test_https_swagger_staff_and_admin_disabled(verified_https, settings, user):
    settings.API_DOCS_ENABLED = True
    settings.API_DOCS_PUBLIC = False
    settings.ADMIN_ENABLED = False
    client = Client()
    peer = {"REMOTE_ADDR": TRUSTED_PEER, "HTTP_X_FORWARDED_PROTO": "https"}
    routes = ("/api/docs/", "/api/schema/", "/api/schema/?format=json")
    assert all(client.get(path, **peer).status_code == 403 for path in routes)
    client.force_login(user)
    assert all(client.get(path, **peer).status_code == 403 for path in routes)
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    assert all(client.get(path, **peer).status_code == 200 for path in routes)
    assert client.get("/admin/", **peer).status_code == 404
    assert client.get("/admin/login/", **peer).status_code == 404


def test_proxy_scheme_and_client_ip_trust_are_independent(verified_https, settings):
    client = Client(enforce_csrf_checks=True)
    peer = {
        "REMOTE_ADDR": TRUSTED_PEER,
        "HTTP_X_FORWARDED_PROTO": "https",
        "HTTP_HOST": "testserver",
    }
    token = client.get(CSRF, **peer).json()["csrf_token"]

    def attempt(forwarded_ip):
        return client.post(
            LOGIN,
            {},
            content_type="application/json",
            HTTP_ORIGIN="https://testserver",
            HTTP_X_CSRFTOKEN=token,
            HTTP_X_FORWARDED_FOR=forwarded_ip,
            **peer,
        )

    for index in range(10):
        assert attempt(f"198.51.100.{index + 1}").status_code == 400
    assert attempt("203.0.113.1").status_code == 429

    settings.LOGIN_TRUSTED_PROXY_NETWORKS = (ip_network("192.0.2.10/32"),)
    for _ in range(10):
        assert attempt("198.51.100.1").status_code == 400
    assert attempt("198.51.100.1").status_code == 429
    assert attempt("203.0.113.1").status_code == 400
