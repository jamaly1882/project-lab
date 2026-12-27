# -*- coding: utf-8 -*-
"""إعدادات نافذة سطح المكتب دون الاعتماد على متصفح النظام."""


def configure_desktop_webview(webview_module):
    """تبقي الروابط داخل WebView وتسمح بفتح ملفات PDF وتنزيلها."""

    # روابط target="_blank" المستخدمة في صفحات الطباعة لا يجب أن
    # تفتح متصفح النظام وتظهر عنوان 127.0.0.1:8000 فيه.
    webview_module.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False

    # بعض ملفات التقارير تُرسل كـ attachment؛ يجب السماح بحفظها
    # بدلاً من إلغاء عملية التنزيل داخل WebView.
    webview_module.settings["ALLOW_DOWNLOADS"] = True


def start_desktop_webview(webview_module, *, frozen=False, is_windows=False):
    """تشغيل النافذة بدون الرجوع إلى متصفح النظام في نسخة EXE."""

    configure_desktop_webview(webview_module)

    options = {
        "debug": False,
        # عزل الكوكيز والتخزين يمنع مشاركة جلسة WebView مع متصفح النظام.
        "private_mode": True,
    }

    if frozen and is_windows:
        # على Windows نطلب محرك WebView2 الأصلي صراحةً بدلاً من
        # ترك pywebview يختار متصفح النظام.
        options["gui"] = "edgechromium"

    webview_module.start(**options)
