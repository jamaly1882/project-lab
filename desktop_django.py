
# -*- coding: utf-8 -*-

import os
import sys
import time
import socket
import shutil
import datetime
import json
import urllib.request
import threading
import traceback
import ctypes
import sqlite3
import secrets
import tempfile

import webview


# ============================================================
# UTF-8
# ============================================================

os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"


# ============================================================
# LOCALHOST / PROXY
# ============================================================

os.environ["NO_PROXY"] = "127.0.0.1,localhost,::1"
os.environ["no_proxy"] = "127.0.0.1,localhost,::1"


# ============================================================
# SETTINGS
# ============================================================

PORT = 8000
LOCK_PORT = 50000
server_lock_socket = None
APP_NAME = "نظام المساحة الإلكتروني"


# ============================================================
# FROZEN
# ============================================================

IS_FROZEN = bool(getattr(sys, "frozen", False))


# ============================================================
# EXE DIR / BUNDLE DIR
# ============================================================

if IS_FROZEN:

    EXE_DIR = os.path.dirname(
        os.path.abspath(sys.executable)
    )

    BUNDLE_DIR = os.path.abspath(
        getattr(sys, "_MEIPASS", EXE_DIR)
    )

else:

    EXE_DIR = os.path.dirname(
        os.path.abspath(__file__)
    )

    BUNDLE_DIR = EXE_DIR


BASE_DIR = EXE_DIR


# ============================================================
# ENVIRONMENT
# ============================================================

os.environ["EREA_APP_DIR"] = BASE_DIR
os.environ["DJANGO_SETTINGS_MODULE"] = "erea.settings"


# ============================================================
# PYTHON PATH
# ============================================================

if BUNDLE_DIR not in sys.path:
    sys.path.insert(0, BUNDLE_DIR)

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)


# ============================================================
# NETWORK DEPLOYMENT
# manager: خادم وقاعدة بيانات على 192.168.10.1
# engineer/coordinator: عميل يتصل بالخادم دون قاعدة محلية
# ============================================================

from erea.deployment import (
    apply_environment,
    get_default_config_path,
    resolve_deployment,
)


DEPLOYMENT = resolve_deployment(
    sys.argv[1:],
    config_path=get_default_config_path(),
)
apply_environment(DEPLOYMENT)
PORT = DEPLOYMENT["port"]
IS_NETWORK_SERVER = DEPLOYMENT["mode"] == "server"
IS_NETWORK_CLIENT = DEPLOYMENT["mode"] == "client"
IS_NETWORKED = IS_NETWORK_SERVER or IS_NETWORK_CLIENT

# لا يمر طلب WebView إلى الخادم عبر بروكسي النظام داخل الشبكة المحلية.
_NO_PROXY_HOSTS = ["127.0.0.1", "localhost", "::1", DEPLOYMENT["server_host"]]
_NO_PROXY_VALUE = ",".join(dict.fromkeys(_NO_PROXY_HOSTS))
os.environ["NO_PROXY"] = _NO_PROXY_VALUE
os.environ["no_proxy"] = _NO_PROXY_VALUE


# ============================================================
# APP DATA DIRECTORY
# EXE: LOCALAPPDATA\Erea\data
# DEVELOPMENT: PROJECT DIRECTORY
# ============================================================

if IS_FROZEN:

    LOCAL_APP_DATA = os.environ.get(
        "LOCALAPPDATA",
        os.path.join(
            os.path.expanduser("~"),
            "AppData",
            "Local"
        )
    )

    EREA_APP_DATA_ROOT = os.path.join(
        LOCAL_APP_DATA,
        "Erea"
    )

    APP_DATA_DIR = os.path.join(
        EREA_APP_DATA_ROOT,
        "data"
    )

else:

    EREA_APP_DATA_ROOT = BASE_DIR
    APP_DATA_DIR = BASE_DIR


if not IS_NETWORK_CLIENT:
    os.makedirs(
        APP_DATA_DIR,
        exist_ok=True
    )


# ============================================================
# HIDE WINDOWS PATH
# ============================================================

