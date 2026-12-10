from rest_framework import serializers

from apps.accounts.permissions import ensure_department_in_scope

from .models import Course, CourseAssignment


class CourseSerializer(serializers.ModelSerializer):
    department_code = serializers.CharField(source="department.code", read_only=True)
    programme_code = serializers.CharField(source="programme.code", read_only=True)
    semester_label = serializers.CharField(source="semester.__str__", read_only=True)
    assigned_lecturers = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = ["id", "code", "title", "description", "credit_units", "department", "department_code", "programme", "programme_code",
                  "year_of_study", "semester", "semester_label", "is_active", "assigned_lecturers", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]

    def get_assigned_lecturers(self, obj) -> list:
        rows = getattr(obj, "active_assignments", None)
        if rows is None:
            rows = obj.assignments.filter(ended_at__isnull=True).select_related("lecturer__user")
        return [{"lecturer": str(a.lecturer_id), "name": a.lecturer.user.full_name, "is_primary": a.is_primary} for a in rows]

    def validate_code(self, value):
        return value.strip().upper()

    def validate_credit_units(self, value):
        if not 1 <= value <= 30:
            raise serializers.ValidationError("Credit units must be between 1 and 30.")
        return value

    def validate_department(self, dept):
        ensure_department_in_scope(self.context["request"].user, dept.pk)
        return dept

    def validate(self, attrs):
        g = lambda k: attrs.get(k, getattr(self.instance, k, None))  # noqa: E731
        dept, prog, sem, year, code = g("department"), g("programme"), g("semester"), g("year_of_study"), g("code")
        errors = {}
        if prog and dept and prog.department_id != dept.pk:
            errors["programme"] = "Programme does not belong to the selected department."
        if prog and year and not 1 <= year <= prog.duration_years:
            errors["year_of_study"] = f"Year of study must be between 1 and {prog.duration_years} for this programme."
        if dept and not dept.is_active:
            errors["department"] = "Department is inactive."
        if errors:
            raise serializers.ValidationError(errors)
        pk = getattr(self.instance, "pk", None)
        if Course.objects.filter(code=code, semester=sem).exclude(pk=pk).exists():
            raise serializers.ValidationError({"code": "A course with this code already exists in this semester."})
        if self.instance and (self.instance.enrolments.exists() or self.instance.sessions.exists()):
            for field in ("department", "programme", "semester"):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError({field: "Cannot be changed once the course has enrolments or attendance sessions."})
        return attrs


class CourseAssignmentSerializer(serializers.ModelSerializer):
    lecturer_name = serializers.CharField(source="lecturer.user.full_name", read_only=True)
    course_code = serializers.CharField(source="course.code", read_only=True)

    class Meta:
        model = CourseAssignment
        fields = ["id", "course", "course_code", "lecturer", "lecturer_name", "is_primary", "ended_at", "created_at"]
        read_only_fields = ["id", "ended_at", "created_at"]

    def validate_course(self, course):
        ensure_department_in_scope(self.context["request"].user, course.department_id)
        if not course.is_active:
            raise serializers.ValidationError("Course is inactive.")
        return course

    def validate_lecturer(self, lecturer):
        if not lecturer.user.is_active:
            raise serializers.ValidationError("Lecturer account is inactive.")
        return lecturer

    def validate(self, attrs):
        course, lecturer = attrs["course"], attrs["lecturer"]
        active = CourseAssignment.objects.filter(course=course, ended_at__isnull=True)
        if active.filter(lecturer=lecturer).exists():
            raise serializers.ValidationError("This lecturer is already assigned to the course.")
        if attrs.get("is_primary", True) and active.filter(is_primary=True).exists():
            raise serializers.ValidationError({"is_primary": "The course already has a primary lecturer. End that assignment or assign as non-primary."})
        return attrs
