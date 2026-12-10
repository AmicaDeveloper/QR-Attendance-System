import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, RoleCode
from apps.attendance import services
from apps.attendance.models import AttendanceRecord
from apps.audit_logs.models import AuditEvent
from apps.core.throttles import CheckInThrottle, QRIssueThrottle
from apps.courses.models import CourseAssignment
from apps.departments.models import Department
from apps.enrolments.models import CourseEnrolment
from apps.programmes.models import Programme
from apps.qr_sessions import tokens
from apps.qr_sessions.models import AttendanceRule, AttendanceSession, CheckInAttempt, QRToken
from apps.qr_sessions.rules import resolve_rule
from apps.academics.models import Semester

from .factories import client_for, give_role, make_lecturer, make_structure, make_student, user_with_role

SESSIONS, CHECKIN, RULES = "/api/v1/attendance/sessions/", "/api/v1/attendance/check-in/", "/api/v1/attendance/rules/"
NOW = timezone.now


class World:
    """Shared synthetic fixture: one course, an assigned lecturer, three enrolled students, outsiders."""

    def build(self):
        cache.clear()
        for code, _ in RoleCode.choices:
            Role.objects.get_or_create(code=code)
        self.dept, self.prog, self.year, self.sem, self.course = make_structure()
        today = timezone.localdate()
        Semester.objects.filter(pk=self.sem.pk).update(start_date=today - timedelta(days=30), end_date=today + timedelta(days=60))
        self.dept_b = Department.objects.create(name="Business", code="BUS")
        self.prog_b = Programme.objects.create(name="BBA", code="BBA", department=self.dept_b)
        self.lec = give_role(make_lecturer(self.dept).user, RoleCode.LECTURER).lecturer_profile
        self.lec2 = give_role(make_lecturer(self.dept).user, RoleCode.LECTURER).lecturer_profile  # not assigned
        CourseAssignment.objects.create(course=self.course, lecturer=self.lec)
        self.students = []
        for _ in range(3):
            s = make_student(self.dept, self.prog)
            give_role(s.user, RoleCode.STUDENT)
            CourseEnrolment.objects.create(student=s, course=self.course)
            self.students.append(s)
        self.s_out = give_role(make_student(self.dept, self.prog).user, RoleCode.STUDENT).student_profile  # not enrolled
        self.admin = user_with_role(RoleCode.SUPER_ADMIN)
        self.acad = user_with_role(RoleCode.ACADEMIC_ADMIN, self.dept)
        self.acad_b = user_with_role(RoleCode.ACADEMIC_ADMIN, self.dept_b)
        self.auditor = user_with_role(RoleCode.AUDIT_REVIEWER)
        self.c_lec, self.c_lec2, self.c_admin, self.c_acad, self.c_acad_b, self.c_aud, self.c_out = (
            client_for(u) for u in (self.lec.user, self.lec2.user, self.admin, self.acad, self.acad_b, self.auditor, self.s_out.user))
        self.c_stu = [client_for(s.user) for s in self.students]

    def session(self, start=-5, end=55, status="SCHEDULED", opened=None, **kw):
        now = NOW()
        s = AttendanceSession.objects.create(course=self.course, lecturer=self.lec, created_by=self.lec.user, status=status,
                                             scheduled_start=now + timedelta(minutes=start), scheduled_end=now + timedelta(minutes=end), **kw)
        if status == "OPEN":
            AttendanceSession.objects.filter(pk=s.pk).update(opened_at=opened or now + timedelta(minutes=start))
            s.refresh_from_db()
        return s

    def open_session(self, **kw):
        return self.session(status="OPEN", **kw)

    def qr(self, session):
        return services.issue_qr(session, self.lec.user)["payload"]

    def scan(self, client, payload, **headers):
        return client.post(CHECKIN, {"token": payload}, format="json", **headers)


