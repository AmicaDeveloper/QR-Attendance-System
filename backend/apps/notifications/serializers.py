from rest_framework import serializers

from apps.accounts.models import RoleCode
from apps.courses.models import Course
from apps.departments.models import Department

from .models import Announcement, Notification


class NotificationSerializer(serializers.ModelSerializer):
    read = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ["id", "type", "title", "body", "payload", "read", "read_at", "created_at"]
        read_only_fields = fields

    def get_read(self, obj) -> bool:
        return obj.read_at is not None


class AnnouncementSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.full_name", read_only=True)
    audience_role = serializers.ChoiceField(choices=[(c, c) for c in (RoleCode.STUDENT, RoleCode.LECTURER, RoleCode.ACADEMIC_ADMIN)], required=False, allow_blank=True)
    department = serializers.PrimaryKeyRelatedField(queryset=Department.objects.all(), required=False, allow_null=True)
    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.all(), required=False, allow_null=True)
    title = serializers.CharField(max_length=200)
    body = serializers.CharField(max_length=5000)

    class Meta:
        model = Announcement
        fields = ["id", "title", "body", "audience_role", "department", "course", "author_name", "published_at", "recipient_count"]
        read_only_fields = ["id", "author_name", "published_at", "recipient_count"]

    def validate(self, attrs):
        course, dept = attrs.get("course"), attrs.get("department")
        if course and dept and course.department_id != dept.pk:
            raise serializers.ValidationError({"department": "The course does not belong to this department."})
        return attrs
