
# -*- mode: python ; coding: utf-8 -*-

import os

from PyInstaller.utils.hooks import (
    collect_submodules,
    collect_data_files,
)


# ============================================================
# PROJECT
# ============================================================

# تشغيل الأمر من جذر المشروع على Windows أو Linux. لا نثبت مسار D:\erea
# لأن نسخة الشبكة تُبنى من نفس المستودع على كل جهاز تطوير.
PROJECT = os.path.abspath(globals().get("SPECPATH", os.getcwd()))

DESKTOP = os.path.join(
    PROJECT,
    "desktop_django.py"
)

DIST_DIR = os.path.join(
    PROJECT,
    "dist"
)

BUILD_DIR = os.path.join(
    PROJECT,
    "build"
)


# ============================================================
# HELPERS
# ============================================================

datas = []

binaries = []


def add_data(source, destination):

    if os.path.exists(source):

        datas.append(
            (
                source,
                destination
            )
        )


# ============================================================
# TEMPLATES
# ============================================================

add_data(
    os.path.join(
        PROJECT,
        "templates"
    ),
    "templates"
)

add_data(
    os.path.join(
        PROJECT,
        "accounts",
        "templates"
    ),
    os.path.join(
        "accounts",
        "templates"
    )
)

add_data(
    os.path.join(
        PROJECT,
        "masha",
        "templates"
    ),
    os.path.join(
        "masha",
        "templates"
    )
)


# ============================================================
# STATIC SOURCE
# ============================================================

add_data(
    os.path.join(
        PROJECT,
        "static_source"
    ),
    "static_source"
)


# ============================================================
# FONTS
# ============================================================

FONTS = os.path.join(
    PROJECT,
    "fonts"
)

if os.path.isdir(FONTS):

    add_data(
        FONTS,
        "fonts"
    )


# ============================================================
# MEDIA IMAGES
# ============================================================

MEDIA_IMAGES = os.path.join(
    PROJECT,
    "media",
    "images"
)

if os.path.isdir(MEDIA_IMAGES):

    add_data(
        MEDIA_IMAGES,
        os.path.join(
            "media",
            "images"
        )
    )


# ============================================================
# DATABASE INITIAL
# ============================================================

DB_FILE = os.path.join(
    PROJECT,
    "db.sqlite3"
)

DB_SEED_SNAPSHOT = os.path.join(
    PROJECT,
    ".db_seed_snapshot.sqlite3"
)


def _make_db_seed_snapshot(
    source_path,
    snapshot_path
):

    """
    إنشاء لقطة متسقة من قاعدة البيانات
    باستخدام SQLite Backup API.
    """

    import datetime as _datetime
    import hashlib
    import sqlite3

    from pathlib import Path as _Path

    for candidate in (
        snapshot_path,
        snapshot_path + "-wal",
        snapshot_path + "-shm",
        snapshot_path + "-journal",
    ):

        try:
            os.remove(candidate)
        except OSError:
            pass

    source_uri = (
        _Path(source_path).resolve().as_uri()
        + "?mode=ro"
    )

    source = sqlite3.connect(
        source_uri,
        uri=True
    )

    try:

        snapshot = sqlite3.connect(
            snapshot_path
        )

        try:

            with snapshot:
                source.backup(snapshot)

            digest = hashlib.sha256()

            tables = [
                row[0]
                for row in snapshot.execute(
                    """
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                    AND name NOT LIKE 'sqlite_%'
                    AND name != '_erea_seed_info'
                    ORDER BY name
                    """
                )
            ]

            for table in tables:

                digest.update(
                    table.encode("utf-8")
                )

                rows = snapshot.execute(
                    f'SELECT * FROM "{table}"'
                ).fetchall()

                for row in sorted(rows, key=repr):

                    digest.update(
                        repr(row).encode("utf-8")
                    )

            seed_id = digest.hexdigest()

            with snapshot:

                snapshot.execute(
                    """
                    CREATE TABLE IF NOT EXISTS _erea_seed_info
                    (
                        key TEXT PRIMARY KEY,
                        value TEXT
                    )
                    """
                )

                snapshot.execute(
                    """
                    INSERT OR REPLACE INTO _erea_seed_info
                    (key, value)
                    VALUES ('seed_id', ?)
                    """,
                    (seed_id,)
                )

                snapshot.execute(
                    """
                    INSERT OR REPLACE INTO _erea_seed_info
                    (key, value)
                    VALUES ('created_at', ?)
                    """,
                    (
                        _datetime.datetime.now().isoformat(
                            timespec="seconds"
                        ),
                    )
                )

        finally:
            snapshot.close()

    finally:
        source.close()

    return seed_id


if os.path.isfile(DB_FILE):

    try:

        _seed_id = _make_db_seed_snapshot(
            DB_FILE,
            DB_SEED_SNAPSHOT
        )

        print(
            f"[DB SEED] {_seed_id[:16]} "
            f"-> {DB_SEED_SNAPSHOT}"
        )

        add_data(
            DB_SEED_SNAPSHOT,
            "."
        )

    except Exception as _exc:

        print(
            "[DB SEED] WARNING: snapshot failed "
            f"({_exc}); bundling db.sqlite3 directly"
        )

        add_data(
            DB_FILE,
            "."
        )


# ============================================================
# WKHTMLTOPDF
# ============================================================

WKHTML_DIR = os.path.join(
    PROJECT,
    "wkhtmltopdf"
)

