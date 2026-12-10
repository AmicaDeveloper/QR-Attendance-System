from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("api/v1/auth/", include("apps.accounts.auth_urls")),
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.departments.urls")),
    path("api/v1/", include("apps.programmes.urls")),
    path("api/v1/", include("apps.academics.urls")),
    path("api/v1/", include("apps.courses.urls")),
    path("api/v1/", include("apps.students.urls")),
    path("api/v1/", include("apps.lecturers.urls")),
    path("api/v1/", include("apps.enrolments.urls")),
    path("api/v1/", include("apps.attendance.urls")),
    path("api/v1/", include("apps.analytics.urls")),
    path("api/v1/", include("apps.reports.urls")),
    path("api/v1/", include("apps.notifications.urls")),
    path("api/v1/", include("apps.audit_logs.urls")),
    path("api/v1/", include("apps.core.urls")),
]
