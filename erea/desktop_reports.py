# -*- coding: utf-8 -*-
"""عرض تقارير PDF داخل نافذة EXE مع شريط وزر رجوع للقائمة السابقة.

هذه الطبقة لا تعمل في المتصفح العادي ما لم يطلبها EXE صراحة. عند تشغيل EXE،
يتحول جواب ``application/pdf`` إلى صفحة صغيرة تحتوي على شريط علوي فيه:
* زر «رجوع للقائمة السابقة» يعود إلى آخر صفحة HTML فتحت المستند.
* عنوان نوع المستند (تقرير مساحي استشارة/بناء، تكليف خروج، طلب استكمال،
  رفض طلب) مستنتج من اسم الملف أو من ترويسة ``X-EREA-Report-Kind``.
* زر طباعة وزر حفظ PDF.
* إطار يعرض ملف PDF نفسه عبر عنوان HTTP عادي، حتى تبقى الطباعة وعرض PDF
  كما كانت عليه.

الملف المؤقت ليس على القرص: يُحتفظ ببيانات PDF في ذاكرة التطبيق لمدة ساعة
ويُقدَّم عبر رابط عشوائي محمي برمز جلسة EXE.

علامة EXE (``__erea_exe=1`` ثم كوكيز ``erea_desktop_ui``) يضعها مشغّل EXE في
رابط البداية في الوضعين المحلي والشبكي. هي علامة واجهة فقط وليست مصادقة:
في الوضع الشبكي يبقى تسجيل دخول Django ونطاق المديرية على الخادم هما الحماية،
وفي الوضع المحلي يبقى رمز EXE شرطاً مستقلاً في ``DesktopOnlyMiddleware``.
"""

import secrets
import threading
import time
from collections import OrderedDict
from urllib.parse import parse_qsl, urlencode, urlsplit

from django.conf import settings
from django.core.exceptions import DisallowedHost
from django.http import Http404, HttpResponse
from django.template.loader import render_to_string

from masha.pdf_utils import (
    pdf_content_disposition,
    pdf_filename_from_content_disposition,
)


DESKTOP_SESSION_COOKIE = "erea_desktop_session"
RETURN_URL_COOKIE = "erea_desktop_return_url"
# علامة واجهة EXE: يضعها المشغّل في رابط البداية (``?__erea_exe=1``) ثم
# تُحفظ ككوكيز جلسة. تُمكّن شريط العرض في وضع الشبكة أيضاً، حيث لا يوجد
# رمز EXE محلي مشترك بين أجهزة المدير والمهندس والمنسق.
DESKTOP_UI_COOKIE = "erea_desktop_ui"
DESKTOP_UI_PARAM = "__erea_exe"
DESKTOP_UI_VALUE = "1"
# ترويسة اختيارية يضعها عرضٌ يعرف نوع مستنده بدقة (مثل التقرير المساحي
# بغرض الاستشارة مقابل البناء، واسمهما متطابقان في اسم الملف). قيمتها رمز
# ASCII قصير حصراً، لأن Django يرمّز الترويسات العربية (RFC 2047) فتظهر
# مشوّهة؛ والعارض يترجم الرمز إلى التسمية العربية أدناه.
REPORT_KIND_HEADER = "X-EREA-Report-Kind"
REPORT_KIND_LABELS = {
    "survey-consultation": "تقرير مساحي بغرض الاستشارة",
    "survey-building": "تقرير مساحي بغرض البناء",
    "exit-assignment": "تكليف خروج",
    "completion-request": "طلب استكمال",
    "rejection": "رفض طلب",
}
PDF_CACHE_PATH = "/desktop/pdf/"
PDF_CACHE_TTL_SECONDS = 60 * 60
PDF_CACHE_LIMIT = 20

# pywebview يفتح روابط target="_blank" في النافذة نفسها على Windows.
# لذلك لا نحتاج إلى نافذة جديدة أو إلى إغلاق البرنامج عند الرجوع.
_pdf_cache = OrderedDict()
_pdf_cache_lock = threading.Lock()


