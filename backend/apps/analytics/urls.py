from django.urls import path

from .views import AcademicDashboardView, AdminDashboardView, AuditDashboardView, LecturerDashboardView, StudentDashboardView

urlpatterns = [
    path("analytics/admin/", AdminDashboardView.as_view(), name="analytics-admin"),
    path("analytics/academic/", AcademicDashboardView.as_view(), name="analytics-academic"),
    path("analytics/lecturer/", LecturerDashboardView.as_view(), name="analytics-lecturer"),
    path("analytics/audit/", AuditDashboardView.as_view(), name="analytics-audit"),
    path("analytics/student/", StudentDashboardView.as_view(), name="analytics-student"),
]
