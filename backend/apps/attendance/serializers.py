import re
from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import RoleCode
from apps.accounts.permissions import ensure_department_in_scope, role_codes
from apps.courses.models import CourseAssignment
from apps.qr_sessions.models import AttendanceRule, AttendanceSession

MAX_SESSION_HOURS = 12


class SessionSerializer(serializers.ModelSerializer):
    course_code = serializers.CharField(source="course.code", read_only=True)
    course_title = serializers.CharField(source="course.title", read_only=True)
    year_of_study = serializers.IntegerField(source="course.year_of_study", read_only=True)
    lecturer_name = serializers.CharField(source="lecturer.user.full_name", read_only=True)

    class Meta:
        model = AttendanceSession
        fields = ["id", "course", "course_code", "course_title", "year_of_study", "lecturer", "lecturer_name", "title", "scheduled_start", "scheduled_end",
                  "status", "opened_at", "closed_at", "late_after_minutes", "created_at", "updated_at"]
        read_only_fields = ["id", "status", "opened_at", "closed_at", "created_at", "updated_at"]
        extra_kwargs = {"lecturer": {"required": False}}

    def validate_late_after_minutes(self, value):
        if value is not None and not 0 <= value <= 180:
            raise serializers.ValidationError("Must be between 0 and 180 minutes.")
        return value

    def validate(self, attrs):
        inst = self.instance
        g = lambda k: attrs.get(k, getattr(inst, k, None))  # noqa: E731
        course, start, end = g("course"), g("scheduled_start"), g("scheduled_end")
        if inst and "course" in attrs and attrs["course"] != inst.course:
            raise serializers.ValidationError({"course": "The course of a session cannot be changed."})
        if inst and inst.status != AttendanceSession.Status.SCHEDULED:
            raise serializers.ValidationError("Only scheduled sessions can be edited.")
        if end <= start:
            raise serializers.ValidationError({"scheduled_end": "End time must be after the start time."})
        if end - start > timedelta(hours=MAX_SESSION_HOURS):
            raise serializers.ValidationError({"scheduled_end": f"A session cannot last longer than {MAX_SESSION_HOURS} hours."})
        sem = course.semester
        if not (sem.start_date <= timezone.localtime(start).date() <= sem.end_date):
            raise serializers.ValidationError({"scheduled_start": "The session must fall within the course's semester."})
        overlap = AttendanceSession.objects.filter(course=course, scheduled_start__lt=end, scheduled_end__gt=start).exclude(status=AttendanceSession.Status.CANCELLED)
        if inst:
            overlap = overlap.exclude(pk=inst.pk)
        if overlap.exists():
            raise serializers.ValidationError("This overlaps another session of the same course.")
        return attrs

    def validate_course(self, course):
        if not course.is_active:
            raise serializers.ValidationError("Course is inactive.")
        return course

    def create(self, validated):
        user = self.context["request"].user
        codes = role_codes(user)
        course = validated["course"]
        lecturer = validated.get("lecturer")
        if lecturer is None:
            lecturer = getattr(user, "lecturer_profile", None)
            if lecturer is None:
                raise serializers.ValidationError({"lecturer": "Specify the lecturer who will run this session."})
        elif RoleCode.SUPER_ADMIN not in codes and RoleCode.ACADEMIC_ADMIN not in codes and lecturer.user_id != user.pk:
            raise serializers.ValidationError({"lecturer": "You can only create sessions for yourself."})
        if RoleCode.SUPER_ADMIN not in codes and RoleCode.ACADEMIC_ADMIN in codes and lecturer.user_id != user.pk:
            ensure_department_in_scope(user, course.department_id)
        if not CourseAssignment.objects.filter(course=course, lecturer=lecturer, ended_at__isnull=True).exists():
            raise serializers.ValidationError({"lecturer": "This lecturer is not currently assigned to the course."})
        if RoleCode.SUPER_ADMIN not in codes and RoleCode.ACADEMIC_ADMIN not in codes and RoleCode.LECTURER not in codes:
            raise serializers.ValidationError("Not permitted.")
        validated["lecturer"] = lecturer
        return AttendanceSession.objects.create(created_by=user, **validated)


class RuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendanceRule
        fields = ["id", "department", "course", "late_after_minutes", "token_ttl_seconds", "token_grace_seconds",
                  "refresh_interval_seconds", "low_attendance_threshold", "correction_window_days", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]
        validators = []

    RANGES = {"late_after_minutes": (0, 180), "token_ttl_seconds": (10, 300), "token_grace_seconds": (0, 60),
              "refresh_interval_seconds": (5, 300), "low_attendance_threshold": (0, 100), "correction_window_days": (1, 90)}

    def validate(self, attrs):
        g = lambda k: attrs.get(k, getattr(self.instance, k, None))  # noqa: E731
        errors = {f: f"Must be between {lo} and {hi}." for f, (lo, hi) in self.RANGES.items() if f in attrs and not lo <= attrs[f] <= hi}
        if g("refresh_interval_seconds") is not None and g("token_ttl_seconds") is not None and g("refresh_interval_seconds") > g("token_ttl_seconds"):
            errors["refresh_interval_seconds"] = "The refresh interval cannot exceed the token lifetime."
        dept, course = g("department"), g("course")
        if dept and course:
            errors["course"] = "A rule applies to a department or a course, not both."
        if errors:
            raise serializers.ValidationError(errors)
        pk = getattr(self.instance, "pk", None)
        same = AttendanceRule.objects.exclude(pk=pk)
        if course and same.filter(course=course).exists() or dept and same.filter(department=dept).exists() or (
                not dept and not course and same.filter(department__isnull=True, course__isnull=True).exists()):
            raise serializers.ValidationError("A rule already exists for this scope.")
        return attrs


KEY_RE = re.compile(r"^[A-Za-z0-9_\-]{8,64}$")


class CheckInSerializer(serializers.Serializer):
    """The token from the scanned QR code, plus device binding parameters."""

    token = serializers.CharField(max_length=512, trim_whitespace=True)
    device_id = serializers.CharField(max_length=128, required=False, allow_blank=True, trim_whitespace=True)
    device_info = serializers.CharField(max_length=255, required=False, allow_blank=True, trim_whitespace=True)