def _desktop_enabled(request):
    """هل الطلب قادم من نافذة EXE وتجب إضافة شريط الرجوع إليه؟

    مساران مقبولان:
    1. الوضع المحلي المجمد: كوكيز رمز EXE الحالي (كما كان سابقاً).
    2. علامة EXE الصريحة: وسيط ``__erea_exe=1`` في أول رابط يفتحه المشغّل،
       أو كوكيز ``erea_desktop_ui`` التي يضعها الوسيط بعد ذلك. هذا المسار
       يعمل في وضع الشبكة (خادم المدير وأجهزة المهندس والمنسق) حيث لا
       يصح رمز EXE المحلي لجهاز آخر، ولا يُعدّ مصادقة بحد ذاته: طلبات
       الشبكة ما تزال تمر بتسجيل دخول Django وتقييد المديرية، وملف PDF
       المؤقت يبقى مربوطاً بجلسة صاحبه الأصلي.
    """

    mode = getattr(settings, "EREA_DEPLOYMENT_MODE", "local")
    if getattr(settings, "IS_FROZEN", False) and mode == "local":
        expected_token = getattr(settings, "DESKTOP_ACCESS_TOKEN", "")
        supplied_token = request.COOKIES.get(DESKTOP_SESSION_COOKIE, "")

        if (
            expected_token
            and supplied_token
            and secrets.compare_digest(supplied_token, expected_token)
        ):
            return True

    if request.COOKIES.get(DESKTOP_UI_COOKIE, "") == DESKTOP_UI_VALUE:
        return True

    return request.GET.get(DESKTOP_UI_PARAM, "") == DESKTOP_UI_VALUE


def _is_pdf_cache_request(request):
    return request.path_info.startswith(PDF_CACHE_PATH)


def _is_pdf_response(response):
    if response.status_code != 200:
        return False

    content_type = response.headers.get("Content-Type", "")
    return content_type.split(";", 1)[0].strip().lower() == "application/pdf"


def _is_attachment_pdf(response):
    """هل طلب PDF صريح كتنزيل؟ نترك تنزيلاتها كما كانت."""

    disposition = response.headers.get("Content-Disposition", "")
    return disposition.strip().lower().startswith("attachment")


def _response_bytes(response):
    """قراءة جواب PDF مرة واحدة دون تفريغ أي استجابة streamed أخرى."""

    if not response.streaming:
        return response.content

    try:
        return b"".join(response.streaming_content)
    finally:
        response.close()


def _copy_cookies(source, destination):
    """الحفاظ على كوكيز الجلسة التي قد يضيفها عرض التقرير الأصلي."""

    for key, morsel in source.cookies.items():
        destination.cookies[key] = morsel.value
        for attribute in (
            "expires",
            "path",
            "domain",
            "max-age",
            "secure",
            "httponly",
            "samesite",
        ):
            value = morsel.get(attribute)
            if value:
                destination.cookies[key][attribute] = value


def _without_desktop_token(path):
    """إزالة رمز الدخول وعلامة EXE من الوجهة قبل وضعها في رابط أو كوكيز."""

    parsed = urlsplit(path)
    if not parsed.query:
        return path

    query = [
        (key, value)
        for key, value in parse_qsl(
            parsed.query,
            keep_blank_values=True,
        )
        if key not in ("_desktop_token", DESKTOP_UI_PARAM)
    ]
    clean_path = parsed.path or "/"
    if query:
        clean_path += "?" + urlencode(query)

    return clean_path


def _safe_local_path(path):
    if not path.startswith("/") or path.startswith("//"):
        return None
    # متصفحات معينة تفسّر Backslash كشرطة مائلة في عنوان خارجي.
    if "\\" in path or path.startswith(PDF_CACHE_PATH):
        return None
    return path


def _local_return_path(request, value):
    """قبول مسار محلي فقط؛ لا نسمح بزر الرجوع بفتح موقع خارجي."""

    if not value:
        return None

    try:
        if value.startswith("/"):
            return _safe_local_path(_without_desktop_token(value))

        parsed = urlsplit(value)
        request_host = request.get_host()
    except (TypeError, ValueError, DisallowedHost):
        return None

    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None

    if parsed.netloc.lower() != request_host.lower():
        return None

    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query

    return _safe_local_path(_without_desktop_token(path))


def _report_return_url(request):
    """استعادة الصفحة التي فتحت التقرير، مع fallback آمن عند غيابها."""

    referer = request.META.get("HTTP_REFERER", "")
    return_path = _local_return_path(request, referer)

    if return_path is None:
        return_path = _local_return_path(
            request,
            request.COOKIES.get(RETURN_URL_COOKIE, ""),
        )

    return return_path or "/"


