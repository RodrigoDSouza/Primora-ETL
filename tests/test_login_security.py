from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from ipaddress import ip_network
from types import SimpleNamespace

import pytest
from django.db import DatabaseError, connections
from django.test import Client
from django.utils import timezone

from apps.core import login_security
from apps.core.models import LoginAttemptBucket

REST = "/api/v1/auth/login/"
WEB = "/conta/entrar/"
ADMIN = "/admin/login/"
PASSWORD = "senha-sintetica-teste-123"


def submit(browser, path, username, password="senha-incorreta", *, csrf=True, **kwargs):
    headers = {}
    if csrf:
        token = browser.get("/api/v1/auth/csrf/").json()["csrf_token"]
        headers["HTTP_X_CSRFTOKEN"] = token
    payload = {"username": username, "password": password}
    if path == REST:
        return browser.post(path, payload, content_type="application/json", **headers, **kwargs)
    return browser.post(path, payload, **headers, **kwargs)


def failure(response, path):
    if path == REST:
        assert response.status_code == 400
        return response.json()["detail"]
    assert response.status_code == 200
    return list(response.context["form"].non_field_errors())


@pytest.mark.django_db
@pytest.mark.parametrize("path", [REST, WEB, ADMIN])
def test_generic_failure_with_and_without_account(path, user):
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    browser = Client(enforce_csrf_checks=True)
    known = failure(submit(browser, path, user.username), path)
    unknown = failure(submit(browser, path, "conta-inexistente"), path)
    assert known and known == unknown
    assert "_auth_user_id" not in browser.session


@pytest.mark.django_db
@pytest.mark.parametrize("path", [REST, WEB, ADMIN])
def test_csrf_required_and_success_uses_same_session(path, user):
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    browser = Client(enforce_csrf_checks=True)
    for _ in range(11):
        assert submit(browser, path, user.username, csrf=False).status_code == 403
    success = submit(browser, path, user.username, PASSWORD)
    assert success.status_code == (200 if path == REST else 302)
    assert browser.get("/api/v1/auth/me/").json()["usuario"]["id"] == user.pk
    assert browser.post("/conta/sair/").status_code == 403
    token = browser.get("/api/v1/auth/csrf/").json()["csrf_token"]
    assert browser.post("/conta/sair/", HTTP_X_CSRFTOKEN=token).status_code == 302
    assert browser.get("/api/v1/auth/me/").status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("username_exists", [False, True])
def test_shared_pair_quota_recovers_and_does_not_lock_other_origins(
    username_exists, user, other_user, monkeypatch
):
    now = [1000.0]
    monkeypatch.setattr(login_security, "clock", lambda: now[0])
    browser = Client(enforce_csrf_checks=True)
    username = user.username if username_exists else "conta-inexistente"
    for path in (REST, WEB, ADMIN, REST, WEB):
        assert failure(submit(browser, path, username), path)
    now[0] = 1059.25
    for path in (REST, WEB, ADMIN):
        blocked = submit(browser, path, username)
        assert blocked.status_code == 429
        assert blocked.headers["Retry-After"] == "1"
        assert "no-store" in blocked.headers["Cache-Control"]
    assert failure(submit(browser, WEB, other_user.username), WEB)
    assert failure(
        submit(browser, REST, username, REMOTE_ADDR="192.0.2.15", HTTP_X_FORWARDED_FOR="127.0.0.1"),
        REST,
    )
    now[0] = 1060.0
    assert failure(submit(browser, ADMIN, username), ADMIN)


@pytest.mark.django_db
def test_admin_policy_and_trusted_proxy(settings, user):
    user.is_staff = True
    user.save(update_fields=["is_staff"])
    browser = Client(enforce_csrf_checks=True)
    for path in ("/admin/", ADMIN, "/admin/auth/user/"):
        assert (
            browser.get(path, REMOTE_ADDR="192.0.2.1", HTTP_X_FORWARDED_FOR="127.0.0.1").status_code
            == 404
        )
    settings.ADMIN_ENABLED = False
    assert browser.get(ADMIN).status_code == 404
    settings.ADMIN_ENABLED = True
    settings.LOGIN_TRUSTED_PROXY_NETWORKS = (ip_network("192.0.2.10/32"),)
    proxy = {"REMOTE_ADDR": "192.0.2.10"}
    for header in ("", "127.0.0.1, 192.0.2.11", "127.0.0.1:1000", "192.0.2.10"):
        assert browser.get(ADMIN, HTTP_X_FORWARDED_FOR=header, **proxy).status_code == 404
    assert browser.get(ADMIN, HTTP_X_FORWARDED_FOR="127.0.0.1", **proxy).status_code == 200
    assert (
        submit(
            browser, ADMIN, user.username, PASSWORD, HTTP_X_FORWARDED_FOR="127.0.0.1", **proxy
        ).status_code
        == 302
    )
    assert browser.get("/admin/", HTTP_X_FORWARDED_FOR="192.0.2.20", **proxy).status_code == 404


@pytest.mark.django_db
def test_staff_login_error_does_not_reveal_non_staff_credentials(user):
    browser = Client(enforce_csrf_checks=True)
    valid_non_staff = failure(submit(browser, ADMIN, user.username, PASSWORD), ADMIN)
    assert valid_non_staff == failure(submit(browser, ADMIN, "conta-inexistente"), ADMIN)
    assert "_auth_user_id" not in browser.session


