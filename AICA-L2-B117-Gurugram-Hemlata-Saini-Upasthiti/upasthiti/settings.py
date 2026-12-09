"""
Django settings for Upasthiti.

Most values come from config.ini (see upasthiti/config.py), so nobody needs
to edit this file to change the database, port or folders.
"""
import os
import sys
from pathlib import Path

from .config import app_dir, data_dir, load_config

CFG = load_config()

# When frozen into Upasthiti.exe, code lives in a temp folder (sys._MEIPASS).
BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
APP_DIR = app_dir()
DATA_DIR = data_dir(CFG)

SECRET_KEY = CFG.get("security", "secret_key")
DEBUG = os.environ.get("UPASTHITI_DEBUG", "0") == "1"
# The app is only reachable on the office network, so any host name is accepted.
ALLOWED_HOSTS = ["*"]

APP_NAME = "Upasthiti"
APP_TAGLINE = "Upasthiti — Attendance, Leave & Compliance, reconciled."

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "core",
    "masters",
    "leave",
    "attendance",
    "standup",
    "feeds",
    "reports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",   # serves CSS/JS without a separate web server
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.LoginRequiredMiddleware",
    "core.middleware.CurrentCompanyMiddleware",
    "core.audit.AuditUserMiddleware",
]

ROOT_URLCONF = "upasthiti.urls"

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
                "core.context.app_context",
            ],
        },
    },
]

WSGI_APPLICATION = "upasthiti.wsgi.application"

# ---------------------------------------------------------------- database
_db = CFG["database"]
if _db.get("engine", "sqlite").strip().lower().startswith("postgres"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": _db.get("name", "upasthiti"),
            "USER": _db.get("user", "upasthiti"),
            "PASSWORD": _db.get("password", ""),
            "HOST": _db.get("host", "localhost"),
            "PORT": _db.get("port", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": DATA_DIR / "upasthiti.sqlite3",
            "OPTIONS": {"timeout": 30},
            "TEST": {"NAME": str(DATA_DIR / "test_upasthiti.sqlite3")},   # on disk, so backup tests work
        }
    }
PG_BIN = _db.get("pg_bin", "").strip()

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------- security
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
SESSION_COOKIE_AGE = int(float(CFG.get("security", "session_hours", fallback="9")) * 3600)
SESSION_SAVE_EVERY_REQUEST = True          # inactivity timeout, not a fixed one
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "SAMEORIGIN"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"
# Failed log-ins before an account is paused, and for how many minutes.
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_MINUTES = 15

# ---------------------------------------------------------------- locale
LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True
DATE_FORMAT = "d-m-Y"
SHORT_DATE_FORMAT = "d-m-Y"
DATETIME_FORMAT = "d-m-Y H:i"
SHORT_DATETIME_FORMAT = "d-m-Y H:i"
DATE_INPUT_FORMATS = ["%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y"]
USE_THOUSAND_SEPARATOR = False

# ---------------------------------------------------------------- files
STATIC_URL = "static/"
STATIC_ROOT = DATA_DIR / "static"
STATIC_ROOT.mkdir(exist_ok=True)
WHITENOISE_USE_FINDERS = True             # no "collectstatic" step needed
MEDIA_URL = "media/"
MEDIA_ROOT = DATA_DIR / "media"
ARCHIVE_ROOT = DATA_DIR / "archive"        # copies of every imported file
IMPORT_TMP = DATA_DIR / "tmp_imports"      # uploads waiting for Confirm
DATA_UPLOAD_MAX_NUMBER_FIELDS = 20000      # big permission / review grids
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": DATA_DIR / "upasthiti.log",
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 3,
            "encoding": "utf-8",
        },
        "console": {"class": "logging.StreamHandler"},
    },
    "root": {"handlers": ["file", "console"], "level": "INFO"},
}
