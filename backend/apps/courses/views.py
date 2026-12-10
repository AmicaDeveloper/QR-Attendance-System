from django.db.models import Prefetch, Q
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.accounts.models import RoleCode
from apps.accounts.permissions import department_scope, role_codes
from apps.accounts.viewsets import ADMIN_ROLES, RoleScopedModelViewSet
from apps.audit_logs import services as audit

from . import notify
from .models import Course, CourseAssignment
from .serializers import CourseAssignmentSerializer, CourseSerializer


class CourseViewSet(RoleScopedModelViewSet):
    serializer_class = CourseSerializer
    write_roles = ADMIN_ROLES
    audit_prefix = "COURSE"
    filterset_fields = ["department", "programme", "semester", "year_of_study", "is_active", "semester__academic_year"]
    search_fields = ["code", "title"]
    ordering_fields = ["code", "title", "year_of_study"]

    def base_queryset(self):
        return Course.objects.select_related("department", "programme", "semester__academic_year").prefetch_related(
            Prefetch("assignments", queryset=CourseAssignment.objects.filter(ended_at__isnull=True).select_related("lecturer__user"), to_attr="active_assignments")
        )

    def filter_for_roles(self, qs):
        user, codes = self.request.user, role_codes(self.request.user)
        if RoleCode.SUPER_ADMIN in codes:
            return qs
        q = Q(pk__in=[])
        if RoleCode.ACADEMIC_ADMIN in codes:
            q |= Q(department_id__in=department_scope(user))
        if RoleCode.LECTURER in codes:
            q |= Q(assignments__lecturer__user=user, assignments__ended_at__isnull=True)
        if RoleCode.STUDENT in codes:
            q |= Q(enrolments__student__user=user, enrolments__status="ACTIVE")
        return qs.filter(q).distinct()


class CourseAssignmentViewSet(RoleScopedModelViewSet):
    serializer_class = CourseAssignmentSerializer
    read_roles = (RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN, RoleCode.LECTURER)
    write_roles = ADMIN_ROLES
    audit_prefix = "COURSE_ASSIGNMENT"
    http_method_names = ["get", "post", "head", "options"]  # assignments are created or ended, never edited
    filterset_fields = ["course", "lecturer", "is_primary"]
    ordering_fields = ["created_at"]

    def object_department_id(self, obj):
        return obj.course.department_id

    def base_queryset(self):
        return CourseAssignment.objects.select_related("course", "lecturer__user")

    def filter_for_roles(self, qs):
        user, codes = self.request.user, role_codes(self.request.user)
        if RoleCode.SUPER_ADMIN in codes:
            return qs
        q = Q(pk__in=[])
        if RoleCode.ACADEMIC_ADMIN in codes:
            q |= Q(course__department_id__in=department_scope(user))
        if RoleCode.LECTURER in codes:
            q |= Q(lecturer__user=user)
        return qs.filter(q)

    def perform_create(self, serializer):
        super().perform_create(serializer)
        notify.assignment_changed(serializer.instance, ended=False)

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("active") in ("1", "true", "True"):
            qs = qs.filter(ended_at__isnull=True)
        return qs

    @action(detail=True, methods=["post"])
    def end(self, request, pk=None):
        assignment = self.get_object()
        if assignment.ended_at:
            raise ValidationError({"detail": "Assignment has already ended."})
        assignment.ended_at = timezone.now()
        assignment.save(update_fields=["ended_at", "updated_at"])
        audit.record(action="COURSE_ASSIGNMENT_ENDED", request=request, target=assignment,
                     metadata={"course": str(assignment.course_id), "lecturer": str(assignment.lecturer_id)})
        notify.assignment_changed(assignment, ended=True)
        return Response(self.get_serializer(assignment).data)
