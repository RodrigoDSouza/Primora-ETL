from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from queue import Queue
from time import monotonic, sleep

import pytest
from django.core.management import call_command
from django.db import DatabaseError, connection, connections, transaction
from django.test import Client
from django.utils import timezone

from apps.core import login_security as quota
from apps.core.models import LoginAttemptBucket

from .test_login_security import ADMIN, REST, WEB, submit

pytestmark = pytest.mark.django_db(transaction=True)


def sql(query, params=None):
    with connection.cursor() as cursor:
        cursor.execute(query, params)
        return cursor.fetchone() if cursor.description else None


def limits():
    return sql("SELECT current_setting('lock_timeout'), current_setting('statement_timeout')")


def create_bucket(key, attempts=1):
    return LoginAttemptBucket.objects.create(
        key=key, attempts=attempts, expires_at=timezone.now() + timedelta(minutes=1)
    )


def separate_connection(handler, *args):
    try:
        return handler(*args)
    finally:
        connections.close_all()


@pytest.mark.parametrize("path", [REST, WEB, ADMIN])
def test_row_lock_times_out_and_login_fails_closed(settings, path):
    settings.LOGIN_RATE_LIMIT_LOCAL = False
    key = quota.bucket_key("origin", "127.0.0.1")
    create_bucket(key)

    def attempt():
        before = limits()
        with pytest.raises(DatabaseError) as error:
            quota.reserve_shared(key, quota.ORIGIN_LIMIT)
        assert error.value.__cause__.sqlstate == "55P03"
        assert limits() == before
        browser = Client(enforce_csrf_checks=True)
        response = submit(browser, path, "quota-teste")
        assert response.status_code == 503
        assert quota.UNAVAILABLE in response.content.decode()
        assert "55P03" not in response.content.decode()
        assert "no-store" in response.headers["Cache-Control"]
        assert "_auth_user_id" not in browser.session
        assert limits() == before

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            LoginAttemptBucket.objects.select_for_update().get(pk=key)
            pool.submit(separate_connection, attempt).result(timeout=5)
    assert LoginAttemptBucket.objects.get(pk=key).attempts == 1
    assert quota.reserve_shared(key, quota.ORIGIN_LIMIT) == 0


def test_statement_timeout_and_savepoint_rollback(monkeypatch, settings):
    settings.LOGIN_RATE_LIMIT_LOCAL = False
    key = "statement-timeout"
    original = quota.RESERVE
    monkeypatch.setattr(quota, "RESERVATION_STATEMENT_TIMEOUT", "40ms")
    monkeypatch.setattr(
        quota,
        "RESERVE",
        "SELECT pg_sleep(1) WHERE %s::int > 0 AND %s::text IS NOT NULL AND %s::int > 0",
    )
    with transaction.atomic():
        sql("SET LOCAL lock_timeout = '3s'")
        sql("SET LOCAL statement_timeout = '5s'")
        with pytest.raises(DatabaseError) as error:
            quota.reserve_shared(key, 5)
        assert error.value.__cause__.sqlstate == "57014"
        assert limits() == ("3s", "5s")
        assert not LoginAttemptBucket.objects.filter(pk=key).exists()
        with pytest.raises(quota.LoginUnavailable):
            quota.reserve(key, 5)
        assert limits() == ("3s", "5s")
        monkeypatch.setattr(quota, "RESERVE", original)
        monkeypatch.setattr(quota, "RESERVATION_STATEMENT_TIMEOUT", "1s")
        assert quota.reserve_shared(key, 5) == 0
        assert limits() == ("3s", "5s")
    assert LoginAttemptBucket.objects.get(pk=key).attempts == 1


def test_waiting_reservation_evaluates_expiry_after_lock(monkeypatch):
    monkeypatch.setattr(quota, "RESERVATION_LOCK_TIMEOUT", "5s")
    monkeypatch.setattr(quota, "RESERVATION_STATEMENT_TIMEOUT", "6s")
    key = "expiry-with-row-lock"
    create_bucket(key, attempts=5)
    pids = Queue()

    def attempt():
        pids.put(sql("SELECT pg_backend_pid()")[0])
        return quota.reserve_shared(key, 5)

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            LoginAttemptBucket.objects.select_for_update().get(pk=key)
            result = pool.submit(separate_connection, attempt)
            worker_pid = pids.get(timeout=3)
            deadline = monotonic() + 3
            while not sql(
                "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE pid=%s AND NOT granted)", [worker_pid]
            )[0]:
                assert monotonic() < deadline, "A conexão concorrente não disputou a linha"
                sleep(0.01)
            expiry = sql(
                "UPDATE core_loginattemptbucket SET expires_at = statement_timestamp() "
                "WHERE key=%s RETURNING expires_at",
                [key],
            )[0]
        assert result.result(timeout=3) == 0
    bucket = LoginAttemptBucket.objects.get(pk=key)
    assert bucket.attempts == 1
    assert bucket.expires_at >= expiry + timedelta(seconds=60)


def test_retry_after_rounds_up_without_extending_expiry():
    key = "retry-after"
    create_bucket(key, attempts=5)
    original = sql(
        "UPDATE core_loginattemptbucket SET expires_at = statement_timestamp() + interval '3.8s' "
        "WHERE key=%s RETURNING expires_at",
        [key],
    )[0]
    assert quota.reserve_shared(key, 5) == 4
    assert LoginAttemptBucket.objects.get(pk=key).expires_at == original


def test_cleanup_skips_locked_rows_and_is_idempotent(monkeypatch):
    monkeypatch.setattr(quota, "PRUNE_BATCH_SIZE", 1)
    monkeypatch.setattr("apps.core.management.commands.limpar_quotas_login.PRUNE_BATCH_SIZE", 1)
    past = timezone.now() - timedelta(seconds=20)
    LoginAttemptBucket.objects.bulk_create(
        [
            LoginAttemptBucket(key=key, attempts=1, expires_at=past)
            for key in ("locked", "old-a", "old-b")
        ]
    )
    create_bucket("live")

    def clean():
        output = StringIO()
        call_command("limpar_quotas_login", max_batches=1, stdout=output)
        return output.getvalue().strip()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            LoginAttemptBucket.objects.select_for_update().get(pk="locked")
            for expected in (1, 1, 0):
                assert pool.submit(separate_connection, clean).result(timeout=4) == (
                    f"Registros removidos: {expected}."
                )
    assert clean() == "Registros removidos: 1."
    assert clean() == "Registros removidos: 0."
    assert list(LoginAttemptBucket.objects.values_list("pk", flat=True)) == ["live"]
