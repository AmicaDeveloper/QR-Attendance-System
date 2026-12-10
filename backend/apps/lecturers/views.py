from django.db import transaction
from django.db.models import Q
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from apps.accounts import services as account_services
from apps.accounts.models import RoleCode
from apps.accounts.permissions import department_scope, role_codes
from apps.accounts.viewsets import ADMIN_ROLES, RoleScopedModelViewSet
from apps.audit_logs import services as audit
from apps.core import csv_import
from apps.core.exports import xlsx_response
from apps.departments.models import Department
from apps.students.views import truthy

from .models import LecturerProfile
from .serializers import LecturerSerializer

IMPORT_COLUMNS = ["email", "full_name", "staff_id", "department_code"]


class LecturerViewSet(RoleScopedModelViewSet):
    serializer_class = LecturerSerializer
    read_roles = (RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN, RoleCode.LECTURER)
    write_roles = ADMIN_ROLES
    audit_prefix = "LECTURER"
    filterset_fields = ["department", "user__is_active"]
    search_fields = ["staff_id", "user__full_name", "user__email"]
    ordering_fields = ["staff_id", "created_at"]

    def base_queryset(self):
        return LecturerProfile.objects.select_related("user", "department")

    def filter_for_roles(self, qs):
        user, codes = self.request.user, role_codes(self.request.user)
        if RoleCode.SUPER_ADMIN in codes:
            return qs
        q = Q(pk__in=[])
        if RoleCode.ACADEMIC_ADMIN in codes:
            q |= Q(department_id__in=department_scope(user))
        if RoleCode.LECTURER in codes:
            q |= Q(user=user)
        return qs.filter(q)

    def _set_active(self, request, active):
        lecturer = self.get_object()
        with transaction.atomic():
            lecturer.user.is_active = active
            lecturer.user.save(update_fields=["is_active", "updated_at"])
            if not active:
                account_services.revoke_all_refresh_tokens(lecturer.user)
        audit.record(action="LECTURER_ACTIVATED" if active else "LECTURER_DEACTIVATED", request=request, target=lecturer)
        return Response(self.get_serializer(lecturer).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        return self._set_active(request, False)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        return self._set_active(request, True)

    @action(detail=True, methods=["post"], url_path="resend-setup")
    def resend_setup(self, request, pk=None):
        lecturer = self.get_object()
        account_services.send_password_reset_email(lecturer.user, setup=True)
        audit.record(action="LECTURER_SETUP_RESENT", request=request, target=lecturer)
        return Response({"detail": "Setup email sent."})

    @action(detail=False, methods=["get"])
    def export(self, request):
        if not role_codes(request.user) & set(ADMIN_ROLES):
            self.permission_denied(request)
        qs = self.filter_queryset(self.get_queryset())
        rows = [(l.staff_id, l.user.full_name, l.user.email, l.user.phone, l.department.code, "Active" if l.user.is_active else "Inactive") for l in qs]
        audit.record(action="LECTURER_LIST_EXPORTED", request=request, metadata={"rows": len(rows)})
        return xlsx_response("lecturers.xlsx", "Lecturers", ["Staff ID", "Full name", "Email", "Phone", "Department", "Status"], rows)

    @action(detail=False, methods=["post"], url_path="import", parser_classes=[MultiPartParser])
    def import_csv(self, request):
        """CSV columns: email, full_name, staff_id, department_code (optional: phone)."""
        if not role_codes(request.user) & set(ADMIN_ROLES):
            self.permission_denied(request)
        rows = csv_import.parse_csv(request.FILES.get("file"), IMPORT_COLUMNS)
        dry_run, skip_invalid = truthy(request.data.get("dry_run")), truthy(request.data.get("skip_invalid"))
        departments = {d.code: d for d in Department.objects.all()}

        def handle(row):
            dept = departments.get(row["department_code"].upper())
            if dept is None:
                raise ValidationError({"department_code": "Unknown department code."})
            ser = LecturerSerializer(
                data={"email": row["email"], "full_name": row["full_name"], "phone": row.get("phone", ""), "staff_id": row["staff_id"], "department": str(dept.pk)},
                context={"request": request},
            )
            ser.is_valid(raise_exception=True)
            ser.save()

        report = csv_import.run_import(rows, handle, dry_run=dry_run, skip_invalid=skip_invalid)
        audit.record(action="LECTURER_IMPORT", request=request, metadata={k: report[k] for k in ("total_rows", "valid_rows", "invalid_rows", "dry_run", "imported")})
        return Response(report)