class RuleTests(World, TestCase):
    def setUp(self):
        self.build()

    def test_resolution_precedence(self):
        self.assertEqual(resolve_rule(self.course).token_ttl_seconds, 30)  # settings default
        AttendanceRule.objects.create(token_ttl_seconds=60, refresh_interval_seconds=50)
        self.assertEqual(resolve_rule(self.course).token_ttl_seconds, 60)  # global
        AttendanceRule.objects.create(department=self.dept, token_ttl_seconds=90, refresh_interval_seconds=60)
        self.assertEqual(resolve_rule(self.course).token_ttl_seconds, 90)  # department
        AttendanceRule.objects.create(course=self.course, token_ttl_seconds=120, refresh_interval_seconds=100)
        self.assertEqual(resolve_rule(self.course).token_ttl_seconds, 120)  # course

    def test_only_super_admin_writes_rules_and_validation(self):
        body = {"department": str(self.dept.pk), "token_ttl_seconds": 45, "refresh_interval_seconds": 30}
        for c in (self.c_acad, self.c_lec, self.c_stu[0], self.c_aud):
            self.assertEqual(c.post(RULES, body, format="json").status_code, 403)
        self.assertEqual(self.c_admin.post(RULES, body, format="json").status_code, 201)
        self.assertEqual(self.c_admin.post(RULES, body, format="json").status_code, 400)  # duplicate scope
        self.assertEqual(self.c_admin.post(RULES, {"course": str(self.course.pk), "token_ttl_seconds": 20, "refresh_interval_seconds": 30}, format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(RULES, {"course": str(self.course.pk), "token_ttl_seconds": 5}, format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(RULES, {"course": str(self.course.pk), "department": str(self.dept.pk)}, format="json").status_code, 400)
        self.assertEqual(self.c_acad.get(RULES).status_code, 200)
        self.assertEqual(self.c_lec.get(RULES).status_code, 403)


class SessionTests(World, TestCase):
    def setUp(self):
        self.build()

    def body(self, start=60, end=120, **kw):
        now = NOW()
        return {"course": str(self.course.pk), "title": "Lecture 1", "scheduled_start": (now + timedelta(minutes=start)).isoformat(),
                "scheduled_end": (now + timedelta(minutes=end)).isoformat(), **kw}

    def test_lecturer_creates_session_for_assigned_course(self):
        r = self.c_lec.post(SESSIONS, self.body(), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["data"]["status"], "SCHEDULED")
        self.assertEqual(r.json()["data"]["lecturer"], str(self.lec.pk))
        self.assertTrue(AuditEvent.objects.filter(action="SESSION_CREATED").exists())

    def test_creation_rules(self):
        self.assertEqual(self.c_lec2.post(SESSIONS, self.body(), format="json").status_code, 400)  # not assigned
        self.assertEqual(self.c_lec.post(SESSIONS, self.body(end=30), format="json").status_code, 400)  # end before start
        self.assertEqual(self.c_lec.post(SESSIONS, self.body(end=60 + 13 * 60), format="json").status_code, 400)  # too long
        far = NOW() + timedelta(days=400)
        self.assertEqual(self.c_lec.post(SESSIONS, {**self.body(), "scheduled_start": far.isoformat(), "scheduled_end": (far + timedelta(hours=1)).isoformat()}, format="json").status_code, 400)  # outside semester
        self.assertEqual(self.c_lec.post(SESSIONS, self.body(), format="json").status_code, 201)
        self.assertEqual(self.c_lec.post(SESSIONS, self.body(start=90, end=150), format="json").status_code, 400)  # overlap
        self.assertEqual(self.c_lec.post(SESSIONS, {**self.body(start=300, end=360), "lecturer": str(self.lec2.pk)}, format="json").status_code, 400)  # impersonating another lecturer
        self.assertEqual(AttendanceSession.objects.count(), 1)

    def test_roles_that_cannot_create(self):
        for c in (self.c_stu[0], self.c_aud):
            self.assertEqual(c.post(SESSIONS, self.body(), format="json").status_code, 403)

    def test_admin_must_name_an_assigned_lecturer_and_academic_scope_applies(self):
        self.assertEqual(self.c_admin.post(SESSIONS, self.body(), format="json").status_code, 400)  # no lecturer given
        self.assertEqual(self.c_admin.post(SESSIONS, {**self.body(), "lecturer": str(self.lec2.pk)}, format="json").status_code, 400)  # unassigned
        self.assertEqual(self.c_acad.post(SESSIONS, {**self.body(), "lecturer": str(self.lec.pk)}, format="json").status_code, 201)
        self.assertEqual(self.c_acad_b.post(SESSIONS, {**self.body(start=300, end=360), "lecturer": str(self.lec.pk)}, format="json").status_code, 403)

    def test_visibility_by_role(self):
        s = self.session()
        self.assertEqual(self.c_lec.get(f"{SESSIONS}{s.pk}/").status_code, 200)
        self.assertEqual(self.c_lec2.get(f"{SESSIONS}{s.pk}/").status_code, 404)
        self.assertEqual(self.c_acad.get(f"{SESSIONS}{s.pk}/").status_code, 200)
        self.assertEqual(self.c_acad_b.get(f"{SESSIONS}{s.pk}/").status_code, 404)
        self.assertEqual(self.c_stu[0].get(f"{SESSIONS}{s.pk}/").status_code, 200)  # enrolled
        self.assertEqual(self.c_out.get(f"{SESSIONS}{s.pk}/").status_code, 404)  # not enrolled
        self.assertEqual(self.c_aud.get(SESSIONS).status_code, 403)

    def test_date_filter_and_status_filter(self):
        self.session()
        self.session(start=300, end=360)
        today = timezone.localdate().isoformat()
        self.assertGreaterEqual(self.c_lec.get(SESSIONS, {"date": today}).json()["pagination"]["count"], 1)
        self.assertEqual(self.c_lec.get(SESSIONS, {"status": "OPEN"}).json()["pagination"]["count"], 0)

    def test_edit_only_while_scheduled(self):
        s = self.session(start=120, end=180)
        self.assertEqual(self.c_lec.patch(f"{SESSIONS}{s.pk}/", {"title": "Renamed", "late_after_minutes": 10}, format="json").status_code, 200)
        self.assertEqual(self.c_lec.patch(f"{SESSIONS}{s.pk}/", {"late_after_minutes": 999}, format="json").status_code, 400)
        self.assertEqual(self.c_lec2.patch(f"{SESSIONS}{s.pk}/", {"title": "Hijack"}, format="json").status_code, 404)
        AttendanceSession.objects.filter(pk=s.pk).update(status="OPEN")
        self.assertEqual(self.c_lec.patch(f"{SESSIONS}{s.pk}/", {"title": "Late edit"}, format="json").status_code, 400)

    def test_open_rules_and_authorisation(self):
        s = self.session()
        self.assertEqual(self.c_lec2.post(f"{SESSIONS}{s.pk}/open/").status_code, 404)  # cannot even see it
        self.assertEqual(self.c_acad.post(f"{SESSIONS}{s.pk}/open/").status_code, 403)  # academic admins do not run sessions
        self.assertEqual(self.c_stu[0].post(f"{SESSIONS}{s.pk}/open/").status_code, 403)
        r = self.c_lec.post(f"{SESSIONS}{s.pk}/open/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.json()["data"]["status"], bool(r.json()["data"]["opened_at"])), ("OPEN", True))
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{s.pk}/open/").status_code, 400)  # already open
        self.assertTrue(AuditEvent.objects.filter(action="SESSION_OPENED", target_id=str(s.pk)).exists())

    def test_open_window(self):
        too_early = self.session(start=120, end=180)
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{too_early.pk}/open/").status_code, 400)
        over = self.session(start=-180, end=-60)
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{over.pk}/open/").status_code, 400)
        soon = self.session(start=20, end=80)
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{soon.pk}/open/").status_code, 200)  # within the 30-minute early window

    def test_unassigned_lecturer_loses_access_when_assignment_ends(self):
        s = self.session()
        CourseAssignment.objects.filter(course=self.course).update(ended_at=NOW())
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{s.pk}/open/").status_code, 403)  # can still see own past session, cannot run it

    def test_only_one_open_session_per_course(self):
        a, b = self.session(), self.session(start=10, end=70)
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{a.pk}/open/").status_code, 200)
        r = self.c_lec.post(f"{SESSIONS}{b.pk}/open/")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "session_conflict"))
        self.c_lec.post(f"{SESSIONS}{a.pk}/close/")
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{b.pk}/open/").status_code, 200)

    def test_cancel(self):
        s = self.session()
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{s.pk}/cancel/").status_code, 200)
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{s.pk}/open/").status_code, 400)
        o = self.open_session()
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{o.pk}/cancel/").status_code, 400)

    def test_close_records_absences_revokes_tokens_and_audits(self):
        s = self.open_session()
        payload = self.qr(s)
        self.assertEqual(self.scan(self.c_stu[0], payload).status_code, 201)
        CourseEnrolment.objects.filter(student=self.students[2]).update(status="DROPPED")  # dropped: must not get an absence
        r = self.c_lec.post(f"{SESSIONS}{s.pk}/close/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["data"]["summary"], {"enrolled": 2, "checked_in": 1, "marked_absent": 1})
        recs = {x.student_id: x for x in AttendanceRecord.objects.filter(session=s)}
        self.assertEqual(recs[self.students[0].pk].status, "PRESENT")
        self.assertEqual((recs[self.students[1].pk].status, recs[self.students[1].pk].method, recs[self.students[1].pk].validation_outcome), ("ABSENT", "SYSTEM", "SYSTEM"))
        self.assertNotIn(self.students[2].pk, recs)
        self.assertFalse(QRToken.objects.filter(session=s, revoked_at__isnull=True).exists())
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{s.pk}/close/").status_code, 400)
        self.assertTrue(AuditEvent.objects.filter(action="SESSION_CLOSED", metadata__marked_absent=1).exists())
        self.assertEqual(self.scan(self.c_stu[1], payload).json()["error"]["code"], "session_closed")  # late scan cannot flip the absence

    def test_super_admin_may_operate_sessions(self):
        s = self.session()
        self.assertEqual(self.c_admin.post(f"{SESSIONS}{s.pk}/open/").status_code, 200)
        self.assertEqual(self.c_admin.post(f"{SESSIONS}{s.pk}/qr/").status_code, 200)
        self.assertEqual(self.c_admin.post(f"{SESSIONS}{s.pk}/close/").status_code, 200)

    def test_auto_close_command_closes_only_long_expired_sessions(self):
        stale = self.open_session(start=-300, end=-120)
        AttendanceSession.objects.filter(pk=stale.pk).update(status="OPEN")
        from apps.courses.models import Course
        other = Course.objects.create(code="CSC888", title="Other", department=self.dept, programme=self.prog, semester=self.sem)
        recent = AttendanceSession.objects.create(course=other, lecturer=self.lec, created_by=self.lec.user, status="OPEN", opened_at=NOW(),
                                                  scheduled_start=NOW() - timedelta(minutes=100), scheduled_end=NOW() - timedelta(minutes=10))
        out = StringIO()
        call_command("close_expired_sessions", stdout=out)
        stale.refresh_from_db(); recent.refresh_from_db()
        self.assertEqual((stale.status, recent.status), ("CLOSED", "OPEN"))
        self.assertIn("Closed 1", out.getvalue())
        self.assertTrue(AttendanceRecord.objects.filter(session=stale, status="ABSENT").count() == 3)
        self.assertTrue(AuditEvent.objects.filter(action="SESSION_CLOSED", metadata__automatic=True).exists())


class QRIssueTests(World, TestCase):
    def setUp(self):
        self.build()
        self.s = self.open_session()
        self.url = f"{SESSIONS}{self.s.pk}/qr/"

    def test_issue_returns_payload_image_and_stores_only_the_hash(self):
        r = self.c_lec.post(self.url)
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()["data"]
        self.assertTrue(d["payload"].startswith("KUQR1."))
        self.assertTrue(d["image"].startswith("data:image/png;base64,"))
        self.assertEqual((d["ttl_seconds"], d["refresh_in_seconds"]), (30, 25))
        raw = d["payload"][len(tokens.PREFIX):]
        self.assertGreaterEqual(len(raw), 43)  # 256 bits
        t = QRToken.objects.get()
        self.assertEqual(t.token_hash, tokens.hash_token(raw))
        self.assertNotIn(raw, t.token_hash)
        self.assertFalse(any(raw in str(v) for v in AuditEvent.objects.values_list("metadata", flat=True)))
        for forbidden in (self.students[0].user.email, self.students[0].registration_number):
            self.assertNotIn(forbidden, d["payload"])  # no personal data in the QR

    def test_png_is_a_decodable_image(self):
        import base64
        import io

        from PIL import Image

        d = self.c_lec.post(self.url).json()["data"]
        img = Image.open(io.BytesIO(base64.b64decode(d["image"].split(",", 1)[1])))
        self.assertEqual(img.format, "PNG")
        self.assertGreater(img.size[0], 100)

    def test_each_issue_is_unique_and_previous_token_stays_valid_until_expiry(self):
        payloads = {self.c_lec.post(self.url).json()["data"]["payload"] for _ in range(20)}
        self.assertEqual(len(payloads), 20)
        first = sorted(payloads)[0]
        self.assertEqual(self.scan(self.c_stu[0], first).status_code, 201)

    def test_display_start_is_audited_once_not_per_rotation(self):
        for _ in range(4):
            self.c_lec.post(self.url)
        self.assertEqual(AuditEvent.objects.filter(action="QR_DISPLAY_STARTED").count(), 1)
        self.assertEqual(QRToken.objects.count(), 4)

    def test_requires_open_session(self):
        sched = self.session(start=20, end=80)
        r = self.c_lec.post(f"{SESSIONS}{sched.pk}/qr/")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "session_conflict"))

    def test_only_operators_can_get_qr(self):
        for c, code in ((self.c_stu[0], 403), (self.c_acad, 403), (self.c_aud, 403), (self.c_lec2, 404), (self.c_out, 403)):
            self.assertEqual(c.post(self.url).status_code, code)
        self.assertEqual(QRToken.objects.count(), 0)

    def test_get_is_not_allowed_and_anonymous_rejected(self):
        self.assertEqual(self.c_lec.get(self.url).status_code, 405)
        self.assertEqual(APIClient().post(self.url).status_code, 401)

    def test_issue_is_rate_limited(self):
        with mock.patch.object(QRIssueThrottle, "THROTTLE_RATES", {"qr_issue": "3/min"}):
            codes = [self.c_lec.post(self.url).status_code for _ in range(5)]
        self.assertEqual(codes, [200, 200, 200, 429, 429])

    def test_rule_controls_ttl(self):
        AttendanceRule.objects.create(course=self.course, token_ttl_seconds=100, refresh_interval_seconds=80)
        d = self.c_lec.post(self.url).json()["data"]
        self.assertEqual((d["ttl_seconds"], d["refresh_in_seconds"]), (100, 80))
        self.assertAlmostEqual((QRToken.objects.get().expires_at - NOW()).total_seconds(), 100, delta=3)


