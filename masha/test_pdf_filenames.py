# -*- coding: utf-8 -*-
"""اختبارات أسماء ملفات تقارير PDF وصاحب الطلب."""

import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.test import RequestFactory, SimpleTestCase

from .pdf_utils import (
    pdf_content_disposition,
    pdf_filename_from_content_disposition,
    report_pdf_filename,
)


class PdfFilenameTests(SimpleTestCase):
    def test_report_filename_uses_owner_type_and_request_number(self):
        self.assertEqual(
            report_pdf_filename("أحمد علي", "تقرير مساحي", 42),
            "أحمد علي_تقرير مساحي_42.pdf",
        )

    def test_pdf_extension_is_not_added_to_person_name(self):
        self.assertEqual(
            report_pdf_filename("أحمد.pdf", "طلب تسليم", 7),
            "أحمد_طلب تسليم_7.pdf",
        )

    def test_utf8_disposition_round_trip_is_ascii_safe(self):
        filename = "ليلى_طلب_تسليم_8.pdf"
        header = pdf_content_disposition(filename, disposition="attachment")

        header.encode("ascii")
        self.assertTrue(header.startswith("attachment;"))
        self.assertEqual(
            pdf_filename_from_content_disposition(header),
            filename,
        )

    def test_generate_pdf_response_uses_person_filename(self):
        from . import views

        filename = "أحمد_تقرير_42.pdf"
        with tempfile.TemporaryDirectory() as directory:
            def write_pdf(_html, path):
                Path(path).write_bytes(b"%PDF-1.4 test")

            with mock.patch.object(
                views,
                "get_downloads_dir",
                return_value=directory,
            ), mock.patch.object(
                views,
                "create_pdf_from_html",
                side_effect=write_pdf,
            ):
                response = views.generate_pdf_response(
                    "<html></html>",
                    filename,
                )

            self.assertEqual(response.status_code, 200)
            self.assertTrue((Path(directory) / filename).is_file())
            self.assertEqual(
                pdf_filename_from_content_disposition(
                    response.headers["Content-Disposition"]
                ),
                filename,
            )

    def test_legacy_form_pdf_no_longer_uses_report_pdf(self):
        from . import views

        form = SimpleNamespace(id=7, name="ليلى")
        template = mock.Mock()
        template.render.return_value = "<html></html>"

        with mock.patch.object(
            views.Form.objects,
            "first",
            return_value=form,
        ), mock.patch.object(
            views,
            "get_template",
            return_value=template,
        ), mock.patch.object(
            views.pdfkit,
            "configuration",
        ), mock.patch.object(
            views.pdfkit,
            "from_string",
            return_value=b"%PDF-1.4 test",
        ):
            response = views.add_form_new_talb(
                RequestFactory().get("/masha/add_form_new_talb")
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            pdf_filename_from_content_disposition(
                response.headers["Content-Disposition"]
            ),
            "ليلى_استمارة_7.pdf",
        )
        self.assertNotIn("report.pdf", response.headers["Content-Disposition"])
