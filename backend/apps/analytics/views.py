from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from django.utils import timezone

from apps.accounts.permissions import IsAdminStaff, IsLecturer, IsStudent, IsSuperAdmin, department_scope, make_role_permission

from . import filters, services

FILTER_PARAMS = [OpenApiParameter(n, str, description=d) for n, d in (
    ("date_from", "YYYY-MM-DD or ISO date-time (session start)"), ("date_to", "YYYY-MM-DD (inclusive) or ISO date-time"),
    ("course", "course id"), ("semester", "semester id"), ("department", "department id"), ("programme", "student programme id"))]


def _int(request, name, default, lo, hi):
    raw = request.query_params.get(name)
    if raw in (None, ""):
        return default
    try:
        return max(lo, min(hi, int(raw)))
    except ValueError:
        raise ValidationError({name: "Must be a whole number."})


class _Dashboard(APIView):
    permission_classes = [IsAuthenticated]

    def respond(self, request, flt, data):
        return Response({"generated_at": timezone.now(), "filters": flt.echo(), **data})


class AdminDashboardView(_Dashboard):
    permission_classes = [IsAuthenticated, IsSuperAdmin]

    @extend_schema(parameters=FILTER_PARAMS + [OpenApiParameter("days", int, description="usage trend length (default 30, max 365)")], responses=dict)
    def get(self, request):
        flt = filters.parse(request)
        return self.respond(request, flt, services.admin_dashboard(request.user, flt, days=_int(request, "days", 30, 7, 365)))


class AcademicDashboardView(_Dashboard):
    """Academic administrators see their departments; super administrators see all (and may filter by department)."""

    permission_classes = [IsAuthenticated, IsAdminStaff]

    @extend_schema(parameters=FILTER_PARAMS + [OpenApiParameter("min_sessions", int)], responses=dict)
    def get(self, request):
        flt = filters.parse(request)
        scope = department_scope(request.user)
        if flt.department and scope is not None and flt.department not in scope:
            raise PermissionDenied("This department is outside your authorised scope.")
        return self.respond(request, flt, services.academic_dashboard(request.user, flt, min_sessions=_int(request, "min_sessions", 3, 1, 50)))


class LecturerDashboardView(_Dashboard):
    permission_classes = [IsAuthenticated, IsLecturer]

    @extend_schema(parameters=FILTER_PARAMS + [OpenApiParameter("min_sessions", int), OpenApiParameter("trend_limit", int)], responses=dict)
    def get(self, request):
        flt = filters.parse(request)
        return self.respond(request, flt, services.lecturer_dashboard(request.user, flt, min_sessions=_int(request, "min_sessions", 3, 1, 50),
                                                                       trend_limit=_int(request, "trend_limit", 10, 1, 50)))


class StudentDashboardView(_Dashboard):
    permission_classes = [IsAuthenticated, IsStudent]

    @extend_schema(parameters=FILTER_PARAMS + [OpenApiParameter("weeks", int)], responses=dict)
    def get(self, request):
        if getattr(request.user, "student_profile", None) is None:
            raise ValidationError({"detail": "No student profile is linked to this account."})
        flt = filters.parse(request)
        return self.respond(request, flt, services.student_dashboard(request.user, flt, weeks=_int(request, "weeks", 12, 1, 52)))


IsAuditViewer = make_role_permission("SUPER_ADMIN", "AUDIT_REVIEWER", name="IsAuditViewer")


class AuditDashboardView(APIView):
    """Privacy / audit reviewer overview. Contains counts only, no personal data."""

    permission_classes = [IsAuthenticated, IsAuditViewer]

    @extend_schema(parameters=[OpenApiParameter("days", int, description="window, 7-365 (default 30)")], responses=dict)
    def get(self, request):
        return Response({"generated_at": timezone.now(), **services.audit_dashboard(_int(request, "days", 30, 7, 365))})
