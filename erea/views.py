"""نقاط صغيرة لاختبار جاهزية خدمة الشبكة."""

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.views.static import serve


def health(request):
    """لا تقرأ قاعدة البيانات؛ تكفي للتأكد من وصول العميل إلى الخادم."""

    return JsonResponse(
        {
            "status": "ok",
            "service": "erea",
            "deployment": getattr(settings, "EREA_DEPLOYMENT_MODE", "local"),
        }
    )


@login_required
def media_file(request, path):
    """تخدم ملفات الخادم مع حفظ حدود المديرية للمرفقات المرتبطة بطلب.

    الملفات غير المرتبطة بأي سجل (مثل صور الواجهة) تبقى متاحة لمستخدم
    مسجّل. أما ملفات Form/report_masahi فتُرفض عندما لا يسمح نطاق المستخدم
    بقراءة السجل صاحب الملف. وتشمل أيضاً صور حدود المساحة وخطوطها
    المرتبطة بنموذج أو تقرير أو وحدة داخل المديرية.
    """
    from django.db.models import Q

    from masha.models import (
        Form,
        Mahther_line,
        Shift_form_hadod,
        report_masahi,
    )
    from masha.scoping import (
        filter_forms,
        filter_mahther_lines,
        filter_reports,
        filter_shift_forms,
    )

    # FileField وImageField لديهما internal type مختلفان قليلاً بين
    # إصدارات Django؛ نختبر النوع الدلالي بدلاً من استيراد الطبقتين.
    for model, scope_queryset in (
        (Form, filter_forms),
        (report_masahi, filter_reports),
        (Shift_form_hadod, filter_shift_forms),
        (Mahther_line, filter_mahther_lines),
    ):
        file_fields = [
            field.name
            for field in model._meta.fields
            if field.get_internal_type() in ("FileField", "ImageField")
        ]
        if not file_fields:
            continue
        query = Q()
        for field_name in file_fields:
            query |= Q(**{field_name: path})
        candidates = model.objects.filter(query)
        if candidates.exists() and not scope_queryset(
            candidates, request.user
        ).exists():
            raise Http404

    return serve(request, path, document_root=settings.MEDIA_ROOT)
