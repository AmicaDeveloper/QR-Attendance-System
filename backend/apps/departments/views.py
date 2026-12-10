from django.db.models import Count

from apps.accounts.models import RoleCode
from apps.accounts.permissions import department_scope
from apps.accounts.viewsets import RoleScopedModelViewSet

from .models import Department
from .serializers import DepartmentLimitedSerializer, DepartmentSerializer


class DepartmentViewSet(RoleScopedModelViewSet):
    write_roles = (RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN)
    audit_prefix = "DEPARTMENT"
    filterset_fields = ["is_active"]
    search_fields = ["name", "code"]
    ordering_fields = ["name", "code"]

    def object_department_id(self, obj):
        return obj.pk

    def base_queryset(self):
        return Department.objects.annotate(
            programme_count=Count("programmes", distinct=True), course_count=Count("courses", distinct=True)
        )

    def get_serializer_class(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS") or department_scope(self.request.user) is None:
            return DepartmentSerializer
        return DepartmentLimitedSerializer

    def create(self, request, *args, **kwargs):
        if department_scope(request.user) is not None:  # only super admins create departments
            self.permission_denied(request)
        return super().create(request, *args, **kwargs)
