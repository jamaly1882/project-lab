"""
أدوات مساعدة لربط المستخدم بالمديرية (جدول Mahfth) وتقييد البيانات المعروضة.

القاعدة:
    * مدير النظام (superuser / staff) يرى جميع المديريات.
    * المستخدم العادي يرى مديريته فقط (المحددة في ملفه الشخصي Profile.mahfth).
"""

from django.db.models import Q

from .models import Form, report_masahi

# أسماء الحقول في نموذج report_masahi التي تشير إلى المديرية
REPORT_MAHFTH_FIELDS = ("mahfth", "form__mahfth")

# أدوار قسم/إدارة المساحة (نفس القيم الموجودة في accounts.Profile.ROLE_CHOICES)
ROLE_DEPARTMENT_HEAD = "رئيس قسم مساحة"
ROLE_SURVEY_ENGINEER = "مهندس مساحة"
ROLE_DEPARTMENT_COORDINATOR = "منسق قسم مساحة"
ROLE_AREA_MANAGER = "مدير إدارة المساحة"

# الصفحة الرئيسية (البروفايل) الخاصة بكل دور بعد تسجيل الدخول
ROLE_HOME_URL_NAMES = {
    ROLE_DEPARTMENT_HEAD: "masha:show_manager_masah_nah",
    ROLE_SURVEY_ENGINEER: "masha:show_astmrat",
    ROLE_DEPARTMENT_COORDINATOR: "masha:interface",
    ROLE_AREA_MANAGER: "masha:screen_adrat_ver",
}


def get_user_role(user):
    """دور المستخدم من ملفه الشخصي (نص فارغ عند عدم وجود دور)."""
    if user is None or not getattr(user, "is_authenticated", False):
        return ""
    profile = getattr(user, "profile", None)
    if profile is None:
        return ""
    return (getattr(profile, "role", "") or "").strip()


def role_home_url_name(user):
    """اسم رابط الصفحة الرئيسية الخاصة بدور المستخدم أو None."""
    return ROLE_HOME_URL_NAMES.get(get_user_role(user))


def is_area_manager(user):
    """مدير إدارة المساحة: مسؤول عن الإدارة كلها ولا يرتبط بمديرية واحدة."""
    return get_user_role(user) == ROLE_AREA_MANAGER


def get_user_mahfth(user):
    """إرجاع كائن المديرية الخاص بالمستخدم أو None.

    الأولوية:
        1) Profile.mahfth  (الحقل الجديد)
        2) Profile.city.mahfth  (الحقل القديم للتوافق مع البيانات السابقة)
    """
    if user is None or not user.is_authenticated:
        return None

    if user.is_superuser:
        return None

    profile = getattr(user, "profile", None)
    if profile is None:
        return None

    if profile.mahfth_id:
        return profile.mahfth

    city = getattr(profile, "city", None)
    if city is not None and city.mahfth_id:
        return city.mahfth

    return None


def is_global_mahfth_manager(user):
    """True only for global admins, not staff accounts assigned to a district."""
    if user is None or not user.is_authenticated:
        return False
    if is_area_manager(user):
        return True
    return user.is_superuser or (user.is_staff and get_user_mahfth(user) is None)


def filter_queryset_by_mahfth(queryset, user, field="mahfth"):
    """تقييد الـ queryset بمديرية المستخدم المرتبط بها، بما في ذلك الموظف المعيّن.

    يقبل field مساراً واحداً أو عدة مسارات بديلة، ويدعم الـ queryset
    المقطّع بإعادة تطبيق الحد بعد فلترة المديرية.
    """
    if user is None or not user.is_authenticated:
        return queryset.none()
    if user.is_superuser or is_area_manager(user):
        # مدير إدارة المساحة يرى معاملات جميع المديريات.
        return queryset

    mahfth = get_user_mahfth(user)
    # A staff account explicitly tied to a district (for example, a department
    # head) is district-scoped too. Unassigned staff remain global administrators.
    if user.is_staff and mahfth is None:
        return queryset
    if mahfth is None:
        return queryset.none()

    fields = (field,) if isinstance(field, str) else tuple(field)
    scope_filter = Q(**{fields[0]: mahfth})
    # Treat later paths as legacy fallbacks only when the primary relation is empty.
    # This prevents an inconsistent secondary relation from overriding a direct
    # assignment to a different district.
    for path in fields[1:]:
        scope_filter |= Q(**{f"{fields[0]}__isnull": True, path: mahfth})

    if queryset.query.is_sliced:
        low = queryset.query.low_mark
        high = queryset.query.high_mark
        base = queryset.all()
        base.query.clear_limits()
        return base.filter(scope_filter)[low:high]

    return queryset.filter(scope_filter)