def hide_windows_path(path):
    """إخفاء مسار أو ملف في Windows دون تغيير بقية خصائصه."""

    if os.name != "nt":
        return False

    try:

        if not os.path.exists(path):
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


# ============================================================
# HIDE APP DATA FOLDERS
# ============================================================

if IS_FROZEN:

    hide_windows_path(EREA_APP_DATA_ROOT)
    hide_windows_path(APP_DATA_DIR)


# ============================================================
# PATHS
# ============================================================

DATABASE_PATH = os.environ.get(
    "EREA_DATABASE_PATH",
    os.path.join(APP_DATA_DIR, "db.sqlite3")
)


# ============================================================
# INITIAL DATABASE
# SUPPORT SPEC SNAPSHOT FIRST
# FALLBACK TO db.sqlite3
# ============================================================

INITIAL_DATABASE_PATH = os.path.join(
    BUNDLE_DIR,
    ".db_seed_snapshot.sqlite3"
)

if not os.path.isfile(INITIAL_DATABASE_PATH):

    INITIAL_DATABASE_PATH = os.path.join(
        BUNDLE_DIR,
        "db.sqlite3"
    )


# ============================================================
# BACKUP PATH
# EXE: LOCALAPPDATA\Erea\data\backup
# DEVELOPMENT: PROJECT\backup
# ============================================================

if IS_FROZEN:

    BACKUP_PATH = os.path.join(
        APP_DATA_DIR,
        "backup"
    )

else:

    BACKUP_PATH = os.path.join(
        BASE_DIR,
        "backup"
    )


SESSION_PATH = os.path.join(
    BASE_DIR,
    "session"
)

STATIC_PATH = os.path.join(
    BASE_DIR,
    "static"
)


# ============================================================
# LOG PATH
# EXE: LOCALAPPDATA\Erea\logs
# DEVELOPMENT: PROJECT\logs
# ============================================================

if IS_FROZEN:

    LOG_PATH = os.path.join(
        EREA_APP_DATA_ROOT,
        "logs"
    )

else:

    LOG_PATH = os.path.join(
        BASE_DIR,
        "logs"
    )


# ============================================================
# MEDIA PATHS
# ============================================================

if IS_NETWORK_SERVER:
    # المرفقات والصور المضمّنة تُحفظ في مجلد بيانات المدير فقط.
    MEDIA_PATH = os.path.join(
        APP_DATA_DIR,
        "media"
    )
else:
    # الحفاظ على مسار الوسائط المحلي في النسخة المستقلة.
    MEDIA_PATH = os.path.join(
        BASE_DIR,
        "media"
    )

INITIAL_MEDIA_IMAGES_PATH = os.path.join(
    BUNDLE_DIR,
    "media",
    "images"
)

MEDIA_IMAGES_PATH = os.path.join(
    MEDIA_PATH,
    "images"
)

# العميل لا يحتاج مجلد وسائط محلياً ولا ينسخ أي وسائط إلى هذا الجهاز.
if not IS_NETWORK_CLIENT:
    os.environ["EREA_MEDIA_PATH"] = MEDIA_PATH
else:
    os.environ.pop("EREA_MEDIA_PATH", None)


# ============================================================
# PASS DATABASE PATH TO DJANGO
# ============================================================

if not IS_NETWORK_CLIENT:
    os.environ["EREA_DATABASE_PATH"] = DATABASE_PATH
else:
    # العميل لا يحتاج ولا يجب أن يفتح ملف SQLite المحلي.
    os.environ.pop("EREA_DATABASE_PATH", None)


# ============================================================
# LOG FILE
# ============================================================

LOG_FILE = os.path.join(
    LOG_PATH,
    "desktop.log"
)


# ============================================================
# HIDE LOGS
# ============================================================

