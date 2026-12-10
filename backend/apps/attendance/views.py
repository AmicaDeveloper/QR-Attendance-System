import django_filters
from django.db.models import Count, Q
from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers as drf_serializers
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import RoleCode
from apps.accounts.permissions import IsStudent, department_scope, role_codes
from apps.accounts.viewsets import ADMIN_ROLES, RoleScopedModelViewSet
from apps.audit_logs import services as audit
from apps.core.throttles import CheckInThrottle, QRIssueThrottle
from apps.enrolments.models import CourseEnrolment
from apps.qr_sessions.models import AttendanceRule, AttendanceSession

from . import services, stats
from .models import AttendanceRecord, AttendanceStatus
from .permissions import SessionPermission
from .serializers import KEY_RE, CheckInSerializer, RuleSerializer, SessionSerializer


class SessionFilter(django_filters.FilterSet):
    date = django_filters.DateFilter(field_name="scheduled_start", lookup_expr="date")
    from_ = django_filters.IsoDateTimeFilter(field_name="scheduled_start", lookup_expr="gte")
    to = django_filters.IsoDateTimeFilter(field_name="scheduled_start", lookup_expr="lte")
    year_of_study = django_filters.NumberFilter(field_name="course__year_of_study")

    class Meta:
        model = AttendanceSession
        fields = ["course", "lecturer", "status", "course__semester", "course__department", "course__year_of_study", "year_of_study"]


class SessionViewSet(RoleScopedModelViewSet):
    serializer_class = SessionSerializer
    permission_classes = [SessionPermission]
    audit_prefix = "SESSION"
    filterset_class = SessionFilter
    search_fields = ["title", "course__code", "course__title"]
    ordering_fields = ["scheduled_start", "status"]

    def base_queryset(self):
        return AttendanceSession.objects.select_related("course__department", "course__semester", "lecturer__user")

    def filter_for_roles(self, qs):
        user, codes = self.request.user, role_codes(self.request.user)
        if RoleCode.SUPER_ADMIN in codes:
            return qs
        q = Q(pk__in=[])
        if RoleCode.ACADEMIC_ADMIN in codes:
            q |= Q(course__department_id__in=department_scope(user))
        if RoleCode.LECTURER in codes:
            q |= Q(course__assignments__lecturer__user=user, course__assignments__ended_at__isnull=True) | Q(lecturer__user=user)
        if RoleCode.STUDENT in codes:
            q |= Q(course__enrolments__student__user=user, course__enrolments__status=CourseEnrolment.Status.ACTIVE)
        return qs.filter(q).distinct()

    # ---- lifecycle
    @action(detail=True, methods=["post"])
    def open(self, request, pk=None):
        session = services.open_session(self.get_object().pk, request.user, request)
        return Response(self.get_serializer(session).data)

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        session, summary = services.close_session(self.get_object().pk, request.user, request)
        return Response({**self.get_serializer(session).data, "summary": summary})

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        session = self.get_object()
        if session.status != AttendanceSession.Status.SCHEDULED:
            raise ValidationError({"detail": "Only a scheduled session can be cancelled. Close an open session instead."})
        session.status = AttendanceSession.Status.CANCELLED
        session.save(update_fields=["status", "updated_at"])
        audit.record(action="SESSION_CANCELLED", request=request, target=session)
        return Response(self.get_serializer(session).data)

    @extend_schema(request=None, responses=inline_serializer("QRPayload", {
        "payload": drf_serializers.CharField(), "image": drf_serializers.CharField(), "expires_at": drf_serializers.DateTimeField(),
        "refresh_in_seconds": drf_serializers.IntegerField(), "ttl_seconds": drf_serializers.IntegerField()}),
        description="Issues a fresh rotating QR token (POST because it creates one). The display should call this every `refresh_in_seconds`.")
    @action(detail=True, methods=["post"], throttle_classes=[QRIssueThrottle])
    def qr(self, request, pk=None):
        return Response(services.issue_qr(self.get_object(), request.user, request))

    # ---- live monitoring
    @action(detail=True, methods=["get"])
    def live(self, request, pk=None):
        """Counts plus recent check-ins. Poll every few seconds; pass ?since=<ISO time> to receive only newer check-ins."""
        session = self.get_object()
        active = CourseEnrolment.objects.filter(course_id=session.course_id, status=CourseEnrolment.Status.ACTIVE)
        enrolled = active.count()
        records = AttendanceRecord.objects.filter(session=session, student__enrolments__in=active)
        counts = {row["status"]: row["n"] for row in records.values("status").annotate(n=Count("pk"))}
        recorded = sum(counts.values())
        recent = records.exclude(status=AttendanceStatus.ABSENT).select_related("student__user").order_by("-recorded_at")
        since = parse_datetime(request.query_params.get("since", "") or "")
        if since:
            recent = recent.filter(recorded_at__gt=since)
        return Response({
            "session": session.pk, "status": session.status,
            "enrolled": enrolled,
            "present": counts.get(AttendanceStatus.PRESENT, 0), "late": counts.get(AttendanceStatus.LATE, 0),
            "excused": counts.get(AttendanceStatus.EXCUSED, 0), "manual": counts.get(AttendanceStatus.MANUAL_ENTRY, 0),
            "pending_review": counts.get(AttendanceStatus.PENDING_REVIEW, 0),
            "absent": counts.get(AttendanceStatus.ABSENT, 0) + max(enrolled - recorded, 0),
            "attendance_percentage": stats.rate(sum(counts.get(k, 0) for k in stats.ATTENDED), counts.get(AttendanceStatus.EXCUSED, 0),
                                                counts.get(AttendanceStatus.PENDING_REVIEW, 0), enrolled) or 0.0,
            "recent": [{"record": r.pk, "registration_number": r.student.registration_number, "name": r.student.user.full_name,
                        "status": r.status, "method": r.method, "recorded_at": r.recorded_at} for r in recent[:25]],
        })


