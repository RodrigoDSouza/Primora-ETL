"""Real cookie sessions and Django CSRF checks; no identity-provider calls."""

import json
import os
import subprocess
import sys
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.conf import settings as django_settings
from django.contrib.auth.models import Permission
from django.contrib.sessions.models import Session
from django.core.cache import caches
from django.core.cache.backends.locmem import LocMemCache
from django.db import DatabaseError
from django.test import Client
from django.urls import Resolver404, resolve, reverse
from django.utils import timezone

from apps.api.views.auth import LoginThrottle
from apps.etl.models import ArquivoImportado, EventoAuditoria, ExecucaoETL

from . import test_api as api_fixtures

api_record_factory = api_fixtures.api_record_factory
pytestmark = pytest.mark.django_db
PASSWORD = "senha-sintetica-teste-123"
ORIGIN = "http://localhost:4200"


def url(name):
    return reverse(f"api:auth-{name}")


@contextmanager
def private_login_cache():
    local = LocMemCache(f"backend03-auth-tests-{uuid4()}", {})
    try:
        with patch.object(LoginThrottle, "cache", local):
            yield local
    finally:
        local.clear()  # Only this test-owned namespace; never the default cache.


@pytest.fixture(autouse=True)
def isolated_throttle_cache():
    with private_login_cache() as local:
        yield local


@pytest.fixture
def browser():
    return Client(enforce_csrf_checks=True)


def csrf(browser, **kwargs):
    response = browser.get(url("csrf"), **kwargs)
    assert response.status_code == 200
    assert set(response.json()) == {"csrf_token"}
    return response.json()["csrf_token"]


def signin(browser, user, *, token=None, **kwargs):
    token = csrf(browser, **kwargs) if token is None else token
    return browser.post(
        url("login"),
        {"username": user.username, "password": PASSWORD},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
        **kwargs,
    )


def assert_public_user(payload, user, permissions=None):
    assert payload == {
        "id": user.pk,
        "nome_exibicao": user.get_full_name().strip() or user.username,
        "permissoes": permissions or [],
    }


def test_anonymous_me_is_json_forbidden_and_csrf_is_public(browser):
    response = browser.get(url("me"))
    assert response.status_code == 403
    assert response.headers["Content-Type"].startswith("application/json")
    assert "Location" not in response
    token = csrf(browser)
    assert len(token) == 64
    assert "csrftoken" in browser.cookies
    assert "sessionid" not in browser.cookies
    assert not Session.objects.exists()


def test_login_rotates_session_and_csrf_and_returns_only_public_data(browser, user):
    user.first_name, user.last_name = "Nome", "Publico"
    user.email = "segredo@example.invalid"
    user.save(update_fields=["first_name", "last_name", "email"])
    session = browser.session
    session["non_auth_data"] = "preserved-by-django"
    session.save()
    old_key = session.session_key
    token = csrf(browser)
    old_csrf_secret = browser.cookies["csrftoken"].value
    response = signin(browser, user, token=token)
    assert response.status_code == 200
    assert set(response.json()) == {"usuario", "csrf_token"}
    assert_public_user(response.json()["usuario"], user)
    assert browser.session.session_key != old_key
    assert not Session.objects.filter(session_key=old_key).exists()
    assert browser.session["non_auth_data"] == "preserved-by-django"
    assert browser.cookies["csrftoken"].value != old_csrf_secret
    assert len(response.json()["csrf_token"]) == 64
    me = browser.get(url("me"))
    assert me.status_code == 200
    assert set(me.json()) == {"usuario"}
    assert_public_user(me.json()["usuario"], user)
    for secret in (user.password, user.email, browser.session.session_key, "non_auth_data"):
        assert secret not in response.content.decode() + me.content.decode()
    # Login has invalidated the pre-login CSRF secret.
    assert browser.post(url("logout"), HTTP_X_CSRFTOKEN=token).status_code == 403
    user.refresh_from_db()
    assert user.last_login is not None
    assert not user.is_staff and not user.is_superuser
    assert not user.groups.exists() and not user.user_permissions.exists()


