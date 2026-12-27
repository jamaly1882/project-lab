
# -*- coding: utf-8 -*-
"""
حماية واجهة Django في النسخة التنفيذية من الفتح المباشر عبر المتصفح.

تعمل الحماية في EXE فقط، وتترك بيئة التطوير دون تغيير.

آلية العمل:
1. يستقبل التطبيق رمز الدخول في أول طلب GET.
2. يتحقق من الرمز.
3. ينشئ Cookie محمية.
4. يحذف الرمز من عنوان الصفحة.
5. يسمح بالطلبات التالية باستخدام Cookie.
"""

import secrets

from django.conf import settings
from django.http import HttpResponseForbidden, HttpResponseRedirect


class DesktopOnlyMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):

        # بيئة التطوير تعمل دون تغيير.
        if not getattr(settings, "IS_FROZEN", False):
            return self.get_response(request)

        expected_token = getattr(
            settings,
            "DESKTOP_ACCESS_TOKEN",
            ""
        )

        # منع الدخول إذا لم يصل رمز EXE.
        if not expected_token:
            return HttpResponseForbidden(
                "Access denied. Start the desktop application."
            )

        # التحقق من Cookie الخاصة بجلسة WebView.
        session_token = request.COOKIES.get(
            "erea_desktop_session",
            ""
        )

        if (
            session_token
            and secrets.compare_digest(
                session_token,
                expected_token
            )
        ):
            return self.get_response(request)

        # الرمز الأولي يُقبل في طلب GET فقط.
        supplied_token = request.GET.get(
            "_desktop_token",
            ""
        )

        if (
            request.method == "GET"
            and supplied_token
            and secrets.compare_digest(
                supplied_token,
                expected_token
            )
        ):

            # حذف رمز الحماية من الرابط مع الاحتفاظ
            # ببقية معاملات الاستعلام.
            clean_query = request.GET.copy()
            clean_query.pop("_desktop_token", None)

            clean_url = request.path
            remaining_query = clean_query.urlencode()

            if remaining_query:
                clean_url += "?" + remaining_query

            response = HttpResponseRedirect(clean_url)

            response.set_cookie(
                key="erea_desktop_session",
                value=expected_token,
                max_age=None,
                httponly=True,
                secure=False,
                samesite="Strict",
                path="/",
            )

            return response

        return HttpResponseForbidden(
            "Access denied. Run the Erea desktop application."
        )
