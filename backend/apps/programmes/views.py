from apps.accounts.models import RoleCode
from apps.accounts.viewsets import RoleScopedModelViewSet

from .models import Programme
from .serializers import ProgrammeSerializer


class ProgrammeViewSet(RoleScopedModelViewSet):
    serializer_class = ProgrammeSerializer
    write_roles = (RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN)
    audit_prefix = "PROGRAMME"
    filterset_fields = ["department", "qualification_level", "is_active"]
    search_fields = ["name", "code"]
    ordering_fields = ["name", "code", "duration_years"]

    def base_queryset(self):
        return Programme.objects.select_related("department")
