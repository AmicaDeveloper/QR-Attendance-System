from django.db import transaction
from django.db.models import Q
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from apps.accounts.models import RoleCode
from apps.accounts.permissions import department_scope, ensure_department_in_scope, role_codes
from apps.accounts.viewsets import ADMIN_ROLES, RoleScopedModelViewSet
from apps.audit_logs import services as audit
from apps.core import csv_import
from apps.core.exports import xlsx_response
from apps.courses.models import Course
from apps.programmes.models import Programme
from apps.students.models import StudentProfile
from apps.students.views import truthy

from . import services
from .models import CourseEnrolment
from .serializers import EnrolmentSerializer

MAX_BULK = 2000


class BulkEnrolSerializer(serializers.Serializer):
    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.all())
    registration_numbers = serializers.ListField(child=serializers.CharField(), required=False, allow_empty=False, max_length=MAX_BULK)
    programme = serializers.PrimaryKeyRelatedField(queryset=Programme.objects.all(), required=False)
    year_of_study = serializers.IntegerField(required=False, min_value=1)

    def validate(self, attrs):
        by_list = "registration_numbers" in attrs
        by_cohort = "programme" in attrs
        if by_list == by_cohort:
            raise serializers.ValidationError("Provide either registration_numbers or a programme (with optional year_of_study).")
        user = self.context["request"].user
        ensure_department_in_scope(user, attrs["course"].department_id)
        if not attrs["course"].is_active:
            raise serializers.ValidationError({"course": "Course is inactive."})
        if by_cohort:
            ensure_department_in_scope(user, attrs["programme"].department_id)
        return attrs


class EnrolmentViewSet(RoleScopedModelViewSet):
    serializer_class = EnrolmentSerializer
    read_roles = (RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN, RoleCode.LECTURER, RoleCode.STUDENT)
    write_roles = ADMIN_ROLES
    audit_prefix = "ENROLMENT"
    http_method_names = ["get", "post", "head", "options"]
    filterset_fields = ["course", "student", "status", "course__semester"]
    search_fields = ["student__registration_number", "student__user__full_name", "course__code"]
    ordering_fields = ["created_at"]

    def object_department_id(self, obj):
        return obj.course.department_id

    def base_queryset(self):
        return CourseEnrolment.objects.select_related("student__user", "course")

    def filter_for_roles(self, qs):
        user, codes = self.request.user, role_codes(self.request.user)
        if RoleCode.SUPER_ADMIN in codes:
            return qs
        q = Q(pk__in=[])
        if RoleCode.ACADEMIC_ADMIN in codes:
            q |= Q(course__department_id__in=department_scope(user))
        if RoleCode.LECTURER in codes:
            q |= Q(course__assignments__lecturer__user=user, course__assignments__ended_at__isnull=True)
        if RoleCode.STUDENT in codes:
            q |= Q(student__user=user)
        return qs.filter(q).distinct()

    def perform_create(self, serializer):
        obj = serializer.save()
        audit.record(action="ENROLMENT_REACTIVATED" if serializer.reactivated else "ENROLMENT_CREATED", request=self.request, target=obj,
                     metadata={"course": str(obj.course_id), "student": str(obj.student_id)})

    @action(detail=True, methods=["post"])
    def drop(self, request, pk=None):
        enrolment = self.get_object()
        if enrolment.status == CourseEnrolment.Status.DROPPED:
            raise ValidationError({"detail": "Enrolment is already dropped."})
        enrolment.status = CourseEnrolment.Status.DROPPED
        enrolment.save(update_fields=["status", "updated_at"])  # attendance history is kept
        audit.record(action="ENROLMENT_DROPPED", request=request, target=enrolment, metadata={"course": str(enrolment.course_id), "student": str(enrolment.student_id)})
        return Response(self.get_serializer(enrolment).data)

    @action(detail=False, methods=["post"])
    def bulk(self, request):
        """Enrol a list of registration numbers, or a whole cohort (programme + optional year), in one course."""
        ser = BulkEnrolSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        not_found = []
        if "registration_numbers" in d:
            wanted = {r.strip().upper() for r in d["registration_numbers"] if r.strip()}
            students = list(StudentProfile.objects.filter(registration_number__in=wanted, user__is_active=True).select_related("user"))
            not_found = sorted(wanted - {s.registration_number for s in students})
        else:
            qs = StudentProfile.objects.filter(programme=d["programme"], user__is_active=True)
            if "year_of_study" in d:
                qs = qs.filter(year_of_study=d["year_of_study"])
            students = list(qs)
        with transaction.atomic():
            result = services.enrol_many(d["course"], students)
        result["not_found_or_inactive"] = not_found
        audit.record(action="ENROLMENT_BULK", request=request, target=d["course"], metadata={k: v for k, v in result.items() if k != "not_found_or_inactive"} | {"not_found": len(not_found)})
        return Response(result, status=201 if result["enrolled"] or result["reactivated"] else 200)

    @action(detail=False, methods=["post"], url_path="import", parser_classes=[MultiPartParser])
    def import_csv(self, request):
        """CSV columns: registration_number, course_code. Form field `semester` (id) resolves the course codes."""
        if not role_codes(request.user) & set(ADMIN_ROLES):
            self.permission_denied(request)
        rows = csv_import.parse_csv(request.FILES.get("file"), ["registration_number", "course_code"])
        semester_id = request.data.get("semester")
        if not semester_id:
            raise ValidationError({"semester": "The semester is required."})
        try:
            courses = {c.code: c for c in Course.objects.filter(semester_id=semester_id)}
        except Exception:  # noqa: BLE001 - malformed id
            raise ValidationError({"semester": "Invalid semester."})
        dry_run, skip_invalid = truthy(request.data.get("dry_run")), truthy(request.data.get("skip_invalid"))

        def handle(row):
            course = courses.get(row["course_code"].upper())
            if course is None:
                raise ValidationError({"course_code": "Unknown course code in this semester."})
            student = StudentProfile.objects.filter(registration_number=row["registration_number"].upper()).first()
            if student is None:
                raise ValidationError({"registration_number": "Unknown registration number."})
            s = EnrolmentSerializer(data={"student": str(student.pk), "course": str(course.pk)}, context={"request": request})
            s.is_valid(raise_exception=True)
            s.save()

        report = csv_import.run_import(rows, handle, dry_run=dry_run, skip_invalid=skip_invalid)
        audit.record(action="ENROLMENT_IMPORT", request=request, metadata={k: report[k] for k in ("total_rows", "valid_rows", "invalid_rows", "dry_run", "imported")})
        return Response(report)

    @action(detail=False, methods=["get"])
    def export(self, request):
        if not role_codes(request.user) & set(ADMIN_ROLES):
            self.permission_denied(request)
        qs = self.filter_queryset(self.get_queryset())
        rows = [(e.student.registration_number, e.student.user.full_name, e.course.code, e.course.title, e.status) for e in qs]
        audit.record(action="ENROLMENT_LIST_EXPORTED", request=request, metadata={"rows": len(rows)})
        return xlsx_response("enrolments.xlsx", "Enrolments", ["Registration number", "Student", "Course code", "Course title", "Status"], rows)