@pytest.mark.parametrize("mode", ["password", "missing_user", "inactive"])
def test_invalid_credentials_are_indistinguishable_and_create_no_session(browser, user, mode):
    username, password = user.username, PASSWORD
    if mode == "password":
        password = "wrong-password"
    elif mode == "missing_user":
        username = "unknown-account"
    else:
        user.is_active = False
        user.save(update_fields=["is_active"])
    token = csrf(browser)
    response = browser.post(
        url("login"),
        {"username": username, "password": password},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 400
    assert response.json() == {"detail": "Credenciais invalidas."}
    assert not Session.objects.exists()
    assert browser.get(url("me")).status_code == 403


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"username": "x"},
        {"password": "x"},
        {"username": "x", "password": ""},
        {"username": "x" * 151, "password": "x"},
        {"username": "x", "password": "x" * 1025},
        {"username": "x", "password": "x", "is_staff": True},
        {"username": "x", "password": "x", "id_token": "untrusted-google-token"},
        {"id_token": "untrusted-google-token"},
        ["username", "password"],
    ],
)
def test_invalid_login_schema_never_creates_identity_or_session(browser, user, payload):
    if (
        isinstance(payload, dict)
        and "username" in payload
        and ("is_staff" in payload or "id_token" in payload)
    ):
        payload = {**payload, "username": user.username, "password": PASSWORD}
    before = type(user).objects.values().get(pk=user.pk)
    token = csrf(browser)
    response = browser.post(
        url("login"), payload, content_type="application/json", HTTP_X_CSRFTOKEN=token
    )
    assert response.status_code == 400
    assert not Session.objects.exists()
    user.refresh_from_db()
    assert not user.is_staff and not user.is_superuser
    assert not user.user_permissions.exists()
    assert "untrusted-google-token" not in response.content.decode()
    assert type(user).objects.values().get(pk=user.pk) == before


@pytest.mark.parametrize(
    "body",
    [
        '{"username":"one","username":"two","password":"private"}',
        '{"username":"one","password":NaN}',
        "{",
    ],
)
def test_malformed_login_json_is_sanitized(browser, body):
    response = browser.post(
        url("login"), body, content_type="application/json", HTTP_X_CSRFTOKEN=csrf(browser)
    )
    assert response.status_code == 400
    assert "private" not in response.content.decode()


@pytest.mark.parametrize("name", ["login", "logout"])
@pytest.mark.parametrize("authenticated", [False, True])
@pytest.mark.parametrize("failure", ["missing", "wrong", "origin"])
def test_csrf_is_required_even_for_anonymous_login_and_logout(
    browser, user, name, authenticated, failure
):
    if authenticated:
        assert signin(browser, user).status_code == 200
    token = csrf(browser)
    kwargs = {}
    if failure != "missing":
        kwargs["HTTP_X_CSRFTOKEN"] = "a" * 64 if failure == "wrong" else token
    if failure == "origin":
        kwargs["HTTP_ORIGIN"] = "https://evil.example.invalid"
    response = browser.post(
        url(name),
        {"username": user.username, "password": PASSWORD},
        content_type="application/json",
        **kwargs,
    )
    assert response.status_code == 403
    assert response.json() == {"detail": "Verificacao CSRF recusada."}
    assert browser.get(url("me")).status_code == (200 if authenticated else 403)


