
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
from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponseForbidden, HttpResponseRedirect


class DesktopOnlyMiddleware:

    _public_exact_paths = {"/health", "/health/"}

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):

        # بيئة التطوير تعمل دون تغيير. في وضع الشبكة يكون الخادم على
        # جهاز المدير ويُؤمَّن الدخول بواسطة Django login/CSRF؛ رمز EXE
        # المحلي ليس له معنى لطلبات الأجهزة البعيدة.
        if not getattr(settings, "IS_FROZEN", False) or getattr(
            settings, "EREA_DEPLOYMENT_MODE", "local"
        ) != "local":
            return self.get_response(request)

        # launcher يفتش عن health قبل إنشاء رمز EXE أو Cookie.
        # نقطة health لا تكشف بيانات ولا تقرأ قاعدة البيانات، لذلك
        # يجب أن تبقى متاحة أيضاً في الوضع المحلي المجمد.
        if request.path_info in self._public_exact_paths:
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


class NetworkAuthenticationMiddleware:
    """تطبيق تسجيل دخول Django على طلبات الشبكة، لا على رمز EXE المحلي.

    بعض شاشات المساحة القديمة لا تحمل ``login_required`` فردياً لأن النسخة
    المحلية كانت تعتمد على ``DesktopOnlyMiddleware`` لحماية التطبيق كله.
    عند فتح الخادم للشبكة لا يمكن اعتماد ذلك الرمز المحلي على laptop آخر،
    لذلك نطلب جلسة Django لكل طلب تطبيقي. هذه الطبقة توضع بعد
    ``AuthenticationMiddleware`` حتى يكون ``request.user`` جاهزاً.
    """

    _public_exact_paths = {
        "/accounts/login",
        "/accounts/login/",
        "/health/",
    }
    _public_prefixes = (
        "/static/",
        # لوحة admin لها بوابة تسجيل دخولها الخاصة.
        "/admin/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        mode = getattr(settings, "EREA_DEPLOYMENT_MODE", "local")
        if mode not in ("server", "client"):
            return self.get_response(request)

        path = request.path_info
        is_public = (
            path in self._public_exact_paths
            or any(path.startswith(prefix) for prefix in self._public_prefixes)
        )
        user = getattr(request, "user", None)
        if is_public or (
            user is not None and getattr(user, "is_authenticated", False)
        ):
            return self.get_response(request)

        return redirect_to_login(
            request.get_full_path(),
            "accounts:login",
        )
