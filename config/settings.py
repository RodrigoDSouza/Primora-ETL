import os
from ipaddress import ip_network
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def positive_int(name, default):
    value = int(os.environ.get(name, default))
    if value <= 0:
        raise ImproperlyConfigured(f"{name} deve ser positivo.")
    return value


def network_list(name, default=""):
    try:
        networks = tuple(
            ip_network(value.strip())
            for value in os.environ.get(name, default).split(",")
            if value.strip()
        )
        if any(network.prefixlen == 0 for network in networks):
            raise ValueError
        return networks
    except ValueError:
        raise ImproperlyConfigured(f"{name} exige redes CIDR específicas.") from None


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured("Configure DJANGO_SECRET_KEY no ambiente ou no .env.")
DEBUG = os.environ.get("DJANGO_DEBUG", "False").lower() in {"true", "1", "yes"}
LOGIN_RATE_LIMIT_LOCAL = DEBUG
LOGIN_TRUSTED_PROXY_NETWORKS = network_list("DJANGO_LOGIN_TRUSTED_PROXY_NETWORKS")
ADMIN_ENABLED = os.environ.get("DJANGO_ADMIN_ENABLED", str(DEBUG)).lower() in {"true", "1", "yes"}
ADMIN_ALLOWED_NETWORKS = network_list(
    "DJANGO_ADMIN_ALLOWED_NETWORKS", "127.0.0.1/32,::1/128" if DEBUG else ""
)
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "login_attempts": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "primora-local-login-attempts",
        "OPTIONS": {"MAX_ENTRIES": 10_000},
    },
}
API_DOCS_ENABLED = os.environ.get("DJANGO_API_DOCS_ENABLED", str(DEBUG)).lower() in {
    "true",
    "1",
    "yes",
}
API_DOCS_PUBLIC = os.environ.get("DJANGO_API_DOCS_PUBLIC", str(DEBUG)).lower() in {
    "true",
    "1",
    "yes",
}
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "corsheaders",
    "apps.api.apps.ApiConfig",
    "apps.core.apps.CoreConfig",
    "apps.etl.apps.EtlConfig",
    "apps.dashboard.apps.DashboardConfig",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "apps.core.login_security.LoginProtectionMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "apps.api.openapi.AutoSchema",
    "SCHEMA_COERCE_PATH_PK": False,
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "apps.api.pagination.ApiPagination",
    "EXCEPTION_HANDLER": "apps.api.exceptions.api_exception_handler",
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Primora ETL",
    "DESCRIPTION": (
        "API REST autenticada pela sessão Django. Antes de um POST, obtenha o token em "
        "GET /api/v1/auth/csrf/ e envie X-CSRFToken junto aos cookies da mesma origem. "
        "Login e logout rotacionam o token. As listagens têm 25 itens por página."
    ),
    "VERSION": "1.0.0",
    "OAS_VERSION": "3.0.3",
    "SERVE_URLCONF": "apps.api.schema_urls",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_COERCE_PATH_PK_SUFFIX": False,
    "POSTPROCESSING_HOOKS": ["apps.api.openapi.fix_nullable_references"],
    "TAGS": [
        {"name": "Autenticação"},
        {"name": "Importações"},
        {"name": "Processamento ETL"},
        {"name": "Execuções"},
        {"name": "Revisão"},
        {"name": "Camada Gold"},
        {"name": "Exportações"},
        {"name": "Auditoria"},
        {"name": "Monitoramento"},
    ],
}
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "primora"),
        "USER": os.environ.get("POSTGRES_USER", "primora"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "OPTIONS": {"connect_timeout": 5},
    }
}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
PRIVATE_UPLOAD_ROOT = Path(os.environ.get("PRIVATE_UPLOAD_ROOT", BASE_DIR / "data/private_uploads"))
LOGIN_URL = "core:login"
LOGIN_REDIRECT_URL = "etl:upload"
LOGOUT_REDIRECT_URL = "core:home"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
# HTTPS será configurado quando houver implantação; esta etapa executa em localhost.
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

ETL_MAX_UPLOAD_BYTES = positive_int("ETL_MAX_UPLOAD_BYTES", 10 * 1024 * 1024)
ETL_MAX_ROWS = positive_int("ETL_MAX_ROWS", 50000)
ETL_MAX_COLUMNS = positive_int("ETL_MAX_COLUMNS", 200)
ETL_MAX_CELLS = positive_int("ETL_MAX_CELLS", 2000000)
ETL_MAX_EXPANDED_BYTES = positive_int("ETL_MAX_EXPANDED_BYTES", 50 * 1024 * 1024)
ETL_MAX_EXPORT_BYTES = positive_int("ETL_MAX_EXPORT_BYTES", 20 * 1024 * 1024)
ETL_PREVIEW_LIMIT = 20
# A habilitação global ainda exige opt-in por execução no comando administrativo.
# CepPolicy valida também os tetos, inclusive valores sobrescritos em testes.
ETL_CEP_ENABLED = os.environ.get("ETL_CEP_ENABLED", "False").lower() in {"true", "1", "yes"}
ETL_CEP_TIMEOUT = float(os.environ.get("ETL_CEP_TIMEOUT", "3"))
ETL_CEP_MAX_CEPS = positive_int("ETL_CEP_MAX_CEPS", 5)
ETL_CEP_MAX_REQUESTS = positive_int("ETL_CEP_MAX_REQUESTS", 10)
ETL_CEP_BUDGET_SECONDS = float(os.environ.get("ETL_CEP_BUDGET_SECONDS", "30"))
ETL_CEP_INTERVAL_SECONDS = float(os.environ.get("ETL_CEP_INTERVAL_SECONDS", "1"))
ETL_CEP_VERIFY_SECONDARY = False
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = ETL_MAX_UPLOAD_BYTES + 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 1
FILE_UPLOAD_HANDLERS = [
    "apps.etl.upload_handlers.LimitedUploadHandler",
    "django.core.files.uploadhandler.MemoryFileUploadHandler",
    "django.core.files.uploadhandler.TemporaryFileUploadHandler",
]


# Cross-origin SPA development uses the same hostname on both ports. Production
# has no cross-origin grants unless an explicit environment allowlist is supplied.
_LOCAL_SPA_ORIGINS = "http://localhost:4200,http://127.0.0.1:4200" if DEBUG else ""
CORS_ALLOWED_ORIGINS = [
    value.strip()
    for value in os.environ.get("DJANGO_CORS_ALLOWED_ORIGINS", _LOCAL_SPA_ORIGINS).split(",")
    if value.strip()
]
CSRF_TRUSTED_ORIGINS = [
    value.strip()
    for value in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", _LOCAL_SPA_ORIGINS).split(",")
    if value.strip()
]
CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r"^/api/v1/.*$"
# Only public download metadata is readable by an explicitly allowed SPA origin.
CORS_EXPOSE_HEADERS = [
    "Content-Disposition",
    "X-Exportacao-Id",
    "X-Conteudo-SHA256",
    "X-Gold-SHA256",
    "X-Registros-Exportados",
    "X-Registros-Excluidos",
]
