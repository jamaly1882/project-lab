
# -*- coding: utf-8 -*-
"""
Django settings for erea project.
"""

import os
import sys
import logging
import ctypes
import secrets
from pathlib import Path


# ============================================================
# BASIC
# ============================================================

BASE_SOURCE_DIR = Path(__file__).resolve().parent.parent


# ============================================================
# FROZEN
# ============================================================

IS_FROZEN = bool(getattr(sys, "frozen", False))

# وضع الشبكة يُقرأ قبل استيراد Django من launcher. الوضع الافتراضي
# ``local`` يحافظ على سلوك النسخة المستقلة دون تغيير.
EREA_DEPLOYMENT_MODE = os.environ.get(
    "EREA_DEPLOYMENT_MODE", "local"
).strip().lower()
IS_NETWORK_SERVER = EREA_DEPLOYMENT_MODE == "server"
IS_NETWORK_CLIENT = EREA_DEPLOYMENT_MODE == "client"
IS_NETWORKED = IS_NETWORK_SERVER or IS_NETWORK_CLIENT
IS_LOCAL_DESKTOP = IS_FROZEN and not IS_NETWORKED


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

# المفتاح يُحفظ محلياً على جهاز الخادم بعد أول تشغيل، أو يُقدّم من البيئة.
# لا نستخدم مفتاحاً ثابثاً مكشوفاً في نسخة تعمل عبر الشبكة.
SECRET_KEY = os.environ.get("EREA_SECRET_KEY", "").strip()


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

if IS_NETWORK_SERVER:
    # طلبات العملاء تصل إلى الخادم بعنوان المدير فقط؛ لا نضيف
    # عناوين أجهزة العملاء ك Hosts مقبولة على الخادم.
    _configured_server_host = (
        os.environ.get("EREA_SERVER_HOST", "").strip()
        or "192.168.10.1"
    )
    if _configured_server_host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_configured_server_host)

if DEBUG:
    ALLOWED_HOSTS.append("testserver")


# نطاقات المعاينة والتحقق المحلي تبقى للنسخة المستقلة فقط. في شبكة
# المديريات لا نضيف أي Host آخر غير عنوان الخادم والـloopback.
if not IS_NETWORKED:
    _EXTRA_HOST = os.environ.get(
        "EREA_EXTRA_HOST",
        ""
    ).strip()

    if _EXTRA_HOST:
        ALLOWED_HOSTS.extend(
            host.strip()
            for host in _EXTRA_HOST.split(",")
            if host.strip()
        )

    # يسمح أيضاً بقائمة hosts مخصصة بدون توسيع السماح إلى أي عنوان عشوائي.
    _ALLOWED_HOSTS_ENV = os.environ.get(
        "EREA_ALLOWED_HOSTS", ""
    ).strip()
    if _ALLOWED_HOSTS_ENV:
        ALLOWED_HOSTS.extend(
            host.strip()
            for host in _ALLOWED_HOSTS_ENV.split(",")
            if host.strip()
        )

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
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "erea.desktop_security.NetworkAuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# middleware المعاينة يعدل hosts وCSRF استجابةً للطلب؛ لا نحمّله
# على خادم المدير أو عملائه. يبقى متاحاً في المعاينة المحلية.
if not IS_NETWORKED:
    MIDDLEWARE.insert(
        3,
        "erea.middleware.PreviewEmbedMiddleware",
    )


# ============================================================
# ROOT URL
# ============================================================

ROOT_URLCONF = "erea.urls"


# ============================================================
# TEMPLATES
# ============================================================

_template_dirs = [BASE_DIR / "templates"]
if BUNDLE_DIR != BASE_DIR:
    # في onefile توجد القوالب داخل _MEIPASS، وليس بالضرورة داخل
    # مجلد EXE القابل للكتابة. نحتفظ بأولوية قوالب المستخدم القديمة.
    _template_dirs.append(BUNDLE_DIR / "templates")

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": _template_dirs,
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


if not IS_NETWORK_CLIENT:
    APP_DATA_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