def hide_logs_folder():
    """
    إخفاء مجلد السجلات وملفاته في Windows.
    لا تحذف هذه الدالة أي ملف.
    """

    if not IS_FROZEN or os.name != "nt":
        return

    try:

        if not os.path.isdir(LOG_PATH):
            return

        for root, dirs, files in os.walk(LOG_PATH):

            for dirname in dirs:

                hide_windows_path(
                    os.path.join(root, dirname)
                )

            for filename in files:

                hide_windows_path(
                    os.path.join(root, filename)
                )

        hide_windows_path(LOG_PATH)

    except Exception:
        pass


# ============================================================
# WRITE LOG
# ============================================================

def write_log(message):
    """
    كتابة السجل دون تسجيل رمز الدخول أو عنوان URL الحامل له.
    """

    try:

        os.makedirs(
            LOG_PATH,
            exist_ok=True
        )

        timestamp = datetime.datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        text = f"[{timestamp}] {message}"

        with open(
            LOG_FILE,
            "a",
            encoding="utf-8"
        ) as f:

            f.write(text + "\n")

        if IS_FROZEN:

            hide_windows_path(LOG_FILE)
            hide_windows_path(LOG_PATH)

    except Exception:
        pass


def show_fatal_error(message):
    """إظهار سبب فشل الإقلاع حتى دون نافذة console في EXE."""

    write_log(message)

    if IS_FROZEN and os.name == "nt":
        try:
            ctypes.windll.user32.MessageBoxW(
                None,
                message,
                APP_NAME,
                0x10,
            )
        except Exception:
            pass


# ============================================================
# APPLICATION SINGLE-INSTANCE LOCK
# ============================================================

def acquire_server_lock():
    """منع نسختين من استخدام نفس المنفذ وقاعدة البيانات على الجهاز."""

    global server_lock_socket

    # نسخة التطوير المحلية قد تختبر أكثر من مثيل. أما EXE المجمد
    # والخادم والعميل فيحتاجون قفلاً واحداً لكل جهاز.
    if not IS_FROZEN and not (IS_NETWORK_SERVER or IS_NETWORK_CLIENT):
        return True
    if server_lock_socket is not None:
        return True

    lock_socket = socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM,
    )
    try:
        # لا نستخدم SO_REUSEADDR هنا؛ يجب أن يفشل bind إذا كان القفل
        # مستخدماً بالفعل من نسخة الخادم الأخرى.
        lock_socket.bind(("127.0.0.1", LOCK_PORT))
        lock_socket.listen(1)
    except OSError:
        lock_socket.close()
        write_log("ANOTHER APPLICATION INSTANCE IS ALREADY RUNNING")
        return False

    server_lock_socket = lock_socket
    write_log("APPLICATION INSTANCE LOCK ACQUIRED")
    return True


def release_server_lock():
    """إطلاق قفل الخادم عند إغلاق النافذة أو فشل الإقلاع."""

    global server_lock_socket

    if server_lock_socket is not None:
        try:
            server_lock_socket.close()
        except OSError:
            pass
        finally:
            server_lock_socket = None


# ============================================================
# DIRECTORIES
# ============================================================

def prepare_directories():

    # السجلات تبقى محلية على كل جهاز. أما الوسائط وقاعدة البيانات
    # والنسخ الاحتياطي والجلسات فلا تُنشأ على العميل.
    directories = [LOG_PATH]
    if not IS_NETWORK_CLIENT:
        directories = [
            MEDIA_PATH,
            MEDIA_IMAGES_PATH,
            LOG_PATH,
            BASE_DIR,
            APP_DATA_DIR,
            BACKUP_PATH,
            SESSION_PATH,
            STATIC_PATH,
        ]

    for directory in directories:

        try:

            os.makedirs(
                directory,
                exist_ok=True
            )

        except Exception:

            write_log("ERROR CREATING DIRECTORY")
            write_log(directory)
            write_log(traceback.format_exc())

    if IS_FROZEN:

        hide_windows_path(EREA_APP_DATA_ROOT)
        hide_windows_path(APP_DATA_DIR)
        hide_windows_path(BACKUP_PATH)

        hide_logs_folder()


# ============================================================
# DATABASE HELPERS
# ============================================================

