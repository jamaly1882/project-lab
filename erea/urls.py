"""erea URL Configuration

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path,include
from django.conf.urls.static import static
from django.conf import settings
from django.conf.urls.static import static
from django.urls import re_path
from django.views.static import serve

from erea.desktop_reports import desktop_pdf_file
from erea.views import health, media_file

urlpatterns = [

    path('admin/', admin.site.urls),
    # فحص جاهزية الخادم من أجهزة المهندس والمنسق دون الحاجة لتسجيل دخول.
    path('health/', health, name='health'),
    # ملف PDF المؤقت المستخدم داخل صفحة عرض التقرير في EXE.
    path(
        'desktop/pdf/<str:token>/',
        desktop_pdf_file,
        name='desktop_pdf_file',
    ),
    # مسارات تطبيق accounts أولاً حتى تعمل صفحة الدخول المخصّصة
    # (اسم المستخدم + كلمة المرور) على /accounts/login/ بدلاً من صفحة
    # django.contrib.auth الافتراضية.
    path('accounts/', include('accounts.urls', namespace='accounts')),
    path('accounts/', include('django.contrib.auth.urls')),
    # ملفات media تبقى محلية على جهاز الخادم، لكن العملاء يحتاجون
    # فتحها عبر نفس الخادم. DEBUG=False لا يُنشئ مسارات static() التلقائية،
    # لذلك نخدم المجلد مع تسجيل دخول Django وتقييد المرفقات بحسب المديرية.
    re_path(r'^media/(?P<path>.*)$', media_file),
    path('', include('masha.urls', namespace='masha')),
    re_path(r'^static/(?P<path>.*)$', serve, {'document_root': settings.STATIC_ROOT, 'show_indexes': True}),


   
]

urlpatterns +=static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
urlpatterns +=static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)