# مفتاح جلسات Django والتوقيعات يبقى ثابتاً بين إعادة تشغيل الخادم.
# في وضع العميل لا يتم استيراد Django لتشغيل خادم أو قاعدة بيانات،
# لذلك لا ننشئ ملف مفتاح محلياً.
if not SECRET_KEY and not IS_NETWORK_CLIENT:
    _secret_file = APP_DATA_DIR / ".secret_key"
    try:
        SECRET_KEY = _secret_file.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        SECRET_KEY = ""
    except OSError as exc:
        if IS_NETWORK_SERVER:
            raise RuntimeError(
                "تعذر قراءة ملف SECRET_KEY على خادم المدير."
            ) from exc
        SECRET_KEY = ""
    if not SECRET_KEY:
        SECRET_KEY = secrets.token_urlsafe(50)
        try:
            _secret_file.write_text(SECRET_KEY, encoding="utf-8")
            try:
                _secret_file.chmod(0o600)
            except OSError:
                pass
        except OSError as exc:
            if IS_NETWORK_SERVER:
                raise RuntimeError(
                    "EREA_SECRET_KEY أو ملف .secret_key غير قابلين "
                    "للكتابة على خادم المدير."
                ) from exc
            # نحتفظ بالسلوك القديم في وضع التطوير فقط.
            SECRET_KEY = secrets.token_urlsafe(50)


# ============================================================
# DATABASE PATH
# ============================================================

DATABASE_PATH = Path(
    os.environ.get(
        "EREA_DATABASE_PATH",
        str(APP_DATA_DIR / "db.sqlite3")
    )
)

if not IS_NETWORK_CLIENT:
    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )


# ============================================================
# DIRECTORIES
# ============================================================

MEDIA_URL = "/media/"
# خادم المدير هو المالك الوحيد للمرفقات؛ نجعل مجلدها داخل مجلد بياناته.
_default_media_root = (
    APP_DATA_DIR / "media"
    if IS_NETWORK_SERVER
    else APP_DIR / "media"
)
MEDIA_ROOT = Path(
    os.environ.get("EREA_MEDIA_PATH", str(_default_media_root))
)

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

# في EXE لا نفترض أن مجلد التشغيل قابل للكتابة. نضع سجلات Django
# بجانب desktop.log داخل %LOCALAPPDATA%\Erea بدلاً من EXE_DIR/logs.
if IS_FROZEN:
    LOG_DIR = APP_DATA_DIR.parent / "logs"
else:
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

directories_to_create = [
    APP_DIR,
    LOG_DIR,
]
if not IS_NETWORK_CLIENT:
    directories_to_create += [
        APP_DATA_DIR,
        DATABASE_PATH.parent,
        MEDIA_ROOT,
        BACKUP_DIR,
        SESSION_DIR,
        STATIC_ROOT,
    ]

for directory in directories_to_create:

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
        # المحرك المخصص يُستخدم داخل خادم المدير فقط لإضافة WAL ومهلة
        # انتظار. أجهزة العملاء لا تشغّل Django ولا تفتح هذا الملف.
        "ENGINE": (
            "erea.sqlite_backend"
            if IS_NETWORK_SERVER
            else "django.db.backends.sqlite3"
        ),
        "NAME": str(DATABASE_PATH),
        "OPTIONS": (
            {"timeout": 20}
            if IS_NETWORK_SERVER
            else {}
        ),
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

# جلسات الخادم المركزي تُحفظ في قاعدة البيانات نفسها، لذلك لا تعتمد
# على مجلد session المختلف على كل laptop.
SESSION_ENGINE = (
    "django.contrib.sessions.backends.db"
    if IS_NETWORK_SERVER
    else "django.contrib.sessions.backends.file"
)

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

_csrf_port = os.environ.get("EREA_PORT", "8000").strip() or "8000"
CSRF_TRUSTED_ORIGINS = [
    "http://127.0.0.1:{}".format(_csrf_port),
    "http://localhost:{}".format(_csrf_port),
]

if IS_NETWORK_SERVER:
    _csrf_server_host = (
        os.environ.get("EREA_SERVER_HOST", "").strip()
        or "192.168.10.1"
    )
    _origin = "http://{}:{}".format(
        _csrf_server_host,
        _csrf_port,
    )
    if _origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(_origin)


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


if not IS_NETWORKED:
    _add_csrf_tls_origins([
        os.environ.get("EREA_EXTRA_HOST", ""),
        os.environ.get("EREA_PREVIEW_HOST", ""),
    ])

    CSRF_TRUSTED_ORIGINS += [
        "https://e2b.app",
        "https://e2b.dev",
        "http://e2b.local",
    ]