class CheckInTests(World, TestCase):
    def setUp(self):
        self.build()
        self.s = self.open_session()
        self.payload = self.qr(self.s)

    def test_success_records_server_side_present_attendance(self):
        r = self.scan(self.c_stu[0], self.payload)
        self.assertEqual(r.status_code, 201, r.content)
        d = r.json()["data"]
        self.assertEqual((d["message"], d["record"]["status"], d["record"]["course"]), ("Attendance recorded.", "PRESENT", self.course.code))
        rec = AttendanceRecord.objects.get()
        self.assertEqual((rec.student_id, rec.session_id, rec.course_id, rec.method, rec.validation_outcome), (self.students[0].pk, self.s.pk, self.course.pk, "QR", "ACCEPTED"))
        self.assertLess(abs((rec.recorded_at - NOW()).total_seconds()), 5)
        self.assertEqual(CheckInAttempt.objects.get().outcome, "ACCEPTED")
        self.assertTrue(AuditEvent.objects.filter(action="ATTENDANCE_CHECK_IN", actor=self.students[0].user).exists())

    def test_client_supplied_identity_status_and_time_are_ignored(self):
        forged = {"token": self.payload, "student": str(self.students[1].pk), "student_id": str(self.students[1].pk), "status": "EXCUSED",
                  "recorded_at": "2000-01-01T00:00:00Z", "session": str(self.s.pk), "method": "MANUAL"}
        r = self.c_stu[0].post(CHECKIN, forged, format="json")
        self.assertEqual(r.status_code, 201)
        rec = AttendanceRecord.objects.get()
        self.assertEqual((rec.student_id, rec.status, rec.method), (self.students[0].pk, "PRESENT", "QR"))
        self.assertGreater(rec.recorded_at.year, 2020)

    def test_late_threshold_measured_from_open_time(self):
        AttendanceSession.objects.filter(pk=self.s.pk).update(status="CLOSED")
        late = self.open_session(start=-40, end=20, opened=NOW() - timedelta(minutes=20))
        r = self.scan(self.c_stu[0], self.qr(late))
        self.assertEqual((r.status_code, r.json()["data"]["record"]["status"], r.json()["data"]["message"]), (201, "LATE", "Attendance recorded as late."))

    def test_lecturer_opening_late_does_not_make_students_late(self):
        AttendanceSession.objects.filter(pk=self.s.pk).update(status="CLOSED")
        s = self.open_session(start=-40, end=20, opened=NOW() - timedelta(minutes=2))
        self.assertEqual(self.scan(self.c_stu[0], self.qr(s)).json()["data"]["record"]["status"], "PRESENT")

    def test_session_and_rule_override_late_minutes(self):
        AttendanceSession.objects.filter(pk=self.s.pk).update(status="CLOSED")
        s = self.open_session(start=-12, end=40, opened=NOW() - timedelta(minutes=12), late_after_minutes=10)
        self.assertEqual(self.scan(self.c_stu[0], self.qr(s)).json()["data"]["record"]["status"], "LATE")
        s.late_after_minutes = None
        s.save()
        AttendanceRule.objects.create(course=self.course, late_after_minutes=30)
        self.assertEqual(self.scan(self.c_stu[1], self.qr(s)).json()["data"]["record"]["status"], "PRESENT")

    def test_invalid_payloads_are_rejected_and_logged(self):
        bad = ["", "   ", "garbage", "KUQR1.", "KUQR1.not-a-real-token-at-all-0123456789", "KUQR1." + "A" * 200, "x" * 5000,
               "KUQR1.'; DROP TABLE attendance_attendancerecord;--", "<script>alert(1)</script>", self.payload[len(tokens.PREFIX):]]
        for p in bad:
            r = self.c_stu[0].post(CHECKIN, {"token": p}, format="json")
            self.assertIn(r.status_code, (400,), p[:30])
        self.assertEqual(AttendanceRecord.objects.count(), 0)
        self.assertTrue(CheckInAttempt.objects.filter(outcome="INVALID").exists())
        self.assertTrue(AuditEvent.objects.filter(action="ATTENDANCE_CHECK_IN_REJECTED", metadata__reason="INVALID").exists())
        self.assertEqual(self.c_stu[0].post(CHECKIN, {}, format="json").status_code, 400)
        self.assertEqual(self.c_stu[0].post(CHECKIN, {"token": {"a": 1}}, format="json").status_code, 400)

    def test_token_without_prefix_is_not_accepted(self):
        self.assertEqual(self.scan(self.c_stu[0], self.payload[len(tokens.PREFIX):]).json()["error"]["code"], "invalid_qr")

    def test_expired_token_rejected_but_grace_window_allows_slow_scans(self):
        QRToken.objects.update(expires_at=NOW() - timedelta(seconds=5))  # inside the 10 s grace
        self.assertEqual(self.scan(self.c_stu[0], self.payload).status_code, 201)
        QRToken.objects.update(expires_at=NOW() - timedelta(seconds=15))  # beyond grace
        r = self.scan(self.c_stu[1], self.payload)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (400, "expired_qr"))
        self.assertEqual(AttendanceRecord.objects.count(), 1)
        self.assertTrue(CheckInAttempt.objects.filter(outcome="EXPIRED", student=self.students[1]).exists())

    def test_revoked_token_rejected(self):
        QRToken.objects.update(revoked_at=NOW())
        self.assertEqual(self.scan(self.c_stu[0], self.payload).json()["error"]["code"], "expired_qr")

    def test_closed_scheduled_and_overrun_sessions_reject(self):
        AttendanceSession.objects.filter(pk=self.s.pk).update(scheduled_end=NOW() - timedelta(minutes=1))  # still OPEN but window over
        self.assertEqual(self.scan(self.c_stu[0], self.payload).json()["error"]["code"], "session_closed")
        AttendanceSession.objects.filter(pk=self.s.pk).update(status="CLOSED")
        r = self.scan(self.c_stu[0], self.payload)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "session_closed"))
        self.assertEqual(AttendanceRecord.objects.count(), 0)

    def test_not_enrolled_and_dropped_students_rejected(self):
        r = self.scan(self.c_out, self.payload)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "not_enrolled"))
        CourseEnrolment.objects.filter(student=self.students[0]).update(status="DROPPED")
        self.assertEqual(self.scan(self.c_stu[0], self.payload).status_code, 403)
        self.assertEqual(AttendanceRecord.objects.count(), 0)
        self.assertTrue(CheckInAttempt.objects.filter(outcome="NOT_ENROLLED", student=self.s_out).exists())

    def test_token_for_one_course_gives_no_credit_in_another(self):
        from apps.courses.models import Course

        other = Course.objects.create(code="CSC777", title="Other", department=self.dept, programme=self.prog, semester=self.sem)
        CourseEnrolment.objects.create(student=self.students[0], course=other)
        AttendanceSession.objects.filter(pk=self.s.pk).update(status="CLOSED")
        s2 = AttendanceSession.objects.create(course=other, lecturer=self.lec, created_by=self.lec.user, status="OPEN", opened_at=NOW(),
                                              scheduled_start=NOW() - timedelta(minutes=1), scheduled_end=NOW() + timedelta(hours=1))
        self.assertEqual(self.scan(self.c_stu[1], services.issue_qr(s2, self.lec.user)["payload"]).status_code, 403)  # students[1] not in `other`

    def test_duplicate_attendance_prevented(self):
        self.assertEqual(self.scan(self.c_stu[0], self.payload).status_code, 201)
        r = self.scan(self.c_stu[0], self.payload)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "duplicate_attendance"))
        self.assertEqual(AttendanceRecord.objects.count(), 1)
        self.assertEqual(CheckInAttempt.objects.filter(outcome="DUPLICATE").count(), 1)

    def test_manual_record_blocks_qr_duplicate(self):
        AttendanceRecord.objects.create(session=self.s, student=self.students[0], course=self.course, status="MANUAL_ENTRY", method="MANUAL",
                                        validation_outcome="MANUAL", operator=self.lec.user, reason="Camera failure")
        self.assertEqual(self.scan(self.c_stu[0], self.payload).status_code, 409)
        self.assertEqual(AttendanceRecord.objects.get().status, "MANUAL_ENTRY")

    def test_idempotent_retry_returns_same_record(self):
        h = {"HTTP_IDEMPOTENCY_KEY": "retry-key-0001"}
        first = self.scan(self.c_stu[0], self.payload, **h)
        again = self.scan(self.c_stu[0], self.payload, **h)
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(first.json()["data"]["record"]["id"], again.json()["data"]["record"]["id"])
        self.assertEqual(AttendanceRecord.objects.count(), 1)
        self.assertEqual(AuditEvent.objects.filter(action="ATTENDANCE_CHECK_IN").count(), 1)
        self.assertEqual(self.scan(self.c_stu[1], self.payload, **h).status_code, 201)  # same key, different student: independent

    def test_idempotency_key_cannot_be_reused_across_sessions_and_must_be_wellformed(self):
        h = {"HTTP_IDEMPOTENCY_KEY": "reused-key-001"}
        self.scan(self.c_stu[0], self.payload, **h)
        AttendanceSession.objects.filter(pk=self.s.pk).update(status="CLOSED")
        s2 = self.open_session(start=-2, end=50)
        r = self.scan(self.c_stu[0], self.qr(s2), **h)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.scan(self.c_stu[1], self.payload, HTTP_IDEMPOTENCY_KEY="bad key!").status_code, 400)

    def test_only_students_can_check_in(self):
        for c, code in ((self.c_lec, 403), (self.c_admin, 403), (self.c_acad, 403), (self.c_aud, 403), (APIClient(), 401)):
            self.assertEqual(self.scan(c, self.payload).status_code, code)
        self.assertEqual(AttendanceRecord.objects.count(), 0)

    def test_student_role_without_profile_is_rejected(self):
        u = user_with_role(RoleCode.STUDENT)
        self.assertEqual(self.scan(client_for(u), self.payload).status_code, 400)

    def test_deactivated_student_cannot_check_in(self):
        self.students[0].user.is_active = False
        self.students[0].user.save()
        self.assertEqual(self.scan(self.c_stu[0], self.payload).status_code, 401)

    def test_check_in_rate_limited_per_user(self):
        with mock.patch.object(CheckInThrottle, "THROTTLE_RATES", {"check_in": "2/min"}):
            codes = [self.c_stu[0].post(CHECKIN, {"token": "KUQR1.nope"}, format="json").status_code for _ in range(4)]
            other = self.c_stu[1].post(CHECKIN, {"token": "KUQR1.nope"}, format="json").status_code
        self.assertEqual(codes, [400, 400, 429, 429])
        self.assertEqual(other, 400)  # another student is unaffected

    def test_shared_token_works_for_any_enrolled_student_by_design(self):
        """Documented limitation: a valid token is not bound to a person, so a classmate can relay it in real time.
        Mitigation is short expiry, lecturer monitoring and post-session review; this is not proof of presence."""
        self.assertEqual(self.scan(self.c_stu[0], self.payload).status_code, 201)
        self.assertEqual(self.scan(self.c_stu[1], self.payload).status_code, 201)


