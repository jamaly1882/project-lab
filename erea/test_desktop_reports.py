# -*- coding: utf-8 -*-

import re
from types import SimpleNamespace

from django.http import Http404, HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings

from masha.pdf_utils import (
    pdf_content_disposition,
    pdf_filename_from_content_disposition,
)

from .desktop_reports import (
    DESKTOP_SESSION_COOKIE,
    DESKTOP_UI_COOKIE,
    RETURN_URL_COOKIE,
    DesktopReportMiddleware,
    _pdf_cache,
    _pdf_cache_lock,
    desktop_pdf_file,
)


@override_settings(
    IS_FROZEN=True,
    DESKTOP_ACCESS_TOKEN="desktop-secret",
    ALLOWED_HOSTS=["127.0.0.1"],
)
class DesktopReportMiddlewareTests(SimpleTestCase):

    def setUp(self):
        self.factory = RequestFactory()
        with _pdf_cache_lock:
            _pdf_cache.clear()

    def tearDown(self):
        with _pdf_cache_lock:
            _pdf_cache.clear()

    def _request(self, path="/masha/outpu_report_masah_nah_to_moatn/1", **headers):
        request = self.factory.get(
            path,
            HTTP_HOST="127.0.0.1:8000",
            **headers,
        )
        request.COOKIES[DESKTOP_SESSION_COOKIE] = "desktop-secret"
        return request

    def _pdf_response(
        self,
        disposition="inline",
        filename="أحمد_تقرير_1.pdf",
    ):
        response = HttpResponse(
            b"%PDF-1.4 desktop report",
            content_type="application/pdf",
        )
        response["Content-Disposition"] = pdf_content_disposition(
            filename,
            disposition=disposition,
        )
        return response

    def test_pdf_viewer_has_back_link_and_serves_original_pdf(self):
        request = self._request(
            HTTP_REFERER="http://127.0.0.1:8000/masha/print_report/"
        )
        original = self._pdf_response()
        original.set_cookie("report-session", "kept")

        viewer = DesktopReportMiddleware(lambda _: original)(request)
        body = viewer.content.decode("utf-8")

        self.assertEqual(viewer.status_code, 200)
        self.assertIn("رجوع", body)
        self.assertIn("حفظ PDF", body)
        self.assertIn('download="أحمد_تقرير_1.pdf"', body)
        self.assertIn('href="/masha/print_report/"', body)
        self.assertEqual(viewer.cookies["report-session"].value, "kept")

        match = re.search(rb'src="([^"]+)"', viewer.content)
        self.assertIsNotNone(match)
        pdf_path = match.group(1).decode("ascii")
        token = pdf_path.rstrip("/").rsplit("/", 1)[-1]

        pdf_request = self._request(pdf_path)
        pdf = desktop_pdf_file(pdf_request, token)
        self.assertEqual(pdf.content, original.content)
        self.assertEqual(pdf.headers["Content-Type"], "application/pdf")
        self.assertTrue(
            pdf.headers["Content-Disposition"].startswith("inline")
        )
        self.assertEqual(
            pdf_filename_from_content_disposition(
                pdf.headers["Content-Disposition"]
            ),
            "أحمد_تقرير_1.pdf",
        )
        self.assertTrue(pdf.xframe_options_exempt)

    def test_explicit_save_keeps_person_filename(self):
        request = self._request()
        filename = "سارة_طلب_42.pdf"
        original = self._pdf_response(filename=filename)
        viewer = DesktopReportMiddleware(lambda _: original)(request)
        pdf_path = re.search(rb'src="([^"]+)"', viewer.content).group(1).decode()
        token = pdf_path.rstrip("/").rsplit("/", 1)[-1]

        download_request = self._request(pdf_path + "?download=1")
        response = DesktopReportMiddleware(
            lambda _: desktop_pdf_file(download_request, token)
        )(download_request)

        self.assertTrue(
            response.headers["Content-Disposition"].startswith("attachment")
        )
        self.assertEqual(
            pdf_filename_from_content_disposition(
                response.headers["Content-Disposition"]
            ),
            filename,
        )

    def test_remembered_source_is_used_when_referer_is_missing(self):
        request = self._request()
        request.COOKIES[RETURN_URL_COOKIE] = "/masha/show_manager_masah_nah/"

        viewer = DesktopReportMiddleware(lambda _: self._pdf_response())(request)

        self.assertIn(
            'href="/masha/show_manager_masah_nah/"',
            viewer.content.decode("utf-8"),
        )

    def test_external_referer_cannot_be_used_as_return_url(self):
        request = self._request(
            HTTP_REFERER="https://example.com/not-the-program"
        )

        viewer = DesktopReportMiddleware(lambda _: self._pdf_response())(request)

        self.assertIn('href="/"', viewer.content.decode("utf-8"))
        self.assertNotIn("example.com", viewer.content.decode("utf-8"))

    def test_cached_pdf_is_limited_to_its_original_session(self):
        request = self._request()
        request.session = SimpleNamespace(session_key="first-session")
        viewer = DesktopReportMiddleware(lambda _: self._pdf_response())(request)
        pdf_path = re.search(rb'src="([^"]+)"', viewer.content).group(1).decode()
        token = pdf_path.rstrip("/").rsplit("/", 1)[-1]

        other_request = self._request(pdf_path)
        other_request.session = SimpleNamespace(session_key="other-session")

        with self.assertRaises(Http404):
            desktop_pdf_file(other_request, token)

    def test_attachment_pdf_keeps_download_behavior(self):
        request = self._request()
        original = self._pdf_response(disposition="attachment")

        response = DesktopReportMiddleware(lambda _: original)(request)

        self.assertIs(response, original)
        self.assertTrue(
            response.headers["Content-Disposition"].startswith("attachment")
        )

    @override_settings(IS_FROZEN=False)
    def test_browser_pdf_response_is_not_changed(self):
        request = self._request()
        original = self._pdf_response()

        response = DesktopReportMiddleware(lambda _: original)(request)

        self.assertIs(response, original)

    def test_ajax_fragment_does_not_replace_saved_source(self):
        request = self._request(
            "/masha/show_report_nah_by_manager_rafth",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        response = HttpResponse("<table></table>", content_type="text/html")

        DesktopReportMiddleware(lambda _: response)(request)

        self.assertNotIn(RETURN_URL_COOKIE, response.cookies)

    # ================================================================
    # شريط EXE في وضع الشبكة وبأنواع المستندات الخمسة
    # ================================================================

    def _viewer_body(self, request, original):
        viewer = DesktopReportMiddleware(lambda _: original)(request)
        return viewer, viewer.content.decode("utf-8")

    @override_settings(EREA_DEPLOYMENT_MODE="server")
    def test_network_exe_marker_cookie_enables_viewer_bar(self):
        """جهازا المهندس/المنسق: لا رمز EXE محلياً، لكن علامة EXE تكفي للشريط."""
        request = self._request("/masha/asder_astmart_location/7")
        del request.COOKIES[DESKTOP_SESSION_COOKIE]
        request.COOKIES[DESKTOP_UI_COOKIE] = "1"

        viewer, body = self._viewer_body(
            request,
            self._pdf_response(filename="أحمد_إصدار_استمارة_7.pdf"),
        )

        self.assertIn("تكليف خروج", body)
        self.assertIn("رجوع للقائمة السابقة", body)
        self.assertIn('id="report-print"', body)
        self.assertIn("طباعة", body)
        self.assertTrue(viewer.status_code == 200)

    @override_settings(EREA_DEPLOYMENT_MODE="client")
    def test_network_without_exe_marker_keeps_raw_pdf(self):
        """بدون علامة EXE يبقى سلوك المتصفح العادي في وضع الشبكة كما هو."""
        request = self._request("/masha/asder_astmart_location/7")
        del request.COOKIES[DESKTOP_SESSION_COOKIE]
        original = self._pdf_response(filename="أحمد_إصدار_استمارة_7.pdf")

        response = DesktopReportMiddleware(lambda _: original)(request)

        self.assertIs(response, original)

    def test_exe_start_param_enables_viewer_and_sets_cookie(self):
        request = self._request(
            "/masha/print_report/?__erea_exe=1",
            HTTP_REFERER="http://127.0.0.1:8000/masha/print_report/",
        )
        del request.COOKIES[DESKTOP_SESSION_COOKIE]

        viewer, body = self._viewer_body(request, self._pdf_response())

        self.assertIn("رجوع للقائمة السابقة", body)
        self.assertEqual(viewer.cookies[DESKTOP_UI_COOKIE].value, "1")

    def test_exe_param_is_stripped_from_return_url(self):
        request = self._request(
            HTTP_REFERER=(
                "http://127.0.0.1:8000/masha/print_report/?__erea_exe=1"
            )
        )

        _, body = self._viewer_body(request, self._pdf_response())

        self.assertIn('href="/masha/print_report/"', body)
        self.assertNotIn("__erea_exe=1\"", body.split("report-back")[1].split(">")[0])

    def test_report_kind_is_inferred_for_each_printable_document(self):
        cases = [
            (
                "/masha/outpu_report_masah_nah_to_moatn/1",
                "أحمد_تقرير مساحي_1.pdf",
                "تقرير مساحي",
            ),
            (
                "/masha/asder_astmart_location/2",
                "أحمد_إصدار_استمارة_2.pdf",
                "تكليف خروج",
            ),
            (
                "/masha/talb_astkmal_by_manger/3",
                "أحمد_طلب_استكمال_الوثيقة_الناقصة_3.pdf",
                "طلب استكمال",
            ),
            (
                "/masha/rafth_astmarh_nah/4",
                "أحمد_طلب_رفض_رفع_مساحي_4.pdf",
                "رفض طلب",
            ),
            (
                "/masha/tslam_astsh",
                "أحمد_طلب_رفع_مساحي_استشارة_5.pdf",
                "تقرير مساحي بغرض الاستشارة",
            ),
            (
                "/masha/tslam",
                "أحمد_طلب_رفع_مساحي_للغرض_البناء_6.pdf",
                "تقرير مساحي بغرض البناء",
            ),
        ]
        for path, filename, expected_kind in cases:
            with self.subTest(path=path):
                request = self._request(path)
                _, body = self._viewer_body(
                    request, self._pdf_response(filename=filename)
                )
                self.assertIn("<h1>" + expected_kind + "</h1>", body)

    def test_report_kind_header_overrides_filename_inference(self):
        """التقرير المساحي له اسم ملف واحد للاستشارة والبناء؛ الترويسة تحسم."""
        request = self._request("/masha/outpu_report_masah_nah_to_moatn/9")
        original = self._pdf_response(filename="أحمد_تقرير مساحي_9.pdf")
        # رمز ASCII حصراً: الترويسة العربية يرمّزها Django (RFC 2047).
        original["X-EREA-Report-Kind"] = "survey-consultation"

        _, body = self._viewer_body(request, original)

        self.assertIn("<h1>تقرير مساحي بغرض الاستشارة</h1>", body)