def filter_forms(queryset, user):
    """تقييد النماذج بمديرية المستخدم، حتى للبيانات القديمة ذات الربط غير المباشر."""
    return filter_queryset_by_mahfth(
        queryset,
        user,
        field=("mahfth", "unit__mahfth"),
    )


def filter_reports(queryset, user):
    """تقييد التقارير بمديرية النموذج أو الوحدة/القطاع المرتبط به."""
    return filter_queryset_by_mahfth(
        queryset,
        user,
        field=(
            "form__mahfth",
            "form__unit__mahfth",
        ),
    )


def filter_shift_forms(queryset, user):
    """تقييد صور حدود المساحة بمديرية Form أو Report المرتبط بها."""

    return filter_queryset_by_mahfth(
        queryset,
        user,
        field=(
            "form__mahfth",
            "form__unit__mahfth",
            "report_masahi__form__mahfth",
            "report_masahi__form__unit__mahfth",
        ),
    )


def filter_mahther_lines(queryset, user):
    """تقييد صور خطوط المساحة بوحدة ومديرية الوحدة المرتبطة بها."""

    return filter_queryset_by_mahfth(
        queryset,
        user,
        field=("unit__mahfth",),
    )


def visible_mahfth_list(user):
    """قائمة المديريات التي يحق للمستخدم رؤيتها (للقوائم المنسدلة)."""
    from .models import Mahfth

    if user is None or not user.is_authenticated:
        return Mahfth.objects.none()
    if user.is_superuser or is_area_manager(user):
        return Mahfth.objects.all()

    mahfth = get_user_mahfth(user)
    if user.is_staff and mahfth is None:
        return Mahfth.objects.all()
    if mahfth is None:
        return Mahfth.objects.none()
    return Mahfth.objects.filter(id=mahfth.id)


def resolve_mahfth_for_user(user, mahfth_id):
    """تحديد المديرية المسموح بها عند إنشاء/تعديل البيانات.

    * المشرف العام أو الموظف غير المرتبط بمديرية: يستطيع اختيار أي مديرية.
    * المستخدم المرتبط بمديرية، بما فيه رئيس القسم: يُجبَر على مديريته.

    يرجع (mahfth, error_message).
    """
    from .models import Mahfth

    if user is None or not user.is_authenticated:
        return None, "يجب تسجيل الدخول أولاً."

    my_mahfth = get_user_mahfth(user)

    # Superusers, and staff accounts without a district assignment, are global
    # administrators. Staff accounts assigned to a district follow the same
    # district boundary as other users.
    if is_area_manager(user) or user.is_superuser or (user.is_staff and my_mahfth is None):
        if not mahfth_id:
            return None, "يجب تحديد المديرية."
        try:
            return Mahfth.objects.get(id=mahfth_id), None
        except (Mahfth.DoesNotExist, ValueError, TypeError):
            return None, "المديرية المحددة غير موجودة."

    if my_mahfth is None:
        # لا ربط مباشر: يُقبل الربط بالاسم عبر مدينة المستخدم إذا طابقت
        # اسم المديرية المطلوبة — حتى لا يُحجب مهندس المديرية نفسها عن التعديل.
        requested = _get_mahfth_by_id(mahfth_id) if mahfth_id else None
        if requested is not None and user_mahfth_matches(user, requested):
            return requested, None
        return None, "لم يتم ربط حسابك بأي مديرية، راجع مدير النظام."

    return my_mahfth, None


def get_user_city(user):
    """إرجاع «مدينة» المستخدم من ملفه الشخصي (إن وجدت)."""
    if user is None or not user.is_authenticated:
        return None

    profile = getattr(user, "profile", None)
    if profile is None:
        return None

    return getattr(profile, "city", None)