class LiveTests(World, TestCase):
    def setUp(self):
        self.build()
        self.s = self.open_session()
        self.payload = self.qr(self.s)
        self.url = f"{SESSIONS}{self.s.pk}/live/"

    def test_live_counts_and_recent(self):
        self.scan(self.c_stu[0], self.payload)
        d = self.c_lec.get(self.url).json()["data"]
        self.assertEqual((d["enrolled"], d["present"], d["late"], d["absent"], d["attendance_percentage"]), (3, 1, 0, 2, 33.3))
        self.assertEqual([r["registration_number"] for r in d["recent"]], [self.students[0].registration_number])
        self.assertNotIn("email", d["recent"][0])
        since = (NOW() + timedelta(seconds=1)).isoformat()
        self.assertEqual(self.c_lec.get(self.url, {"since": since}).json()["data"]["recent"], [])

    def test_after_close_counts_stay_consistent(self):
        self.scan(self.c_stu[0], self.payload)
        self.c_lec.post(f"{SESSIONS}{self.s.pk}/close/")
        d = self.c_lec.get(self.url).json()["data"]
        self.assertEqual((d["status"], d["present"], d["absent"], len(d["recent"])), ("CLOSED", 1, 2, 1))

    def test_live_access_control(self):
        for c, code in ((self.c_lec, 200), (self.c_admin, 200), (self.c_acad, 200), (self.c_lec2, 404), (self.c_acad_b, 404), (self.c_aud, 403)):
            self.assertEqual(c.get(self.url).status_code, code)
        # a student can load session metadata but the roster/live feed is withheld from the student role
        self.assertEqual(self.c_stu[0].get(self.url).status_code, 403)


