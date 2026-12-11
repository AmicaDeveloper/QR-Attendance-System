import os
from datetime import date, timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction
from django.db.utils import InternalError, DatabaseError
from django.test import TestCase
from django.utils import timezone

from apps.academics.models import AcademicYear
from apps.accounts.models import Role, RoleCode, User, UserRole
from apps.attendance.models import AttendanceCorrectionRequest, AttendanceRecord, AttendanceRecordRevision
from apps.audit_logs.models import AuditEvent
from apps.enrolments.models import CourseEnrolment
from apps.qr_sessions.models import AttendanceRule, QRToken

from .factories import make_lecturer, make_session, make_structure, make_student, make_user


class SchemaBase(TestCase):
    def setUp(self):
        self.dept, self.prog, self.year, self.sem, self.course = make_structure()
        self.student = make_student(self.dept, self.prog)
        self.lecturer = make_lecturer(self.dept)
        self.session = make_session(self.course, self.lecturer, self.lecturer.user)

    def record(self, **kw):
        data = dict(session=self.session, student=self.student, course=self.course, status="PRESENT",
                    method="QR", validation_outcome="ACCEPTED")
        data.update(kw)
        return AttendanceRecord.objects.create(**data)


class RolesAndUsers(SchemaBase):
    def test_five_roles_seeded(self):
        self.assertEqual(set(Role.objects.values_list("code", flat=True)), {c for c, _ in RoleCode.choices})

    def test_email_unique_case_normalised(self):
        User.objects.create_user(email="Dup@Example.test", password="x", full_name="x")
        self.assertTrue(User.objects.filter(email="dup@example.test").exists())
        with self.assertRaises(IntegrityError):
            User.objects.create_user(email="DUP@example.test", password="x", full_name="y")

    def test_userrole_unscoped_duplicate_rejected(self):
        role = Role.objects.get(code="LECTURER")
        UserRole.objects.create(user=self.lecturer.user, role=role)
        with self.assertRaises(IntegrityError), transaction.atomic():
            UserRole.objects.create(user=self.lecturer.user, role=role)


class AcademicConstraints(SchemaBase):
    def test_only_one_active_year(self):
        AcademicYear.objects.filter(pk=self.year.pk).update(is_active=True)
        with self.assertRaises(IntegrityError):
            AcademicYear.objects.create(label="2030/2031", start_date=date(2030, 8, 1), end_date=date(2031, 7, 1), is_active=True)

    def test_year_end_before_start_rejected(self):
        with self.assertRaises(IntegrityError):
            AcademicYear.objects.create(label="2040/2041", start_date=date(2041, 1, 1), end_date=date(2040, 1, 1))

    def test_duplicate_student_registration_rejected(self):
        with self.assertRaises(IntegrityError):
            from apps.students.models import StudentProfile
            StudentProfile.objects.create(user=make_user("stu"), registration_number=self.student.registration_number,
                                          programme=self.prog, department=self.dept)

    def test_duplicate_course_code_in_semester_rejected(self):
        from apps.courses.models import Course
        with self.assertRaises(IntegrityError):
            Course.objects.create(code=self.course.code, title="Dup", department=self.dept, programme=self.prog, semester=self.sem)

    def test_duplicate_enrolment_rejected(self):
        CourseEnrolment.objects.create(student=self.student, course=self.course)
        with self.assertRaises(IntegrityError):
            CourseEnrolment.objects.create(student=self.student, course=self.course)

    def test_protect_prevents_deleting_department_in_use(self):
        from django.db.models import ProtectedError
        with self.assertRaises(ProtectedError):
            self.dept.delete()

    def test_rule_refresh_cannot_exceed_ttl(self):
        with self.assertRaises(IntegrityError):
            AttendanceRule.objects.create(token_ttl_seconds=20, refresh_interval_seconds=30)

    def test_session_end_must_follow_start(self):
        from apps.qr_sessions.models import AttendanceSession
        now = timezone.now()
        with self.assertRaises(IntegrityError):
            AttendanceSession.objects.create(course=self.course, lecturer=self.lecturer, scheduled_start=now,
                                             scheduled_end=now - timedelta(hours=1), created_by=self.lecturer.user)


