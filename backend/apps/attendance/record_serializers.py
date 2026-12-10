from rest_framework import serializers

from apps.qr_sessions.models import AttendanceSession
from apps.students.models import StudentProfile

from .models import AttendanceCorrectionRequest, AttendanceRecord, AttendanceRecordRevision, AttendanceStatus as S

MANUAL_STATUSES = (S.PRESENT, S.LATE, S.EXCUSED, S.MANUAL_ENTRY)
CORRECTION_STATUS_CHOICES = AttendanceCorrectionRequest.Status.choices
SESSION_STATUS_CHOICES = AttendanceSession.Status.choices
RECORD_METHOD_CHOICES = AttendanceRecord.Method.choices
STUDENT_REQUESTABLE_CHOICES = [(s.value, s.label) for s in (S.PRESENT, S.LATE, S.EXCUSED)]
CORRECTION_STATUSES = (S.PRESENT, S.LATE, S.EXCUSED, S.ABSENT, S.MANUAL_ENTRY, S.PENDING_REVIEW)


class RevisionSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", read_only=True)

    class Meta:
        model = AttendanceRecordRevision
        fields = ["id", "previous_status", "new_status", "actor_name", "reason", "correction_request", "created_at"]


class StudentRevisionSerializer(RevisionSerializer):
    class Meta(RevisionSerializer.Meta):
        fields = ["id", "previous_status", "new_status", "reason", "created_at"]  # students see what changed and why, not who


class RecordSerializer(serializers.ModelSerializer):
    course_code = serializers.CharField(source="course.code", read_only=True)
    session_title = serializers.CharField(source="session.title", read_only=True)
    session_date = serializers.DateTimeField(source="session.scheduled_start", read_only=True)
    student_registration_number = serializers.CharField(source="student.registration_number", read_only=True)
    student_name = serializers.CharField(source="student.user.full_name", read_only=True)
    operator_name = serializers.CharField(source="operator.full_name", read_only=True, default=None)
    pending_correction = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = AttendanceRecord
        fields = ["id", "session", "session_title", "session_date", "course", "course_code", "student", "student_registration_number",
                  "student_name", "status", "method", "validation_outcome", "recorded_at", "operator_name", "reason", "pending_correction"]
        read_only_fields = fields


class RecordStudentSerializer(RecordSerializer):
    class Meta(RecordSerializer.Meta):
        fields = [f for f in RecordSerializer.Meta.fields if f not in ("operator_name", "student")]
        read_only_fields = fields


class RecordDetailMixin:
    def get_revisions(self, obj) -> list:
        cls = StudentRevisionSerializer if self.student_view else RevisionSerializer
        return cls(obj.revisions.all(), many=True).data


class RecordDetailSerializer(RecordDetailMixin, RecordSerializer):
    student_view = False
    revisions = serializers.SerializerMethodField()

    class Meta(RecordSerializer.Meta):
        fields = RecordSerializer.Meta.fields + ["revisions"]
        read_only_fields = fields


class RecordStudentDetailSerializer(RecordDetailMixin, RecordStudentSerializer):
    student_view = True
    revisions = serializers.SerializerMethodField()

    class Meta(RecordStudentSerializer.Meta):
        fields = RecordStudentSerializer.Meta.fields + ["revisions"]
        read_only_fields = fields


class ManualEntrySerializer(serializers.Serializer):
    session = serializers.UUIDField()
    student = serializers.PrimaryKeyRelatedField(queryset=StudentProfile.objects.all())
    status = serializers.ChoiceField(choices=[(s.value, s.label) for s in MANUAL_STATUSES])
    reason = serializers.CharField(min_length=5, max_length=500, trim_whitespace=True)


class CorrectSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[(s.value, s.label) for s in CORRECTION_STATUSES])
    reason = serializers.CharField(min_length=5, max_length=500, trim_whitespace=True)


class CorrectionRequestSerializer(serializers.ModelSerializer):
    course_code = serializers.CharField(source="record.course.code", read_only=True)
    session_date = serializers.DateTimeField(source="record.session.scheduled_start", read_only=True)
    current_status = serializers.CharField(source="record.status", read_only=True)
    student_registration_number = serializers.CharField(source="record.student.registration_number", read_only=True)
    student_name = serializers.CharField(source="record.student.user.full_name", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.full_name", read_only=True, default=None)

    class Meta:
        model = AttendanceCorrectionRequest
        fields = ["id", "record", "course_code", "session_date", "student_registration_number", "student_name", "current_status",
                  "requested_status", "reason", "status", "reviewed_by_name", "review_note", "reviewed_at", "created_at"]
        read_only_fields = fields


class CorrectionRequestStudentSerializer(CorrectionRequestSerializer):
    class Meta(CorrectionRequestSerializer.Meta):
        fields = [f for f in CorrectionRequestSerializer.Meta.fields if f != "reviewed_by_name"]
        read_only_fields = fields


class CorrectionCreateSerializer(serializers.Serializer):
    record = serializers.UUIDField()
    requested_status = serializers.ChoiceField(choices=STUDENT_REQUESTABLE_CHOICES)
    reason = serializers.CharField(min_length=10, max_length=1000, trim_whitespace=True)


class ReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["APPROVE", "REJECT"])
    note = serializers.CharField(required=False, allow_blank=True, max_length=500, default="")
