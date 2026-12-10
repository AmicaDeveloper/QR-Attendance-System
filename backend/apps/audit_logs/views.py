import django_filters
from django.db.models import Count
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import make_role_permission

from .models import AuditEvent
from .serializers import AuditEventSerializer

IsAuditViewer = make_role_permission("SUPER_ADMIN", "AUDIT_REVIEWER", name="IsAuditViewer")


class AuditFilter(django_filters.FilterSet):
    action_prefix = django_filters.CharFilter(field_name="action", lookup_expr="startswith")
    actor_email = django_filters.CharFilter(field_name="actor_label", lookup_expr="icontains")
    date_from = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="gte")
    date_to = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="lte")

    class Meta:
        model = AuditEvent
        fields = ["action", "actor", "target_type", "target_id", "outcome", "ip_address"]


class AuditEventViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Read-only. Audit records are append-only at the database level; there is no write endpoint and no way to alter them."""

    permission_classes = [IsAuthenticated, IsAuditViewer]
    serializer_class = AuditEventSerializer
    queryset = AuditEvent.objects.all()
    filterset_class = AuditFilter
    search_fields = ["actor_label", "action", "target_id"]
    ordering_fields = ["created_at", "action"]

    @extend_schema(operation_id="audit_actions", responses=dict)
    @action(detail=False, methods=["get"])
    def actions(self, request):
        """Distinct actions with counts (for building filter menus)."""
        return Response([{"action": a, "count": n} for a, n in AuditEvent.objects.values_list("action").annotate(n=Count("pk")).order_by("action")])