class AttendanceConstraints(SchemaBase):
    def test_duplicate_session_student_rejected(self):
        self.record()
        with self.assertRaises(IntegrityError):
            self.record()

    def test_manual_requires_operator_and_reason(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.record(method="MANUAL", status="MANUAL_ENTRY", validation_outcome="MANUAL")
        rec = self.record(method="MANUAL", status="MANUAL_ENTRY", validation_outcome="MANUAL",
                          operator=self.lecturer.user, reason="Camera failure")
        self.assertEqual(rec.method, "MANUAL")

    def test_idempotency_key_unique_per_student(self):
        self.record(idempotency_key="abc")
        s2 = make_session(self.course, self.lecturer, self.lecturer.user)
        with self.assertRaises(IntegrityError):
            self.record(session=s2, idempotency_key="abc")

    def test_one_pending_correction_per_record(self):
        rec = self.record(status="ABSENT", method="SYSTEM", validation_outcome="SYSTEM")
        kw = dict(record=rec, requested_by=self.student.user, requested_status="PRESENT", reason="I was there")
        AttendanceCorrectionRequest.objects.create(**kw)
        with self.assertRaises(IntegrityError):
            AttendanceCorrectionRequest.objects.create(**kw)

    def test_qr_token_hash_unique(self):
        exp = timezone.now() + timedelta(seconds=30)
        QRToken.objects.create(session=self.session, token_hash="a" * 64, expires_at=exp)
        with self.assertRaises(IntegrityError):
            QRToken.objects.create(session=self.session, token_hash="a" * 64, expires_at=exp)


class AppendOnly(SchemaBase):
    def _revision(self):
        rec = self.record(status="ABSENT", method="SYSTEM", validation_outcome="SYSTEM")
        return AttendanceRecordRevision.objects.create(record=rec, previous_status="ABSENT", new_status="PRESENT",
                                                       actor=self.lecturer.user, reason="Verified")

    def test_audit_orm_update_and_delete_blocked(self):
        ev = AuditEvent.objects.create(action="TEST")
        ev.action = "CHANGED"
        with self.assertRaises(PermissionError):
            ev.save()
        with self.assertRaises(PermissionError):
            ev.delete()

    def test_audit_database_trigger_blocks_raw_update_and_delete(self):
        AuditEvent.objects.create(action="TEST")
        for sql in ("UPDATE audit_logs_auditevent SET action='X'", "DELETE FROM audit_logs_auditevent"):
            with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as cur:
                cur.execute(sql)
        self.assertEqual(AuditEvent.objects.filter(action="TEST").count(), 1)

    def test_queryset_bulk_update_blocked_by_trigger(self):
        AuditEvent.objects.create(action="TEST")
        with self.assertRaises(DatabaseError), transaction.atomic():
            AuditEvent.objects.update(action="TAMPERED")

    def test_revision_history_immutable(self):
        rev = self._revision()
        with self.assertRaises(DatabaseError), transaction.atomic():
            AttendanceRecordRevision.objects.filter(pk=rev.pk).update(new_status="ABSENT")
        with self.assertRaises(DatabaseError), transaction.atomic():
            AttendanceRecordRevision.objects.filter(pk=rev.pk).delete()


class BootstrapAndHealth(TestCase):
    def test_bootstrap_requires_env(self):
        with mock.patch.dict(os.environ, {"BOOTSTRAP_ADMIN_EMAIL": "", "BOOTSTRAP_ADMIN_PASSWORD": ""}):
            with self.assertRaises(CommandError):
                call_command("bootstrap_superadmin")

    def test_bootstrap_rejects_weak_password(self):
        with mock.patch.dict(os.environ, {"BOOTSTRAP_ADMIN_EMAIL": "root@example.test", "BOOTSTRAP_ADMIN_PASSWORD": "123"}):
            with self.assertRaises(CommandError):
                call_command("bootstrap_superadmin")
        self.assertFalse(User.objects.exists())

    def test_bootstrap_creates_admin_once_and_audits(self):
        env = {"BOOTSTRAP_ADMIN_EMAIL": "Root@Example.test", "BOOTSTRAP_ADMIN_PASSWORD": "Str0ng-Synthetic-Pw!"}
        with mock.patch.dict(os.environ, env):
            call_command("bootstrap_superadmin", stdout=StringIO())
            call_command("bootstrap_superadmin", stdout=StringIO())
        self.assertEqual(User.objects.filter(email="root@example.test").count(), 1)
        self.assertTrue(UserRole.objects.filter(user__email="root@example.test", role__code="SUPER_ADMIN").exists())
        self.assertTrue(AuditEvent.objects.filter(action="ACCOUNT_BOOTSTRAP").exists())

    def test_bootstrap_supports_flags_and_blocks_duplicate_email(self):
        existing = make_user("staff")
        with self.assertRaises(CommandError):
            call_command(
                "bootstrap_superadmin",
                email=existing.email,
                password="Str0ng-Synthetic-Pw!",
            )
        with mock.patch.dict(os.environ, {"BOOTSTRAP_ADMIN_NAME": ""}):
            call_command(
                "bootstrap_superadmin",
                email="FlagAdmin@Example.test",
                password="Str0ng-Synthetic-Pw!",
                name="",
                stdout=StringIO(),
            )
        u = User.objects.get(email="flagadmin@example.test")
        self.assertEqual(u.full_name, "System Administrator")
        self.assertTrue(UserRole.objects.filter(user=u, role__code="SUPER_ADMIN").exists())

    def test_run_migration_command_rejects_unknown_and_missing_url(self):
        import run_migration_command

        with self.assertRaises(SystemExit):
            run_migration_command.main(["dropdb"])
        with mock.patch.dict(os.environ, {"MIGRATION_DATABASE_URL": ""}, clear=False):
            with mock.patch("run_migration_command._load_env_file"):
                with self.assertRaises(SystemExit):
                    run_migration_command.main(["migrate"])
        with mock.patch.dict(
            os.environ,
            {"MIGRATION_DATABASE_URL": "postgresql://postgres: ref:pw @ example.com:5432/postgres"},
            clear=False,
        ):
            with self.assertRaises(SystemExit):
                run_migration_command.main(["check_connection"])

    def test_health_endpoint_reports_database_ok(self):
        resp = self.client.get("/api/v1/health/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["data"]["database"], "ok")

    def test_scheduled_command_requires_configured_secret(self):
        with mock.patch.dict(os.environ, {"CRON_SECRET": ""}):
            resp = self.client.get("/api/v1/cron/close-expired-sessions/")
        self.assertEqual(resp.status_code, 503)

    def test_scheduled_command_rejects_invalid_secret(self):
        with mock.patch.dict(os.environ, {"CRON_SECRET": "test-secret-value"}):
            resp = self.client.get(
                "/api/v1/cron/close-expired-sessions/",
                HTTP_AUTHORIZATION="Bearer incorrect",
            )
        self.assertEqual(resp.status_code, 401)

    def test_scheduled_command_runs_only_after_secret_validation(self):
        with mock.patch.dict(os.environ, {"CRON_SECRET": "test-secret-value"}):
            with mock.patch("apps.core.views.call_command") as run_command:
                resp = self.client.get(
                    "/api/v1/cron/close-expired-sessions/",
                    HTTP_AUTHORIZATION="Bearer test-secret-value",
                )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["command"], "close_expired_sessions")
        run_command.assert_called_once()

    def test_scheduled_command_does_not_run_unlisted_command(self):
        with mock.patch.dict(os.environ, {"CRON_SECRET": "test-secret-value"}):
            with mock.patch("apps.core.views.call_command") as run_command:
                resp = self.client.get(
                    "/api/v1/cron/not-a-command/",
                    HTTP_AUTHORIZATION="Bearer test-secret-value",
                )
        self.assertEqual(resp.status_code, 404)
        run_command.assert_not_called()
