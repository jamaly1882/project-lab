
# -*- coding: utf-8 -*-
"""
Django settings for erea project.
"""

import os
import sys
import logging
import ctypes
from pathlib import Path


# ============================================================
# BASIC
# ============================================================

BASE_SOURCE_DIR = Path(__file__).resolve().parent.parent


# ============================================================
# FROZEN
# ============================================================

IS_FROZEN = bool(getattr(sys, "frozen", False))


# ============================================================
# APP DIRECTORY
# ============================================================

if IS_FROZEN:
    APP_DIR = Path(os.path.abspath(os.path.dirname(sys.executable)))
else:
    APP_DIR = BASE_SOURCE_DIR


# ============================================================
# PYINSTALLER BUNDLE DIRECTORY
# ============================================================

if IS_FROZEN:
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
else:
    BUNDLE_DIR = BASE_SOURCE_DIR


# ============================================================
# BASE DIR
# ============================================================

BASE_DIR = APP_DIR


# ============================================================
# SECRET KEY
# ============================================================

SECRET_KEY = "django-insecure-change-this-key"


# ============================================================
# DEBUG
# ============================================================

DEBUG = False


# ============================================================
# ALLOWED HOSTS
# ============================================================

ALLOWED_HOSTS = [
    "127.0.0.1",
    "localhost",
]

if DEBUG:
    ALLOWED_HOSTS.append("testserver")


_EXTRA_HOST = os.environ.get(
    "EREA_EXTRA_HOST",
    ""
).strip()

if _EXTRA_HOST:
    ALLOWED_HOSTS.append(_EXTRA_HOST)


ALLOWED_HOSTS += [
    ".e2b.app",
    ".e2b.local",
]


# ============================================================
# APPLICATIONS
# ============================================================

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "import_export",
    "masha",
    "accounts",
]


# ============================================================
# DESKTOP ACCESS SECURITY
# ============================================================

DESKTOP_ACCESS_TOKEN = os.environ.get(
    "EREA_DESKTOP_ACCESS_TOKEN",
    ""
).strip()


# ============================================================
# MIDDLEWARE
# ============================================================

MIDDLEWARE = [
    
    "erea.desktop_security.DesktopOnlyMiddleware",
    # في EXE فقط: إضافة زر رجوع لصفحات عرض تقارير PDF.
    # المتصفح العادي يمر دون أي تغيير.
    "erea.desktop_reports.DesktopReportMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "erea.middleware.PreviewEmbedMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


# ============================================================
# ROOT URL
# ============================================================

ROOT_URLCONF = "erea.urls"


# ============================================================
# TEMPLATES
# ============================================================

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [
            BASE_DIR / "templates",
        ],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "accounts.context_processors.user_mahfth",
            ],
        },
    },
]


# ============================================================
# WSGI
# ============================================================

WSGI_APPLICATION = "erea.wsgi.application"


# ============================================================
# APP DATA DIRECTORY
# EXE: LOCALAPPDATA\Erea\data
# DEVELOPMENT: PROJECT DIRECTORY
# ============================================================

if IS_FROZEN:
    APP_DATA_DIR = (
        Path(
            os.environ.get(
                "LOCALAPPDATA",
                str(Path.home() / "AppData" / "Local")
            )
        )
        / "Erea"
        / "data"
    )
else:
    APP_DATA_DIR = APP_DIR


APP_DATA_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# ============================================================
# DATABASE PATH
# ============================================================

DATABASE_PATH = Path(
    os.environ.get(
        "EREA_DATABASE_PATH",
        str(APP_DATA_DIR / "db.sqlite3")
    )
)

DATABASE_PATH.parent.mkdir(
    parents=True,
    exist_ok=True
)


# ============================================================
# DIRECTORIES
# ============================================================

MEDIA_URL = "/media/"
MEDIA_ROOT = APP_DIR / "media"

STATIC_URL = "/static/"

STATIC_SOURCE_DIR = BUNDLE_DIR / "static_source"

STATIC_ROOT = APP_DIR / "static"

STATICFILES_DIRS = []

if STATIC_SOURCE_DIR.is_dir():
    STATICFILES_DIRS.append(STATIC_SOURCE_DIR)


# ============================================================
# BACKUP / SESSION / LOGS
# ============================================================

if IS_FROZEN:
    BACKUP_DIR = APP_DATA_DIR / "backup"
else:
    BACKUP_DIR = APP_DIR / "backup"


SESSION_DIR = APP_DIR / "session"

LOG_DIR = APP_DIR / "logs"

LOG_FILE = LOG_DIR / "erea.log"

FONTS_DIR = BUNDLE_DIR / "fonts"


# ============================================================
# HIDE WINDOWS PATH
# ============================================================