def hide_database_files():
    """إخفاء قاعدة البيانات وملفات SQLite الجانبية."""

    for candidate in (
        DATABASE_PATH,
        DATABASE_PATH + "-wal",
        DATABASE_PATH + "-shm",
        DATABASE_PATH + "-journal",
    ):

        hide_windows_path(candidate)


def _sqlite_backup(source_path, destination_path):
    """نسخة SQLite متسقة وatomic دون إتلاف النسخة السابقة عند الفشل."""

    if not os.path.isfile(source_path):
        raise FileNotFoundError(source_path)

    destination_dir = os.path.dirname(
        os.path.abspath(destination_path)
    )
    descriptor, temporary_path = tempfile.mkstemp(
        prefix=".erea-backup-",
        suffix=".tmp",
        dir=destination_dir,
    )
    os.close(descriptor)

    try:
        source = sqlite3.connect(source_path)
        try:
            destination = sqlite3.connect(temporary_path)
            try:
                with destination:
                    source.backup(destination)
            finally:
                destination.close()
        finally:
            source.close()

        # لا نلمس destination_path إلا بعد إغلاق connections ونجاح Backup.
        os.replace(temporary_path, destination_path)
    except Exception:
        try:
            os.remove(temporary_path)
        except OSError:
            pass
        raise


# ============================================================
# DATABASE PREPARATION
# ============================================================

def prepare_database():

    if IS_NETWORK_CLIENT:
        write_log("CLIENT MODE: LOCAL DATABASE DISABLED")
        return True

    try:

        write_log("================================")
        write_log("PREPARE DATABASE")
        write_log(f"DATABASE_PATH = {DATABASE_PATH}")

        write_log(
            f"INITIAL_DATABASE_PATH = {INITIAL_DATABASE_PATH}"
        )

        # أي ملف قاعدة موجود هو بيانات المستخدم. لا نقرأ بصمة ولا
        # نستبدله ببذرة EXE؛ قد يكون قديماً أو بلا بصمة أو مفتوحاً
        # من نسخة أخرى. الترحيلات فقط هي التي تعدّل هيكل القاعدة.
        if os.path.isfile(DATABASE_PATH):

            write_log("EXISTING DATABASE PRESERVED")
            hide_database_files()
            return True

        # قاعدة البناء الأولية غير موجودة.
        if not os.path.isfile(INITIAL_DATABASE_PATH):

            write_log("INITIAL DATABASE NOT FOUND")

            return False

        # نسخ بذرة SQLite عبر Backup API أيضاً؛ copy2 مخصص للوسائط فقط.
        _sqlite_backup(
            INITIAL_DATABASE_PATH,
            DATABASE_PATH,
        )

        write_log("INITIAL DATABASE COPIED")
        write_log(f"FROM: {INITIAL_DATABASE_PATH}")
        write_log(f"TO: {DATABASE_PATH}")

        hide_database_files()

        return True

    except Exception:

        write_log("ERROR prepare_database")
        write_log(traceback.format_exc())

        return False


# ============================================================
# MEDIA IMAGES
# ============================================================

