# -*- mode: python ; coding: utf-8 -*-

import os
from PyInstaller.utils.hooks import (
    collect_submodules,
    collect_data_files,
)


# ============================================================
# PROJECT
# ============================================================

PROJECT = r"D:\erea"

DESKTOP = os.path.join(
    PROJECT,
    "desktop_django.py"
)


# ============================================================
# HELPERS
# ============================================================

datas = []

binaries = []


def add_data(
    source,
    destination
):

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
#
# مهم جدًا
# ============================================================

MEDIA_IMAGES = os.path.join(

    PROJECT,
    "media",
    "images"

)

if os.path.isdir(
    MEDIA_IMAGES
):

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

if os.path.isfile(
    DB_FILE
):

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


if os.path.isdir(
    WKHTML_DIR
):

    for root, dirs, files in os.walk(
        WKHTML_DIR
    ):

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

        key = (
            str(item).lower()
        )

        if key in seen:

            continue

        seen.add(key)

        result.append(item)

    return result


datas = unique_items(
    datas
)

binaries = unique_items(
    binaries
)

hiddenimports = unique_items(
    hiddenimports
)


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
# HIDE DATABASE + LOGS AFTER BUILD (WINDOWS)
# ============================================================
# عند تنفيذ أمر البناء:
#   python -m PyInstaller --clean --noconfirm desktop_django.spec
# تُخفى قاعدة البيانات وملفات logs (سمة الإخفاء في Windows)
# في مجلد المشروع ومجلد الإخراج إن وُجدت فيهما.


def _hide_path_after_build(path):

    try:

        if os.name != "nt" or not os.path.exists(path):
            return False

        import ctypes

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

        if result:
            print(f"[HIDE] {path}")

        return bool(result)

    except Exception as exc:

        print(f"[HIDE] تعذر الإخفاء: {path} ({exc})")
        return False


def _hide_database_and_logs(base_dir):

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
        _hide_path_after_build(candidate)

    logs_dir = os.path.join(
        base_dir,
        "logs"
    )

    if os.path.isdir(logs_dir):

        for root, _dirs, files in os.walk(logs_dir):

            for filename in files:

                _hide_path_after_build(
                    os.path.join(root, filename)
                )

        _hide_path_after_build(logs_dir)


_hide_database_and_logs(PROJECT)

for _dist_dir in (
    os.path.join(PROJECT, "dist"),
    os.path.join(PROJECT, "dist", "نظام_المساحة"),
    os.path.join(PROJECT, "dist", "desktop_django"),
):

    if os.path.isdir(_dist_dir):
        _hide_database_and_logs(_dist_dir)