class RaceBase(World, TransactionTestCase):
    """Real concurrency: separate threads and database connections, committed data."""

    def setUp(self):
        if connection.vendor == "sqlite":
            self.skipTest("Concurrent multi-threaded check-in tests require PostgreSQL")
        self.build()
        self.s = self.open_session()
        self.payload = self.qr(self.s)

    def run_parallel(self, jobs):
        barrier = threading.Barrier(len(jobs))

        def wrap(job):
            try:
                barrier.wait(timeout=10)
                return job()
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            return [f.result() for f in [pool.submit(wrap, j) for j in jobs]]


class ConcurrencyTests(RaceBase):
    def extra_students(self, n):
        out = []
        for _ in range(n):
            s = give_role(make_student(self.dept, self.prog).user, RoleCode.STUDENT).student_profile
            CourseEnrolment.objects.create(student=s, course=self.course)
            out.append(client_for(s.user))
        return out

    def test_many_students_checking_in_at_once_all_recorded_once(self):
        clients = self.extra_students(20)
        res = self.run_parallel([lambda c=c: self.scan(c, self.payload).status_code for c in clients])
        self.assertEqual(res, [201] * 20)
        self.assertEqual(AttendanceRecord.objects.filter(session=self.s).count(), 20)

    def test_same_student_submitting_in_parallel_creates_exactly_one_record(self):
        c = self.c_stu[0]
        res = self.run_parallel([lambda: self.scan(c, self.payload).status_code for _ in range(8)])
        self.assertEqual(sorted(res), [201] + [409] * 7)
        self.assertEqual(AttendanceRecord.objects.filter(session=self.s, student=self.students[0]).count(), 1)

    def test_parallel_idempotent_retries_do_not_duplicate(self):
        c = self.c_stu[1]
        res = self.run_parallel([lambda: self.scan(c, self.payload, HTTP_IDEMPOTENCY_KEY="race-key-0001").status_code for _ in range(6)])
        self.assertEqual(AttendanceRecord.objects.filter(student=self.students[1]).count(), 1)
        self.assertTrue(set(res) <= {200, 201, 409})
        self.assertIn(201, res)

    def test_check_ins_racing_with_close_leave_exactly_one_consistent_record_per_student(self):
        clients = self.extra_students(15)
        everyone = list(self.c_stu) + clients
        jobs = [lambda c=c: ("scan", self.scan(c, self.payload)) for c in everyone]
        jobs.append(lambda: ("close", services.close_session(self.s.pk, self.lec.user)))
        results = self.run_parallel(jobs)
        enrolled = CourseEnrolment.objects.filter(course=self.course, status="ACTIVE").count()
        records = {r.student_id: r for r in AttendanceRecord.objects.filter(session=self.s)}
        self.assertEqual(len(records), enrolled)  # one record per student, none missing, none duplicated
        self.assertEqual(AttendanceRecord.objects.filter(session=self.s).count(), enrolled)
        accepted = 0
        for kind, resp in results:
            if kind != "scan":
                continue
            if resp.status_code == 201:
                accepted += 1
            else:
                self.assertEqual(resp.json()["error"]["code"], "session_closed")
        self.assertEqual(AttendanceRecord.objects.filter(session=self.s).exclude(status="ABSENT").count(), accepted)
        self.assertEqual(AttendanceSession.objects.get(pk=self.s.pk).status, "CLOSED")
