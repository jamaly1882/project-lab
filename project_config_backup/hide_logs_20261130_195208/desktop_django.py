# -*- coding: utf-8 -*-

import os
import sys
import time
import socket
import shutil
import datetime
import threading
import traceback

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
APP_NAME = "نظام المساحة الإلكتروني"


# ============================================================
# FROZEN
# ============================================================

IS_FROZEN = bool(getattr(sys, "frozen", False))


# ============================================================
# EXE DIR / BUNDLE DIR
# ============================================================

if IS_FROZEN:
    EXE_DIR = os.path.dirname(os.path.abspath(sys.executable))
    BUNDLE_DIR = os.path.abspath(getattr(sys, "_MEIPASS", EXE_DIR))
else:
    EXE_DIR = os.path.dirname(os.path.abspath(__file__))
    BUNDLE_DIR = EXE_DIR


# ============================================================
# DATA DIR
#
# Development: project directory
# EXE: %LOCALAPPDATA%\Erea (unless EREA_APP_DIR is explicitly set)
# ============================================================

if IS_FROZEN:
    BASE_DIR = os.path.abspath(
        os.environ.get(
            "EREA_APP_DIR",
            os.path.join(
                os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                "Erea",
            ),
        )
    )
else:
    BASE_DIR = EXE_DIR

# Django settings and launcher must use the exact same writable data folder.
os.environ["EREA_APP_DIR"] = BASE_DIR
os.environ["DJANGO_SETTINGS_MODULE"] = "erea.settings"


# ============================================================
# PYTHON PATH
# ============================================================

for path in (BUNDLE_DIR, BASE_DIR, EXE_DIR):
    if path and path not in sys.path:
        sys.path.insert(0, path)


# ============================================================
# PATHS
# ============================================================

APP_DATA_ROOT = os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
    "Erea",
)

DATA_PATH = os.path.join(APP_DATA_ROOT, "data")
DATABASE_PATH = os.path.join(DATA_PATH, "db_encrypted.sqlite3")

MEDIA_PATH = os.path.join(BASE_DIR, "media")
INITIAL_MEDIA_IMAGES_PATH = os.path.join(BUNDLE_DIR, "media", "images")
OLD_MEDIA_PATH = os.path.join(EXE_DIR, "media")
MEDIA_IMAGES_PATH = os.path.join(MEDIA_PATH, "images")

BACKUP_PATH = os.path.join(BASE_DIR, "backup")
SESSION_PATH = os.path.join(BASE_DIR, "session")
STATIC_PATH = os.path.join(BASE_DIR, "static")
LOG_PATH = os.path.join(BASE_DIR, "logs")
LOG_FILE = os.path.join(LOG_PATH, "desktop.log")


# ============================================================
# LOGGING
# ============================================================