def _remember_return_url(request, response):
    """تذكير آخر صفحة HTML حقيقية، وليس طلب AJAX داخلي."""

    if request.method != "GET" or response.status_code != 200:
        return

    if _is_pdf_cache_request(request) or _is_pdf_response(response):
        return

    content_type = response.headers.get("Content-Type", "")
    if not content_type.lower().startswith("text/html"):
        return

    # بعض الصفحات تُحمّل قوائم التقارير عبر fetch أو iframe ثم تضعها
    # في الصفحة الرئيسية. لا نريد أن تصبح عنوان هذه القطعة وجهة الرجوع.
    if request.META.get("HTTP_X_REQUESTED_WITH") == "XMLHttpRequest":
        return

    fetch_destination = request.META.get("HTTP_SEC_FETCH_DEST", "")
    if fetch_destination and fetch_destination != "document":
        return

    response.set_cookie(
        key=RETURN_URL_COOKIE,
        value=_without_desktop_token(request.get_full_path()),
        max_age=24 * 60 * 60,
        httponly=True,
        secure=False,
        samesite="Strict",
        path="/",
    )


def _report_owner(request):
    """ربط التقرير بجلسة أو مستخدم صاحب الطلب الأصلي."""

    session = getattr(request, "session", None)
    session_key = getattr(session, "session_key", None)
    if session_key:
        return "session:" + session_key

    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return "user:" + str(user.pk)

    return "anonymous"


def _cache_pdf(pdf_data, owner, filename=""):
    """حفظ بيانات التقرير واسم ملفه مؤقتاً وإرجاع رمز رابط عرضه."""

    now = time.monotonic()

    with _pdf_cache_lock:
        expired = [
            token
            for token, entry in _pdf_cache.items()
            if entry[1] <= now
        ]
        for token in expired:
            _pdf_cache.pop(token, None)

        token = secrets.token_urlsafe(24)
        while token in _pdf_cache:
            token = secrets.token_urlsafe(24)

        _pdf_cache[token] = (
            pdf_data,
            now + PDF_CACHE_TTL_SECONDS,
            owner,
            filename,
        )

        # النافذة تعرض تقريراً واحداً في كل مرة عادةً. الحد يمنع تراكم
        # ذاكرة التقارير القديمة خلال جلسة عمل طويلة.
        while len(_pdf_cache) > PDF_CACHE_LIMIT:
            _pdf_cache.popitem(last=False)

    return token


def _report_kind(request, pdf_response, filename):
    """نوع المستند كما يظهر في شريط EXE.

    الأسبقية لترويسة ``X-EREA-Report-Kind`` التي يضعها العرض عندما يعرف
    نوعه بدقة (التقرير المساحي بغرض الاستشارة/البناء مثلاً). وإلا يُستنتج
    من اسم الملف ومسار الطلب، بأسماء الملفات الفعلية التي تنتجها العروض:
    ``طلب_استكمال_الوثيقة_الناقصة`` و``طلب_رفض_رفع_مساحي`` و
    ``إصدار_استمارة`` و``طلب_تسليم`` و``طلب_رفع_مساحي_استشارة``.
    """

    header_kind = pdf_response.headers.get(REPORT_KIND_HEADER, "")
    header_kind = "".join(
        char for char in str(header_kind) if ord(char) >= 32
    ).strip()[:80]
    if header_kind in REPORT_KIND_LABELS:
        return REPORT_KIND_LABELS[header_kind]
    if header_kind and "=" not in header_kind:
        # تسمية عربية مباشرة إن وصلت سليمة من مصدر آخر (لا ترميز RFC 2047).
        return header_kind

    # تجاهل الفواصل بين الكلمات لتطابق ``تقرير مساحي`` و``تقرير_مساحي``.
    compact = "".join(
        (filename or "").split() + [request.path_info or ""]
    ).replace("_", "").replace("-", "").lower()

    # الترتيب مهم: «استكمال» قبل «استشارة»، و«رفض» قبل بقية الأنواع.
    if "استكمال" in compact or "astkmal" in compact:
        return "طلب استكمال"
    if "رفض" in compact or "rafth" in compact:
        return "رفض طلب"
    if (
        "استمارة"
        in compact
        or "تكليفخروج" in compact
        or "تصريحخروج" in compact
        or "astmart" in compact
    ):
        return "تكليف خروج"
    if "استشارة" in compact or "astsh" in compact:
        return "تقرير مساحي بغرض الاستشارة"
    if "بناء" in compact or "ترخيص" in compact:
        return "تقرير مساحي بغرض البناء"
    if "تسليم" in compact:
        return "طلب تسليم"
    return "تقرير مساحي"