def test_logout_flushes_session_and_replayed_cookie_is_rejected(browser, user):
    login = signin(browser, user)
    assert login.status_code == 200
    key = browser.session.session_key
    old_secret = browser.cookies["csrftoken"].value
    response = browser.post(url("logout"), HTTP_X_CSRFTOKEN=login.json()["csrf_token"])
    assert response.status_code == 204 and response.content == b""
    assert response.cookies["sessionid"].value == ""
    assert response.cookies["sessionid"]["max-age"] == 0
    assert not Session.objects.filter(session_key=key).exists()
    assert browser.cookies["csrftoken"].value != old_secret
    attacker = Client(enforce_csrf_checks=True)
    attacker.cookies["sessionid"] = key
    assert attacker.get(url("me")).status_code == 403
    # Idempotent anonymous logout still requires a current CSRF token.
    assert browser.post(url("logout"), HTTP_X_CSRFTOKEN=csrf(browser)).status_code == 204


def test_expired_session_is_rejected(browser, user):
    assert signin(browser, user).status_code == 200
    Session.objects.filter(session_key=browser.session.session_key).update(
        expire_date=timezone.now() - timedelta(seconds=1)
    )
    assert browser.get(url("me")).status_code == 403


@pytest.mark.parametrize("name", ["login", "logout"])
def test_get_never_authenticates_or_logs_out(browser, user, name):
    assert signin(browser, user).status_code == 200
    key = browser.session.session_key
    response = browser.get(url(name))
    assert response.status_code == 405
    assert browser.get(url("me")).status_code == 200
    assert browser.session.session_key == key


@pytest.mark.parametrize("name", ["me", "csrf"])
def test_read_endpoints_do_not_accept_post(browser, user, name):
    if name == "me":
        assert signin(browser, user).status_code == 200
    token = csrf(browser)
    assert browser.post(url(name), HTTP_X_CSRFTOKEN=token).status_code == 405


@pytest.mark.parametrize("name", ["csrf", "me", "login", "logout"])
def test_auth_responses_are_never_cached(browser, user, name):
    login = signin(browser, user)
    assert login.status_code == 200
    if name == "login":
        response = login
    elif name == "logout":
        response = browser.post(url(name), HTTP_X_CSRFTOKEN=login.json()["csrf_token"])
    else:
        response = browser.get(url(name))
    assert "no-store" in response.headers["Cache-Control"]
    assert "private" in response.headers["Cache-Control"]


@pytest.mark.parametrize("privilege", ["normal", "staff", "view", "direct", "group", "superuser"])
def test_me_exposes_only_effective_public_permissions(browser, user, django_user_model, privilege):
    if privilege in {"staff", "superuser"}:
        user.is_staff = True
        user.is_superuser = privilege == "superuser"
        user.save(update_fields=["is_staff", "is_superuser"])
    elif privilege in {"view", "direct", "group"}:
        permission = Permission.objects.get(
            content_type__app_label="etl",
            codename=("view_eventoauditoria" if privilege == "view" else "view_all_audit"),
        )
        if privilege == "group":
            from django.contrib.auth.models import Group

            group = Group.objects.create(name="auditores-sinteticos")
            group.permissions.add(permission)
            user.groups.add(group)
        else:
            user.user_permissions.add(permission)
    response = signin(browser, user)
    assert response.status_code == 200
    expected = ["etl.view_all_audit"] if privilege in {"direct", "group", "superuser"} else []
    assert_public_user(response.json()["usuario"], user, expected)
    assert_public_user(browser.get(url("me")).json()["usuario"], user, expected)