def form_directorate_id(form):
    """معرّف مديرية الطلب (Form.mahfth).

    للبيانات القديمة التي لا تحمل مديرية مباشرة على الطلب، تُستخدم مديرية
    الوحدة المرتبطة به كبديل — تماماً كما في ``filter_forms``. عندما لا توجد
    مديرية بأيٍّ من الطريقين يُرجَع None فلا يطابق أي مهندس.
    """
    if form is None:
        return None
    if getattr(form, "mahfth_id", None):
        return form.mahfth_id
    if getattr(form, "unit_id", None):
        unit = getattr(form, "unit", None)
        return getattr(unit, "mahfth_id", None) if unit is not None else None
    return None


def _can_edit_any_mahfth(user):
    """هل يمكن للمستخدم تعديل طلبات أي مديرية (لا مديريته فقط)؟

    مدير النظام ومدير إدارة المساحة عامّان على النظام كله. أما حساب الموظف
    (is_staff) الذي لا مديرية مربوطة به فعامّ فقط عندما لا يحمل دوراً من
    أدوار الأقسام؛ فصاحب الدور (مهندس/رئيس/منسق) مقيّد بمديريته دائماً ولا
    يستفيد من استثناء «الموظف بلا مديرية» الذي تتمتع به الحسابات القديمة.
    """
    if user is None or not user.is_authenticated:
        return False
    if user.is_superuser or is_area_manager(user):
        return True
    return bool(
        user.is_staff
        and not get_user_role(user)
        and get_user_mahfth(user) is None
    )


def _normalize_directorate_name(name):
    """توحيد اسم المديرية لمقارنة الاسماء: تجريد «مديرية/مدينة» والمسافات."""
    text = (name or "").strip()
    for prefix in ("مديرية ", "مدينة ", "مديرية", "مدينة"):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
            break
    return text


def _user_city_directorate_names(user):
    """أسماء مديرية المستخدم من مدينة ملفه عندما لا يوجد ربط مباشر بها.

    حسابات قديمة كثيرة مربوطة بمدينة نصية (City.city) دون ربط مباشر
    بمديرية، فلا يظهر لها التعديل رغم أن اسم مدينتها هو اسم المديرية نفسها.
    """
    city = get_user_city(user)
    raw = (getattr(city, "city", "") or "").strip() if city is not None else ""
    if not raw:
        return []
    core = _normalize_directorate_name(raw)
    names = {raw}
    if core:
        names.update({core, f"مديرية {core}", f"مدينة {core}"})
    return list(names)


def _form_directorate_name(form):
    """اسم مديرية الطلب (المباشرة أو عبر الوحدة للبيانات القديمة)."""
    if form is None:
        return ""
    mahfth = getattr(form, "mahfth", None) if getattr(form, "mahfth_id", None) else None
    if mahfth is None and getattr(form, "unit_id", None):
        unit = getattr(form, "unit", None)
        mahfth = getattr(unit, "mahfth", None) if unit is not None else None
    return (getattr(mahfth, "name", "") or "") if mahfth is not None else ""


def _get_mahfth_by_id(mahfth_id):
    """جلب مديرية بالمعرّف أو None عند عدم وجودها/خطأ في القيمة."""
    from .models import Mahfth

    try:
        return Mahfth.objects.get(id=mahfth_id)
    except (Mahfth.DoesNotExist, ValueError, TypeError):
        return None


def user_mahfth_matches(user, mahfth):
    """هل المديرية المعطاة هي مديرية المستخدم نفسها؟

    بالمعرّف عند وجود ربط مباشر، وإلا بمقارنة الاسم الموحّد مع اسم
    مدينة المستخدم — لمهندس/منسق المديرية نفسه المربوط بالمدينة اسماً.
    """
    if user is None or not user.is_authenticated or mahfth is None:
        return False
    mine = get_user_mahfth(user)
    if mine is not None:
        return mine.id == mahfth.id
    city_names = {
        _normalize_directorate_name(name)
        for name in _user_city_directorate_names(user)
    }
    return _normalize_directorate_name(getattr(mahfth, "name", "")) in city_names