def prepare_media_images():

    if IS_NETWORK_CLIENT:
        write_log("CLIENT MODE: MEDIA COPY SKIPPED")
        return True

    try:

        os.makedirs(
            MEDIA_IMAGES_PATH,
            exist_ok=True
        )

        write_log("================================")
        write_log("PREPARE MEDIA IMAGES")

        write_log(
            f"INITIAL = {INITIAL_MEDIA_IMAGES_PATH}"
        )

        write_log(
            f"DESTINATION = {MEDIA_IMAGES_PATH}"
        )

        if not os.path.isdir(INITIAL_MEDIA_IMAGES_PATH):

            write_log("NO INITIAL MEDIA IMAGES")

            return True

        copied_count = 0
        skipped_count = 0
        error_count = 0

        for root, dirs, files in os.walk(
            INITIAL_MEDIA_IMAGES_PATH
        ):

            for filename in files:

                source = os.path.join(
                    root,
                    filename
                )

                relative_path = os.path.relpath(
                    source,
                    INITIAL_MEDIA_IMAGES_PATH
                )

                destination = os.path.join(
                    MEDIA_IMAGES_PATH,
                    relative_path
                )

                destination_dir = os.path.dirname(
                    destination
                )

                os.makedirs(
                    destination_dir,
                    exist_ok=True
                )

                if os.path.isfile(destination):

                    skipped_count += 1

                    continue

                try:

                    shutil.copy2(
                        source,
                        destination
                    )

                    copied_count += 1

                    write_log(f"COPIED: {source}")
                    write_log(f"TO: {destination}")

                except Exception:

                    error_count += 1

                    write_log("ERROR COPYING IMAGE")
                    write_log(f"SOURCE: {source}")

                    write_log(
                        f"DESTINATION: {destination}"
                    )

                    write_log(traceback.format_exc())

        write_log("================================")
        write_log("MEDIA IMAGES RESULT")
        write_log(f"MEDIA COPIED = {copied_count}")
        write_log(f"MEDIA SKIPPED = {skipped_count}")
        write_log(f"MEDIA ERRORS = {error_count}")

        return error_count == 0

    except Exception:

        write_log("ERROR prepare_media_images")
        write_log(traceback.format_exc())

        return False


# ============================================================
# WKHTMLTOPDF
# ============================================================

def check_wkhtmltopdf():

    candidates = [

        os.path.join(
            BUNDLE_DIR,
            "wkhtmltopdf",
            "bin",
            "wkhtmltopdf.exe"
        ),

        os.path.join(
            BASE_DIR,
            "wkhtmltopdf",
            "bin",
            "wkhtmltopdf.exe"
        ),

        r"C:\wkhtmltopdf\bin\wkhtmltopdf.exe",
    ]

    write_log("================================")
    write_log("CHECK WKHTMLTOPDF")

    for path in candidates:

        write_log(f"CHECK WKHTML: {path}")

        if os.path.isfile(path):

            os.environ["WKHTMLTOPDF_CMD"] = path

            wkhtml_dir = os.path.dirname(path)

            current_path = os.environ.get(
                "PATH",
                ""
            )

            if wkhtml_dir not in current_path:

                os.environ["PATH"] = (
                    wkhtml_dir
                    + os.pathsep
                    + current_path
                )

            write_log(f"WKHTML FOUND: {path}")

            return path

    write_log("WKHTMLTOPDF NOT FOUND")

    return None


# ============================================================
# BACKUP
# ============================================================

def backup_database():

    if IS_NETWORK_CLIENT:
        write_log("CLIENT MODE: BACKUP SKIPPED")
        return False

    try:

        if not os.path.isfile(DATABASE_PATH):

            write_log(
                "BACKUP SKIPPED - DATABASE NOT FOUND"
            )

            return False

        os.makedirs(
            BACKUP_PATH,
            exist_ok=True
        )

        if IS_FROZEN:
            hide_windows_path(BACKUP_PATH)

        timestamp = datetime.datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        backup_file = os.path.join(
            BACKUP_PATH,
            f"db_{timestamp}.sqlite3"
        )

        # استخدام SQLite Backup API فقط؛ لا ننسخ ملف قاعدة بيانات حيّاً
        # بشكل خام عند فشل العملية لأنه قد يكون غير متسق.
        try:

            _sqlite_backup(
                DATABASE_PATH,
                backup_file,
            )

        except Exception:

            write_log("SQLITE BACKUP FAILED")
            write_log(traceback.format_exc())
            return False

        if IS_FROZEN:
            hide_windows_path(backup_file)

        write_log(
            f"BACKUP CREATED: {backup_file}"
        )

        # لا نحذف أي نسخة احتياطية قديمة تلقائياً؛ ملفات backup
        # ملك للبيانات ويجب الاحتفاظ بها حتى يحذفها المستخدم.
        return True

    except Exception:

        write_log("ERROR backup_database")
        write_log(traceback.format_exc())

        return False


# ============================================================
# MIGRATE DATABASE
# ============================================================