def test_session_rest_keeps_operational_and_audit_permissions(
    browser, user, other_user, api_record_factory
):
    own_file, own_execution = api_record_factory()
    foreign_file, foreign_execution = api_record_factory(owner=other_user)
    for document, execution in ((own_file, own_execution), (foreign_file, foreign_execution)):
        EventoAuditoria.objects.create(
            arquivo=document,
            execucao=execution,
            operacao="importacao_confirmada",
            origem="sistema",
            resultado="sucesso",
        )
    assert signin(browser, user).status_code == 200
    assert browser.get(reverse("api:importacao-detail", args=[own_file.pk])).status_code == 200
    assert browser.get(reverse("api:importacao-detail", args=[foreign_file.pk])).status_code == 404
    assert (
        browser.get(reverse("api:execucao-detail", args=[foreign_execution.pk])).status_code == 404
    )
    assert browser.get(reverse("api:auditoria-eventos")).json()["count"] == 1
    user.user_permissions.add(
        Permission.objects.get(content_type__app_label="etl", codename="view_all_audit")
    )
    assert browser.get(url("me")).json()["usuario"]["permissoes"] == ["etl.view_all_audit"]
    assert browser.get(reverse("api:auditoria-eventos")).json()["count"] == 2
    assert (
        browser.get(reverse("api:execucao-detail", args=[foreign_execution.pk])).status_code == 404
    )
    before = list(ExecucaoETL.objects.order_by("pk").values())
    response = browser.post(
        reverse("api:importacao-processar", args=[foreign_file.pk]),
        {},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf(browser),
    )
    assert response.status_code == 404
    assert list(ExecucaoETL.objects.order_by("pk").values()) == before
    assert ArquivoImportado.objects.count() == 2


