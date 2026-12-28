"""اختبارات انتقال التقارير بين قوائم الإدارة ورئيس القسم."""

import tempfile

from django.contrib.auth.models import Permission, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.template.loader import render_to_string
from django.urls import reverse

from accounts.models import City, Profile
from .models import (
    AStmrah, Form, Mahfth, Location, Resone, Shift_form_hadod, Type_block,
    Type_kah, Type_map, Type_natural, Type_seol, Unit, report_masahi, typ,
)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class ReportApprovalFlowTests(TestCase):
    def setUp(self):
        self.mahfth = Mahfth.objects.create(name="مديرية الاختبار")
        self.form = Form.objects.create(
            name="قطعة اختبار",
            mahfth=self.mahfth,
            kml_file=SimpleUploadedFile("test.kml", b"<kml/>"),
        )
        self.report = report_masahi.objects.create(
            name="مساحي",
            form=self.form,
            kml_file=SimpleUploadedFile("report.kml", b"<kml/>"),
            agree_adarah_generl_by_manager_mahfth=True,
        )
        self.url = reverse(
            "masha:agree_report_masahi_by_manager_mangmant_adarah",
            args=[self.report.pk],
        )

    @staticmethod
    def _make_manager(username):
        return User.objects.create_user(username, password="pass12345", is_staff=True)

    def _make_head(self, username, mahfth):
        user = User.objects.create_user(username, password="pass12345")
        # إشارة post_save تنشئ Profile تلقائياً عند إنشاء المستخدم.
        profile, _ = Profile.objects.get_or_create(user=user)
        profile.mahfth = mahfth
        profile.save()
        return user

    def test_head_approval_moves_report_to_ready_reports(self):
        """موافقة رئيس القسم تُخرج التقرير من قوائم الانتظار وتُظهره في الجاهزة."""
        head = self._make_head("head1", self.mahfth)
        self.client.force_login(head)

        response = self.client.post(
            self.url, {"exit": "منجزة", "text36": "تمت الموافقة", "no_salm_5": ""}
        )

        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertTrue(self.report.return_masah_jm)
        self.assertFalse(self.report.masahi_convert)
        # علم الموافقة محفوظ حتى تبقى المعاملة في قائمة مدير الإدارة العامة.
        self.assertTrue(self.report.agree_adarah_generl_by_manager_mahfth)
        self.assertFalse(self.report.rafth_adarah_generl_by_manager_mahfth)
        self.assertEqual(self.report.ajaml, "تمت الموافقة")

        # يختفي من قائمة رئيس القسم، ويبقى في قوائم مدير الإدارة العامة.
        pending = self.client.get(
            reverse("masha:show_convert_to_mashi_from_fero_nah")
        ).context["show_manger_form"]
        self.assertNotIn(self.report, pending)
        self.client.logout()
        self.client.force_login(self._make_manager("manager6"))
        management_list = self.client.get(
            reverse("masha:show_convert_to_mashi_from_fero_nah_adrah")
        ).context["show_manger_form"]
        self.assertIn(self.report, management_list)
        self.client.logout()
        self.client.force_login(head)

        ready = report_masahi.objects.filter(
            return_masah_jm=True,
            rafth_adarah_generl=False,
            masahi_convert=False,
            rafth_adarah_generl_by_manager_mahfth=False,
        )
        self.assertIn(self.report, ready)
        ready_page = self.client.get(reverse("masha:show_report_nah_by_manager"))
        self.assertIn(self.report, ready_page.context["print_report_x"])

    def test_manager_approval_keeps_report_in_management_list(self):
        """موافقة مدير الإدارة تُبقي علم الموافقة محفوظاً لقائمة الإدارة العامة."""
        self.client.force_login(self._make_manager("manager2"))

        response = self.client.post(self.url, {"exit": "منجزة", "text36": ""})

        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertTrue(self.report.agree_adarah_generl_by_manager_mahfth)
        self.assertFalse(self.report.masahi_convert)
        self.assertFalse(self.report.return_masah_jm)

        management_list = self.client.get(
            reverse("masha:show_convert_to_mashi_from_fero_nah_adrah")
        ).context["show_manger_form"]
        self.assertIn(self.report, management_list)

    def test_rejection_keeps_report_out_of_ready_reports(self):
        self.client.force_login(self._make_manager("manager3"))

        response = self.client.post(
            self.url, {"exit": "رفض", "no_salm_5": "تعديل مطلوب", "text36": ""}
        )

        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertTrue(self.report.rafth_adarah_generl_by_manager_mahfth)
        self.assertFalse(self.report.return_masah_jm)
        self.assertFalse(self.report.agree_adarah_generl_by_manager_mahfth)
        self.assertEqual(self.report.resone_refth_adrah, "تعديل مطلوب")

    def test_head_cannot_approve_report_from_another_mahfth(self):
        other_mahfth = Mahfth.objects.create(name="مديرية أخرى")
        self.client.force_login(self._make_head("head2", other_mahfth))

        response = self.client.post(self.url, {"exit": "منجزة"})

        self.assertEqual(response.status_code, 404)
        self.report.refresh_from_db()
        self.assertFalse(self.report.masahi_convert)
        self.assertFalse(self.report.return_masah_jm)

    def test_missing_action_is_rejected(self):
        self.client.force_login(self._make_manager("manager4"))
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, 400)

    def test_sector_column_is_hidden_in_list_tables(self):
        """عمود «القطاع» لا يظهر في جداول العرض الخاصة بالتقارير."""
        self.client.force_login(
            User.objects.create_superuser("admin5", "admin5@example.com", "pass12345")
        )
        for url_name in (
            "masha:show_convert_to_mashi_from_fero_nah_adrah",
            "masha:show_convert_to_mashi_from_fero",
            "masha:print_report",
        ):
            response = self.client.get(reverse(url_name))
            self.assertEqual(response.status_code, 200, url_name)
            self.assertNotContains(response, "القطاع", msg_prefix=url_name)

    def test_management_screen_keeps_reports_for_non_staff_manager(self):
        """الموافقة من شاشة الإدارة العامة تبقى المعاملة في قوائم المدير."""
        head = self._make_head("manager_screen_user", self.mahfth)
        self.client.force_login(head)

        response = self.client.post(
            self.url, {"exit": "منجزة", "space": "management", "text36": ""}
        )

        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertTrue(self.report.agree_adarah_generl_by_manager_mahfth)
        self.assertFalse(self.report.return_masah_jm)
        management_list = self.client.get(
            reverse("masha:show_convert_to_mashi_from_fero_nah_adrah")
        ).context["show_manger_form"]
        self.assertIn(self.report, management_list)

    def test_management_dashboard_keeps_three_sections(self):
        """صفحة مدير الإدارة العامة تعرض الوارد والمقبول والمرفوض."""
        self.client.force_login(self._make_manager("manager7"))
        for url_name in ("masha:show_managment_nah", "masha:screen_adrat_ver"):
            response = self.client.get(reverse(url_name))
            self.assertEqual(response.status_code, 200, url_name)
            body = response.content.decode()
            for section in ("الوارد من الفروع", "المقبولة من الادارة", "المرفوضة من  الادارة"):
                self.assertIn(section, body, url_name)
            self.assertIn("num_unread_1", response.context or {}, url_name)

    def test_report_detail_passes_approval_screen(self):
        head = self._make_head("head3", self.mahfth)
        self.client.force_login(head)
        response = self.client.get(
            reverse("masha:show_report_adrah", args=[self.report.pk]) + "?space=head"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="approval_space"')
        self.assertContains(response, 'value="head"')

    def test_full_flow_from_management_to_ready_reports(self):
        """المسار الكامل: اعتماد الإدارة العامة ثم اعتماد رئيس القسم."""
        manager = self._make_manager("manager8")
        self.client.force_login(manager)
        # المعاملة محوّلة إلى الإدارة العامة وبانتظار اعتماد المدير العام.
        self.report.tr_masah = True
        self.report.masahi_convert = True
        self.report.agree_adarah_generl_by_manager_mahfth = False
        self.report.save()

        incoming = self.client.get(
            reverse("masha:show_convert_to_mashi_from_fero")
        ).context["show_manger_form"]
        self.assertIn(self.report, incoming)

        response = self.client.post(
            self.url, {"exit": "منجزة", "space": "management", "text36": ""}
        )
        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertTrue(self.report.agree_adarah_generl_by_manager_mahfth)
        self.assertFalse(self.report.return_masah_jm)

        # المعاملة تظهر لرئيس القسم، ولا تظهر في الجاهزة قبل اعتماده.
        self.client.logout()
        head = self._make_head("head7", self.mahfth)
        self.client.force_login(head)
        pending = self.client.get(
            reverse("masha:show_convert_to_mashi_from_fero_nah")
        ).context["show_manger_form"]
        self.assertIn(self.report, pending)
        ready_before = self.client.get(
            reverse("masha:show_report_nah_by_manager")
        ).context["print_report_x"]
        self.assertNotIn(self.report, ready_before)

        response = self.client.post(
            self.url, {"exit": "منجزة", "space": "head", "text36": "2026-12-2"}
        )
        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertTrue(self.report.return_masah_jm)
        self.assertFalse(self.report.masahi_convert)

        pending = self.client.get(
            reverse("masha:show_convert_to_mashi_from_fero_nah")
        ).context["show_manger_form"]
        self.assertNotIn(self.report, pending)
        ready = self.client.get(
            reverse("masha:show_report_nah_by_manager")
        ).context["print_report_x"]
        self.assertIn(self.report, ready)

    def test_head_approval_clears_previous_rejection(self):
        """اعتماد رئيس القسم يلغي أعلام الرفض السابقة فتظهر المعاملة في الجاهزة."""
        self.report.rafth_adarah_generl = True
        self.report.rafth_adarah_generl_by_manager_mahfth = True
        self.report.save()

        head = self._make_head("head5", self.mahfth)
        self.client.force_login(head)
        response = self.client.post(
            self.url, {"exit": "منجزة", "space": "head", "text36": ""}
        )
        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertTrue(self.report.return_masah_jm)
        self.assertFalse(self.report.rafth_adarah_generl)
        self.assertFalse(self.report.rafth_adarah_generl_by_manager_mahfth)

        ready = self.client.get(
            reverse("masha:show_report_nah_by_manager")
        ).context["print_report_x"]
        self.assertIn(self.report, ready)

    def test_staff_head_screen_approval_marks_report_ready(self):
        """حساب رئيس القسم غير المربوط بمديرية يعتمد من شاشته (space=head)."""
        head = User.objects.create_user("head6", password="pass12345", is_staff=True)
        self.client.force_login(head)

        response = self.client.post(
            self.url, {"exit": "منجزة", "space": "head", "text36": ""}
        )
        self.assertEqual(response.status_code, 200)
        self.report.refresh_from_db()
        self.assertTrue(self.report.return_masah_jm)

        ready = self.client.get(
            reverse("masha:show_report_nah_by_manager")
        ).context["print_report_x"]
        self.assertIn(self.report, ready)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class ShiftBoundaryScreenTests(TestCase):
    """اختبارات شاشة «الحدود والأطوال بحسب الإسقاط»."""

    def setUp(self):
        self.mahfth = Mahfth.objects.create(name="مديرية الحدود")
        self.form = Form.objects.create(
            name="قطعة حدود",
            mahfth=self.mahfth,
            kml_file=SimpleUploadedFile("test.kml", b"<kml/>"),
        )
        self.url = reverse(
            "masha:add_locatios_shift_to_report_masah", args=[self.form.pk]
        )
        self.user = self._make_user("engineer1", self.mahfth)
        self.client.force_login(self.user)

    def _make_user(self, username, mahfth):
        user = User.objects.create_user(username, password="pass12345")
        profile, _ = Profile.objects.get_or_create(user=user)
        profile.mahfth = mahfth
        profile.save()
        return user

    def _post_data(self, rows, initial_forms=0, total_forms=None):
        data = {
            "form-TOTAL_FORMS": str(total_forms if total_forms is not None else len(rows)),
            "form-INITIAL_FORMS": str(initial_forms),
            "form-MIN_NUM_FORMS": "4",
            "form-MAX_NUM_FORMS": "1000",
        }
        for index, row in enumerate(rows):
            for key, value in row.items():
                data[f"form-{index}-{key}"] = value
        return data

    @staticmethod
    def _row(direction, quantity, boundary="جار", **extra):
        row = {
            "sh": direction,
            "quantity": quantity,
            "shar_atjah": boundary,
            "type_street": "",
            "width_street": "",
            "number_strate": "",
        }
        row.update(extra)
        return row

    def test_screen_saves_four_directional_boundaries_and_updates_form_area(self):
        data = self._post_data(
            [
                self._row("شمال", "20"),
                self._row("جنوب", "20"),
                self._row("شرق", "30"),
                self._row("غرب", "30"),
            ]
        )
        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 302)
        report = report_masahi.objects.get(form=self.form)
        shifts = Shift_form_hadod.objects.filter(form=self.form, report_masahi=report)
        self.assertEqual(shifts.count(), 4)
        self.assertTrue(all(shift.pk for shift in shifts))
        self.form.refresh_from_db()
        # ((شمال+جنوب)/2) × ((شرق+غرب)/2) = (20) × (30)
        self.assertEqual(float(self.form.erea_asqt), 600.0)

    def test_empty_screen_shows_one_row_per_direction_in_order(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<body class="boundary-page" dir="rtl">')
        self.assertContains(response, "flex-direction: row;")
        self.assertContains(response, ".boundary-page-section")
        self.assertContains(response, "display: block;")
        page = response.content.decode()
        self.assertEqual(page.count('class="boundary-page-section"'), 2)
        applicant_heading = page.index("بيانات مقدم الطلب")
        applicant_data = page.index("اسم صاحب الطلب")
        boundaries_heading = page.index("الحدود والاطوال بحسب الاسقاط")
        boundaries_table = page.index('class="table table-bordered table-striped shift-table"')
        self.assertLess(applicant_heading, applicant_data)
        self.assertLess(applicant_data, boundaries_heading)
        self.assertLess(boundaries_heading, boundaries_table)
        self.assertNotIn('class="alert alert-warning"', page[boundaries_heading:boundaries_table])
        forms = response.context["formset"].forms
        directions = [form["sh"].value() for form in forms]
        self.assertEqual(directions, ["شمال", "جنوب", "شرق", "غرب"])
        self.assertEqual(
            [list(form.fields["sh"].choices) for form in forms],
            [[("شمال", "شمال")], [("جنوب", "جنوب")], [("شرق", "شرق")], [("غرب", "غرب")]],
        )

    def test_report_coordinate_inputs_have_three_parts_per_axis(self):
        url = reverse("masha:astkmal_report_masah_nah", args=[self.form.pk])

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        for field_id in (
            "northing-part-1", "northing-part-2", "northing-part-3",
            "easting-part-1", "easting-part-2", "easting-part-3",
        ):
            self.assertContains(response, f'id="{field_id}"')
        self.assertContains(response, 'name="northing_1" id="northing-part-1" class="form-control coordinate-part" maxlength="7"')
        self.assertContains(response, 'name="easting_1" id="easting-part-1" class="form-control coordinate-part" maxlength="6"')
        self.assertContains(response, "grid-template-columns: 1fr;")

    def test_report_renders_two_entered_coordinate_pairs_as_two_rows(self):
        html = render_to_string(
            "masha/outpu_report_masah_nah_to_moatn.html",
            {
                "locations": [{
                    "coordinate_rows": [
                        {"easting": "012345", "northing": "0123456"},
                        {"easting": "123456", "northing": "1234567"},
                    ]
                }]
            },
        )
        coordinates_table = html.split('<table class="coordinates-table"', 1)[1].split("</table>", 1)[0]

        self.assertEqual(coordinates_table.count("<tr>"), 2)
        self.assertIn("012345", coordinates_table)
        self.assertIn("1234567", coordinates_table)
        self.assertIn('<td class="label-cell">الشرق</td>', coordinates_table)
        self.assertIn('<td class="label-cell">الشمال</td>', coordinates_table)
        self.assertNotIn("الشرقيات", coordinates_table)
        self.assertNotIn("الشماليات", coordinates_table)

    def test_all_six_coordinate_parts_save_independently(self):
        self.form.width_street_big_not = 0
        self.form.save()
        unit = Unit.objects.create(name="وحدة اختبار", mahfth=self.mahfth)
        block = Type_block.objects.create(name="بلوك اختبار")
        natural = Type_natural.objects.create(name="طبيعي")
        seol = Type_seol.objects.create(name="بعيد عن السيل")
        kah = Type_kah.objects.create(name="بعيد عن الكهرباء")
        Type_map.objects.create(name="إحداثيات")

        data = {
            "hid_gata": unit.pk,
            "hid_map_location": "إحداثيات",
            "hid_block": block.pk,
            "hid_nat": natural.pk,
            "hid_seol": seol.name,
            "hid_kah": kah.name,
            "name": self.form.name,
            "easting_1": "012345",
            "easting_2": "123456",
            "easting_3": "234567",
            "northing_1": "0123456",
            "northing_2": "1234567",
            "northing_3": "2345678",
        }
        response = self.client.post(
            reverse("masha:add_abade_report_masahi", args=[self.form.pk]), data
        )

        self.assertEqual(response.status_code, 200)
        location = Location.objects.get(form=self.form)
        self.assertEqual(
            (location.easting_1, location.easting_2, location.easting_3),
            ("012345", "123456", "234567"),
        )
        self.assertEqual(
            (location.northing_1, location.northing_2, location.northing_3),
            ("0123456", "1234567", "2345678"),
        )

    def test_all_six_coordinate_cells_required_for_coordinate_map_types(self):
        """الخانات الست إجبارية كاملة لأنواع الإسقاط: معالم وإحداثيات وصورة جوية."""
        self.form.width_street_big_not = 0
        self.form.save()
        unit = Unit.objects.create(name="وحدة اختبار", mahfth=self.mahfth)
        block = Type_block.objects.create(name="بلوك اختبار")
        natural = Type_natural.objects.create(name="طبيعي")
        seol = Type_seol.objects.create(name="بعيد عن السيل")
        kah = Type_kah.objects.create(name="بعيد عن الكهرباء")
        for map_name in ("معالم", "إحداثيات", "صورة جوية"):
            Type_map.objects.create(name=map_name)

        base_data = {
            "hid_gata": unit.pk,
            "hid_block": block.pk,
            "hid_nat": natural.pk,
            "hid_seol": seol.name,
            "hid_kah": kah.name,
            "name": self.form.name,
            "easting_1": "012345",
            "easting_2": "123456",
            "easting_3": "234567",
            "northing_1": "0123456",
            "northing_2": "1234567",
            "northing_3": "2345678",
        }
        coordinate_fields = (
            "easting_1", "easting_2", "easting_3",
            "northing_1", "northing_2", "northing_3",
        )
        for map_type in ("معالم", "إحداثيات", "صورة جوية"):
            for field_name in coordinate_fields:
                with self.subTest(map_type=map_type, missing=field_name):
                    response = self.client.post(
                        reverse(
                            "masha:add_abade_report_masahi", args=[self.form.pk]
                        ),
                        {
                            **base_data,
                            "hid_map_location": map_type,
                            field_name: "",
                        },
                    )
                    self.assertEqual(response.status_code, 400)
                    self.assertContains(
                        response, "جميع خانات الشرق", status_code=400
                    )
                    self.assertFalse(
                        Location.objects.filter(form=self.form).exists()
                    )
            # مسافة بيضاء فقط لا تُعد قيمة مدخلة أيضاً.
            response = self.client.post(
                reverse("masha:add_abade_report_masahi", args=[self.form.pk]),
                {**base_data, "hid_map_location": map_type, "easting_2": "   "},
            )
            self.assertEqual(response.status_code, 400, map_type)
            self.assertFalse(Location.objects.filter(form=self.form).exists())

    def test_astkmal_screen_requires_projection_type_before_boundaries(self):
        """الضغط على رابط إدخال الحدود يتحقق أولاً أن نوع الإسقاط محدد."""
        url = reverse("masha:astkmal_report_masah_nah", args=[self.form.pk])

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "a[href*=\"/add_locatios_shift_to_report_masah/\"]",
        )
        self.assertContains(
            response,
            "يرجى تحديد نوع الإسقاط أولاً قبل إدخال الحدود",
        )

    def test_report_screen_marks_all_six_coordinate_cells_required(self):
        url = reverse("masha:astkmal_report_masah_nah", args=[self.form.pk])

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        for index in (1, 2, 3):
            self.assertContains(
                response,
                f'name="northing_{index}" id="northing-part-{index}" class="form-control coordinate-part" maxlength="7" required',
            )
            self.assertContains(
                response,
                f'name="easting_{index}" id="easting-part-{index}" class="form-control coordinate-part" maxlength="6" required',
            )
        # التسمية بالشرق والشمال فقط، دون الشماليات والشرقيات.
        self.assertContains(response, 'aria-label="الخانة الأولى من الشمال"')
        self.assertContains(response, 'aria-label="الخانة الأولى من الشرق"')
        self.assertNotContains(response, "الشماليات")
        self.assertNotContains(response, "الشرقيات")
        self.assertContains(
            response,
            "يجب إدخال جميع خانات الشرق (3 خانات) والشمال (3 خانات) عند اختيار معالم أو إحداثيات أو صورة جوية",
        )
        self.assertContains(
            response, '"معالم", "إحداثيات", "احدثيات", "صورة جوية"'
        )

    def _post_abade_data(self, map_type, **extra):
        unit, _ = Unit.objects.get_or_create(
            name="وحدة اختبار", mahfth=self.mahfth
        )
        block, _ = Type_block.objects.get_or_create(name="بلوك اختبار")
        natural, _ = Type_natural.objects.get_or_create(name="طبيعي")
        seol, _ = Type_seol.objects.get_or_create(name="بعيد عن السيل")
        kah, _ = Type_kah.objects.get_or_create(name="بعيد عن الكهرباء")
        Type_map.objects.get_or_create(name=map_type)
        data = {
            "hid_gata": unit.pk,
            "hid_map_location": map_type,
            "hid_block": block.pk,
            "hid_nat": natural.pk,
            "hid_seol": seol.name,
            "hid_kah": kah.name,
            "name": self.form.name,
            "easting_1": "012345",
            "easting_2": "123456",
            "easting_3": "234567",
            "northing_1": "0123456",
            "northing_2": "1234567",
            "northing_3": "2345678",
        }
        data.update(extra)
        return data

    def test_all_six_cells_saved_for_landmark_and_aerial_map_types(self):
        """معالم وصورة جوية: تُحفظ الخانات الست مثل الإحداثيات تماماً."""
        self.form.width_street_big_not = 0
        self.form.save()
        for map_type in ("معالم", "صورة جوية"):
            with self.subTest(map_type=map_type):
                Location.objects.filter(form=self.form).delete()
                response = self.client.post(
                    reverse(
                        "masha:add_abade_report_masahi", args=[self.form.pk]
                    ),
                    self._post_abade_data(map_type),
                )
                self.assertEqual(response.status_code, 200, map_type)
                location = Location.objects.get(form=self.form)
                self.assertEqual(
                    (location.easting_1, location.easting_2, location.easting_3),
                    ("012345", "123456", "234567"),
                )
                self.assertEqual(
                    (
                        location.northing_1,
                        location.northing_2,
                        location.northing_3,
                    ),
                    ("0123456", "1234567", "2345678"),
                )

    def test_edited_land_area_is_saved(self):
        """مساحة الأرض المحسوبة تلقائياً قابلة للتعديل هنا وتُحفظ القيمة الجديدة."""
        self.form.width_street_big_not = 0
        self.form.erea_asqt = "500"
        self.form.save()
        response = self.client.post(
            reverse("masha:add_abade_report_masahi", args=[self.form.pk]),
            self._post_abade_data("إحداثيات", erea_asqt="650.5"),
        )
        self.assertEqual(response.status_code, 200)
        self.form.refresh_from_db()
        self.assertEqual(self.form.erea_asqt, "650.5")
        report = report_masahi.objects.get(form=self.form)
        self.assertEqual(report.erea_asqt, "650.5")

    def test_invalid_land_area_is_rejected_and_missing_area_keeps_current(self):
        self.form.width_street_big_not = 0
        self.form.erea_asqt = "500"
        self.form.save()
        url = reverse("masha:add_abade_report_masahi", args=[self.form.pk])

        response = self.client.post(
            url, self._post_abade_data("إحداثيات", erea_asqt="abc")
        )
        self.assertEqual(response.status_code, 400)
        self.form.refresh_from_db()
        self.assertEqual(self.form.erea_asqt, "500")

        # بدون قيمة مرسلة تبقى المساحة المحسوبة تلقائياً كما هي.
        response = self.client.post(url, self._post_abade_data("إحداثيات"))
        self.assertEqual(response.status_code, 200)
        self.form.refresh_from_db()
        self.assertEqual(self.form.erea_asqt, "500")

    def test_screen_prefills_existing_boundaries(self):
        report = report_masahi.objects.create(
            name="مساحي",
            form=self.form,
            kml_file=SimpleUploadedFile("report.kml", b"<kml/>"),
        )
        Shift_form_hadod.objects.create(
            form=self.form,
            report_masahi=report,
            sh="شمال",
            quantity="25",
            shar_atjah="شارع",
            type_street="اسفلتي",
            width_street=10,
            number_strate="12",
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        shifts = response.context["formset"]
        self.assertEqual(shifts.initial_form_count(), 1)
        first = shifts.forms[0]
        self.assertEqual(first.initial["quantity"], "25")
        self.assertEqual(first.initial["number_strate"], "12")
        self.assertContains(response, "25")
        self.assertContains(response, "12")

    def test_editing_updates_row_without_creating_duplicates(self):
        report = report_masahi.objects.create(
            name="مساحي",
            form=self.form,
            kml_file=SimpleUploadedFile("report.kml", b"<kml/>"),
        )
        shifts = [
            Shift_form_hadod.objects.create(
                form=self.form,
                report_masahi=report,
                sh=direction,
                quantity="20",
                shar_atjah="جار",
                number_strate="",
            )
            for direction in ("شمال", "جنوب", "شرق", "غرب")
        ]

        data = self._post_data(
            [
                dict(self._row("شمال", "21"), id=shifts[0].pk),
                dict(self._row("جنوب", "22"), id=shifts[1].pk),
                dict(self._row("شرق", "23"), id=shifts[2].pk),
                dict(self._row("غرب", "24"), id=shifts[3].pk),
            ],
            initial_forms=4,
        )
        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            Shift_form_hadod.objects.filter(form=self.form, report_masahi=report).count(),
            4,
        )
        for shift, expected in zip(shifts, ("21", "22", "23", "24")):
            shift.refresh_from_db()
            self.assertEqual(shift.quantity, expected)

    def test_deleting_row_removes_it(self):
        report = report_masahi.objects.create(
            name="مساحي",
            form=self.form,
            kml_file=SimpleUploadedFile("report.kml", b"<kml/>"),
        )
        shifts = [
            Shift_form_hadod.objects.create(
                form=self.form,
                report_masahi=report,
                sh=direction,
                quantity="20",
                shar_atjah="جار",
                number_strate="",
            )
            for direction in ("شمال", "جنوب", "شرق", "غرب", "غرب")
        ]

        rows = [
            dict(self._row("شمال", "20"), id=shifts[0].pk),
            dict(self._row("جنوب", "20"), id=shifts[1].pk),
            dict(self._row("شرق", "20"), id=shifts[2].pk),
            dict(self._row("غرب", "20"), id=shifts[3].pk),
            dict(self._row("غرب", "20"), id=shifts[4].pk, DELETE="on"),
        ]
        data = self._post_data(rows, initial_forms=5)

        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Shift_form_hadod.objects.filter(pk=shifts[4].pk).exists())
        self.assertEqual(
            Shift_form_hadod.objects.filter(form=self.form, report_masahi=report).count(),
            4,
        )

    def test_validation_errors_are_shown_in_page(self):
        data = self._post_data([self._row("شمال", "20")])
        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["formset"].non_form_errors())
        self.assertContains(response, "alert-danger")
        self.assertEqual(
            Shift_form_hadod.objects.filter(form=self.form).count(),
            0,
        )

    def test_street_fields_required_only_for_street_rows(self):
        """صف «جار» بلا بيانات شارع لا يتأثر بصف «شارع» آخر في نفس الفورمسيت."""
        data = self._post_data(
            [
                self._row("شمال", "20", boundary="جار"),
                self._row("جنوب", "20", boundary="جار"),
                self._row(
                    "شرق",
                    "20",
                    boundary="شارع",
                    type_street="اسفلتي",
                    width_street="10",
                    number_strate="7",
                ),
                self._row("غرب", "20", boundary="جار"),
            ]
        )
        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            Shift_form_hadod.objects.filter(form=self.form).count(), 4
        )

    def test_fraction_saved_in_following_cell_and_area_uses_total(self):
        """الكسر في الخانة التي تلي البُعد، والمساحة تُحسب من الجمع الكامل."""
        data = self._post_data(
            [
                dict(self._row("شمال", "20"), quantity_fraction="25"),
                dict(self._row("جنوب", "19"), quantity_fraction="75"),
                dict(self._row("شرق", "30"), quantity_fraction="50"),
                dict(self._row("غرب", "29"), quantity_fraction="50"),
            ]
        )
        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 302)
        north = Shift_form_hadod.objects.get(form=self.form, sh="شمال")
        self.assertEqual(north.quantity, "20")
        self.assertEqual(north.quantity_fraction, "25")
        self.assertEqual(north.quantity_total, "20.25")
        self.form.refresh_from_db()
        # ((20.25+19.75)/2) × ((30.50+29.50)/2) = 20 × 30
        self.assertEqual(float(self.form.erea_asqt), 600.0)

    def test_dimension_without_fraction_stays_as_before(self):
        """البُعد بلا كسر: الجمع يساوي البُعد نفسه كما كان سابقاً."""
        data = self._post_data(
            [
                dict(self._row("شمال", "20"), quantity_fraction=""),
                dict(self._row("جنوب", "20"), quantity_fraction=""),
                dict(self._row("شرق", "30"), quantity_fraction=""),
                dict(self._row("غرب", "30"), quantity_fraction=""),
            ]
        )
        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 302)
        north = Shift_form_hadod.objects.get(form=self.form, sh="شمال")
        self.assertEqual(north.quantity_total, "20")
        self.assertEqual(north.quantity_fraction_part, "")
        self.form.refresh_from_db()
        self.assertEqual(float(self.form.erea_asqt), 600.0)

    def test_fraction_must_be_digits_only(self):
        data = self._post_data(
            [
                dict(self._row("شمال", "20"), quantity_fraction="2a"),
                self._row("جنوب", "20"),
                self._row("شرق", "30"),
                self._row("غرب", "30"),
            ]
        )
        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            any(
                form.errors.get("quantity_fraction")
                for form in response.context["formset"].forms
            )
        )
        self.assertEqual(
            Shift_form_hadod.objects.filter(form=self.form).count(), 0
        )

    def test_existing_whole_and_fraction_prefill_following_cells(self):
        """المحفوظ (20 + كسر 25) والقديم ("20.25") يُعرضان مقسومين للخانتين."""
        report = report_masahi.objects.create(
            name="مساحي",
            form=self.form,
            kml_file=SimpleUploadedFile("report.kml", b"<kml/>"),
        )
        Shift_form_hadod.objects.create(
            form=self.form,
            report_masahi=report,
            sh="شمال",
            quantity="20.25",
            shar_atjah="جار",
            number_strate="",
        )
        Shift_form_hadod.objects.create(
            form=self.form,
            report_masahi=report,
            sh="جنوب",
            quantity="30",
            quantity_fraction="50",
            shar_atjah="جار",
            number_strate="",
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        forms = response.context["formset"].forms
        self.assertEqual(forms[0].initial["quantity"], "20")
        self.assertEqual(forms[0].initial["quantity_fraction"], "25")
        self.assertEqual(forms[1].initial["quantity"], "30")
        self.assertEqual(forms[1].initial["quantity_fraction"], "50")

    def test_edit_without_fraction_field_preserves_saved_fraction(self):
        """قالب لا يعرض خانة الكسر لا يفقد كسر السجل المحفوظ عند الحفظ."""
        report = report_masahi.objects.create(
            name="مساحي",
            form=self.form,
            kml_file=SimpleUploadedFile("report.kml", b"<kml/>"),
        )
        north = Shift_form_hadod.objects.create(
            form=self.form,
            report_masahi=report,
            sh="شمال",
            quantity="20",
            quantity_fraction="25",
            shar_atjah="جار",
            number_strate="",
        )
        data = self._post_data(
            [
                dict(self._row("شمال", "21"), id=north.pk),
                self._row("جنوب", "20"),
                self._row("شرق", "30"),
                self._row("غرب", "30"),
            ],
            initial_forms=1,
        )
        response = self.client.post(self.url, data)

        self.assertEqual(response.status_code, 302)
        north.refresh_from_db()
        self.assertEqual(north.quantity, "21")
        self.assertEqual(north.quantity_fraction, "25")
        self.assertEqual(north.quantity_total, "21.25")

    def test_report_shows_plan_type_and_land_status_row(self):
        """صف نوع المخطط (نوع البلوك) وحالة الأرض (رأي المهندس) في التقرير."""
        block = Type_block.objects.create(name="بلوك سكني")
        self.form.type_block = block
        self.form.save()
        report = report_masahi.objects.create(
            name="مساحي",
            form=self.form,
            opnine_eng="الأرض سليمة وقابلة للبناء",
            kml_file=SimpleUploadedFile("report.kml", b"<kml/>"),
        )

        html = render_to_string(
            "masha/outpu_report_masah_nah_to_moatn.html",
            {"xx": self.form, "masah": report},
        )

        self.assertIn("نوع المخطط: بلوك سكني", html)
        self.assertIn("حالة الأرض: الأرض سليمة وقابلة للبناء", html)

    def test_report_omits_applicant_details_and_keeps_owner_details(self):
        """التقرير لا يعرض بيانات مقدم الطلب بل بيانات المالك فقط."""
        self.form.name_wk = "مقدم الطلب المحذوف"
        self.form.phone_wk = "0777111111"
        self.form.card_id_wk = "APPLICANT-ID"
        self.form.name = "اسم المالك الظاهر"
        self.form.phone = "0777222222"
        self.form.card_id = "OWNER-ID"

        html = render_to_string(
            "masha/outpu_report_masah_nah_to_moatn.html",
            {"xx": self.form},
        )

        self.assertNotIn("اسم مقدم الطلب", html)
        for applicant_value in (
            self.form.name_wk,
            self.form.phone_wk,
            self.form.card_id_wk,
        ):
            self.assertNotIn(applicant_value, html)

        self.assertIn("اسم المالك", html)
        self.assertIn(self.form.name, html)
        self.assertIn(self.form.phone, html)
        self.assertIn(self.form.card_id, html)

    def test_report_shows_only_final_projection_dimensions(self):
        """التقرير يعرض الأبعاد النهائية دون عمود الكسر أو البعد الأولي."""
        html = render_to_string(
            "masha/outpu_report_masah_nah_to_moatn.html",
            {
                "f": [
                    Shift_form_hadod(
                        sh="شمال",
                        quantity="20",
                        quantity_fraction="25",
                        shar_atjah="جار",
                    ),
                    Shift_form_hadod(
                        sh="جنوب",
                        quantity="30",
                        shar_atjah="جار",
                    ),
                ]
            },
        )
        technical_table = html.split("البيانات الفنية للأرض", 1)[1].split(
            "</table>", 1
        )[0]

        self.assertIn("الأبعاد النهائية<br>حسب الإسقاط", technical_table)
        self.assertNotIn("الكسرات", technical_table)
        self.assertEqual(technical_table.count('class="label-cell"'), 6)
        self.assertNotIn("<td>20</td>", technical_table)
        self.assertNotIn("<td>25</td>", technical_table)
        self.assertIn("<td>20.25</td>", technical_table)
        self.assertIn("<td>30</td>", technical_table)

    def test_cannot_open_screen_of_another_mahfth(self):
        other = Mahfth.objects.create(name="مديرية ثانية")
        other_form = Form.objects.create(
            name="قطعة أخرى",
            mahfth=other,
            kml_file=SimpleUploadedFile("other.kml", b"<kml/>"),
        )
        response = self.client.get(
            reverse("masha:add_locatios_shift_to_report_masah", args=[other_form.pk])
        )
        self.assertEqual(response.status_code, 404)


class DesktopDatabaseSeedTests(TestCase):
    """بذرة EXE تُستخدم لأول إنشاء فقط، ولا تحل محل بيانات الجهاز."""

    @staticmethod
    def _import_desktop():
        import sys
        import types

        sys.modules.setdefault("webview", types.ModuleType("webview"))
        import desktop_django

        return desktop_django

    @staticmethod
    def _make_db(path, seed_id, names):
        import sqlite3

        connection = sqlite3.connect(path)
        try:
            with connection:
                connection.execute(
                    "CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)"
                )
                connection.executemany(
                    "INSERT INTO items (name) VALUES (?)",
                    [(name,) for name in names],
                )
                if seed_id is not None:
                    connection.execute(
                        "CREATE TABLE _erea_seed_info "
                        "(key TEXT PRIMARY KEY, value TEXT)"
                    )
                    connection.execute(
                        "INSERT INTO _erea_seed_info (key, value) "
                        "VALUES ('seed_id', ?)",
                        (seed_id,),
                    )
        finally:
            connection.close()

    @staticmethod
    def _db_names(path):
        import sqlite3

        connection = sqlite3.connect(path)
        try:
            return [
                row[0]
                for row in connection.execute(
                    "SELECT name FROM items ORDER BY id"
                )
            ]
        finally:
            connection.close()

    def test_existing_database_is_never_replaced_by_bundled_seed(self):
        import os
        import sqlite3
        import tempfile
        from unittest import mock

        desktop_django = self._import_desktop()

        with tempfile.TemporaryDirectory() as tmp:
            bundled = os.path.join(tmp, "bundled.sqlite3")
            current = os.path.join(tmp, "device.sqlite3")
            backup_dir = os.path.join(tmp, "backup")
            self._make_db(bundled, "seed_new", ["بيانات البناء"])
            self._make_db(
                current,
                "seed_old",
                ["سجل Device", "سجل آخر"],
            )

            with mock.patch.object(desktop_django, "IS_NETWORK_CLIENT", False), \
                 mock.patch.object(desktop_django, "IS_NETWORK_SERVER", False), \
                 mock.patch.object(desktop_django, "DATABASE_PATH", current), \
                 mock.patch.object(desktop_django, "INITIAL_DATABASE_PATH", bundled), \
                 mock.patch.object(desktop_django, "BACKUP_PATH", backup_dir), \
                 mock.patch.object(desktop_django, "_sqlite_backup") as backup, \
                 mock.patch.object(desktop_django.shutil, "copy2") as copy2, \
                 mock.patch.object(desktop_django, "write_log"):
                self.assertTrue(desktop_django.prepare_database())

            backup.assert_not_called()
            copy2.assert_not_called()
            self.assertEqual(
                self._db_names(current),
                ["سجل Device", "سجل آخر"],
            )
            self.assertFalse(os.path.exists(backup_dir))

            connection = sqlite3.connect(current)
            try:
                with connection:
                    connection.execute(
                        "INSERT INTO items (name) VALUES ('أدخلته بعد التثبيت')"
                    )
            finally:
                connection.close()

            with mock.patch.object(desktop_django, "DATABASE_PATH", current), \
                 mock.patch.object(desktop_django, "INITIAL_DATABASE_PATH", bundled), \
                 mock.patch.object(desktop_django, "write_log"):
                self.assertTrue(desktop_django.prepare_database())

            self.assertEqual(
                self._db_names(current),
                ["سجل Device", "سجل آخر", "أدخلته بعد التثبيت"],
            )

    def test_bundled_seed_is_copied_only_when_database_is_absent(self):
        import os
        import tempfile
        from unittest import mock

        desktop_django = self._import_desktop()
        with tempfile.TemporaryDirectory() as tmp:
            bundled = os.path.join(tmp, "bundled.sqlite3")
            current = os.path.join(tmp, "new-device.sqlite3")
            self._make_db(bundled, "seed_new", ["بيانات البناء"])

            with mock.patch.object(desktop_django, "IS_NETWORK_CLIENT", False), \
                 mock.patch.object(desktop_django, "DATABASE_PATH", current), \
                 mock.patch.object(desktop_django, "INITIAL_DATABASE_PATH", bundled), \
                 mock.patch.object(desktop_django, "write_log"):
                self.assertTrue(desktop_django.prepare_database())

            self.assertEqual(self._db_names(current), ["بيانات البناء"])


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class EngineerEditDirectoratePermissionTests(TestCase):
    """تعديل الأبعاد وبيانات التقرير: مديرية الطلب نفسها مديرية المهندس فقط.

    يغطي صفحتي المهندس:
    * ``search-page`` (تعديل بيانات التقرير) وما يحفظه: ``edit_report_ajax``.
    * ``serch_data_report_mashi_to_update`` (تعديل الأبعاد): ``edit_form_shifts_nah``.
    """

    def setUp(self):
        self.own_mahfth = Mahfth.objects.create(name="مديرية صنعاء")
        self.other_mahfth = Mahfth.objects.create(name="مديرية عدن")
        self.engineer = self._make_engineer("eng-own", self.own_mahfth)
        # شاشة تعديل بيانات التقرير تتطلب هذه الصلاحية أصلاً (user_passes_test).
        self.perm = Permission.objects.get(
            codename="add_shift_form_hadod",
            content_type__app_label="masha",
            content_type__model="shift_form_hadod",
        )
        self.engineer.user_permissions.add(self.perm)
        # أسباب الرفض التي تتحقق منها الشاشتان برقم ثابت.
        self.resone_shifts = Resone.objects.create(id=1, name="سبب الأبعاد")
        self.resone_report = Resone.objects.create(id=2, name="سبب التقرير")

        self.own_report_form = self._make_form("طلب تقرير صنعاء", self.own_mahfth)
        self._make_report(self.own_report_form, self.resone_report)
        self.other_report_form = self._make_form("طلب تقرير عدن", self.other_mahfth)
        self._make_report(self.other_report_form, self.resone_report)

        self.own_shifts_form = self._make_form("طلب أبعاد صنعاء", self.own_mahfth)
        self.own_shifts_report = self._make_report(
            self.own_shifts_form, self.resone_shifts
        )
        self.other_shifts_form = self._make_form("طلب أبعاد عدن", self.other_mahfth)
        self.other_shifts_report = self._make_report(
            self.other_shifts_form, self.resone_shifts
        )

        self.client.force_login(self.engineer)

    @staticmethod
    def _make_engineer(username, mahfth, is_staff=False):
        user = User.objects.create_user(
            username, password="pass12345", is_staff=is_staff
        )
        profile, _ = Profile.objects.get_or_create(user=user)
        profile.role = "مهندس مساحة"
        profile.mahfth = mahfth
        profile.save()
        return user

    @staticmethod
    def _make_form(name, mahfth, unit=None):
        return Form.objects.create(name=name, mahfth=mahfth, unit=unit)

    @staticmethod
    def _make_report(form, resone):
        return report_masahi.objects.create(
            name="مساحي",
            form=form,
            resone=resone,
            tr_masah=True,
            rafth_adarah_generl=True,
            kml_file=SimpleUploadedFile("report.kml", b"<kml/>"),
        )

    def _search_ids(self, url_name):
        response = self.client.get(reverse(url_name), {"q": "طلب"})
        self.assertEqual(response.status_code, 200, url_name)
        return {item["id"] for item in response.json()["results"]}

    def test_report_data_search_only_returns_own_directorate(self):
        ids = self._search_ids("masha:live_search_ajax_report")
        self.assertIn(self.own_report_form.id, ids)
        self.assertNotIn(self.other_report_form.id, ids)

    def test_dimensions_search_only_returns_own_directorate(self):
        ids = self._search_ids("masha:live_search_ajax_hadod_a")
        self.assertIn(self.own_shifts_form.id, ids)
        self.assertNotIn(self.other_shifts_form.id, ids)

    def test_legacy_form_without_mahfth_follows_its_unit_directorate(self):
        """طلب قديم بلا مديرية مباشرة: مديريته من وحدته، بنفس القاعدة."""
        own_unit = Unit.objects.create(name="وحدة صنعاء", mahfth=self.own_mahfth)
        other_unit = Unit.objects.create(name="وحدة عدن", mahfth=self.other_mahfth)
        legacy_own = self._make_form("طلب قديم صنعاء", None, unit=own_unit)
        legacy_other = self._make_form("طلب قديم عدن", None, unit=other_unit)

        ids = self._search_ids("masha:live_search_ajax_report")
        self.assertIn(legacy_own.id, ids)
        self.assertNotIn(legacy_other.id, ids)
        self.assertEqual(
            self.client.get(
                reverse("masha:edit_form_shifts_nah", args=[legacy_other.id])
            ).status_code,
            404,
        )

    def test_engineer_cannot_open_other_directorate_report_data_edit(self):
        response = self.client.get(
            reverse("masha:search_edit_form", args=[self.other_report_form.id])
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.get(
            reverse("masha:search_edit_form", args=[self.own_report_form.id])
        )
        self.assertEqual(response.status_code, 200)

    def test_engineer_cannot_open_other_directorate_dimensions_edit(self):
        response = self.client.get(
            reverse("masha:edit_form_shifts_nah", args=[self.other_shifts_form.id])
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.get(
            reverse("masha:edit_form_shifts_nah", args=[self.own_shifts_form.id])
        )
        self.assertEqual(response.status_code, 200)

    def test_engineer_cannot_save_other_directorate_report_data(self):
        response = self.client.post(
            reverse("masha:edit_report_ajax", args=[self.other_report_form.id]),
            {"name": "اسم معدّل"},
        )
        self.assertEqual(response.status_code, 404)
        self.other_report_form.refresh_from_db()
        self.assertEqual(self.other_report_form.name, "طلب تقرير عدن")

    def test_engineer_cannot_save_other_directorate_dimensions(self):
        response = self.client.post(
            reverse("masha:edit_form_shifts_nah", args=[self.other_shifts_form.id]),
            {},
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            Shift_form_hadod.objects.filter(form=self.other_shifts_form).count(), 0
        )
        self.other_shifts_report.refresh_from_db()
        self.assertTrue(self.other_shifts_report.rafth_adarah_generl)

    def test_engineer_cannot_open_or_save_report_data_after_head_rejection(self):
        """بعد رفض رئيس القسم: مهندس المديرية لا يفتح ولا يحفظ بيانات التقرير."""
        report = report_masahi.objects.get(form=self.own_report_form)
        report.rafth_adarah_generl_by_manager_mahfth = True
        report.save()

        response = self.client.get(
            reverse("masha:search_edit_form", args=[self.own_report_form.id])
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("masha:search_page"))

        response = self.client.post(
            reverse("masha:edit_report_ajax", args=[self.own_report_form.id]),
            {"name": "اسم معدّل"},
        )
        self.assertEqual(response.status_code, 403)
        self.own_report_form.refresh_from_db()
        self.assertEqual(self.own_report_form.name, "طلب تقرير صنعاء")

    def test_system_manager_can_fully_edit_report_data_after_head_rejection(self):
        """مدير النظام يرى شاشة تعديل بيانات التقرير كاملة ويحفظ بعد الرفض."""
        report = report_masahi.objects.get(form=self.own_report_form)
        report.rafth_adarah_generl_by_manager_mahfth = True
        report.save()
        admin = User.objects.create_superuser(
            "admin-head-rejected", "admin@example.com", "pass12345"
        )
        self.client.force_login(admin)

        response = self.client.get(
            reverse("masha:search_edit_form", args=[self.own_report_form.id])
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse("masha:edit_report_ajax", args=[self.own_report_form.id]),
            {"name": "تعديل مدير النظام"},
        )
        self.assertEqual(response.status_code, 200)
        self.own_report_form.refresh_from_db()
        self.assertEqual(self.own_report_form.name, "تعديل مدير النظام")

    def test_engineer_can_save_report_data_in_allowed_rejection_state(self):
        """الحالة المسموحة العادية (رفض بسبب بيانات التقرير): الحفظ يعمل."""
        response = self.client.post(
            reverse("masha:edit_report_ajax", args=[self.own_report_form.id]),
            {"name": "اسم معدّل"},
        )
        self.assertEqual(response.status_code, 200)
        self.own_report_form.refresh_from_db()
        self.assertEqual(self.own_report_form.name, "اسم معدّل")

    def test_engineer_can_save_dimensions_of_own_directorate(self):
        shift = Shift_form_hadod.objects.create(
            form=self.own_shifts_form,
            report_masahi=self.own_shifts_report,
            sh="شمال",
            quantity="20",
            shar_atjah="جار",
            number_strate="",
        )
        data = {
            "form-TOTAL_FORMS": "1",
            "form-INITIAL_FORMS": "1",
            "form-MIN_NUM_FORMS": "0",
            "form-MAX_NUM_FORMS": "1000",
            "form-0-id": str(shift.pk),
            "form-0-sh": "شمال",
            "form-0-quantity": "25",
            "form-0-shar_atjah": "جار",
            "form-0-type_street": "",
            "form-0-width_street": "",
            "form-0-number_strate": "",
        }
        response = self.client.post(
            reverse("masha:edit_form_shifts_nah", args=[self.own_shifts_form.id]),
            data,
        )
        self.assertEqual(response.status_code, 302)
        shift.refresh_from_db()
        self.assertEqual(shift.quantity, "25")
        self.own_shifts_report.refresh_from_db()
        self.assertFalse(self.own_shifts_report.rafth_adarah_generl)

    def test_engineer_linked_by_city_name_can_edit_own_directorate_dimensions(self):
        """مهندس مديريته مربوطة بمدينته اسماً فقط يعدّل أبعاد مديريته نفسها.

        يشمل المسار كاملاً: بحث الأبعاد، قائمة التقارير المرفوضة (مدخل
        التعديل)، فتح ``edit_form_shifts_nah`` وحفظه — وتبقى مديرية أخرى
        محجوبة في كل خطوة.
        """
        city_engineer = User.objects.create_user(
            "eng-city", password="pass12345"
        )
        profile, _ = Profile.objects.get_or_create(user=city_engineer)
        profile.role = "مهندس مساحة"
        profile.mahfth = None
        profile.city = City.objects.create(city="صنعاء", phone_number="1")
        profile.save()
        self.client.force_login(city_engineer)

        ids = self._search_ids("masha:live_search_ajax_hadod_a")
        self.assertIn(self.own_shifts_form.id, ids)
        self.assertNotIn(self.other_shifts_form.id, ids)

        response = self.client.get(
            reverse("masha:show_report_nah_by_manager_rafth")
        )
        self.assertEqual(response.status_code, 200)
        report_ids = set(
            response.context["print_report_x"].values_list("id", flat=True)
        )
        self.assertIn(self.own_shifts_report.id, report_ids)
        self.assertNotIn(self.other_shifts_report.id, report_ids)

        dashboard = self.client.get(reverse("masha:show_astmrat"))
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.context["rafth_ald"], 2)

        response = self.client.get(
            reverse("masha:edit_form_shifts_nah", args=[self.own_shifts_form.id])
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.get(
            reverse(
                "masha:edit_form_shifts_nah", args=[self.other_shifts_form.id]
            )
        )
        self.assertEqual(response.status_code, 404)

        shift = Shift_form_hadod.objects.create(
            form=self.own_shifts_form,
            report_masahi=self.own_shifts_report,
            sh="شمال",
            quantity="20",
            shar_atjah="جار",
            number_strate="",
        )
        data = {
            "form-TOTAL_FORMS": "1",
            "form-INITIAL_FORMS": "1",
            "form-MIN_NUM_FORMS": "0",
            "form-MAX_NUM_FORMS": "1000",
            "form-0-id": str(shift.pk),
            "form-0-sh": "شمال",
            "form-0-quantity": "25",
            "form-0-shar_atjah": "جار",
            "form-0-type_street": "",
            "form-0-width_street": "",
            "form-0-number_strate": "",
        }
        response = self.client.post(
            reverse("masha:edit_form_shifts_nah", args=[self.own_shifts_form.id]),
            data,
        )
        self.assertEqual(response.status_code, 302)
        shift.refresh_from_db()
        self.assertEqual(shift.quantity, "25")
        self.own_shifts_report.refresh_from_db()
        self.assertFalse(self.own_shifts_report.rafth_adarah_generl)

    def test_dimensions_search_marks_only_editable_forms(self):
        """رابط تعديل الأبعاد يظهر فقط للطلب ذي التقرير المرفوض بسبب (1)."""
        response = self.client.get(
            reverse("masha:live_search_ajax_hadod_a"), {"q": "طلب"}
        )
        self.assertEqual(response.status_code, 200)
        flags = {
            item["id"]: item["can_edit_dimensions"]
            for item in response.json()["results"]
        }
        self.assertTrue(flags[self.own_shifts_form.id])
        self.assertFalse(flags[self.own_report_form.id])

    def test_report_search_marks_only_editable_forms(self):
        """رابط تعديل بيانات التقرير يظهر فقط للطلب في حالته المسموحة."""
        response = self.client.get(
            reverse("masha:live_search_ajax_report"), {"q": "طلب"}
        )
        self.assertEqual(response.status_code, 200)
        flags = {
            item["id"]: item["can_edit_report"]
            for item in response.json()["results"]
        }
        self.assertTrue(flags[self.own_report_form.id])
        self.assertFalse(flags[self.own_shifts_form.id])

    def test_dashboard_autoloads_rejected_reports_and_counts_own(self):
        """لوحة المهندس تحمل قائمة المرفوضة تلقائياً (لا تظهر فارغة بعد الحفظ)."""
        response = self.client.get(reverse("masha:show_astmrat"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'loadContent(null, "/show_report_nah_by_manager_rafth")',
        )
        self.assertEqual(response.context["rafth_ald"], 2)

    def test_engineer_can_open_and_save_rejected_report_regardless_of_name_or_tr_masah(self):
        """المرفوض بسبب (2) يظهر لمهندس مديريته ويعدّله ولو تغيّر اسمه/ترحيله.

        يظهر في «الطلبات المرفوضة»، ويُفتح في تعديل بيانات التقرير ويُحفظ؛
        وبعد الحفظ يُرفع علم الرفض فيختفي من قائمة المرفوضة ويدخل قائمة
        اعتماد المدير.
        """
        form = self._make_form("طلب مرفوض صنعاء", self.own_mahfth)
        report = report_masahi.objects.create(
            name="تقرير آخر",
            form=form,
            resone=self.resone_report,
            tr_masah=False,
            rafth_adarah_generl=True,
            kml_file=SimpleUploadedFile("report.kml", b"<kml/>"),
        )

        response = self.client.get(
            reverse("masha:show_report_nah_by_manager_rafth")
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            report.id,
            set(response.context["print_report_x"].values_list("id", flat=True)),
        )

        response = self.client.get(
            reverse("masha:search_edit_form", args=[form.id])
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse("masha:edit_report_ajax", args=[form.id]),
            {"name": "بيانات معدلة"},
        )
        self.assertEqual(response.status_code, 200)
        form.refresh_from_db()
        report.refresh_from_db()
        self.assertEqual(form.name, "بيانات معدلة")
        self.assertFalse(report.rafth_adarah_generl)

        response = self.client.get(
            reverse("masha:show_report_nah_by_manager_rafth")
        )
        self.assertNotIn(
            report.id,
            set(response.context["print_report_x"].values_list("id", flat=True)),
        )

    def test_engineer_role_without_permission_can_open_report_edit(self):
        """دور مهندس المساحة يكفي لدخول تعديل بيانات التقرير بلا صلاحية مباشرة."""
        engineer = self._make_engineer("eng-no-perm", self.own_mahfth)
        self.client.force_login(engineer)
        response = self.client.get(
            reverse("masha:search_edit_form", args=[self.own_report_form.id])
        )
        self.assertEqual(response.status_code, 200)

    def test_engineer_invalid_dimensions_post_rerenders_with_errors(self):
        """إدخال خاطئ في الأبعاد يعيد الصفحة بأخطائها بدل خطأ خادم."""
        shift = Shift_form_hadod.objects.create(
            form=self.own_shifts_form,
            report_masahi=self.own_shifts_report,
            sh="شمال",
            quantity="20",
            shar_atjah="جار",
            number_strate="",
        )
        data = {
            "form-TOTAL_FORMS": "1",
            "form-INITIAL_FORMS": "1",
            "form-MIN_NUM_FORMS": "0",
            "form-MAX_NUM_FORMS": "1000",
            "form-0-id": str(shift.pk),
            "form-0-sh": "شمال",
            "form-0-quantity": "abc",
            "form-0-shar_atjah": "جار",
            "form-0-type_street": "",
            "form-0-width_street": "",
            "form-0-number_strate": "",
        }
        response = self.client.post(
            reverse("masha:edit_form_shifts_nah", args=[self.own_shifts_form.id]),
            data,
        )
        self.assertEqual(response.status_code, 200)
        shift.refresh_from_db()
        self.assertEqual(shift.quantity, "20")
        self.own_shifts_report.refresh_from_db()
        self.assertTrue(self.own_shifts_report.rafth_adarah_generl)

    def test_staff_engineer_without_directorate_cannot_search_or_edit(self):
        """مهندس is_staff بلا مديرية مربوطة لا يتجاوز مديريته (لا توجد له أصلاً)."""
        staff_engineer = self._make_engineer("eng-staff", None, is_staff=True)
        staff_engineer.user_permissions.add(self.perm)
        self.client.force_login(staff_engineer)

        for url_name in (
            "masha:live_search_ajax_report",
            "masha:live_search_ajax_hadod_a",
        ):
            response = self.client.get(reverse(url_name), {"q": "طلب"})
            self.assertEqual(response.status_code, 200, url_name)
            self.assertEqual(response.json()["results"], [], url_name)

        self.assertEqual(
            self.client.get(
                reverse(
                    "masha:search_edit_form", args=[self.own_report_form.id]
                )
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse(
                    "masha:edit_form_shifts_nah",
                    args=[self.own_shifts_form.id],
                )
            ).status_code,
            404,
        )
        response = self.client.post(
            reverse("masha:edit_report_ajax", args=[self.own_report_form.id]),
            {"name": "اسم معدّل"},
        )
        self.assertEqual(response.status_code, 404)
        self.own_report_form.refresh_from_db()
        self.assertEqual(self.own_report_form.name, "طلب تقرير صنعاء")

    def test_superuser_search_still_sees_all_directorates(self):
        admin = User.objects.create_superuser(
            "admin-edit", "admin@example.com", "pass12345"
        )
        self.client.force_login(admin)
        ids = self._search_ids("masha:live_search_ajax_report")
        self.assertIn(self.own_report_form.id, ids)
        self.assertIn(self.other_report_form.id, ids)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class CoordinatorEditDirectoratePermissionTests(TestCase):
    """تعديل بيانات الطلب للمنسق: مديرية الطلب نفسها مديرية المنسق فقط.

    يغطي صفحتي منسق القسم:
    * ``search_page_talb`` (استشارة): بحث ``live_search_ajax``، فتح
      ``search_edit_form_talb``، وحفظ ``edit_form_talb``.
    * ``serch_page_talb_bana`` (بناء/ترخيص): بحث ``live_search_ajax_bana``،
      فتح ``search_edit_form_talb_bana``، وحفظ ``update_request``.
    """

    def setUp(self):
        self.own_mahfth = Mahfth.objects.create(name="مديرية صنعاء")
        self.other_mahfth = Mahfth.objects.create(name="مديرية عدن")
        self.coordinator = self._make_coordinator("coord-own", self.own_mahfth)
        self.typ_doc = typ.objects.create(name="وثيقة اختبار")
        self.astmrah = AStmrah.objects.create(name="استمارة اختبار")

        self.own_talb_form = self._make_form(
            "طلب استشارة صنعاء", self.own_mahfth, "استشارة"
        )
        self.other_talb_form = self._make_form(
            "طلب استشارة عدن", self.other_mahfth, "استشارة"
        )
        self.own_bana_form = self._make_form(
            "طلب بناء صنعاء",
            self.own_mahfth,
            "اصدار تقرير مساحي بغرض الترخيص",
        )
        self.other_bana_form = self._make_form(
            "طلب بناء عدن",
            self.other_mahfth,
            "اصدار تقرير مساحي بغرض الترخيص",
        )

        self.client.force_login(self.coordinator)

    @staticmethod
    def _make_coordinator(username, mahfth, is_staff=False):
        user = User.objects.create_user(
            username, password="pass12345", is_staff=is_staff
        )
        profile, _ = Profile.objects.get_or_create(user=user)
        profile.role = "منسق قسم مساحة"
        profile.mahfth = mahfth
        profile.save()
        return user

    @staticmethod
    def _make_form(name, mahfth, hidden_ansh_hdm):
        return Form.objects.create(
            name=name,
            name_wk=name,
            mahfth=mahfth,
            hidden_ansh_hdm=hidden_ansh_hdm,
            saft_sahb_talab="صاحب الطلب",
            streat_name="",
            content="",
            resone_refth="",
            typ_aqur="",
            service_bana="",
        )

    def _search_ids(self, url_name):
        response = self.client.get(reverse(url_name), {"q": "طلب"})
        self.assertEqual(response.status_code, 200, url_name)
        return {item["id"] for item in response.json()["results"]}

    def test_talb_search_only_returns_own_directorate(self):
        ids = self._search_ids("masha:live_search_ajax")
        self.assertIn(self.own_talb_form.id, ids)
        self.assertNotIn(self.other_talb_form.id, ids)

    def test_bana_search_only_returns_own_directorate(self):
        ids = self._search_ids("masha:live_search_ajax_bana")
        self.assertIn(self.own_bana_form.id, ids)
        self.assertNotIn(self.other_bana_form.id, ids)

    def test_coordinator_cannot_open_other_directorate_talb_edit(self):
        response = self.client.get(
            reverse("masha:search_edit_form_talb", args=[self.other_talb_form.id])
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.get(
            reverse("masha:search_edit_form_talb", args=[self.own_talb_form.id])
        )
        self.assertEqual(response.status_code, 200)

    def test_coordinator_cannot_open_other_directorate_bana_edit(self):
        response = self.client.get(
            reverse(
                "masha:search_edit_form_talb_bana",
                args=[self.other_bana_form.id],
            )
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.get(
            reverse(
                "masha:search_edit_form_talb_bana", args=[self.own_bana_form.id]
            )
        )
        self.assertEqual(response.status_code, 200)

    def test_coordinator_cannot_save_other_directorate_talb(self):
        response = self.client.post(
            reverse("masha:edit_form_talb", args=[self.other_talb_form.id]),
            {
                "card_id": "1",
                "name": "اسم معدّل",
                "phone": "1",
                "typ": "وثيقة اختبار",
            },
        )
        self.assertEqual(response.status_code, 404)
        self.other_talb_form.refresh_from_db()
        self.assertEqual(self.other_talb_form.name, "طلب استشارة عدن")

    def test_coordinator_can_save_talb_of_own_directorate(self):
        response = self.client.post(
            reverse("masha:edit_form_talb", args=[self.own_talb_form.id]),
            {
                "card_id": "123",
                "name": "اسم معدّل",
                "name_wk": "اسم معدّل",
                "phone": "777000000",
                "phone_wk": "",
                "card_id_wk": "",
                "ansh_hdm": "",
                "vald_document": "",
                "year": "",
                "month_a": "",
                "typ": "وثيقة اختبار",
                "streat_name": "",
                "streat_name_gr": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.own_talb_form.refresh_from_db()
        self.assertEqual(self.own_talb_form.name, "اسم معدّل")

    def test_coordinator_cannot_save_other_directorate_bana(self):
        response = self.client.post(
            reverse("masha:update_request", args=[self.other_bana_form.id]),
            {
                "list_form": "صاحب الطلب",
                "ansh_hdm": "استمارة اختبار",
                "type_document": "وثيقة اختبار",
                "mderah": str(self.other_mahfth.id),
                "card_id": "1",
                "phone": "1",
                "name": "اسم معدّل",
            },
        )
        self.assertEqual(response.status_code, 404)
        self.other_bana_form.refresh_from_db()
        self.assertEqual(self.other_bana_form.name, "طلب بناء عدن")

    def test_coordinator_linked_by_city_name_can_edit_own_directorate_bana(self):
        """منسق مديريته مربوطة بالمدينة اسماً فقط يعدّل طلبات مديريته نفسها.

        سابقاً كان الربط المباشر (FK) شرطاً وحيداً فلا تظهر صفحة التعديل
        ولا نتائج البحث لهذا المنسق رغم تطابق الاسم، ولا يبقى إلا مدير النظام.
        """
        city_user = User.objects.create_user(
            "coord-city", password="pass12345"
        )
        profile, _ = Profile.objects.get_or_create(user=city_user)
        profile.role = "منسق قسم مساحة"
        profile.mahfth = None
        profile.city = City.objects.create(city="صنعاء", phone_number="1")
        profile.save()
        self.client.force_login(city_user)

        ids = self._search_ids("masha:live_search_ajax_bana")
        self.assertIn(self.own_bana_form.id, ids)
        self.assertNotIn(self.other_bana_form.id, ids)

        response = self.client.get(
            reverse(
                "masha:search_edit_form_talb_bana", args=[self.own_bana_form.id]
            )
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.get(
            reverse(
                "masha:search_edit_form_talb_bana",
                args=[self.other_bana_form.id],
            )
        )
        self.assertEqual(response.status_code, 404)

        response = self.client.post(
            reverse("masha:update_request", args=[self.own_bana_form.id]),
            {
                "list_form": "صاحب الطلب",
                "ansh_hdm": "استمارة اختبار",
                "type_document": "وثيقة اختبار",
                "mderah": str(self.own_mahfth.id),
                "card_id": "123",
                "phone": "777000000",
                "name": "اسم معدّل بالمدينة",
                "streat_name": "",
                "streat_name_gr": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.own_bana_form.refresh_from_db()
        self.assertEqual(self.own_bana_form.name, "اسم معدّل بالمدينة")

    def test_coordinator_can_save_bana_of_own_directorate(self):
        response = self.client.post(
            reverse("masha:update_request", args=[self.own_bana_form.id]),
            {
                "list_form": "صاحب الطلب",
                "ansh_hdm": "استمارة اختبار",
                "type_document": "وثيقة اختبار",
                "mderah": str(self.own_mahfth.id),
                "card_id": "123",
                "phone": "777000000",
                "name": "اسم معدّل",
                "streat_name": "",
                "streat_name_gr": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.own_bana_form.refresh_from_db()
        self.assertEqual(self.own_bana_form.name, "اسم معدّل")
        self.assertEqual(self.own_bana_form.mahfth_id, self.own_mahfth.id)

    def test_staff_coordinator_without_directorate_cannot_search_or_edit(self):
        """منسق is_staff بلا مديرية مربوطة لا يتجاوز مديريته (لا توجد له أصلاً)."""
        staff_coordinator = self._make_coordinator(
            "coord-staff", None, is_staff=True
        )
        self.client.force_login(staff_coordinator)

        for url_name in ("masha:live_search_ajax", "masha:live_search_ajax_bana"):
            response = self.client.get(reverse(url_name), {"q": "طلب"})
            self.assertEqual(response.status_code, 200, url_name)
            self.assertEqual(response.json()["results"], [], url_name)

        self.assertEqual(
            self.client.get(
                reverse(
                    "masha:search_edit_form_talb", args=[self.own_talb_form.id]
                )
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse(
                    "masha:search_edit_form_talb_bana",
                    args=[self.own_bana_form.id],
                )
            ).status_code,
            404,
        )
        response = self.client.post(
            reverse("masha:edit_form_talb", args=[self.own_talb_form.id]),
            {"card_id": "1", "name": "x", "phone": "1", "typ": "وثيقة اختبار"},
        )
        self.assertEqual(response.status_code, 404)
        self.own_talb_form.refresh_from_db()
        self.assertEqual(self.own_talb_form.name, "طلب استشارة صنعاء")

    def test_superuser_search_still_sees_all_directorates(self):
        admin = User.objects.create_superuser(
            "admin-coord", "admin@example.com", "pass12345"
        )
        self.client.force_login(admin)
        talb_ids = self._search_ids("masha:live_search_ajax")
        self.assertIn(self.own_talb_form.id, talb_ids)
        self.assertIn(self.other_talb_form.id, talb_ids)
        bana_ids = self._search_ids("masha:live_search_ajax_bana")
        self.assertIn(self.own_bana_form.id, bana_ids)
        self.assertIn(self.other_bana_form.id, bana_ids)