def migrate_database():

    if IS_NETWORK_CLIENT:
        write_log("CLIENT MODE: MIGRATION SKIPPED")
        return True

    try:

        os.environ["DJANGO_SETTINGS_MODULE"] = "erea.settings"
        os.environ["EREA_DATABASE_PATH"] = DATABASE_PATH

        write_log("================================")
        write_log("MIGRATE DATABASE")

        from django.core.management import (
            execute_from_command_line
        )

        execute_from_command_line([
            "manage.py",
            "migrate",
            "--noinput",
        ])

        write_log("DATABASE MIGRATED")

        return True

    except SystemExit as exc:

        if exc.code in (None, 0):

            write_log("DATABASE MIGRATED")

            return True

        write_log(
            f"MIGRATE EXIT CODE = {exc.code}"
        )

        return False

    except Exception:

        write_log("ERROR MIGRATE DATABASE")
        write_log(traceback.format_exc())

        return False


# ============================================================
# START DJANGO
# ============================================================

def start_django():

    if IS_NETWORK_CLIENT:
        write_log("CLIENT MODE: DJANGO SERVER NOT STARTED")
        return

    django_start_time = time.time()

    try:

        os.environ["DJANGO_SETTINGS_MODULE"] = "erea.settings"
        os.environ["EREA_DATABASE_PATH"] = DATABASE_PATH

        write_log("================================")
        write_log("START DJANGO")

        write_log(
            "DJANGO SETTINGS = "
            f"{os.environ.get('DJANGO_SETTINGS_MODULE')}"
        )

        write_log(f"BASE_DIR = {BASE_DIR}")
        write_log(f"BUNDLE_DIR = {BUNDLE_DIR}")
        write_log(f"DATABASE_PATH = {DATABASE_PATH}")

        from django.core.management import (
            execute_from_command_line
        )

        write_log("DJANGO IMPORTED")

        # الخادم الشبكي يستمع على جميع واجهات جهاز المدير؛ العميل
        # يتصل بـ 192.168.10.1 ولا يشغّل خادماً محلياً.
        bind_host = (
            DEPLOYMENT["listen_host"]
            if IS_NETWORK_SERVER
            else "127.0.0.1"
        )
        execute_from_command_line([
            "manage.py",
            "runserver",
            f"{bind_host}:{PORT}",
            "--noreload",
            "--insecure",
        ])

    except Exception:

        write_log("ERROR DJANGO")
        write_log(traceback.format_exc())

    finally:

        elapsed = time.time() - django_start_time

        write_log(
            f"DJANGO THREAD ENDED AFTER {elapsed:.2f} SEC"
        )


# ============================================================
# WAIT FOR DJANGO
# ============================================================

def wait_for_django(timeout=60, host=None, django_thread=None):
    """الانتظار حتى يعيد خادم Django استجابة health حقيقية."""

    if host is None:
        host = (
            DEPLOYMENT["server_host"]
            if IS_NETWORK_CLIENT
            else "127.0.0.1"
        )

    start = time.time()
    health_url = "http://{}:{}/health/".format(host, PORT)

    write_log("================================")
    write_log("WAITING FOR DJANGO HEALTH")

    while time.time() - start < timeout:

        if (
            django_thread is not None
            and django_thread.ident is not None
            and not django_thread.is_alive()
        ):
            write_log(
                "DJANGO SERVER STOPPED BEFORE HEALTH CHECK PASSED"
            )
            return False

        try:
            with urllib.request.urlopen(
                health_url,
                timeout=1,
            ) as response:
                if response.status == 200:
                    payload = json.loads(
                        response.read().decode("utf-8")
                    )
                    if (
                        payload.get("status") == "ok"
                        and payload.get("service") == "erea"
                    ):
                        elapsed = time.time() - start
                        write_log("DJANGO HEALTH READY")
                        write_log(f"HEALTH URL = {health_url}")
                        write_log(
                            f"READY AFTER {elapsed:.2f} SEC"
                        )
                        return True
        except Exception:
            # قد يكون المنفذ مفتوحاً قبل اكتمال Django أو قد يكون
            # التطبيق الآخر مستمعاً على المنفذ؛ لا نعتبر ذلك جاهزاً.
            pass

        time.sleep(0.2)

    elapsed = time.time() - start
    write_log("DJANGO HEALTH TIMEOUT")
    write_log(f"TIMEOUT AFTER {elapsed:.2f} SEC")
    return False