def write_log(message):
    try:
        os.makedirs(LOG_PATH, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {message}\n")
    except Exception:
        pass


# ============================================================
# DIRECTORIES
# ============================================================

def prepare_directories():
    directories = [
        BASE_DIR,
        DATA_PATH,
        MEDIA_PATH,
        MEDIA_IMAGES_PATH,
        BACKUP_PATH,
        SESSION_PATH,
        STATIC_PATH,
        LOG_PATH,
    ]
    for directory in directories:
        try:
            os.makedirs(directory, exist_ok=True)
        except Exception:
            write_log(f"ERROR CREATING DIRECTORY: {directory}")
            write_log(traceback.format_exc())


# ============================================================
# SAFE COPY HELPERS
# ============================================================

def copy_tree_missing_files(source_dir, destination_dir, label="MIGRATION"):
    """Copy files recursively, never overwrite an existing destination, and keep source."""
    if not os.path.isdir(source_dir):
        return 0, 0

    copied = 0
    errors = 0
    for root, dirs, files in os.walk(source_dir):
        rel_dir = os.path.relpath(root, source_dir)
        target_root = destination_dir if rel_dir == "." else os.path.join(destination_dir, rel_dir)
        try:
            os.makedirs(target_root, exist_ok=True)
        except Exception:
            errors += 1
            write_log(f"{label}: unable to create directory: {target_root}")
            write_log(traceback.format_exc())
            continue

        for filename in files:
            src = os.path.join(root, filename)
            dst = os.path.join(target_root, filename)
            if os.path.exists(dst):
                continue
            try:
                shutil.copy2(src, dst)
                copied += 1
                write_log(f"{label}: copied {src} -> {dst}")
            except Exception:
                errors += 1
                write_log(f"{label}: copy failed: {src} -> {dst}")
                write_log(traceback.format_exc())
    return copied, errors


# ============================================================
# DATABASE
# ============================================================


def prepare_database():
    """
    Verify the encrypted SQLCipher database.
    Never copy a plaintext SQLite database into this location.
    """
    connection = None

    try:
        from sqlcipher3 import dbapi2 as cipher
        from erea.sqlcipher_backend.key_manager import load_key

        write_log("================================")
        write_log("VERIFY ENCRYPTED DATABASE")
        write_log(f"DATABASE_PATH = {DATABASE_PATH}")

        if not os.path.isfile(DATABASE_PATH):
            write_log(
                "ENCRYPTED DATABASE NOT FOUND - "
                "REFUSING TO COPY PLAINTEXT DATABASE"
            )
            return False

        key = load_key()
        connection = cipher.connect(DATABASE_PATH)

        connection.execute(
            "PRAGMA key = \"x'" + key.hex() + "'\""
        )

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            write_log(f"DATABASE INTEGRITY FAILED: {integrity}")
            return False

        write_log("ENCRYPTED DATABASE VERIFIED")
        write_log("DATABASE INTEGRITY: ok")
        return True

    except Exception:
        write_log("ERROR VERIFYING ENCRYPTED DATABASE")
        write_log(traceback.format_exc())
        return False

    finally:
        if connection is not None:
            connection.close()


# ============================================================
# MIGRATE EXISTING USER MEDIA (OLD EXE LOCATION)
# ============================================================

def migrate_existing_media():
    try:
        if not IS_FROZEN:
            return True
        if os.path.abspath(OLD_MEDIA_PATH) == os.path.abspath(MEDIA_PATH):
            return True
        if not os.path.isdir(OLD_MEDIA_PATH):
            write_log("NO OLD MEDIA DIRECTORY TO MIGRATE")
            return True

        write_log("================================")
        write_log("MIGRATE EXISTING MEDIA")
        write_log(f"SOURCE = {OLD_MEDIA_PATH}")
        write_log(f"DESTINATION = {MEDIA_PATH}")
        copied, errors = copy_tree_missing_files(OLD_MEDIA_PATH, MEDIA_PATH, "MEDIA MIGRATION")
        write_log(f"MEDIA MIGRATION COPIED = {copied}")
        write_log(f"MEDIA MIGRATION ERRORS = {errors}")
        # Do not delete old files. Keep source intact for user verification.
        return errors == 0
    except Exception:
        write_log("ERROR migrate_existing_media")
        write_log(traceback.format_exc())
        return False


# ============================================================
# MEDIA IMAGES (PACKAGED DEFAULT IMAGES)
# ============================================================

def prepare_media_images():
    try:
        os.makedirs(MEDIA_IMAGES_PATH, exist_ok=True)
        write_log("================================")
        write_log("PREPARE MEDIA IMAGES")
        write_log(f"INITIAL = {INITIAL_MEDIA_IMAGES_PATH}")
        write_log(f"DESTINATION = {MEDIA_IMAGES_PATH}")

        if not os.path.isdir(INITIAL_MEDIA_IMAGES_PATH):
            write_log("NO INITIAL MEDIA IMAGES")
            return True

        copied_count, error_count = copy_tree_missing_files(
            INITIAL_MEDIA_IMAGES_PATH,
            MEDIA_IMAGES_PATH,
            "BUNDLED IMAGE COPY",
        )
        write_log(f"MEDIA COPIED = {copied_count}")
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
        os.path.join(BUNDLE_DIR, "wkhtmltopdf", "bin", "wkhtmltopdf.exe"),
        os.path.join(EXE_DIR, "wkhtmltopdf", "bin", "wkhtmltopdf.exe"),
        r"C:\wkhtmltopdf\bin\wkhtmltopdf.exe",
    ]

    write_log("================================")
    write_log("CHECK WKHTMLTOPDF")
    for path in candidates:
        write_log(f"CHECK WKHTML: {path}")
        if os.path.isfile(path):
            os.environ["WKHTMLTOPDF_CMD"] = path
            wkhtml_dir = os.path.dirname(path)
            current_path = os.environ.get("PATH", "")
            if wkhtml_dir not in current_path:
                os.environ["PATH"] = wkhtml_dir + os.pathsep + current_path
            write_log(f"WKHTML FOUND: {path}")
            return path
    write_log("WKHTMLTOPDF NOT FOUND")
    return None


# ============================================================
# BACKUP
# ============================================================


def backup_database():
    """
    Create an encrypted SQLCipher backup and verify its integrity.
    Never delete manual backups or unrelated files.
    """
    source = None
    destination = None
    backup_file = None
    success = False

    try:
        from sqlcipher3 import dbapi2 as cipher
        from erea.sqlcipher_backend.key_manager import load_key

        if not os.path.isfile(DATABASE_PATH):
            write_log("BACKUP SKIPPED - ENCRYPTED DATABASE NOT FOUND")
            return False

        os.makedirs(BACKUP_PATH, exist_ok=True)

        timestamp = datetime.datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        backup_file = os.path.join(
            BACKUP_PATH,
            f"db_encrypted_auto_{timestamp}.sqlite3",
        )

        if os.path.exists(backup_file):
            write_log("BACKUP REFUSED - TARGET ALREADY EXISTS")
            return False

        key = load_key()
        key_sql = "PRAGMA key = \"x'" + key.hex() + "'\""

        source = cipher.connect(DATABASE_PATH)
        source.execute(key_sql)

        destination = cipher.connect(backup_file)
        destination.execute(key_sql)

        source.backup(destination)

        integrity = destination.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError(
                "Backup integrity check failed: " + str(integrity)
            )

        table_count = destination.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table'"
        ).fetchone()[0]

        if table_count == 0:
            raise RuntimeError("Backup contains no tables.")

        write_log(f"ENCRYPTED BACKUP CREATED: {backup_file}")
        write_log("BACKUP INTEGRITY: ok")
        write_log(f"BACKUP TABLES: {table_count}")

        success = True
        return True

    except Exception:
        write_log("ERROR CREATING ENCRYPTED BACKUP")
        write_log(traceback.format_exc())
        return False

    finally:
        if destination is not None:
            destination.close()

        if source is not None:
            source.close()

        if not success and backup_file and os.path.exists(backup_file):
            try:
                os.remove(backup_file)
                write_log("FAILED PARTIAL BACKUP REMOVED")
            except Exception:
                write_log("COULD NOT REMOVE FAILED PARTIAL BACKUP")