def test_html_and_rest_share_the_same_session(browser, user):
    assert signin(browser, user).status_code == 200
    assert browser.get(reverse("etl:upload")).status_code == 200
    browser.post(reverse("core:logout"), HTTP_X_CSRFTOKEN=csrf(browser))
    assert browser.get(url("me")).status_code == 403
    token = csrf(browser)
    response = browser.post(
        reverse("core:login"),
        {"username": user.username, "password": PASSWORD},
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 302
    assert browser.get(url("me")).status_code == 200


@pytest.mark.parametrize("debug", [False, True])
def test_secure_cookie_defaults_are_not_weakened(debug):
    env = os.environ.copy()
    env["DJANGO_DEBUG"] = str(debug)
    env.pop("DJANGO_CORS_ALLOWED_ORIGINS", None)
    env.pop("DJANGO_CSRF_TRUSTED_ORIGINS", None)
    script = """import json,runpy
s=runpy.run_path("config/settings.py")
print(json.dumps({key:s[key] for key in ("SESSION_COOKIE_SECURE","CSRF_COOKIE_SECURE","SESSION_COOKIE_HTTPONLY","SESSION_COOKIE_SAMESITE","CORS_ALLOWED_ORIGINS","CSRF_TRUSTED_ORIGINS","CORS_ALLOW_ALL_ORIGINS")}))"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", script], env=env, capture_output=True, text=True, check=True
    )
    values = json.loads(result.stdout)
    assert values["SESSION_COOKIE_SECURE"] is (not debug)
    assert values["CSRF_COOKIE_SECURE"] is (not debug)
    assert values["SESSION_COOKIE_HTTPONLY"] is True
    assert values["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert values["CORS_ALLOW_ALL_ORIGINS"] is False
    expected = ["http://localhost:4200", "http://127.0.0.1:4200"] if debug else []
    assert values["CORS_ALLOWED_ORIGINS"] == values["CSRF_TRUSTED_ORIGINS"] == expected


def test_https_response_sets_secure_session_cookie(browser, user, settings):
    settings.SESSION_COOKIE_SECURE = True
    settings.CSRF_COOKIE_SECURE = True
    token = csrf(browser, secure=True)
    response = signin(browser, user, token=token, secure=True, HTTP_ORIGIN="https://testserver")
    assert response.status_code == 200
    session_cookie = response.cookies[django_settings.SESSION_COOKIE_NAME]
    assert session_cookie["secure"] and session_cookie["httponly"]
    assert session_cookie["samesite"] == "Lax"
    assert response.cookies["csrftoken"]["secure"]


@pytest.mark.parametrize("origin", [ORIGIN, "http://127.0.0.1:4200"])
def test_allowed_cross_origin_login_logout_and_preflight(browser, user, settings, origin):
    settings.CORS_ALLOWED_ORIGINS = [origin]
    settings.CSRF_TRUSTED_ORIGINS = [origin]
    preflight = browser.options(
        url("login"),
        HTTP_ORIGIN=origin,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type,x-csrftoken",
    )
    assert preflight.status_code == 200
    assert preflight.headers["Access-Control-Allow-Origin"] == origin
    assert preflight.headers["Access-Control-Allow-Credentials"] == "true"
    assert "x-csrftoken" in preflight.headers["Access-Control-Allow-Headers"]
    assert "origin" in preflight.headers["Vary"].lower()
    login = signin(browser, user, HTTP_ORIGIN=origin)
    assert login.status_code == 200
    assert login.headers["Access-Control-Allow-Origin"] == origin
    me = browser.get(url("me"), HTTP_ORIGIN=origin)
    assert me.status_code == 200
    assert me.headers["Access-Control-Allow-Credentials"] == "true"
    logout = browser.post(
        url("logout"), HTTP_ORIGIN=origin, HTTP_X_CSRFTOKEN=login.json()["csrf_token"]
    )
    assert logout.status_code == 204
    assert logout.headers["Access-Control-Allow-Origin"] == origin


@pytest.mark.parametrize(
    "origin", ["https://evil.example.invalid", "null", "http://localhost:4201"]
)
def test_untrusted_origins_cannot_read_or_authenticate(browser, user, settings, origin):
    settings.CORS_ALLOWED_ORIGINS = [ORIGIN]
    settings.CSRF_TRUSTED_ORIGINS = [ORIGIN]
    bootstrap = browser.get(url("csrf"), HTTP_ORIGIN=origin)
    assert "Access-Control-Allow-Origin" not in bootstrap
    response = signin(browser, user, token=bootstrap.json()["csrf_token"], HTTP_ORIGIN=origin)
    assert response.status_code == 403
    assert "Access-Control-Allow-Origin" not in response
    assert browser.get(url("me")).status_code == 403


def test_cors_is_not_a_replacement_for_csrf(browser, user, settings):
    settings.CORS_ALLOWED_ORIGINS = [ORIGIN]
    settings.CSRF_TRUSTED_ORIGINS = []
    response = signin(browser, user, HTTP_ORIGIN=ORIGIN)
    assert response.status_code == 403
    assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert response.json() == {"detail": "Verificacao CSRF recusada."}


@pytest.mark.parametrize(
    "route", ["/accounts/google/login/", "/accounts/google/login/callback/", "/api/v1/auth/google/"]
)
def test_google_is_not_exposed_without_an_adopted_provider(route, settings, monkeypatch):
    monkeypatch.setenv("GOOGLE_OIDC_CLIENT_ID", "synthetic-no-activation")
    monkeypatch.setenv("GOOGLE_OIDC_CLIENT_SECRET", "synthetic-no-activation")
    assert not any(app.startswith("allauth") for app in settings.INSTALLED_APPS)
    with pytest.raises(Resolver404):
        resolve(route)


def test_login_throttle_does_not_trust_forwarded_headers(browser):
    token = csrf(browser)
    for index in range(10):
        response = browser.post(
            url("login"),
            {},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
            HTTP_X_FORWARDED_FOR=f"192.0.2.{index}",
        )
        assert response.status_code == 400
    response = browser.post(
        url("login"), {}, content_type="application/json", HTTP_X_CSRFTOKEN=token
    )
    assert response.status_code == 429
    assert "Retry-After" in response


def test_login_database_failure_is_sanitized(browser, monkeypatch):
    def fail(*args, **kwargs):
        raise DatabaseError("password=private-secret SELECT internal")

    monkeypatch.setattr("apps.api.views.auth.AuthenticationForm.is_valid", fail)
    response = browser.post(
        url("login"),
        {"username": "x", "password": "x"},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf(browser),
    )
    assert response.status_code == 503
    assert response.json() == {"detail": "Serviço temporariamente indisponível."}
    assert "private-secret" not in response.content.decode()


def throttle_key():
    return LoginThrottle.cache_format % {"scope": "auth_login", "ident": "127.0.0.1"}


def exhaust_login_quota(browser, token, local):
    remaining = 10 - len(local.get(throttle_key(), []))
    for _ in range(remaining):
        response = browser.post(
            url("login"), {}, content_type="application/json", HTTP_X_CSRFTOKEN=token
        )
        assert response.status_code == 400
    assert len(local.get(throttle_key())) == 10


@pytest.mark.parametrize(
    "method,status",
    [
        ("get", 405),
        ("head", 405),
        ("options", 200),
        ("put", 405),
        ("patch", 405),
        ("delete", 405),
    ],
)
@pytest.mark.parametrize("exhausted", [False, True])
def test_non_post_methods_leave_login_quota_unchanged(
    browser, user, isolated_throttle_cache, method, status, exhausted
):
    token = csrf(browser)
    local = isolated_throttle_cache
    if exhausted:
        exhaust_login_quota(browser, token, local)
    history = local.get(throttle_key(), [])
    for _ in range(12):
        response = getattr(browser, method)(url("login"), HTTP_X_CSRFTOKEN=token)
        assert response.status_code == status
    assert local.get(throttle_key(), []) == history
    response = signin(browser, user, token=token)
    assert response.status_code == (429 if exhausted else 200)
    assert browser.get(url("me")).status_code == (403 if exhausted else 200)


@pytest.mark.parametrize("authenticated", [False, True])
@pytest.mark.parametrize("exhausted", [False, True])
def test_csrf_failure_precedes_throttle_and_consumes_no_quota(
    browser, user, isolated_throttle_cache, authenticated, exhausted
):
    if authenticated:
        assert signin(browser, user).status_code == 200
    token = csrf(browser)
    local = isolated_throttle_cache
    if exhausted:
        exhaust_login_quota(browser, token, local)
    history = local.get(throttle_key(), [])
    for _ in range(12):
        response = browser.post(
            url("login"),
            {"username": user.username, "password": PASSWORD},
            content_type="application/json",
        )
        assert response.status_code == 403
        assert response.json() == {"detail": "Verificacao CSRF recusada."}
    assert local.get(throttle_key(), []) == history
    # An unsupported unsafe method still goes through CSRF before its 405.
    assert browser.put(url("login"), {}, content_type="application/json").status_code == 403
    assert local.get(throttle_key(), []) == history
    assert signin(browser, user, token=token).status_code == (429 if exhausted else 200)


@pytest.mark.parametrize(
    "extra",
    [
        {"is_staff": True},
        {"is_superuser": True},
        {"id_token": "synthetic-google-token-never-consumed"},
        {"permissoes": ["etl.view_all_audit"]},
    ],
)
def test_forbidden_fields_with_valid_credentials_stop_before_authentication(
    browser, user, extra, monkeypatch
):
    before = type(user).objects.values().get(pk=user.pk)
    identities = type(user).objects.count()
    token = csrf(browser)

    def forbidden(*args, **kwargs):
        pytest.fail("Forbidden fields must not reach credential/provider authentication")

    with monkeypatch.context() as guard:
        guard.setattr("apps.api.views.auth.AuthenticationForm.is_valid", forbidden)
        response = browser.post(
            url("login"),
            {"username": user.username, "password": PASSWORD, **extra},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
    assert response.status_code == 400
    assert response.json() == {"detail": "Campos nao permitidos."}
    assert not Session.objects.exists()
    assert browser.get(url("me")).status_code == 403
    assert type(user).objects.values().get(pk=user.pk) == before
    assert type(user).objects.count() == identities
    user.refresh_from_db()
    assert not user.is_staff and not user.is_superuser
    assert not user.groups.exists() and not user.user_permissions.exists()
    assert "synthetic-google-token" not in response.content.decode()
    # Positive control: these exact credentials work when extra fields are removed.
    assert signin(browser, user, token=token).status_code == 200


def test_private_throttle_cache_preserves_other_namespaces_and_entries(
    browser, settings, isolated_throttle_cache
):
    # Even the default-cache sentinel belongs to a test-only backend. Never touch
    # a deployment's shared cache while proving isolation and fixture cleanup.
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": f"backend03-default-sentinel-{uuid4()}",
        }
    }
    default = caches["default"]
    default.set("unrelated", "default-sentinel", 300)
    isolated_throttle_cache.set("unrelated", "outer-sentinel", 300)
    with private_login_cache() as inner:
        inner.set("unrelated", "inner-sentinel", 300)
        token = csrf(browser)
        exhaust_login_quota(browser, token, inner)
        assert (
            browser.post(
                url("login"), {}, content_type="application/json", HTTP_X_CSRFTOKEN=token
            ).status_code
            == 429
        )
        assert inner.get("unrelated") == "inner-sentinel"
        assert default.get("unrelated") == "default-sentinel"
        assert isolated_throttle_cache.get("unrelated") == "outer-sentinel"
    assert LoginThrottle.cache is isolated_throttle_cache
    assert default.get("unrelated") == "default-sentinel"
    assert isolated_throttle_cache.get("unrelated") == "outer-sentinel"
    default.delete("unrelated")


def test_protected_apis_reject_session_and_cookie_replay_after_rest_logout(
    browser, user, api_record_factory
):
    document, execution = api_record_factory()
    event = EventoAuditoria.objects.create(
        arquivo=document,
        execucao=execution,
        operacao="importacao_confirmada",
        origem="sistema",
        resultado="sucesso",
    )
    targets = [
        reverse("api:importacao-list"),
        reverse("api:importacao-detail", args=[document.pk]),
        reverse("api:execucao-list"),
        reverse("api:execucao-detail", args=[execution.pk]),
        reverse("api:auditoria-eventos"),
        reverse("api:auditoria-execucoes"),
        reverse("api:auditoria-evento-detail", args=[event.pk]),
    ]
    login = signin(browser, user)
    assert login.status_code == 200
    key = browser.cookies["sessionid"].value
    for target in targets:
        assert browser.get(target).status_code == 200
    before = list(ExecucaoETL.objects.order_by("pk").values())
    events = list(EventoAuditoria.objects.order_by("pk").values())
    assert (
        browser.post(url("logout"), HTTP_X_CSRFTOKEN=login.json()["csrf_token"]).status_code == 204
    )
    attacker = Client(enforce_csrf_checks=True)
    attacker.cookies["sessionid"] = key
    for target in targets:
        assert browser.get(target).status_code == 403
        assert attacker.get(target).status_code == 403
    response = browser.post(
        reverse("api:importacao-processar", args=[document.pk]),
        {},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf(browser),
    )
    assert response.status_code == 403
    assert list(ExecucaoETL.objects.order_by("pk").values()) == before
    assert list(EventoAuditoria.objects.order_by("pk").values()) == events


def test_second_account_flushes_first_account_session_and_ownership(
    browser, user, other_user, api_record_factory
):
    other_user.set_password(PASSWORD)
    other_user.save(update_fields=["password"])
    own, _ = api_record_factory()
    foreign, _ = api_record_factory(owner=other_user)
    assert signin(browser, user).status_code == 200
    old_key = browser.cookies["sessionid"].value
    old_secret = browser.cookies["csrftoken"].value
    session = browser.session
    session["first-account-marker"] = "must-be-flushed"
    session.save()
    assert browser.get(reverse("api:importacao-detail", args=[own.pk])).status_code == 200
    assert browser.get(reverse("api:importacao-detail", args=[foreign.pk])).status_code == 404
    response = signin(browser, other_user, token=csrf(browser))
    assert response.status_code == 200
    assert_public_user(response.json()["usuario"], other_user)
    assert browser.cookies["sessionid"].value != old_key
    assert browser.cookies["csrftoken"].value != old_secret
    assert not Session.objects.filter(session_key=old_key).exists()
    assert "first-account-marker" not in browser.session
    assert browser.get(reverse("api:importacao-detail", args=[own.pk])).status_code == 404
    assert browser.get(reverse("api:importacao-detail", args=[foreign.pk])).status_code == 200
    attacker = Client(enforce_csrf_checks=True)
    attacker.cookies["sessionid"] = old_key
    assert attacker.get(url("me")).status_code == 403
    for account in (user, other_user):
        account.refresh_from_db()
        assert not account.is_staff and not account.is_superuser
        assert not account.user_permissions.exists()


def test_deactivated_authenticated_user_loses_access_on_next_request(
    browser, user, api_record_factory
):
    document, _ = api_record_factory()
    assert signin(browser, user).status_code == 200
    assert browser.get(reverse("api:importacao-detail", args=[document.pk])).status_code == 200
    user.is_active = False
    user.save(update_fields=["is_active"])
    for target in (url("me"), reverse("api:importacao-list"), reverse("api:auditoria-eventos")):
        assert browser.get(target).status_code == 403
    response = signin(browser, user, token=csrf(browser))
    assert response.status_code == 400
    assert response.json() == {"detail": "Credenciais invalidas."}
    assert browser.get(url("me")).status_code == 403


@pytest.mark.parametrize("authenticated", [False, True])
def test_failed_authentication_preserves_current_csrf_and_existing_session(
    browser, user, authenticated
):
    if authenticated:
        assert signin(browser, user).status_code == 200
    token = csrf(browser)
    old_secret = browser.cookies["csrftoken"].value
    old_session_cookie = (
        browser.cookies.get("sessionid").value if "sessionid" in browser.cookies else None
    )
    before = type(user).objects.values().get(pk=user.pk)
    response = browser.post(
        url("login"),
        {"username": user.username, "password": "wrong-password"},
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 400
    assert response.json() == {"detail": "Credenciais invalidas."}
    assert browser.cookies["csrftoken"].value == old_secret
    current_session_cookie = (
        browser.cookies.get("sessionid").value if "sessionid" in browser.cookies else None
    )
    assert current_session_cookie == old_session_cookie
    assert type(user).objects.values().get(pk=user.pk) == before
    assert browser.get(url("me")).status_code == (200 if authenticated else 403)
    if not authenticated:
        assert not Session.objects.exists()
    assert signin(browser, user, token=token).status_code == 200
    assert browser.cookies["csrftoken"].value != old_secret


def test_throttle_window_expires_at_sixty_seconds_without_sleep(
    browser, user, isolated_throttle_cache, monkeypatch
):
    clock = [1000.0]
    monkeypatch.setattr(LoginThrottle, "timer", staticmethod(lambda: clock[0]))
    token = csrf(browser)
    exhaust_login_quota(browser, token, isolated_throttle_cache)
    clock[0] = 1059.999
    response = signin(browser, user, token=token)
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "1"
    clock[0] = 1060.0
    assert signin(browser, user, token=token).status_code == 200
    assert isolated_throttle_cache.get(throttle_key()) == [1060.0]


@pytest.mark.parametrize("name,method", [("login", "post"), ("logout", "post"), ("me", "get")])
def test_auth_views_do_not_inherit_relaxed_global_authentication_or_permissions(
    browser, settings, name, method
):
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_AUTHENTICATION_CLASSES": [],
        "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    }
    response = getattr(browser, method)(url(name))
    assert response.status_code == 403
    if method == "post":
        assert response.json() == {"detail": "Verificacao CSRF recusada."}
    assert not Session.objects.exists()
