"""Settings for the CA Office Notice Intake and Task Dashboard.

All environment-specific values come from environment variables (or a .env-style
file loaded by the Windows service wrapper). Secrets are never committed.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return env(name, str(default)).lower() in ("1", "true", "yes", "on")


def _secret_key():
    """Read the Django secret key from a file outside the project, or env."""
    path = env("CA_SECRET_KEY_FILE")
    if path and Path(path).exists():
        return Path(path).read_text().strip()
    key = env("CA_SECRET_KEY")
    if key:
        return key
    if env_bool("CA_DEBUG", False):
        return "dev-only-insecure-key-do-not-use-in-production"
    raise RuntimeError("Set CA_SECRET_KEY_FILE or CA_SECRET_KEY")


DEBUG = env_bool("CA_DEBUG", False)
SECRET_KEY = _secret_key()
ALLOWED_HOSTS = [h.strip() for h in env("CA_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "apps.core",
    "apps.accounts",
    "apps.audit",
    "apps.masters",
    "apps.cases",
    "apps.tasks",
    "apps.dashboard",
    "apps.vault",
    "apps.intake",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.core.middleware.CurrentRequestMiddleware",
    "apps.accounts.middleware.SessionTimeoutMiddleware",
    "apps.accounts.middleware.LoginRequiredMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "ca_notice.urls"
WSGI_APPLICATION = "ca_notice.wsgi.application"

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
                "apps.core.context_processors.app_context",
            ],
        },
    },
]

# Database: PostgreSQL 16 in the office (default). CA_DB_ENGINE=sqlite gives a single-file database for
# the portable demo / Windows .exe build (see exe_build/), with no database server to install.
if env("CA_DB_ENGINE", "postgresql").lower() == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": env("CA_SQLITE_PATH", str(BASE_DIR / "var" / "ca_notice.sqlite3")),
            "OPTIONS": {"timeout": 30},
        }
    }
    SILENCED_SYSTEM_CHECKS = ["models.W047"]  # SQLite cannot enforce one nulls-distinct unique rule
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("CA_DB_NAME", "ca_notice"),
            "USER": env("CA_DB_USER", "ca_app"),
            "PASSWORD": env("CA_DB_PASSWORD", ""),
            "HOST": env("CA_DB_HOST", "localhost"),
            "PORT": env("CA_DB_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Lockout and session rules (PERMISSIONS.md section 6)
CA_LOCKOUT_ATTEMPTS = int(env("CA_LOCKOUT_ATTEMPTS", "5"))
CA_LOCKOUT_MINUTES = int(env("CA_LOCKOUT_MINUTES", "15"))
CA_IDLE_TIMEOUT_MINUTES = int(env("CA_IDLE_TIMEOUT_MINUTES", "30"))
CA_ABSOLUTE_TIMEOUT_HOURS = int(env("CA_ABSOLUTE_TIMEOUT_HOURS", "10"))
SESSION_COOKIE_AGE = CA_ABSOLUTE_TIMEOUT_HOURS * 3600
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

# Security headers / cookies (HTTPS on LAN in production)
SECURE_HTTPS = env_bool("CA_HTTPS", not DEBUG)
SESSION_COOKIE_SECURE = SECURE_HTTPS
CSRF_COOKIE_SECURE = SECURE_HTTPS
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
if SECURE_HTTPS:
    SECURE_HSTS_SECONDS = 31536000
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("CA_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

# India locale: dd-mm-yyyy, Asia/Kolkata
LANGUAGE_CODE = "en"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True
FORMAT_MODULE_PATH = ["ca_notice.formats"]

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = Path(env("CA_STATIC_ROOT", BASE_DIR / "staticfiles"))

# Protected uploads (task evidence in Phase 1; the vault arrives in Phase 2).
# Never served as static files: downloads go through a permission-checked view.
CA_EVIDENCE_ROOT = Path(env("CA_EVIDENCE_ROOT", BASE_DIR / "var" / "evidence"))
CA_MAX_UPLOAD_MB = int(env("CA_MAX_UPLOAD_MB", "50"))

# Phase 2: document vault and intake staging (folders outside the code folder in production)
CA_VAULT_ROOT = Path(env("CA_VAULT_ROOT", BASE_DIR / "var" / "vault"))
CA_STAGING_ROOT = Path(env("CA_STAGING_ROOT", BASE_DIR / "var" / "staging"))
CA_STAGING_RETENTION_DAYS = int(env("CA_STAGING_RETENTION_DAYS", "30"))
CA_TESSERACT_CMD = env("CA_TESSERACT_CMD", "")  # e.g. C:\Program Files\Tesseract-OCR\tesseract.exe
CA_OCR_LANG = env("CA_OCR_LANG", "eng")  # English only (decided 15-12-2026)
CA_WORKER_POLL_SECONDS = int(env("CA_WORKER_POLL_SECONDS", "120"))
CA_SECRETS_KEY_FILE = env("CA_SECRETS_KEY_FILE", "")  # key for stored App Passwords / API keys, outside the DB
CA_IMAP_HOST = env("CA_IMAP_HOST", "imap.gmail.com")
CA_MAIL_MAX_ACCOUNTS = 5
CA_MAIL_MAX_MESSAGE_MB = 35
CA_ZIP_MAX_ENTRIES = 200
CA_ZIP_MAX_RATIO = 100
CA_ALLOWED_UPLOAD_EXT = [".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".docx", ".xlsx", ".zip"]
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("CA_LOG_LEVEL", "INFO")},
}