if os.path.isdir(WKHTML_DIR):

    for root, dirs, files in os.walk(WKHTML_DIR):

        relative = os.path.relpath(
            root,
            WKHTML_DIR
        )

        destination = os.path.join(
            "wkhtmltopdf",
            ""
            if relative == "."
            else relative
        )

        for filename in files:

            source = os.path.join(
                root,
                filename
            )

            datas.append(
                (
                    source,
                    destination
                )
            )


# ============================================================
# REPORTLAB DATA
# ============================================================

try:

    datas += collect_data_files(
        "reportlab"
    )

except Exception:

    pass


# ============================================================
# WEBVIEW DATA
# ============================================================

try:

    datas += collect_data_files(
        "webview"
    )

except Exception:

    pass


# ============================================================
# HIDDEN IMPORTS
# ============================================================

hiddenimports = []

hiddenimports += collect_submodules(
    "django"
)

hiddenimports += collect_submodules(
    "erea"
)

hiddenimports.append(
    "erea.desktop_security"
)

hiddenimports.append(
    "erea.desktop_webview"
)

hiddenimports.append(
    "erea.desktop_reports"
)

hiddenimports += collect_submodules(
    "masha"
)

hiddenimports += collect_submodules(
    "accounts"
)

hiddenimports += collect_submodules(
    "bootstrap4"
)

hiddenimports += collect_submodules(
    "import_export"
)

hiddenimports += collect_submodules(
    "reportlab"
)

hiddenimports += collect_submodules(
    "webview"
)

# نسخة EXE على Windows تحتاج إلى تضمين محرك WebView2 الأصلي
# حتى لا يحاول pywebview فتح الرابط في متصفح النظام.
if os.name == "nt":
    hiddenimports += [
        "clr",
        "clr_loader",
        "webview.platforms.winforms",
        "webview.platforms.edgechromium",
        "webview.platforms.mshtml",
    ]

hiddenimports += collect_submodules(
    "django_auto_logout"
)

hiddenimports += collect_submodules(
    "dbbackup"
)


# ============================================================
# REMOVE DUPLICATES
# ============================================================

def unique_items(items):

    result = []
    seen = set()

    for item in items:

        key = str(item).lower()

        if key in seen:
            continue

        seen.add(key)
        result.append(item)

    return result


datas = unique_items(datas)
binaries = unique_items(binaries)
hiddenimports = unique_items(hiddenimports)


# ============================================================
# ANALYSIS
# ============================================================

a = Analysis(

    [DESKTOP],

    pathex=[
        PROJECT
    ],

    binaries=binaries,

    datas=datas,

    hiddenimports=hiddenimports,

    hookspath=[],

    hooksconfig={},

    runtime_hooks=[],

    excludes=[],

    noarchive=False,

)


# ============================================================
# PYZ
# ============================================================

pyz = PYZ(
    a.pure,
    a.zipped_data,
)


# ============================================================
# EXE
# ============================================================

exe = EXE(

    pyz,

    a.scripts,

    a.binaries,

    a.datas,

    [],

    name="نظام_المساحة",

    debug=False,

    bootloader_ignore_signals=False,

    strip=False,

    upx=True,

    console=False,

)


# ============================================================
# HIDE DATABASE FILES
# ============================================================

def _hide_path(path):

    try:

        if os.name != "nt":
            return False

        if not os.path.exists(path):
            return False

        import ctypes

        FILE_ATTRIBUTE_HIDDEN = 0x02

        attributes = (
            ctypes.windll.kernel32.GetFileAttributesW(
                str(path)
            )
        )

        if attributes == -1:
            return False

        result = (
            ctypes.windll.kernel32.SetFileAttributesW(
                str(path),
                attributes | FILE_ATTRIBUTE_HIDDEN
            )
        )

        return bool(result)

    except Exception:

        return False


def _hide_database_files(base_dir):

    db_path = os.path.join(
        base_dir,
        "db.sqlite3"
    )

    for candidate in (
        db_path,
        db_path + "-wal",
        db_path + "-shm",
        db_path + "-journal",
    ):

        _hide_path(candidate)


def _hide_tree(path):
    """إخفاء شجرة ملفات كاملة دون حذفها."""

    for root, dirs, files in os.walk(path):
        for dirname in dirs:
            _hide_path(os.path.join(root, dirname))

        for filename in files:
            _hide_path(os.path.join(root, filename))

    _hide_path(path)


def hide_logs_in_directory(base_dir):
    """إخفاء مجلدات logs وملفات .log داخل مجلد البناء."""

    if not os.path.isdir(base_dir):
        return

    if os.path.basename(
        os.path.normpath(base_dir)
    ).lower() == "logs":
        _hide_tree(base_dir)
        return

    for root, dirs, files in os.walk(base_dir):
        for dirname in list(dirs):
            if dirname.lower() == "logs":
                _hide_tree(
                    os.path.join(root, dirname)
                )
                dirs.remove(dirname)

        for filename in files:
            if filename.lower().endswith(".log"):
                _hide_path(
                    os.path.join(root, filename)
                )


_hide_database_files(PROJECT)

_hide_database_files(DIST_DIR)

# إخفاء السجلات بعد اكتمال إنشاء نسخة EXE.
for directory in (
    os.path.join(PROJECT, "logs"),
    DIST_DIR,
    BUILD_DIR,
):
    hide_logs_in_directory(directory)


# ============================================================
# REMOVE TEMPORARY DATABASE SNAPSHOT
# ============================================================

for candidate in (
    DB_SEED_SNAPSHOT,
    DB_SEED_SNAPSHOT + "-wal",
    DB_SEED_SNAPSHOT + "-shm",
    DB_SEED_SNAPSHOT + "-journal",
):

    try:
        os.remove(candidate)

    except OSError:
        pass
