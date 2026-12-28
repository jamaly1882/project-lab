"""اختبار انتقال المعاملة بين المنسق ورئيس القسم والمهندس."""

import re
import tempfile
from html import unescape
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile
from .models import (
    Form,
    Mahther_line,
    Mahfth,
    Shift_form_hadod,
    Unit,
)


class CoordinatorManagerEngineerWorkflowTests(TestCase):
    def setUp(self):
        self.own_mahfth = Mahfth.objects.create(name="مديرية الشبكة")
        self.other_mahfth = Mahfth.objects.create(name="مديرية أخرى")
        self.coordinator = self._user(
            "coordinator-network", "منسق قسم مساحة", self.own_mahfth
        )
        self.manager = self._user(
            "manager-network", "رئيس قسم مساحة", self.own_mahfth
        )
        self.engineer = self._user(
            "engineer-network", "مهندس مساحة", self.own_mahfth
        )

    @staticmethod
    def _user(username, role, mahfth):
        user = User.objects.create_user(username, password="pass12345")
        profile, _created = Profile.objects.get_or_create(user=user)
        profile.role = role
        profile.mahfth = mahfth
        profile.save()
        return user

    @staticmethod
    def _form(name, mahfth, purpose="استشارة"):
        return Form.objects.create(
            name=name,
            name_wk=name,
            mahfth=mahfth,
            hidden_ansh_hdm=purpose,
            saft_sahb_talab="صاحب الطلب",
            streat_name="الحي",
            content="",
            resone_refth="",
            typ_aqur="",
            service_bana="",
        )

    @staticmethod
    def _table_cell_texts(html, tag):
        cells = re.findall(
            fr"<{tag}(?:\s[^>]*)?>(.*?)</{tag}>", html, flags=re.DOTALL
        )
        return [
            " ".join(unescape(re.sub(r"<[^>]+>", "", cell)).split())
            for cell in cells
        ]

    def _create_through_coordinator(
        self, purpose="استشارة", endpoint="masha:form_add_masah_nah", extra=None
    ):
        self.client.force_login(self.coordinator)
        data = {
            "hid_mah": str(self.own_mahfth.pk),
            "name_aml": "طلب شبكة " + purpose,
            "hid_type_form_rakash": "صاحب الطلب",
            "hid_type_aqure": "",
            "streat_name": "الحي",
            "content": "",
            "resone_refth": "",
            "f2": "مقدم الطلب",
            "f4": "000",
            "f6": "000",
            "hid_ansh_hdm": purpose,
            "service_bana": "",
        }
        if extra:
            data.update(extra)
        response = self.client.post(reverse(endpoint), data)
        self.assertEqual(response.status_code, 200, response.content)
        return Form.objects.get(name="طلب شبكة " + purpose)

    def _approve(self, form, engineer_name="مهندس الشبكة"):
        self.client.force_login(self.manager)
        return self.client.post(
            reverse("masha:add_unit_nah_eng_masha"),
            {
                "number": str(form.pk),
                "ex": "منجزة",
                "rasone_rafth_maml": "",
                "show_astkmal_id": "",
                "eng_name": engineer_name,
            },
        )

    def _issue_permit(self, form, endpoint, pdf_status=200):
        self.client.force_login(self.manager)
        with (
            patch("masha.views.get_report_image_path", return_value=""),
            patch("masha.views.image_to_base64", return_value=""),
            patch(
                "masha.views.generate_pdf_response",
                return_value=HttpResponse(
                    b"pdf", status=pdf_status, content_type="application/pdf"
                ),
            ),
        ):
            return self.client.get(reverse(endpoint, args=[form.pk]))

    def _assert_pdf_visibility(self, purpose, pdf_status):
        if purpose == "استشارة":
            dashboard_name = "masha:interface_nah_astshr"
            json_name = "masha:interface_nah_astshr_json_astsherh"
            list_name = "masha:show_tsrah_exit_eng_by_manger_astsherh"
            search_name = "masha:live_search_tsrah_exit"
            print_list_name = "masha:print_talbt_nah"
            endpoint = "masha:asder_astmart_location_report"
        else:
            dashboard_name = "masha:enter_data_report_masahi_screen"
            json_name = "masha:interface_nah_astshr_json"
            list_name = "masha:show_tsrah_exit_eng_by_manger"
            search_name = "masha:live_search_tsrah_bana_report"
            print_list_name = "masha:print_talbt_nah_bana"
            endpoint = "masha:asder_astmart_location"

        form = self._form(
            "طلب visibility " + purpose + " " + str(pdf_status),
            self.own_mahfth,
            purpose=purpose,
        )
        self.assertEqual(self._approve(form).status_code, 200)

        self.client.force_login(self.coordinator)
        before_dashboard = self.client.get(reverse(dashboard_name))
        before_count = before_dashboard.context["num_unread_3"]
        if purpose == "استشارة":
            before_print_count = before_dashboard.context["num_print_requests"]
            self.assertEqual(before_print_count, before_count)
        before_list = self.client.get(reverse(list_name))
        self.assertIn(form, before_list.context["form"])

        self.client.force_login(self.manager)
        before_head = self.client.get(
            reverse("masha:show_manager_masah_nah")
        )
        before_head_count = before_head.context["num_unread_3"]
        before_head_list = self.client.get(
            reverse("masha:show_tsrah_exit_eng_by_manger_by_manger")
        )
        self.assertIn(form, before_head_list.context["form"])

        response = self._issue_permit(form, endpoint, pdf_status=pdf_status)
        self.assertEqual(response.status_code, pdf_status, response.content)
        form.refresh_from_db()
        issued = pdf_status == 200
        self.assertEqual(form.exit_permit_issued, issued)
        self.assertTrue(form.exit_eng)

        should_remain = not issued
        expected_count = before_count if should_remain else before_count - 1
        expected_head_count = (
            before_head_count if should_remain else before_head_count - 1
        )

        self.client.force_login(self.coordinator)
        dashboard = self.client.get(reverse(dashboard_name))
        self.assertEqual(dashboard.context["num_unread_3"], expected_count)
        notification = self.client.get(reverse(json_name))
        self.assertEqual(notification.json()["num_unread_3"], expected_count)
        if purpose == "استشارة":
            self.assertEqual(
                dashboard.context["num_print_requests"], before_print_count
            )
            self.assertEqual(
                notification.json()["num_print_requests"], before_print_count
            )
        accepted = self.client.get(reverse(list_name))
        if should_remain:
            self.assertIn(form, accepted.context["form"])
        else:
            self.assertNotIn(form, accepted.context["form"])

        if purpose == "اصدار تقرير مساحي بغرض الترخيص":
            legacy_dashboard = self.client.get(
                reverse("masha:enter_face_enter_nah")
            )
            self.assertEqual(
                legacy_dashboard.context["num_unread_3"], expected_count
            )

        # البحث وقائمة الطباعة/Aرشيف لا يتغيران بعد الإخفاء من القائمة.
        search = self.client.get(reverse(search_name), {"q": form.name})
        self.assertEqual(search.status_code, 200, search.content)
        self.assertIn(
            form.pk,
            [item["id"] for item in search.json()["results"]],
        )
        print_list = self.client.get(reverse(print_list_name))
        self.assertIn(form, print_list.context["form"])

        self.client.force_login(self.manager)
        head_dashboard = self.client.get(
            reverse("masha:show_manager_masah_nah")
        )
        self.assertEqual(
            head_dashboard.context["num_unread_3"], expected_head_count
        )
        head_notification = self.client.get(
            reverse("masha:show_manager_masah_nah_json")
        )
        self.assertEqual(
            head_notification.json()["num_unread_3"], expected_head_count
        )
        head_accepted = self.client.get(
            reverse("masha:show_tsrah_exit_eng_by_manger_by_manger")
        )
        if should_remain:
            self.assertIn(form, head_accepted.context["form"])
        else:
            self.assertNotIn(form, head_accepted.context["form"])

        head_search = self.client.get(
            reverse("masha:live_search_ajax_tsrah_exit_tsrah_karoj"),
            {"q": form.name},
        )
        self.assertIn(
            form.pk,
            [item["id"] for item in head_search.json()["results"]],
        )
        archive_date = form.sent_att.date().isoformat()
        archive = self.client.get(
            reverse("masha:serch_in_screen_prisdent_masah_talbt_to_data_base"),
            {"zz": archive_date, "q": archive_date},
        )
        self.assertEqual(archive.status_code, 200, archive.content)
        self.assertIn(form, archive.context["form"])

        self.client.force_login(self.engineer)
        engineer_page = self.client.get(
            reverse("masha:show_tlabt_nah_rakis")
        )
        self.assertIn(form, engineer_page.context["form"])

    def test_successful_pdf_hides_permit_from_pending_queues_only(self):
        for purpose in (
            "استشارة",
            "اصدار تقرير مساحي بغرض الترخيص",
        ):
            with self.subTest(purpose=purpose):
                self._assert_pdf_visibility(purpose, 200)

    def test_failed_pdf_keeps_permit_in_pending_queues(self):
        for purpose in (
            "استشارة",
            "اصدار تقرير مساحي بغرض الترخيص",
        ):
            with self.subTest(purpose=purpose):
                self._assert_pdf_visibility(purpose, 500)

    def test_both_purposes_move_from_coordinator_to_manager_to_engineer(self):
        for purpose in (
            "استشارة",
            "اصدار تقرير مساحي بغرض الترخيص",
        ):
            with self.subTest(purpose=purpose):
                form = self._create_through_coordinator(purpose)
                self.assertFalse(form.show_tasrah_karoj)
                self.assertFalse(form.exit_eng)

                self.client.force_login(self.manager)
                manager_page = self.client.get(
                    reverse("masha:agree_tsrah_xx")
                )
                self.assertEqual(manager_page.status_code, 200)
                self.assertContains(manager_page, form.name)
                self.assertContains(
                    manager_page,
                    reverse(
                        "masha:add_motan_service_jamhore_to_fane",
                        args=[form.pk],
                    ),
                )

                response = self._approve(form)
                self.assertEqual(response.status_code, 200, response.content)
                form.refresh_from_db()
                self.assertTrue(form.show_tasrah_karoj)
                self.assertTrue(form.exit_eng)

                self.client.force_login(self.engineer)
                engineer_page = self.client.get(
                    reverse("masha:show_tlabt_nah_rakis")
                )
                self.assertEqual(engineer_page.status_code, 200)
                self.assertIn(form, engineer_page.context["form"])
                self.assertContains(engineer_page, form.name)

    def test_engineer_new_requests_table_reverses_columns_for_rtl(self):
        form = self._form("طلب ترتيب الأعمدة", self.own_mahfth)
        form.show_tasrah_karoj = True
        form.exit_eng = True
        form.ajaml = "2026-12-28"
        form.save(
            update_fields=["show_tasrah_karoj", "exit_eng", "ajaml"]
        )
        self.client.force_login(self.engineer)

        response = self.client.get(reverse("masha:show_tlabt_nah_rakis"))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertEqual(
            self._table_cell_texts(html, "th"),
            [
                "رقم الطلب",
                "تاريخ الطلب",
                "نوع الطلب",
                "المديرية",
                "وحدة الجوار",
                "اسم مقدم الطلب",
                "اسم المالك",
                "اسم الحي",
                "استكمال بيانات التقرير المساحي",
            ],
        )
        self.assertEqual(
            self._table_cell_texts(html, "td"),
            [
                str(form.pk),
                "2026-12-28",
                "استشارة",
                self.own_mahfth.name,
                "-",
                form.name,
                form.name,
                "الحي",
                "استكمال بيانات التقرير المساحي",
            ],
        )
        self.assertContains(
            response,
            reverse(
                "masha:add_locatios_shift_to_report_masah", args=[form.pk]
            ),
        )

    def _assert_approved_permit_remains_visible(
        self, purpose, dashboard_name, json_name, list_name
    ):
        form = self._create_through_coordinator(purpose)
        self.client.force_login(self.coordinator)
        before_approval = self.client.get(reverse(dashboard_name))
        self.assertEqual(before_approval.context["num_unread_3"], 0)
        before_list = self.client.get(reverse(list_name))
        self.assertNotIn(form, before_list.context["form"])

        response = self._approve(form)
        self.assertEqual(response.status_code, 200, response.content)
        form.refresh_from_db()
        self.assertTrue(form.show_tasrah_karoj)
        self.assertTrue(form.exit_eng)

        self.client.force_login(self.coordinator)
        dashboard = self.client.get(reverse(dashboard_name))
        self.assertEqual(dashboard.context["num_unread_3"], 1)
        self.assertContains(dashboard, 'data-counter="num_unread_3">1</span>')
        notification = self.client.get(reverse(json_name))
        self.assertEqual(notification.json()["num_unread_3"], 1)
        accepted = self.client.get(reverse(list_name))
        self.assertIn(form, accepted.context["form"])
        self.assertContains(accepted, form.name)

        self.client.force_login(self.manager)
        manager_dashboard = self.client.get(
            reverse("masha:show_manager_masah_nah")
        )
        self.assertEqual(manager_dashboard.context["num_unread_3"], 1)
        self.assertContains(
            manager_dashboard, 'data-counter="num_unread_3">1</span>'
        )
        manager_notification = self.client.get(
            reverse("masha:show_manager_masah_nah_json")
        )
        self.assertEqual(manager_notification.json()["num_unread_3"], 1)
        manager_accepted = self.client.get(
            reverse("masha:show_tsrah_exit_eng_by_manger_by_manger")
        )
        self.assertIn(form, manager_accepted.context["form"])
        self.assertContains(manager_accepted, form.name)

        self.client.force_login(self.engineer)
        engineer_dashboard = self.client.get(reverse("masha:show_astmrat"))
        self.assertEqual(engineer_dashboard.context["form"], 1)
        self.assertEqual(engineer_dashboard.context["num_unread_1"], 1)
        self.assertContains(
            engineer_dashboard, 'data-counter="form">1</span>'
        )
        # «طلبات مقبولة» بند واجهوي فقط؛ لا نغيّر قائمة الطلبات أو بياناتها.
        self.assertNotContains(engineer_dashboard, "طلبات مقبولة")
        self.assertNotContains(
            engineer_dashboard,
            '<span class="badge badge-danger notification-badge" '
            'data-counter="num_unread_1">',
        )
        engineer_notification = self.client.get(
            reverse("masha:show_astmrat_json")
        )
        self.assertEqual(engineer_notification.json()["form"], 1)
        self.assertEqual(engineer_notification.json()["num_unread_1"], 1)
        engineer_page = self.client.get(
            reverse("masha:show_tlabt_nah_rakis")
        )
        self.assertIn(form, engineer_page.context["form"])
        return form

    def test_consultation_exit_permit_remains_visible_after_head_approval(self):
        self._assert_approved_permit_remains_visible(
            "استشارة",
            "masha:interface_nah_astshr",
            "masha:interface_nah_astshr_json_astsherh",
            "masha:show_tsrah_exit_eng_by_manger_astsherh",
        )

    def test_building_exit_permit_remains_visible_after_head_approval(self):
        form = self._assert_approved_permit_remains_visible(
            "اصدار تقرير مساحي بغرض الترخيص",
            "masha:enter_data_report_masahi_screen",
            "masha:interface_nah_astshr_json",
            "masha:show_tsrah_exit_eng_by_manger",
        )
        self.client.force_login(self.coordinator)
        legacy_dashboard = self.client.get(
            reverse("masha:enter_face_enter_nah")
        )
        self.assertEqual(legacy_dashboard.context["num_unread_3"], 1)
        legacy_list = self.client.get(
            reverse("masha:show_tsrah_exit_eng_by_manger")
        )
        self.assertIn(form, legacy_list.context["form"])

    def test_head_notification_clears_after_successful_permit_issuance(self):
        for endpoint in (
            "masha:asder_astmart_location_report",
            "masha:asder_astmart_location",
        ):
            with self.subTest(endpoint=endpoint):
                form = self._form("طلب إصدار " + endpoint, self.own_mahfth)
                self._approve(form)
                self.client.force_login(self.manager)
                before = self.client.get(
                    reverse("masha:show_manager_masah_nah")
                )
                self.assertEqual(before.context["num_unread_3"], 1)

                response = self._issue_permit(form, endpoint)
                self.assertEqual(response.status_code, 200, response.content)
                form.refresh_from_db()
                self.assertTrue(form.exit_eng)
                self.assertTrue(form.exit_permit_issued)

                after = self.client.get(
                    reverse("masha:show_manager_masah_nah")
                )
                self.assertEqual(after.context["num_unread_3"], 0)
                self.assertContains(
                    after, 'data-counter="num_unread_3" style="display:none"'
                )
                notification = self.client.get(
                    reverse("masha:show_manager_masah_nah_json")
                )
                self.assertEqual(notification.json()["num_unread_3"], 0)
                accepted = self.client.get(
                    reverse("masha:show_tsrah_exit_eng_by_manger_by_manger")
                )
                self.assertNotIn(form, accepted.context["form"])

                self.client.force_login(self.engineer)
                engineer_page = self.client.get(
                    reverse("masha:show_tlabt_nah_rakis")
                )
                self.assertIn(form, engineer_page.context["form"])

    def test_failed_pdf_does_not_clear_head_notification(self):
        form = self._form("طلب فشل إصدار التصريح", self.own_mahfth)
        self._approve(form)
        response = self._issue_permit(
            form, "masha:asder_astmart_location_report", pdf_status=500
        )
        self.assertEqual(response.status_code, 500)
        form.refresh_from_db()
        self.assertTrue(form.exit_eng)
        self.assertFalse(form.exit_permit_issued)

        self.client.force_login(self.manager)
        dashboard = self.client.get(
            reverse("masha:show_manager_masah_nah")
        )
        self.assertEqual(dashboard.context["num_unread_3"], 1)
        notification = self.client.get(
            reverse("masha:show_manager_masah_nah_json")
        )
        self.assertEqual(notification.json()["num_unread_3"], 1)

    def test_other_directorate_cannot_be_approved_or_seen_by_any_role(self):
        own = self._form("طلب المديرية نفسها", self.own_mahfth)
        other = self._form("طلب مديرية أخرى", self.other_mahfth)
        self._approve(own)
        other.show_tasrah_karoj = True
        other.exit_eng = True
        other.save(update_fields=["show_tasrah_karoj", "exit_eng"])

        self.client.force_login(self.engineer)
        response = self.client.get(reverse("masha:show_tlabt_nah_rakis"))
        visible = set(response.context["form"])
        self.assertIn(own, visible)
        self.assertNotIn(other, visible)

        self.client.force_login(self.coordinator)
        dashboard = self.client.get(
            reverse("masha:interface_nah_astshr")
        )
        self.assertEqual(dashboard.context["num_unread_3"], 1)
        notification = self.client.get(
            reverse("masha:interface_nah_astshr_json_astsherh")
        )
        self.assertEqual(notification.json()["num_unread_3"], 1)
        accepted = self.client.get(
            reverse("masha:show_tsrah_exit_eng_by_manger_astsherh")
        )
        visible = set(accepted.context["form"])
        self.assertIn(own, visible)
        self.assertNotIn(other, visible)

        self.client.force_login(self.manager)
        response = self.client.post(
            reverse("masha:add_unit_nah_eng_masha"),
            {
                "number": str(other.pk),
                "ex": "منجزة",
                "rasone_rafth_maml": "",
                "show_astkmal_id": "",
                "eng_name": "",
            },
        )
        self.assertEqual(response.status_code, 404)

        dashboard = self.client.get(
            reverse("masha:show_manager_masah_nah")
        )
        self.assertEqual(dashboard.context["num_unread_3"], 1)
        notification = self.client.get(
            reverse("masha:show_manager_masah_nah_json")
        )
        self.assertEqual(notification.json()["num_unread_3"], 1)
        accepted = self.client.get(
            reverse("masha:show_tsrah_exit_eng_by_manger_by_manger")
        )
        visible = set(accepted.context["form"])
        self.assertIn(own, visible)
        self.assertNotIn(other, visible)

    def test_reject_or_complete_approved_permit_updates_all_workflows(self):
        cases = (
            (
                "رفض",
                "rafth_maml",
                "masha:rafth_mamlah_form_by_manger_astsherh",
            ),
            (
                "استكمال",
                "talb_astkml",
                "masha:talb_astkmal_mamlah_astsherh",
            ),
        )
        for action, state_field, destination in cases:
            with self.subTest(action=action):
                form = self._form("طلب " + action, self.own_mahfth)
                self._approve(form)
                self.client.force_login(self.manager)
                dashboard = self.client.get(
                    reverse("masha:show_manager_masah_nah")
                )
                self.assertEqual(dashboard.context["num_unread_3"], 1)

                response = self.client.post(
                    reverse("masha:add_unit_nah_eng_masha"),
                    {
                        "number": str(form.pk),
                        "ex": action,
                        "rasone_rafth_maml": (
                            "بيانات ناقصة" if action == "رفض" else ""
                        ),
                        "show_astkmal_id": (
                            "مستند الاستكمال" if action == "استكمال" else ""
                        ),
                        "eng_name": "",
                    },
                )
                self.assertEqual(response.status_code, 200, response.content)
                form.refresh_from_db()
                self.assertFalse(form.show_tasrah_karoj)
                self.assertFalse(form.exit_eng)
                self.assertTrue(getattr(form, state_field))

                dashboard = self.client.get(
                    reverse("masha:show_manager_masah_nah")
                )
                self.assertEqual(dashboard.context["num_unread_3"], 0)
                notification = self.client.get(
                    reverse("masha:show_manager_masah_nah_json")
                )
                self.assertEqual(notification.json()["num_unread_3"], 0)
                accepted = self.client.get(
                    reverse("masha:show_tsrah_exit_eng_by_manger_by_manger")
                )
                self.assertNotIn(form, accepted.context["form"])

                self.client.force_login(self.coordinator)
                dashboard = self.client.get(
                    reverse("masha:interface_nah_astshr")
                )
                self.assertEqual(dashboard.context["num_unread_3"], 0)
                accepted = self.client.get(
                    reverse("masha:show_tsrah_exit_eng_by_manger_astsherh")
                )
                self.assertNotIn(form, accepted.context["form"])
                destination_page = self.client.get(reverse(destination))
                self.assertIn(form, destination_page.context["form"])

                self.client.force_login(self.engineer)
                engineer_page = self.client.get(
                    reverse("masha:show_tlabt_nah_rakis")
                )
                self.assertNotIn(form, engineer_page.context["form"])

    def test_non_managers_cannot_approve(self):
        form = self._form("طلب للاختبار", self.own_mahfth)
        regular_user = self._user(
            "regular-network-user", "", self.own_mahfth
        )
        for user in (self.coordinator, self.engineer, regular_user):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.post(
                    reverse("masha:add_unit_nah_eng_masha"),
                    {"number": str(form.pk), "ex": "منجزة"},
                )
                self.assertEqual(response.status_code, 403)
                form.refresh_from_db()
                self.assertFalse(form.exit_eng)

    def test_manager_search_is_not_available_to_other_roles(self):
        form = self._form("طلب بحث المدير", self.own_mahfth)
        for user in (self.coordinator, self.engineer):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.get(
                    reverse("masha:live_search_ajax_tsrah_exit_nah"),
                    {"q": form.name},
                )
                self.assertEqual(response.status_code, 403)

        self.client.force_login(self.manager)
        response = self.client.get(
            reverse("masha:live_search_ajax_tsrah_exit_nah"),
            {"q": form.name},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(form.pk, [item["id"] for item in response.json()["results"]])

    def test_approval_does_not_require_engineer_assignment(self):
        form = self._form("طلب بدون تعيين مسبق", self.own_mahfth)
        response = self._approve(form, engineer_name="")
        self.assertEqual(response.status_code, 200, response.content)
        form.refresh_from_db()
        self.assertTrue(form.exit_eng)

        self.client.force_login(self.engineer)
        response = self.client.get(reverse("masha:show_tlabt_nah_rakis"))
        self.assertIn(form, response.context["form"])

    def test_entry_defaults_missing_legacy_text_fields(self):
        self.client.force_login(self.coordinator)
        response = self.client.post(
            reverse("masha:form_add_masah_nah"),
            {
                "hid_mah": str(self.own_mahfth.pk),
                "name_aml": "طلب API مختصر",
            },
        )
        self.assertEqual(response.status_code, 200, response.content)
        form = Form.objects.get(name="طلب API مختصر")
        for field_name in (
            "typ_aqur",
            "saft_sahb_talab",
            "streat_name",
            "content",
            "resone_refth",
            "service_bana",
            "rasone_rafth_maml",
            "phone_wk",
            "card_id_wk",
            "hidden_ansh_hdm",
        ):
            self.assertEqual(getattr(form, field_name), "")

    def test_legacy_entry_saves_media_and_keeps_directorate_scope(self):
        gif = b"gif-test-data"
        with tempfile.TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                form = self._create_through_coordinator(
                    purpose="استشارة مرفقات",
                    endpoint="masha:form_add_masah",
                    extra={
                        "img_parsone": SimpleUploadedFile(
                            "identity.gif", gif, content_type="image/gif"
                        )
                    },
                )
                self.assertTrue(form.img_parsone)
                media_url = form.img_parsone.url

                for user in (
                    self.coordinator,
                    self.manager,
                    self.engineer,
                ):
                    with self.subTest(user=user.username):
                        self.client.force_login(user)
                        response = self.client.get(media_url)
                        self.assertEqual(response.status_code, 200)
                        content = (
                            b"".join(response.streaming_content)
                            if response.streaming
                            else response.content
                        )
                        self.assertEqual(content, gif)

                other_engineer = self._user(
                    "other-engineer-media", "مهندس مساحة", self.other_mahfth
                )
                self.client.force_login(other_engineer)
                self.assertEqual(self.client.get(media_url).status_code, 404)

                self.client.logout()
                self.assertEqual(self.client.get(media_url).status_code, 302)

    def test_related_shift_and_line_media_keep_directorate_scope(self):
        with tempfile.TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                own_form = self._form("طلب حدود own", self.own_mahfth)
                other_form = self._form("طلب حدود other", self.other_mahfth)
                own_shift = Shift_form_hadod.objects.create(
                    form=own_form,
                    mahther_line=SimpleUploadedFile(
                        "own-shift.gif", b"own-shift", content_type="image/gif"
                    ),
                    true="",
                    number_strate="",
                )
                other_shift = Shift_form_hadod.objects.create(
                    form=other_form,
                    mahther_line=SimpleUploadedFile(
                        "other-shift.gif", b"other-shift", content_type="image/gif"
                    ),
                    true="",
                    number_strate="",
                )
                own_line = Mahther_line.objects.create(
                    eng_1="",
                    eng_2="",
                    eng_resive="",
                    unit=Unit.objects.create(
                        name="وحدة own", mahfth=self.own_mahfth
                    ),
                    mahther_line_nah=SimpleUploadedFile(
                        "own-line.gif", b"own-line", content_type="image/gif"
                    ),
                )
                other_line = Mahther_line.objects.create(
                    eng_1="",
                    eng_2="",
                    eng_resive="",
                    unit=Unit.objects.create(
                        name="وحدة other", mahfth=self.other_mahfth
                    ),
                    mahther_line_nah=SimpleUploadedFile(
                        "other-line.gif", b"other-line", content_type="image/gif"
                    ),
                )
                other_engineer = self._user(
                    "other-engineer-related-media",
                    "مهندس مساحة",
                    self.other_mahfth,
                )

                cases = (
                    (own_shift.mahther_line, self.engineer, 200),
                    (other_shift.mahther_line, self.engineer, 404),
                    (own_line.mahther_line_nah, self.engineer, 200),
                    (other_line.mahther_line_nah, self.engineer, 404),
                    (own_shift.mahther_line, other_engineer, 404),
                    (other_shift.mahther_line, other_engineer, 200),
                    (own_line.mahther_line_nah, other_engineer, 404),
                    (other_line.mahther_line_nah, other_engineer, 200),
                )
                for field, user, expected_status in cases:
                    with self.subTest(file=field.name, user=user.username):
                        self.client.force_login(user)
                        response = self.client.get(field.url)
                        self.assertEqual(response.status_code, expected_status)

    def test_rejection_does_not_appear_to_engineer(self):
        form = self._form("طلب مرفوض", self.own_mahfth)
        self.client.force_login(self.manager)
        response = self.client.post(
            reverse("masha:add_unit_nah_eng_masha"),
            {
                "number": str(form.pk),
                "ex": "رفض",
                "rasone_rafth_maml": "بيانات ناقصة",
                "show_astkmal_id": "",
                "eng_name": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        form.refresh_from_db()
        self.assertTrue(form.rafth_maml)
        self.assertFalse(form.exit_eng)

        self.client.force_login(self.engineer)
        response = self.client.get(reverse("masha:show_tlabt_nah_rakis"))
        self.assertNotIn(form, response.context["form"])