@pytest.mark.django_db
@pytest.mark.parametrize("path", [REST, WEB, ADMIN])
def test_storage_failure_is_closed_without_exposing_error(settings, user, monkeypatch, path):
    settings.LOGIN_RATE_LIMIT_LOCAL = False

    def unavailable(*args):
        raise DatabaseError("marcador-interno-sintetico")

    monkeypatch.setattr(login_security, "reserve_shared", unavailable)
    browser = Client(enforce_csrf_checks=True)
    response = submit(browser, path, user.username, PASSWORD)
    assert response.status_code == 503
    assert b"marcador-interno" not in response.content
    assert "_auth_user_id" not in browser.session


@pytest.mark.django_db(transaction=True)
def test_postgresql_reservations_are_atomic_across_connections(settings):
    settings.LOGIN_RATE_LIMIT_LOCAL = False
    key = login_security.bucket_key("origin", "192.0.2.1")

    def reserve(_):
        try:
            login_security.reserve(key, 5)
        except login_security.LoginLimited as exc:
            assert 1 <= exc.wait <= 60
            return False
        else:
            return True
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(reserve, range(15))) == 5
    bucket = LoginAttemptBucket.objects.get(pk=key)
    assert bucket.attempts == 5
    assert login_security.reserve_shared(key, 5) > 0
    bucket.refresh_from_db()
    assert bucket.attempts == 5
    LoginAttemptBucket.objects.filter(pk=key).update(
        expires_at=timezone.now() - timedelta(seconds=1)
    )
    assert login_security.reserve_shared(key, 5) == 0
    assert LoginAttemptBucket.objects.get(pk=key).attempts == 1


@pytest.mark.django_db
def test_postgresql_cleanup_preserves_live_buckets():
    now = timezone.now()
    LoginAttemptBucket.objects.create(
        key="expired", attempts=1, expires_at=now - timedelta(seconds=1)
    )
    LoginAttemptBucket.objects.create(
        key="live", attempts=1, expires_at=now + timedelta(seconds=60)
    )
    login_security.prune_expired()
    assert list(LoginAttemptBucket.objects.values_list("pk", flat=True)) == ["live"]


@pytest.mark.django_db
def test_production_login_paths_share_persistent_buckets(settings, user):
    settings.LOGIN_RATE_LIMIT_LOCAL = False
    for path in (REST, WEB, ADMIN, REST, WEB):
        assert failure(submit(Client(enforce_csrf_checks=True), path, user.username), path)
    blocked = submit(Client(enforce_csrf_checks=True), ADMIN, user.username)
    assert blocked.status_code == 429
    assert sorted(LoginAttemptBucket.objects.values_list("attempts", flat=True)) == [5, 6]


@pytest.mark.django_db
def test_html_and_rest_sessions_isolate_uploaded_records(user, other_user, upload_file):
    owner, other = (Client(enforce_csrf_checks=True) for _ in range(2))
    assert submit(owner, WEB, user.username, PASSWORD).status_code == 302
    assert submit(other, REST, other_user.username, "outra-senha-sintetica-123").status_code == 200
    token = owner.get("/api/v1/auth/csrf/").json()["csrf_token"]
    result = owner.post(
        "/api/v1/importacoes/upload/", {"arquivo": upload_file()}, HTTP_X_CSRFTOKEN=token
    )
    assert result.status_code == 201
    path = f"/api/v1/importacoes/{result.json()['id']}/"
    assert owner.get(path).status_code == 200
    assert other.get(path).status_code == 404
    for _ in range(6):
        last_try = submit(owner, REST, user.username)
    assert last_try.status_code == 429
    token = owner.get("/api/v1/auth/csrf/").json()["csrf_token"]
    assert owner.post("/api/v1/auth/logout/", HTTP_X_CSRFTOKEN=token).status_code == 204
    assert owner.get(path).status_code == 403


@pytest.mark.parametrize(
    "first,second,different",
    [
        ("192.0.2.10", "::ffff:192.0.2.10", "192.0.2.11"),
        ("2001:db8:1:2::1", "2001:0db8:1:2::ff", "2001:db8:1:3::1"),
    ],
)
def test_exact_origin_quota_groups_ip_variants(first, second, different, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(login_security, "clock", lambda: now[0])

    def admit(address):
        return login_security.admit_origin(SimpleNamespace(META={"REMOTE_ADDR": address}))

    origin = admit(first)
    for _ in range(9):
        assert admit(second) == origin
    assert admit(different) != origin
    now[0] = 1059.9
    with pytest.raises(login_security.LoginLimited) as error:
        admit(second)
    assert error.value.wait == 1
    now[0] = 1060.0
    assert admit(first) == origin


@pytest.mark.parametrize(
    "value", [None, 123, "127.0.0.1:80", "fe80::1%eth0", "192.0.2.1, 192.0.2.2"]
)
def test_invalid_transport_address_is_rejected(value):
    request = SimpleNamespace(META={"REMOTE_ADDR": value, "HTTP_X_FORWARDED_FOR": "127.0.0.1"})
    with pytest.raises(login_security.LoginUnavailable):
        login_security.admit_origin(request)
