import django_filters
from django.db.models import Exists, OuterRef, Q
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import RoleCode
from apps.accounts.permissions import role_codes

from . import corrections, stats
from .models import AttendanceCorrectionRequest, AttendanceRecord, AttendanceStatus
from .permissions import READ_ROLES, WRITE_ROLES
from .record_serializers import (
    CorrectionCreateSerializer, CorrectionRequestSerializer, CorrectionRequestStudentSerializer, CorrectSerializer, ManualEntrySerializer,
    RecordDetailSerializer, RecordSerializer, RecordStudentDetailSerializer, RecordStudentSerializer, ReviewSerializer,
)
from .scoping import scope_records


def is_student_only(user):
    codes = role_codes(user)
    return codes == {RoleCode.STUDENT}


class RecordFilter(django_filters.FilterSet):
    date_from = django_filters.IsoDateTimeFilter(field_name="session__scheduled_start", lookup_expr="gte")
    date_to = django_filters.IsoDateTimeFilter(field_name="session__scheduled_start", lookup_expr="lte")

    class Meta:
        model = AttendanceRecord
        fields = ["course", "session", "student", "status", "method", "course__semester", "course__department", "student__programme"]


class RecordPermission(BasePermission):
    def has_permission(self, request, view):
        roles = READ_ROLES if request.method in SAFE_METHODS else WRITE_ROLES
        return bool(role_codes(request.user) & roles)


class RecordViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Attendance records are read-only here; changes go through `manual` and `correct`, which keep full history."""

    permission_classes = [RecordPermission]
    filterset_class = RecordFilter
    search_fields = ["student__registration_number", "student__user__full_name", "course__code"]
    ordering_fields = ["recorded_at", "status", "session__scheduled_start"]

    def get_queryset(self):
        qs = AttendanceRecord.objects.select_related("course", "session", "student__user", "operator").prefetch_related("revisions__actor")
        pending = AttendanceCorrectionRequest.objects.filter(record=OuterRef("pk"), status="PENDING")
        return scope_records(qs.annotate(pending_correction=Exists(pending)), self.request.user)

    def get_serializer_class(self):
        student = is_student_only(self.request.user)
        if self.action == "retrieve":
            return RecordStudentDetailSerializer if student else RecordDetailSerializer
        return RecordStudentSerializer if student else RecordSerializer

    @extend_schema(request=ManualEntrySerializer, responses=RecordSerializer)
    @action(detail=False, methods=["post"])
    def manual(self, request):
        """Fallback entry for students who cannot scan (no smartphone, camera or connectivity problems, accessibility needs)."""
        ser = ManualEntrySerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        record = corrections.manual_entry(actor=request.user, session_id=d["session"], student=d["student"], status=d["status"], reason=d["reason"], request=request)
        return Response(RecordSerializer(self.get_queryset().get(pk=record.pk)).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=CorrectSerializer, responses=RecordDetailSerializer)
    @action(detail=True, methods=["post"])
    def correct(self, request, pk=None):
        record = self.get_object()
        ser = CorrectSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        corrections.correct_record(actor=request.user, record_id=record.pk, new_status=ser.validated_data["status"], reason=ser.validated_data["reason"], request=request)
        return Response(RecordDetailSerializer(self.get_queryset().get(pk=record.pk)).data)


class CorrectionPermission(BasePermission):
    def has_permission(self, request, view):
        codes = role_codes(request.user)
        action_ = getattr(view, "action", None)
        if request.method in SAFE_METHODS:
            return bool(codes & READ_ROLES)
        if action_ in ("create", "withdraw"):
            return RoleCode.STUDENT in codes
        return bool(codes & WRITE_ROLES)  # review


class CorrectionRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    permission_classes = [CorrectionPermission]
    filterset_fields = ["status", "requested_status", "record__course", "record__session"]
    search_fields = ["record__student__registration_number", "record__student__user__full_name", "record__course__code"]
    ordering_fields = ["created_at", "status"]

    def get_queryset(self):
        qs = AttendanceCorrectionRequest.objects.select_related("record__course", "record__session", "record__student__user", "reviewed_by")
        return scope_records(qs, self.request.user, prefix="record__")

    def get_serializer_class(self):
        return CorrectionRequestStudentSerializer if is_student_only(self.request.user) else CorrectionRequestSerializer

    @extend_schema(request=CorrectionCreateSerializer, responses=CorrectionRequestSerializer)
    def create(self, request, *args, **kwargs):
        ser = CorrectionCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        req = corrections.submit_request(user=request.user, record_id=d["record"], requested_status=d["requested_status"], reason=d["reason"], request=request)
        return Response(self.get_serializer(self.get_queryset().get(pk=req.pk)).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ReviewSerializer, responses=CorrectionRequestSerializer)
    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        req = self.get_object()
        ser = ReviewSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        corrections.review_request(reviewer=request.user, request_id=req.pk, approve=ser.validated_data["decision"] == "APPROVE",
                                   note=ser.validated_data["note"], request=request)
        return Response(self.get_serializer(self.get_queryset().get(pk=req.pk)).data)

    @extend_schema(request=None, responses=CorrectionRequestSerializer)
    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        req = self.get_object()
        corrections.withdraw_request(user=request.user, request_id=req.pk, request=request)
        return Response(self.get_serializer(self.get_queryset().get(pk=req.pk)).data)


GROUPS = {
    "course": ("course_id", "course__code", "course__title"),
    "student": ("student_id", "student__registration_number", "student__user__full_name"),
    "session": ("session_id", "session__title", "session__scheduled_start", "course__code"),
    "student_course": ("student_id", "student__registration_number", "student__user__full_name", "course_id", "course__code"),
}


class StatisticsView(APIView):
    """Attendance figures over CLOSED sessions, limited to what the caller may see.
    Filters: course, session, student, status, method, course__semester, course__department, student__programme, date_from, date_to.
    group_by: course (default) | student | session | student_course. sort=rate lists lowest attendance first.
    below_threshold=true keeps only groups under the course's low-attendance threshold (course / student_course)."""

    permission_classes = [IsAuthenticated, RecordPermission]

    @extend_schema(responses=dict, parameters=[])
    def get(self, request):
        group_by = request.query_params.get("group_by", "course")
        if group_by not in GROUPS:
            raise ValidationError({"group_by": f"Use one of: {', '.join(GROUPS)}."})
        qs = scope_records(AttendanceRecord.objects.filter(session__status="CLOSED"), request.user)
        qs = RecordFilter(request.query_params, queryset=qs).qs
        summary = stats.finish({k: v for k, v in qs.aggregate(**stats.count_annotations()).items()})
        summary["sessions"] = qs.values("session").distinct().count()
        fields = GROUPS[group_by]
        rows = list(qs.values(*fields).annotate(**stats.count_annotations()))
        thresholds = {}
        if group_by in ("course", "student_course"):
            from apps.qr_sessions.rules import RuleResolver
            thresholds = RuleResolver().thresholds({r["course_id"] for r in rows})
        for row in rows:
            stats.finish(row)
            if group_by in ("course", "student_course"):
                row["threshold"] = thresholds[row["course_id"]]
                row["below_threshold"] = row["rate"] is not None and row["rate"] < row["threshold"]
            if group_by in ("student", "student_course") and is_student_only(request.user):
                row.pop("student_id", None)
        if request.query_params.get("below_threshold") in ("1", "true", "True"):
            rows = [r for r in rows if r.get("below_threshold")]
        if request.query_params.get("sort") == "rate":
            rows.sort(key=lambda r: (r["rate"] is None, r["rate"] or 0))
        elif group_by == "session":
            rows.sort(key=lambda r: r["session__scheduled_start"], reverse=True)
        else:
            rows.sort(key=lambda r: str(r.get(fields[1])))
        limit = min(int(request.query_params.get("limit", 200) or 200), 1000)
        return Response({"group_by": group_by, "summary": summary, "groups": rows[:limit], "groups_truncated": len(rows) > limit})
