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
