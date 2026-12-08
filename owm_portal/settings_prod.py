# ruff: noqa: F405
import os

from .settings import *  # noqa: F403


DEBUG = False
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "").split(",")

DATABASES["default"] = {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": os.environ.get("DB_NAME", "owm_portal"),
    "USER": "postgres",
    "PASSWORD": "",
    "HOST": os.environ.get("DB_HOST", "localhost"),
    "PORT": os.environ.get("DB_PORT", "5432"),
}


MIDDLEWARE.insert(
    MIDDLEWARE.index("django.middleware.security.SecurityMiddleware"),
    "whitenoise.middleware.WhiteNoiseMiddleware",
)

INSTALLED_APPS += [
    "django_rq",
    "django_tasks_rq",
]

LOGGING["loggers"][""] = {
    "level": "INFO",
    "handlers": ["console"],
}

SECRET_KEY_FILE = Path(os.environ["SECRET_KEY_FILE"])
if not SECRET_KEY_FILE.exists():
    from django.core.management.utils import get_random_secret_key

    SECRET_KEY_FILE.write_text(get_random_secret_key())

SECRET_KEY = SECRET_KEY_FILE.read_text().strip()

STATIC_ROOT = os.environ.get("STATIC_ROOT", BASE_DIR / "static")
STORAGES = {
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

CSRF_COOKIE_SECURE = True

if os.environ.get("TRUST_PROXY_HEADERS", "").lower() in ("1", "true", "yes"):
    # Only safe behind a proxy that overwrites this header, like the bundled Caddy.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True

TASKS = {
    "default": {
        "BACKEND": "django_tasks_rq.RQBackend",
        "QUEUES": ["default"],
    },
}

RQ_QUEUES = {
    "default": {
        "HOST": os.environ.get("RQ_HOST"),
        "PORT": 6379,
        "DB": 0,
        "DEFAULT_TIMEOUT": 360,
        "DEFAULT_RESULT_TTL": 800,
    },
}

if SMTP_HOST := os.environ.get("SMTP_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = SMTP_HOST
    EMAIL_PORT = int(os.environ.get("SMTP_PORT", 587))
    EMAIL_HOST_USER = os.environ.get("SMTP_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    EMAIL_USE_TLS = True