# ============================================================
# WEBVIEW API
# ============================================================

class Api:

    def minimize(self):

        try:

            if webview.windows:
                webview.windows[0].minimize()

        except Exception:
            pass

    def close(self):

        try:

            if webview.windows:
                webview.windows[0].destroy()

        except Exception:
            pass


# ============================================================
# DESKTOP ACCESS TOKEN
# ============================================================

def create_desktop_access_token():

    """
    إنشاء رمز عشوائي جديد لكل تشغيل للنسخة التنفيذية.

    يجب استدعاء هذه الدالة قبل أول استيراد لإعدادات Django.
    """

    if not IS_FROZEN or IS_NETWORKED:

        # البيئة المحلية فقط تستخدم رمز EXE. في شبكة المديريات تعتمد
        # الطلبات على تسجيل دخول Django وCSRF على الخادم المركزي.
        os.environ.pop(
            "EREA_DESKTOP_ACCESS_TOKEN",
            None
        )

        return ""

    token = secrets.token_urlsafe(32)

    os.environ["EREA_DESKTOP_ACCESS_TOKEN"] = token

    return token


# ============================================================
# MAIN
# ============================================================

def _open_webview(start_url):
    """فتح التطبيق في WebView دون الاعتماد على متصفح النظام."""

    from erea.desktop_webview import (
        configure_desktop_webview,
        start_desktop_webview,
    )

    configure_desktop_webview(webview)
    webview_start_time = time.time()
    write_log("CREATING WEBVIEW WINDOW")
    webview.create_window(
        APP_NAME,
        start_url,
        width=1400,
        height=900,
        resizable=True,
        text_select=True,
        js_api=Api(),
    )
    write_log("WEBVIEW WINDOW CREATED")
    write_log("STARTING WEBVIEW")
    start_desktop_webview(
        webview,
        frozen=IS_FROZEN,
        is_windows=(os.name == "nt"),
    )
    write_log(
        "WEBVIEW ENDED AFTER {:.2f} SEC".format(
            time.time() - webview_start_time
        )
    )