# ============================================================
# START DJANGO
# ============================================================

def start_django():
    django_start_time = time.time()
    try:
        os.environ["DJANGO_SETTINGS_MODULE"] = "erea.settings"
        os.environ["EREA_APP_DIR"] = BASE_DIR
        write_log("================================")
        write_log("START DJANGO")
        write_log(f"DJANGO SETTINGS = {os.environ.get('DJANGO_SETTINGS_MODULE')}")
        write_log(f"BASE_DIR = {BASE_DIR}")
        write_log(f"BUNDLE_DIR = {BUNDLE_DIR}")

        from django.core.management import execute_from_command_line
        write_log("DJANGO IMPORTED")
        execute_from_command_line([
            "manage.py",
            "runserver",
            f"127.0.0.1:{PORT}",
            "--noreload",
            "--insecure",
        ])

    except Exception:
        write_log("ERROR DJANGO")
        write_log(traceback.format_exc())
    finally:
        elapsed = time.time() - django_start_time
        write_log(f"DJANGO THREAD ENDED AFTER {elapsed:.2f} SEC")


# ============================================================
# WAIT FOR DJANGO
# ============================================================

def wait_for_django(timeout=60):
    start = time.time()
    write_log("================================")
    write_log("WAITING FOR DJANGO PORT")
    while time.time() - start < timeout:
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(0.5)
            result = sock.connect_ex(("127.0.0.1", PORT))
            sock.close()
            sock = None
            if result == 0:
                elapsed = time.time() - start
                write_log("DJANGO PORT READY")
                write_log(f"PORT = {PORT}")
                write_log(f"READY AFTER {elapsed:.2f} SEC")
                return True
        except Exception:
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
        time.sleep(0.2)

    elapsed = time.time() - start
    write_log("DJANGO PORT TIMEOUT")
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
# MAIN
# ============================================================

def main():
    application_start = time.time()
    try:
        write_log("")
        write_log("================================")
        write_log("START APPLICATION")
        write_log("================================")
        write_log(f"EXE_DIR = {EXE_DIR}")
        write_log(f"BUNDLE_DIR = {BUNDLE_DIR}")
        write_log(f"BASE_DIR = {BASE_DIR}")
        write_log(f"IS_FROZEN = {IS_FROZEN}")
        write_log(f"PORT = {PORT}")
        write_log(f"NO_PROXY = {os.environ.get('NO_PROXY')}")

        prepare_directories()

        if not prepare_database():
            write_log("FATAL: ENCRYPTED DATABASE VERIFICATION FAILED")
            write_log("APPLICATION START ABORTED")
            return

        # Migrate user-uploaded media from the old EXE-adjacent location,
        # preserving all old files and never overwriting destination files.
        if not migrate_existing_media():
            write_log("WARNING: EXISTING MEDIA MIGRATION HAD ERRORS")

        if not prepare_media_images():
            write_log("WARNING: MEDIA PREPARATION FAILED")

        check_wkhtmltopdf()
        backup_database()

        write_log("CREATING DJANGO THREAD")
        django_thread = threading.Thread(target=start_django, daemon=True)
        django_thread.start()
        write_log("DJANGO THREAD STARTED")

        if not wait_for_django():
            write_log("DJANGO DID NOT START")
            return

        webview_start_time = time.time()
        write_log("CREATING WEBVIEW WINDOW")
        webview.create_window(
            APP_NAME,
            f"http://127.0.0.1:{PORT}/",
            width=1400,
            height=900,
            resizable=True,
            text_select=True,
            js_api=Api(),
        )
        write_log("WEBVIEW WINDOW CREATED")
        write_log("STARTING WEBVIEW")
        webview.start()
        webview_elapsed = time.time() - webview_start_time
        write_log(f"WEBVIEW ENDED AFTER {webview_elapsed:.2f} SEC")

    except Exception:
        write_log("================================")
        write_log("FATAL ERROR")
        write_log(traceback.format_exc())

    finally:
        application_elapsed = time.time() - application_start
        write_log("================================")
        write_log(f"APPLICATION ENDED AFTER {application_elapsed:.2f} SEC")
        write_log("================================")


# ============================================================
# ENTRY
# ============================================================

if __name__ == "__main__":
    main()
