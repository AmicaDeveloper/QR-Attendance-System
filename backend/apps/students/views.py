from django.db import transaction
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
from apps.programmes.models import Programme

from django.db.models import Q

from .models import StudentProfile
from .serializers import StudentSerializer

IMPORT_COLUMNS = ["email", "full_name", "registration_number", "programme_code", "year_of_study"]


def truthy(value):
    return str(value).lower() in ("1", "true", "yes", "on")


class StudentViewSet(RoleScopedModelViewSet):
    serializer_class = StudentSerializer
    read_roles = (RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN, RoleCode.STUDENT)
    write_roles = ADMIN_ROLES
    audit_prefix = "STUDENT"
    filterset_fields = ["programme", "department", "year_of_study", "user__is_active"]
    search_fields = ["registration_number", "user__full_name", "user__email"]
    ordering_fields = ["registration_number", "year_of_study", "created_at"]

    def base_queryset(self):
        return StudentProfile.objects.select_related("user", "programme", "department")

    def filter_for_roles(self, qs):
        user, codes = self.request.user, role_codes(self.request.user)
        if RoleCode.SUPER_ADMIN in codes:
            return qs
        q = Q(pk__in=[])
        if RoleCode.ACADEMIC_ADMIN in codes:
            q |= Q(department_id__in=department_scope(user))
        if RoleCode.STUDENT in codes:
            q |= Q(user=user)
        return qs.filter(q)

    @action(detail=False, methods=["get"])
    def me(self, request):
        profile = self.base_queryset().filter(user=request.user).first()
        if profile is None:
            raise ValidationError({"detail": "No student profile is linked to this account."})
        return Response(self.get_serializer(profile).data)

    def _set_active(self, request, active):
        student = self.get_object()
        user = student.user
        with transaction.atomic():
            user.is_active = active
            user.save(update_fields=["is_active", "updated_at"])
            if not active:
                account_services.revoke_all_refresh_tokens(user)
        audit.record(action="STUDENT_ACTIVATED" if active else "STUDENT_DEACTIVATED", request=request, target=student)
        return Response(self.get_serializer(student).data)

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        return self._set_active(request, False)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        return self._set_active(request, True)

    @action(detail=True, methods=["post"], url_path="resend-setup")
    def resend_setup(self, request, pk=None):
        student = self.get_object()
        account_services.send_password_reset_email(student.user, setup=True)
        audit.record(action="STUDENT_SETUP_RESENT", request=request, target=student)
        return Response({"detail": "Setup email sent."})

    @action(detail=True, methods=["post"], url_path="reset-device")
    def reset_device(self, request, pk=None):
        if not role_codes(request.user) & set(ADMIN_ROLES):
            self.permission_denied(request)
        student = self.get_object()
        student.device_id = None
        student.device_info = None
        student.device_registered_at = None
        student.save(update_fields=["device_id", "device_info", "device_registered_at", "updated_at"])
        audit.record(action="STUDENT_DEVICE_RESET", request=request, target=student)
        return Response({"detail": f"Registered device for {student.registration_number} has been reset."})

    @action(detail=False, methods=["get"])
    def export(self, request):
        if not role_codes(request.user) & set(ADMIN_ROLES):
            self.permission_denied(request)
        qs = self.filter_queryset(self.get_queryset())
        rows = [(s.registration_number, s.user.full_name, s.user.email, s.user.phone, s.programme.code, s.department.code,
                 s.year_of_study, "Active" if s.user.is_active else "Inactive") for s in qs]
        audit.record(action="STUDENT_LIST_EXPORTED", request=request, metadata={"rows": len(rows)})
        return xlsx_response("students.xlsx", "Students", ["Registration number", "Full name", "Email", "Phone", "Programme", "Department", "Year", "Status"], rows)

    @action(detail=False, methods=["post"], url_path="import", parser_classes=[MultiPartParser])
    def import_csv(self, request):
        """CSV columns: email, full_name, registration_number, programme_code, year_of_study (optional: phone)."""
        if not role_codes(request.user) & set(ADMIN_ROLES):
            self.permission_denied(request)
        rows = csv_import.parse_csv(request.FILES.get("file"), IMPORT_COLUMNS)
        dry_run, skip_invalid = truthy(request.data.get("dry_run")), truthy(request.data.get("skip_invalid"))
        programmes = {p.code: p for p in Programme.objects.all()}

        def handle(row):
            programme = programmes.get(row["programme_code"].upper())
            if programme is None:
                raise ValidationError({"programme_code": "Unknown programme code."})
            if not row["year_of_study"].isdigit():
                raise ValidationError({"year_of_study": "Must be a whole number."})
            ser = StudentSerializer(
                data={"email": row["email"], "full_name": row["full_name"], "phone": row.get("phone", ""),
                      "registration_number": row["registration_number"], "programme": str(programme.pk), "year_of_study": int(row["year_of_study"])},
                context={"request": request},
            )
            ser.is_valid(raise_exception=True)
            ser.save()

        report = csv_import.run_import(rows, handle, dry_run=dry_run, skip_invalid=skip_invalid)
        audit.record(action="STUDENT_IMPORT", request=request, metadata={k: report[k] for k in ("total_rows", "valid_rows", "invalid_rows", "dry_run", "imported")})
        return Response(report)
