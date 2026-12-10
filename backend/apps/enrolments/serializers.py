from rest_framework import serializers

from apps.accounts.permissions import ensure_department_in_scope

from .models import CourseEnrolment


class EnrolmentSerializer(serializers.ModelSerializer):
    student_registration_number = serializers.CharField(source="student.registration_number", read_only=True)
    student_name = serializers.CharField(source="student.user.full_name", read_only=True)
    course_code = serializers.CharField(source="course.code", read_only=True)

    class Meta:
        model = CourseEnrolment
        fields = ["id", "student", "student_registration_number", "student_name", "course", "course_code", "status", "created_at", "updated_at"]
        read_only_fields = ["id", "status", "created_at", "updated_at"]
        validators = []  # duplicate handling is in validate(): a dropped enrolment is re-activated, not rejected

    reactivated = False

    def validate_course(self, course):
        ensure_department_in_scope(self.context["request"].user, course.department_id)
        if not course.is_active:
            raise serializers.ValidationError("Course is inactive.")
        return course

    def validate_student(self, student):
        if not student.user.is_active:
            raise serializers.ValidationError("Student account is inactive.")
        return student

    def validate(self, attrs):
        existing = CourseEnrolment.objects.filter(student=attrs["student"], course=attrs["course"]).first()
        if existing and existing.status == CourseEnrolment.Status.ACTIVE:
            raise serializers.ValidationError("Student is already enrolled in this course.")
        self._existing = existing
        return attrs

    def create(self, validated):
        if self._existing:  # re-enrol a previously dropped student
            self._existing.status = CourseEnrolment.Status.ACTIVE
            self._existing.save(update_fields=["status", "updated_at"])
            self.reactivated = True
            return self._existing
        return super().create(validated)
