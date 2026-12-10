import django_filters
from rest_framework import mixins, serializers, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.accounts.permissions import make_role_permission

from .models import AttendanceRecordRevision

IsHistoryViewer = make_role_permission("SUPER_ADMIN", "AUDIT_REVIEWER", name="IsHistoryViewer")


class RevisionSerializer(serializers.ModelSerializer):
    course_code = serializers.CharField(source="record.course.code", read_only=True)
    student_registration_number = serializers.CharField(source="record.student.registration_number", read_only=True)
    actor_name = serializers.CharField(source="actor.full_name", read_only=True)

    class Meta:
        model = AttendanceRecordRevision
        fields = ["id", "created_at", "record", "course_code", "student_registration_number", "previous_status", "new_status", "actor", "actor_name", "reason", "correction_request"]
        read_only_fields = fields


class RevisionFilter(django_filters.FilterSet):
    date_from = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="gte")
    date_to = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="lte")

    class Meta:
        model = AttendanceRecordRevision
        fields = ["record", "actor", "record__student", "record__course", "new_status", "previous_status"]


class RevisionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Read-only history of every attendance status change, for privacy and audit review."""

    permission_classes = [IsAuthenticated, IsHistoryViewer]
    serializer_class = RevisionSerializer
    filterset_class = RevisionFilter
    queryset = AttendanceRecordRevision.objects.select_related("record__course", "record__student", "actor")
    search_fields = ["reason", "record__student__registration_number"]
    ordering_fields = ["created_at"]
