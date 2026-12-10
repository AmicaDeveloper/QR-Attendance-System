from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers as drf, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import RoleCode
from apps.accounts.permissions import department_scope, role_codes
from apps.audit_logs import services as audit
from apps.courses.models import CourseAssignment

from . import services
from .audience import resolve_audience
from .models import Announcement, Notification
from .serializers import AnnouncementSerializer, NotificationSerializer


class NotificationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """A user's own notification centre. Notifications are created by the system only."""

    permission_classes = [IsAuthenticated]
    serializer_class = NotificationSerializer
    filterset_fields = ["type"]
    ordering_fields = ["created_at"]
    search_fields = ["title", "body"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        qs = Notification.objects.filter(recipient=self.request.user)
        flag = self.request.query_params.get("unread")
        if flag in ("1", "true", "True"):
            qs = qs.filter(read_at__isnull=True)
        elif flag in ("0", "false", "False"):
            qs = qs.filter(read_at__isnull=False)
        return qs

    @extend_schema(operation_id="notifications_unread_count", responses=inline_serializer("UnreadCount", {"unread": drf.IntegerField()}))
    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        return Response({"unread": Notification.objects.filter(recipient=request.user, read_at__isnull=True).count()})

    @extend_schema(request=None, responses=NotificationSerializer)
    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        n = self.get_object()
        if n.read_at is None:
            n.read_at = timezone.now()
            n.save(update_fields=["read_at", "updated_at"])
        return Response(self.get_serializer(n).data)

    @extend_schema(request=None, responses=inline_serializer("ReadAll", {"updated": drf.IntegerField()}))
    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        n = Notification.objects.filter(recipient=request.user, read_at__isnull=True).update(read_at=timezone.now(), updated_at=timezone.now())
        return Response({"updated": n})


class AnnouncementViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    """Publish a message to a defined audience. Recipients see it in their notification centre. Announcements cannot be edited once sent."""

    permission_classes = [IsAuthenticated]
    serializer_class = AnnouncementSerializer
    ordering_fields = ["published_at"]
    search_fields = ["title", "body"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Announcement.objects.none()
        qs = Announcement.objects.select_related("author")
        return qs if RoleCode.SUPER_ADMIN in role_codes(self.request.user) else qs.filter(author=self.request.user)

    def check_permissions(self, request):
        super().check_permissions(request)
        if not role_codes(request.user) & {RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN, RoleCode.LECTURER}:
            self.permission_denied(request)

    def _authorise(self, user, role, dept, course):
        """Check the caller may address this audience; returns the effective audience role."""
        codes = role_codes(user)
        if RoleCode.SUPER_ADMIN in codes:
            return role
        if RoleCode.ACADEMIC_ADMIN in codes:
            scope = department_scope(user) or set()
            target = course.department_id if course else (dept.pk if dept else None)
            if target is None or target not in scope:
                raise PermissionDenied("Choose a department or course within your authorised scope.")
            return role
        # lecturers may message the students of a course they currently teach
        if not course or not CourseAssignment.objects.filter(course=course, lecturer__user=user, ended_at__isnull=True).exists():
            raise PermissionDenied("Lecturers can send announcements to the students of their own courses.")
        if role not in ("", RoleCode.STUDENT):
            raise PermissionDenied("Lecturers can address students only.")
        return RoleCode.STUDENT

    @extend_schema(request=AnnouncementSerializer, responses=AnnouncementSerializer)
    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        role, dept, course = d.get("audience_role", ""), d.get("department"), d.get("course")
        role = self._authorise(request.user, role, dept, course)
        recipients = resolve_audience(role=role, department=dept, course=course)
        with transaction.atomic():
            ann = Announcement.objects.create(author=request.user, title=d["title"], body=d["body"], audience_role=role, department=dept, course=course,
                                              published_at=timezone.now(), recipient_count=len(recipients))
            services.notify(recipients, services.Type.ANNOUNCEMENT, d["title"], d["body"], {"announcement": str(ann.pk), "from": request.user.full_name})
        audit.record(action="ANNOUNCEMENT_PUBLISHED", request=request, target=ann,
                     metadata={"recipients": len(recipients), "role": role, "department": str(dept.pk) if dept else None, "course": str(course.pk) if course else None})
        return Response(self.get_serializer(ann).data, status=status.HTTP_201_CREATED)