def user_can_edit_form(user, form):
    """صلاحية تعديل طلب بعينه: مديرية الطلب هي نفس مديرية المستخدم.

    تُستخدم في شاشات تعديل المهندس (الأبعاد وبيانات التقرير): لا يعدّل
    المهندس إلا طلبات مديريته، ومن لا مديرية مربوطة به لا يعدّل شيئاً.
    عند غياب الربط المباشر بمديرية يُقبل تطابق الاسم مع مدينة المستخدم.
    """
    if form is None or user is None or not user.is_authenticated:
        return False
    if _can_edit_any_mahfth(user):
        return True
    mahfth = get_user_mahfth(user)
    if mahfth is not None:
        return form_directorate_id(form) == mahfth.id
    city_names = {
        _normalize_directorate_name(name)
        for name in _user_city_directorate_names(user)
    }
    form_name = _normalize_directorate_name(_form_directorate_name(form))
    return bool(form_name) and form_name in city_names


def filter_forms_for_edit(queryset, user):
    """تقييد نتائج البحث في شاشات التعديل بمديرية المستخدم نفسها.

    يشبه ``filter_forms`` إلا أن حسابات الأدوار (ومنها المهندس) لا تتجاوز
    مديريتها حتى لو كانت is_staff بلا مديرية مربوطة — عندها لا تظهر نتائج.
    """
    if user is None or not user.is_authenticated:
        return queryset.none()
    if _can_edit_any_mahfth(user):
        return queryset

    mahfth = get_user_mahfth(user)
    if mahfth is not None:
        scope_filter = Q(mahfth=mahfth) | Q(
            mahfth__isnull=True, unit__mahfth=mahfth
        )
    else:
        # لا ربط مباشر بمديرية: تُطابَق مديرية الطلب باسم مدينة المستخدم
        # حتى يظهر التعديل لمهندس/منسق المديرية نفسها ولا يبقى لمدير النظام وحده.
        names = _user_city_directorate_names(user)
        if not names:
            return queryset.none()
        scope_filter = Q(mahfth__name__in=names) | Q(
            mahfth__isnull=True, unit__mahfth__name__in=names
        )

    if queryset.query.is_sliced:
        low = queryset.query.low_mark
        high = queryset.query.high_mark
        base = queryset.all()
        base.query.clear_limits()
        return base.filter(scope_filter)[low:high]

    return queryset.filter(scope_filter)


def filter_reports_for_edit(queryset, user):
    """تقييد تقارير شاشات التعديل بمديرية المستخدم نفسها (طلب التقرير/وحدته).

    نظير ``filter_forms_for_edit`` للتقارير: تُستخدم في قائمة التقارير
    المرفوضة التي تفتح صفحات تعديل المهندس (الأبعاد وبيانات التقرير)،
    حتى يرى مهندس المديرية نفسها — المرتبط بمديرية مباشرة أو بمدينة
    اسماً — تقارير مديريته فقط، ولا تظهر لغيره تقارير مديرية أخرى.
    """
    if user is None or not user.is_authenticated:
        return queryset.none()
    if _can_edit_any_mahfth(user):
        return queryset

    mahfth = get_user_mahfth(user)
    if mahfth is not None:
        scope_filter = Q(form__mahfth=mahfth) | Q(
            form__mahfth__isnull=True, form__unit__mahfth=mahfth
        )
    else:
        names = _user_city_directorate_names(user)
        if not names:
            return queryset.none()
        scope_filter = Q(form__mahfth__name__in=names) | Q(
            form__mahfth__isnull=True, form__unit__mahfth__name__in=names
        )

    if queryset.query.is_sliced:
        low = queryset.query.low_mark
        high = queryset.query.high_mark
        base = queryset.all()
        base.query.clear_limits()
        return base.filter(scope_filter)[low:high]

    return queryset.filter(scope_filter)


def get_user_city_name(user):
    """اسم مدينة المستخدم.

    الأولوية:
        1) Profile.city.city  (المدينة المسجّلة في الملف الشخصي)
        2) اسم مديرية المستخدم  (Profile.mahfth أو Profile.city.mahfth)
    """
    city = get_user_city(user)
    if city is not None:
        name = (city.city or "").strip()
        if name:
            return name

    mahfth = get_user_mahfth(user)
    if mahfth is not None:
        return (mahfth.name or "").strip()

    return ""


def scope_name_for_user(user):
    """الاسم المستخدم لمطابقة «مدينة» المستخدم مع المديريات/الروابط.

    يجمع بين المدينة والمديرية حتى تعمل المقارنة في القوالب سواء رُبط
    المستخدم بمدينة أو بمديرية مباشرة.
    """
    return get_user_city_name(user)