def hide_windows_path(path):
    """
    إخفاء مجلد أو ملف في Windows.
    لا يغير خصائص الملفات الأخرى.
    """

    if not IS_FROZEN or os.name != "nt":
        return False

    try:
        path = Path(path)

        if not path.exists():
            return False

        FILE_ATTRIBUTE_HIDDEN = 0x02

        attributes = ctypes.windll.kernel32.GetFileAttributesW(
            str(path)
        )

        if attributes == -1:
            return False

        result = ctypes.windll.kernel32.SetFileAttributesW(
            str(path),
            attributes | FILE_ATTRIBUTE_HIDDEN
        )

        return bool(result)

    except Exception:
        return False


class HiddenFileHandler(logging.FileHandler):
    """FileHandler يبقي السجل متاحاً مع إخفائه في نسخ Windows المجمّدة."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        hide_windows_path(self.baseFilename)


# ============================================================
# CREATE DIRECTORIES
# ============================================================

for directory in [
    APP_DIR,
    APP_DATA_DIR,
    MEDIA_ROOT,
    BACKUP_DIR,
    SESSION_DIR,
    LOG_DIR,
    STATIC_ROOT,
]:

    try:
        directory.mkdir(
            parents=True,
            exist_ok=True
        )

    except Exception:
        pass


# ============================================================
# HIDE DATABASE / BACKUP / LOGS
# ============================================================

if IS_FROZEN:

    hide_windows_path(APP_DATA_DIR.parent)
    hide_windows_path(APP_DATA_DIR)
    hide_windows_path(BACKUP_DIR)
    hide_windows_path(LOG_DIR)

    hide_windows_path(DATABASE_PATH)

    for suffix in ("-wal", "-shm", "-journal"):
        hide_windows_path(str(DATABASE_PATH) + suffix)

    hide_windows_path(LOG_FILE)


# ============================================================
# DATABASE CONFIGURATION
# ============================================================

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(DATABASE_PATH),
    }
}


# ============================================================
# PASSWORD VALIDATION
# ============================================================

AUTH_PASSWORD_VALIDATORS = []


# ============================================================
# LANGUAGE
# ============================================================

LANGUAGE_CODE = "ar"

TIME_ZONE = "Asia/Aden"

USE_I18N = True

USE_TZ = True


# ============================================================
# SESSIONS
# ============================================================

SESSION_ENGINE = "django.contrib.sessions.backends.file"

SESSION_FILE_PATH = str(SESSION_DIR)


# ============================================================
# STATIC FILES
# ============================================================

STATICFILES_STORAGE = (
    "django.contrib.staticfiles.storage.StaticFilesStorage"
)


# ============================================================
# DEFAULT AUTO FIELD
# ============================================================

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ============================================================
# WKHTMLTOPDF
# ============================================================

WKHTMLTOPDF_CANDIDATES = [
    BUNDLE_DIR
    / "wkhtmltopdf"
    / "bin"
    / "wkhtmltopdf.exe",

    APP_DIR
    / "wkhtmltopdf"
    / "bin"
    / "wkhtmltopdf.exe",

    BASE_SOURCE_DIR
    / "wkhtmltopdf"
    / "bin"
    / "wkhtmltopdf.exe",

    Path(r"C:\wkhtmltopdf\bin\wkhtmltopdf.exe"),
]


# ============================================================
# LOGGING
# ============================================================

LOGGING = {
    "version": 1,

    "disable_existing_loggers": False,

    "formatters": {
        "verbose": {
            "format": (
                "[{asctime}] "
                "{levelname} "
                "{name}: "
                "{message}"
            ),
            "style": "{",
        },
    },

    "handlers": {
        "file": {
            "level": "INFO",
            "class": "erea.settings.HiddenFileHandler",
            "filename": str(LOG_FILE),
            "encoding": "utf-8",
            "formatter": "verbose",
        },

        "console": {
            "level": "INFO",
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
    },

    "loggers": {
        "django": {
            "handlers": ["file", "console"],
            "level": "INFO",
            "propagate": False,
        },

        "erea": {
            "handlers": ["file", "console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}


# ============================================================
# CSRF
# ============================================================

CSRF_TRUSTED_ORIGINS = [
    "http://127.0.0.1:8000",
    "http://localhost:8000",
]


def _add_csrf_tls_origins(hosts):
    """
    إضافة نسخ HTTP وHTTPS من نطاقات المعاينة.
    """

    for host in hosts:

        host = (host or "").strip().lstrip(".")

        if not host or host in (
            "127.0.0.1",
            "localhost"
        ):
            continue

        for scheme in ("http", "https"):

            origin = f"{scheme}://{host}"

            if origin not in CSRF_TRUSTED_ORIGINS:
                CSRF_TRUSTED_ORIGINS.append(origin)


_add_csrf_tls_origins([
    os.environ.get("EREA_EXTRA_HOST", ""),
    os.environ.get("EREA_PREVIEW_HOST", ""),
])


CSRF_TRUSTED_ORIGINS += [
    "https://e2b.app",
    "https://e2b.dev",
    "http://e2b.local",
]