class RuleViewSet(RoleScopedModelViewSet):
    serializer_class = RuleSerializer
    read_roles = ADMIN_ROLES
    write_roles = (RoleCode.SUPER_ADMIN,)
    audit_prefix = "ATTENDANCE_RULE"
    filterset_fields = ["department", "course"]

    def base_queryset(self):
        return AttendanceRule.objects.select_related("department", "course")

    def filter_for_roles(self, qs):
        scope = department_scope(self.request.user)
        if scope is None:
            return qs
        return qs.filter(Q(department_id__in=scope) | Q(course__department_id__in=scope) | Q(department__isnull=True, course__isnull=True))


class CheckInView(APIView):
    """Student QR check-in. The client sends only the scanned token (and optionally an Idempotency-Key header)."""

    permission_classes = [IsAuthenticated, IsStudent]
    throttle_classes = [CheckInThrottle]

    @extend_schema(request=CheckInSerializer, responses=inline_serializer("CheckInResponse", {
        "message": drf_serializers.CharField(), "record": drf_serializers.DictField()}))
    def post(self, request):
        ser = CheckInSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        if getattr(request.user, "student_profile", None) is None:
            raise ValidationError({"detail": "No student profile is linked to this account."})
        key = request.headers.get("Idempotency-Key")
        if key is not None and not KEY_RE.match(key):
            raise ValidationError({"idempotency_key": "Use 8-64 letters, digits, '-' or '_'."})
        device_id = ser.validated_data.get("device_id") or request.headers.get("X-Device-Id")
        device_info = ser.validated_data.get("device_info") or request.headers.get("X-Device-Info") or request.META.get("HTTP_USER_AGENT", "")[:255]
        result = services.check_in(
            user=request.user,
            payload=ser.validated_data["token"],
            idempotency_key=key,
            device_id=device_id,
            device_info=device_info,
            request=request,
        )
        if result.outcome == services.Outcome.ACCEPTED:
            r = result.record
            body = {"message": "Attendance recorded." if r.status == AttendanceStatus.PRESENT else "Attendance recorded as late.",
                    "record": {"id": str(r.pk), "status": r.status, "recorded_at": r.recorded_at, "course": r.course.code,
                               "course_title": r.course.title, "session": str(r.session_id)}}
            return Response(body, status=status.HTTP_200_OK if result.replay else status.HTTP_201_CREATED)
        code, http_status, message = services.REJECTION_MESSAGES[result.outcome]
        detail = {"recorded_at": result.record.recorded_at, "status": result.record.status} if result.outcome == services.Outcome.DUPLICATE and result.record else None
        return Response({"success": False, "error": {"code": code, "message": message, "details": detail}}, status=http_status)