def main():

    application_start = time.time()

    try:
        if not acquire_server_lock():
            show_fatal_error(
                "التطبيق يعمل بالفعل على هذا الجهاز. "
                "أغلق النافذة السابقة ثم أعد المحاولة."
            )
            return

        # مهم جداً: إنشاء الرمز المحلي قبل استيراد Django أو migrate.
        # في وضع الشبكة هذه الدالة لا تُنشئ رمزاً ولا تطلبه من العملاء.
        desktop_token = create_desktop_access_token()

        write_log("")
        write_log("================================")
        write_log("START APPLICATION")
        write_log("================================")
        write_log(f"EXE_DIR = {EXE_DIR}")
        write_log(f"BUNDLE_DIR = {BUNDLE_DIR}")
        write_log(f"BASE_DIR = {BASE_DIR}")
        write_log(f"APP_DATA_DIR = {APP_DATA_DIR}")
        write_log(f"BACKUP_PATH = {BACKUP_PATH}")
        write_log(f"LOG_PATH = {LOG_PATH}")
        write_log(f"IS_FROZEN = {IS_FROZEN}")
        write_log(f"DEPLOYMENT MODE = {DEPLOYMENT['mode']}")
        write_log(f"DEVICE ROLE = {DEPLOYMENT['role']}")
        write_log(f"SERVER HOST = {DEPLOYMENT['server_host']}")
        write_log(f"PORT = {PORT}")
        if not IS_NETWORK_CLIENT:
            write_log(f"DATABASE_PATH = {DATABASE_PATH}")
        write_log(f"NO_PROXY = {os.environ.get('NO_PROXY')}")
        # لا نسجل value desktop_token مطلقاً.

        prepare_directories()

        if IS_NETWORK_CLIENT:
            # العميل لا ينشئ db.sqlite3، ولا ينسخ بذرة أو وسائط،
            # ولا يجري migrate أو start_django.
            if not wait_for_django(timeout=15):
                show_fatal_error(
                    "تعذر الوصول إلى خادم مدير المساحة. "
                    "تأكد من تشغيل Manager والمنفذ 8000."
                )
                return
            # علامة EXE تجعل خادم المدير يعرض مستندات الطباعة داخل شريط
            # فيه زر «رجوع للقائمة السابقة» بدل PDF خام بلا تنقل.
            start_url = DEPLOYMENT["server_url"] + "?__erea_exe=1"
        else:
            database_existed = os.path.isfile(DATABASE_PATH)
            database_prepared = prepare_database()

            if not database_prepared:
                # غياب البذرة عند أول تشغيل يسمح بإنشاء قاعدة جديدة.
                # أما أي فشل مع وجود قاعدة أو بذرة فيجب إيقافه قبل
                # الترحيل حتى لا نعمل على ملف غير مضمون.
                if (
                    database_existed
                    or os.path.isfile(DATABASE_PATH)
                    or os.path.isfile(INITIAL_DATABASE_PATH)
                ):
                    show_fatal_error(
                        "تعذر تجهيز قاعدة البيانات. لم يتم استبدال "
                        "الملف الموجود. راجع desktop.log."
                    )
                    return
                write_log(
                    "NO BUNDLED SEED; WILL CREATE A NEW DATABASE"
                )

            if not prepare_media_images():
                write_log("WARNING: MEDIA PREPARATION FAILED")
            check_wkhtmltopdf()

            # أي قاعدة موجودة قبل migrate يجب أن تكون لها نسخة
            # احتياطية متسقة. لا نُكمل الترحيل إذا فشل Backup.
            if os.path.isfile(DATABASE_PATH):
                if not backup_database():
                    show_fatal_error(
                        "تعذر إنشاء النسخة الاحتياطية. لم تُطبَّق "
                        "الترحيلات. راجع desktop.log."
                    )
                    return
            elif database_existed:
                show_fatal_error(
                    "قاعدة البيانات المفقودة لم تُنسخ احتياطياً. "
                    "راجع desktop.log."
                )
                return

            if not migrate_database():
                show_fatal_error(
                    "تعذر تحديث قاعدة البيانات. لم تُفتح نافذة "
                    "التطبيق. راجع desktop.log."
                )
                return

            write_log("CREATING DJANGO THREAD")
            django_thread = threading.Thread(
                target=start_django,
                daemon=True,
            )
            django_thread.start()
            write_log("DJANGO THREAD STARTED")
            if not wait_for_django(django_thread=django_thread):
                show_fatal_error(
                    "تعذر تشغيل الخادم المحلي. راجع desktop.log "
                    "وتأكد من عدم استخدام المنفذ 8000."
                )
                return

            if IS_FROZEN and not IS_NETWORKED:
                start_url = (
                    f"http://127.0.0.1:{PORT}/"
                    f"?_desktop_token={desktop_token}&__erea_exe=1"
                )
            else:
                # حتى الخادم الشبكي يفتح نافذة المدير محلياً؛ العملاء
                # البعيدون يستخدمون DEPLOYMENT['server_url'] أعلاه.
                start_url = DEPLOYMENT["local_url"] + "?__erea_exe=1"

        _open_webview(start_url)

    except Exception:
        write_log("================================")
        write_log("FATAL ERROR")
        write_log(traceback.format_exc())
        show_fatal_error(
            "حدث خطأ غير متوقع أثناء تشغيل التطبيق. "
            "راجع desktop.log."
        )

    finally:
        release_server_lock()
        application_elapsed = time.time() - application_start
        write_log("================================")
        write_log(
            "APPLICATION ENDED AFTER {:.2f} SEC".format(
                application_elapsed
            )
        )
        write_log("================================")
        hide_logs_folder()


# ============================================================
# ENTRY
# ============================================================

if __name__ == "__main__":
    main()
