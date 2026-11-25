"""Shared admission control for Django and DRF login forms."""

import math
import time
import unicodedata
from contextlib import contextmanager
from ipaddress import ip_address, ip_network
from threading import Lock

from django.conf import settings
from django.core.cache import caches
from django.db import DatabaseError, connection, transaction
from django.http import HttpResponse, HttpResponseNotFound
from django.utils.cache import add_never_cache_headers
from django.utils.crypto import salted_hmac

ORIGIN_LIMIT = 10
ACCOUNT_ORIGIN_LIMIT = 5
WINDOW_SECONDS = 60
RESERVATION_LOCK_TIMEOUT = "250ms"
RESERVATION_STATEMENT_TIMEOUT = "1s"
PRUNE_BATCH_SIZE = 256
UNAVAILABLE = "Autenticação temporariamente indisponível."
THROTTLED = "Limite de tentativas atingido. Tente novamente mais tarde."
clock = time.monotonic
local_lock = Lock()

# Evaluate the window in a new statement after acquiring the row lock.
RESERVE = """
UPDATE core_loginattemptbucket
SET attempts = CASE WHEN expires_at <= statement_timestamp() THEN 1 ELSE attempts + 1 END,
    expires_at = CASE WHEN expires_at <= statement_timestamp()
                      THEN statement_timestamp() + %s * interval '1 second' ELSE expires_at END
WHERE key = %s AND (expires_at <= statement_timestamp() OR attempts < %s)
RETURNING key
"""
LOCK_BUCKET = "SELECT key FROM core_loginattemptbucket WHERE key = %s FOR UPDATE"


class LoginUnavailable(Exception):
    pass


class LoginLimited(Exception):
    def __init__(self, wait):
        self.wait = wait


def parse_address(value):
    if not isinstance(value, str) or not value or len(value) > 64 or "%" in value:
        return None
    try:
        address = ip_address(value.strip())
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def client_address(request):
    peer = parse_address(request.META.get("REMOTE_ADDR"))
    if peer is None:
        return None
    if not any(peer in network for network in settings.LOGIN_TRUSTED_PROXY_NETWORKS):
        return peer
    # The configured last hop must overwrite this header with one verified address.
    address = parse_address(request.META.get("HTTP_X_FORWARDED_FOR"))
    if address is None or any(address in n for n in settings.LOGIN_TRUSTED_PROXY_NETWORKS):
        return None
    return address


def bucket_key(scope, origin, username=""):
    material = f"{scope}\0{origin}\0{username}"
    digest = salted_hmac("primora-login-attempts-v1", material, algorithm="sha256").hexdigest()
    return f"primora:login:v1:{scope}:{digest}"


def local_cache():
    return caches["login_attempts"]


def reserve_local(key, maximum):
    with local_lock:
        now = clock()
        cache = local_cache()
        count, deadline = cache.get(key, (0, now + WINDOW_SECONDS))
        if now >= deadline:
            count, deadline = 0, now + WINDOW_SECONDS
        if count >= maximum:
            return math.ceil(deadline - now)
        cache.set(key, (count + 1, deadline), timeout=math.ceil(deadline - now))
        return 0


@contextmanager
def bounded_cursor(lock_timeout, statement_timeout):
    nested = connection.in_atomic_block or not connection.get_autocommit()
    with transaction.atomic(), connection.cursor() as cursor:
        if nested:
            cursor.execute(
                "SELECT current_setting('lock_timeout'), current_setting('statement_timeout')"
            )
            previous = cursor.fetchone()
        configure = (
            "SELECT set_config('lock_timeout', %s, true), set_config('statement_timeout', %s, true)"
        )
        cursor.execute(configure, [lock_timeout, statement_timeout])
        yield cursor
        # A released savepoint retains SET LOCAL on success. Restore the caller's values.
        # On error, atomic rolls back to the savepoint (or rolls back the top-level transaction).
        if nested:
            cursor.execute(configure, previous)


def lock_bucket(cursor, key):
    cursor.execute(LOCK_BUCKET, [key])
    if cursor.fetchone() is not None:
        return
    cursor.execute(
        """
        INSERT INTO core_loginattemptbucket (key, attempts, expires_at)
        VALUES (%s, 0, statement_timestamp())
        ON CONFLICT (key) DO NOTHING
        RETURNING key
        """,
        [key],
    )
    if cursor.fetchone() is None:
        cursor.execute(LOCK_BUCKET, [key])
        if cursor.fetchone() is None:
            # Maintenance can remove an expired row between a conflict and a lock.
            raise LoginUnavailable


def reserve_shared(key, maximum):
    with bounded_cursor(RESERVATION_LOCK_TIMEOUT, RESERVATION_STATEMENT_TIMEOUT) as cursor:
        lock_bucket(cursor, key)
        cursor.execute(RESERVE, [WINDOW_SECONDS, key, maximum])
        if cursor.fetchone() is not None:
            return 0
        # The conflicting row remains locked until this transaction exits.
        cursor.execute(
            """
            SELECT GREATEST(1, CEIL(EXTRACT(EPOCH FROM expires_at - statement_timestamp())))
            FROM core_loginattemptbucket WHERE key = %s
            """,
            [key],
        )
        return int(cursor.fetchone()[0])


def prune_expired():
    with bounded_cursor("250ms", "2s") as cursor:
        cursor.execute(
            """
            DELETE FROM core_loginattemptbucket WHERE key IN (
                SELECT key FROM core_loginattemptbucket
                WHERE expires_at <= statement_timestamp()
                ORDER BY expires_at LIMIT %s FOR UPDATE SKIP LOCKED
            )
            """,
            [PRUNE_BATCH_SIZE],
        )
        return cursor.rowcount


def reserve(key, maximum):
    try:
        if settings.LOGIN_RATE_LIMIT_LOCAL:
            wait = reserve_local(key, maximum)
        else:
            wait = reserve_shared(key, maximum)
    except DatabaseError:
        raise LoginUnavailable from None
    if wait:
        raise LoginLimited(wait)


def admit_origin(request):
    address = client_address(request)
    if address is None:
        raise LoginUnavailable
    origin = str(address if address.version == 4 else ip_network(f"{address}/64", strict=False))
    reserve(bucket_key("origin", origin), ORIGIN_LIMIT)
    return origin


def admit_account(origin, username):
    if isinstance(username, str) and len(username) <= 150:
        account = unicodedata.normalize("NFKC", username.strip()).casefold()
        if account:
            reserve(bucket_key("pair", origin, account), ACCOUNT_ORIGIN_LIMIT)


class LoginProtectionMiddleware:
    """Runs after Django CSRF checks. DRF performs admission inside its own view."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        match = request.resolver_match
        if match.namespace == "admin":
            address = client_address(request) if settings.ADMIN_ENABLED else None
            if address is None or not any(address in n for n in settings.ADMIN_ALLOWED_NETWORKS):
                response = HttpResponseNotFound()
                add_never_cache_headers(response)
                return response
        if request.method != "POST" or match.view_name not in {"core:login", "admin:login"}:
            return None
        try:
            origin = admit_origin(request)
            admit_account(origin, request.POST.get("username"))
        except LoginLimited as exc:
            response = HttpResponse(THROTTLED, status=429, headers={"Retry-After": str(exc.wait)})
        except LoginUnavailable:
            response = HttpResponse(UNAVAILABLE, status=503)
        else:
            return None
        add_never_cache_headers(response)
        return response