def _set_desktop_ui_cookie(request, response):
    """حفظ علامة EXE كوكيز جلسة عندما يصل وسيطها في رابط البداية."""

    if request.GET.get(DESKTOP_UI_PARAM, "") != DESKTOP_UI_VALUE:
        return

    response.set_cookie(
        key=DESKTOP_UI_COOKIE,
        value=DESKTOP_UI_VALUE,
        max_age=None,
        httponly=True,
        secure=False,
        samesite="Strict",
        path="/",
    )


def _viewer_response(request, pdf_response):
    pdf_data = _response_bytes(pdf_response)
    filename = pdf_filename_from_content_disposition(
        pdf_response.headers.get("Content-Disposition", "")
    )
    token = _cache_pdf(pdf_data, _report_owner(request), filename)

    html = render_to_string(
        "masha/desktop_report_viewer.html",
        {
            "pdf_url": PDF_CACHE_PATH + token + "/",
            "pdf_filename": filename or "document.pdf",
            "report_kind": _report_kind(request, pdf_response, filename),
            "return_url": _report_return_url(request),
        },
        request=request,
    )

    response = HttpResponse(
        html,
        content_type="text/html; charset=utf-8",
    )
    response["Cache-Control"] = "no-store"
    response.xframe_options_exempt = True
    _copy_cookies(pdf_response, response)

    return response


class DesktopReportMiddleware:
    """تحويل استجابات PDF فقط عندما يكون الطلب من EXE."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not _desktop_enabled(request):
            return self.get_response(request)

        response = self.get_response(request)

        # رابط PDF المؤقت يجب أن يبقى ملف PDF حقيقياً داخل iframe.
        # نحتفظ باسم الملف وترويسة filename*، ونسمح بطلب الحفظ الصريح.
        if _is_pdf_cache_request(request):
            _set_desktop_ui_cookie(request, response)
            if _is_pdf_response(response):
                content_disposition = response.headers.get(
                    "Content-Disposition", ""
                )
                is_download = request.GET.get("download") == "1"
                if not content_disposition:
                    response["Content-Disposition"] = "inline"
                elif (
                    content_disposition.lower().startswith("attachment")
                    and not is_download
                ):
                    response["Content-Disposition"] = (
                        "inline" + content_disposition[len("attachment"):]
                    )
                response.headers.pop("X-Frame-Options", None)
                response.xframe_options_exempt = True
            return response

        if (
            request.method == "GET"
            and _is_pdf_response(response)
            and not _is_attachment_pdf(response)
        ):
            viewer = _viewer_response(request, response)
            _set_desktop_ui_cookie(request, viewer)
            return viewer

        _set_desktop_ui_cookie(request, response)
        _remember_return_url(request, response)
        return response


def desktop_pdf_file(request, token):
    """تقديم بيانات PDF المؤقتة لصفحة العرض داخل EXE فقط."""

    if not _desktop_enabled(request):
        raise Http404

    now = time.monotonic()
    request_owner = _report_owner(request)

    with _pdf_cache_lock:
        entry = _pdf_cache.get(token)
        if entry is None or entry[1] <= now:
            _pdf_cache.pop(token, None)
            raise Http404

        pdf_data, _, owner = entry[:3]
        filename = entry[3] if len(entry) > 3 else ""
        if owner != request_owner:
            raise Http404

        _pdf_cache.move_to_end(token)

    response = HttpResponse(
        pdf_data,
        content_type="application/pdf",
    )
    disposition = (
        "attachment"
        if request.GET.get("download") == "1"
        else "inline"
    )
    response["Content-Disposition"] = pdf_content_disposition(
        filename or "document.pdf",
        disposition=disposition,
    )
    response["Cache-Control"] = "private, no-cache"
    response.xframe_options_exempt = True

    return response
