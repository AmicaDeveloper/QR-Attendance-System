from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.db import transaction
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import RoleCode, User
from apps.attendance import services as att_services
from apps.attendance.models import AttendanceRecord, AttendanceRecordRevision
from apps.audit_logs.models import AuditEvent
from apps.courses.models import Course, CourseAssignment
from apps.enrolments.models import CourseEnrolment
from apps.notifications import services as ns
from apps.notifications.models import Announcement, Notification
from apps.qr_sessions.models import AttendanceSession, CheckInAttempt, QRToken

from .factories import client_for, give_role, make_lecturer, make_student, user_with_role
from .test_phase6_qr import CHECKIN, NOW, SESSIONS, World
from .test_phase7_records import COR, MANUAL, REC, Helpers
from .test_phase8_dashboards import Dash

NOTI, ANN, AUD, REV = "/api/v1/notifications/", "/api/v1/announcements/", "/api/v1/audit-logs/", "/api/v1/attendance/revisions/"
ASSIGN = "/api/v1/course-assignments/"
T = Notification.Type


def of(type_, user=None):
    qs = Notification.objects.filter(type=type_)
    return qs.filter(recipient=user) if user is not None else qs


class TriggerTests(Helpers, TestCase):
    def setUp(self):
        self.build()
        self.fire = lambda: self.captureOnCommitCallbacks(execute=True)

    def test_successful_check_in_notifies_the_student_only_and_not_on_replay(self):
        s = self.open_session()
        payload = self.qr(s)
        key = {"HTTP_IDEMPOTENCY_KEY": "notify-key-001"}
        with self.fire():
            self.assertEqual(self.scan(self.c_stu[0], payload, **key).status_code, 201)
        with self.fire():
            self.assertEqual(self.scan(self.c_stu[0], payload, **key).status_code, 200)  # retry
        n = of(T.ATTENDANCE_RECORDED)
        self.assertEqual([x.recipient_id for x in n], [self.students[0].user.pk])
        self.assertIn("present", n[0].body)
        self.assertIn(self.course.code, n[0].body)

    def test_invalid_and_expired_scans_notify_once_per_window(self):
        s = self.open_session()
        payload = self.qr(s)
        with self.fire():
            for _ in range(3):
                self.c_stu[0].post(CHECKIN, {"token": "KUQR1.not-a-real-token"}, format="json")
        self.assertEqual(of(T.QR_INVALID, self.students[0].user).count(), 1)  # de-duplicated
        QRToken.objects.update(expires_at=NOW() - timedelta(seconds=30))
        with self.fire():
            self.scan(self.c_stu[1], payload)
        self.assertEqual(of(T.QR_INVALID, self.students[1].user).count(), 1)
        fresh = self.qr(s)
        with self.fire():
            self.assertEqual(self.scan(self.c_out, fresh).status_code, 403)  # not enrolled: told in the response, no notification
        self.assertEqual(of(T.QR_INVALID, self.s_out.user).count(), 0)

    def test_duplicate_scan_notifies_once(self):
        s = self.open_session()
        payload = self.qr(s)
        with self.fire():
            self.scan(self.c_stu[0], payload)
        with self.fire():
            self.scan(self.c_stu[0], payload)
            self.scan(self.c_stu[0], payload)
        self.assertEqual(of(T.DUPLICATE, self.students[0].user).count(), 1)

    def test_opening_a_session_notifies_actively_enrolled_students_only(self):
        CourseEnrolment.objects.filter(student=self.students[2]).update(status="DROPPED")
        s = self.session()
        with self.fire():
            self.assertEqual(self.c_lec.post(f"{SESSIONS}{s.pk}/open/").status_code, 200)
        self.assertEqual({x.recipient_id for x in of(T.SESSION_OPENED)}, {self.students[0].user.pk, self.students[1].user.pk})
        self.assertEqual(of(T.SESSION_OPENED).first().payload["course"], self.course.code)

    def test_closing_tells_each_student_their_own_final_status(self):
        s = self.open_session()
        with self.fire():
            self.scan(self.c_stu[0], self.qr(s))
        with self.fire():
            self.assertEqual(self.c_lec.post(f"{SESSIONS}{s.pk}/close/").status_code, 200)
        by_user = {x.recipient_id: x for x in of(T.SESSION_CLOSED)}
        self.assertEqual(len(by_user), 3)
        self.assertIn("present", by_user[self.students[0].user.pk].body)
        self.assertIn("absent", by_user[self.students[1].user.pk].body)
        self.assertNotIn(self.lec.user.pk, by_user)  # the lecturer closed it themselves

    def test_automatic_close_also_tells_the_lecturer(self):
        stale = self.open_session(start=-300, end=-120)
        with self.fire():
            self.assertEqual(att_services.close_expired_sessions(), 1)
        self.assertTrue(of(T.SESSION_CLOSED, self.lec.user).exists())
        self.assertEqual(of(T.SESSION_CLOSED).count(), 4)  # 3 students + the lecturer
        stale.refresh_from_db()
        self.assertEqual(stale.status, "CLOSED")

    def test_manual_entry_and_direct_correction_notify_the_student(self):
        s = self.open_session()
        with self.fire():
            self.c_lec.post(MANUAL, {"session": str(s.pk), "student": str(self.students[0].pk), "status": "MANUAL_ENTRY", "reason": "Camera not working"}, format="json")
        self.assertIn("recorded you as", of(T.ATTENDANCE_RECORDED, self.students[0].user).get().body)
        closed = self.closed(days_ago=1)
        rec = self.rec(closed, self.students[1], "ABSENT", method="SYSTEM")
        with self.fire():
            self.correct(self.c_lec, rec, "PRESENT")
        n = of(T.ATTENDANCE_CORRECTED, self.students[1].user).get()
        self.assertIn("from absent to present", n.body)
        self.assertEqual(of(T.ATTENDANCE_CORRECTED).count(), 1)

    def test_correction_request_notifies_reviewers_and_the_decision_notifies_the_student(self):
        rec = self.rec(self.closed(days_ago=1), self.students[0], "ABSENT", method="SYSTEM")
        with self.fire():
            self.request_correction(self.c_stu[0], rec)
        got = {x.recipient_id for x in of(T.CORRECTION_SUBMITTED)}
        self.assertEqual(got, {self.lec.user.pk, self.acad.pk})  # assigned lecturer and department administrator
        for outsider in (self.lec2.user, self.acad_b, self.students[0].user, self.admin):
            self.assertNotIn(outsider.pk, got)
        req_id = self.c_lec.get(COR).json()["data"][0]["id"]
        with self.fire():
            self.c_lec.post(f"{COR}{req_id}/review/", {"decision": "REJECT", "note": "No supporting evidence"}, format="json")
        n = of(T.CORRECTION_REVIEWED, self.students[0].user).get()
        self.assertIn("rejected", n.title.lower())
        self.assertIn("No supporting evidence", n.body)
        self.assertEqual(of(T.CORRECTION_REVIEWED).count(), 1)

    def test_assignment_changes_notify_the_lecturer(self):
        with self.fire():
            r = self.c_acad.post(ASSIGN, {"course": str(self.course.pk), "lecturer": str(self.lec2.pk), "is_primary": False}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(of(T.COURSE_ASSIGNMENT, self.lec2.user).get().title, "New course assignment")
        with self.fire():
            self.c_acad.post(f"{ASSIGN}{r.json()['data']['id']}/end/")
        self.assertEqual(of(T.COURSE_ASSIGNMENT, self.lec2.user).count(), 2)
        self.assertTrue(of(T.COURSE_ASSIGNMENT, self.lec2.user).filter(title="Course assignment ended").exists())

    def test_rolled_back_work_notifies_nobody(self):
        with self.fire() as callbacks:
            try:
                with transaction.atomic():
                    ns.later(lambda: ns.notify([self.students[0].user], T.ANNOUNCEMENT, "Should not exist"))
                    raise RuntimeError("abort")
            except RuntimeError:
                pass
        self.assertEqual(len(callbacks), 0)
        self.assertFalse(Notification.objects.exists())

    def test_notification_failure_never_breaks_attendance(self):
        s = self.open_session()
        payload = self.qr(s)
        with mock.patch.object(Notification.objects, "bulk_create", side_effect=RuntimeError("db down")):
            with self.assertLogs("apps.notifications.services", "ERROR"):
                with self.fire():
                    r = self.scan(self.c_stu[0], payload)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(AttendanceRecord.objects.filter(student=self.students[0]).count(), 1)


class LowAttendanceTests(Dash, TestCase):
    def setUp(self):
        self.data()

    def test_command_warns_students_below_threshold_once(self):
        out = StringIO()
        call_command("send_low_attendance_warnings", stdout=out)
        recipients = {x.recipient_id for x in of(T.LOW_ATTENDANCE)}
        self.assertEqual(recipients, {self.students[0].user.pk, self.students[2].user.pk})  # 50% and 66.7%; the 100% student is not warned
        n = of(T.LOW_ATTENDANCE, self.students[0].user).get()
        self.assertIn("50.0%", n.body)
        self.assertIn("75%", n.body)
        self.assertIn("Sent 2 warning", out.getvalue())
        call_command("send_low_attendance_warnings", stdout=StringIO())
        self.assertEqual(of(T.LOW_ATTENDANCE).count(), 2)  # not repeated inside 14 days

    def test_threshold_rule_and_minimum_sessions_and_enrolment_are_respected(self):
        from apps.qr_sessions.models import AttendanceRule

        AttendanceRule.objects.create(course=self.course, low_attendance_threshold=55)
        call_command("send_low_attendance_warnings", stdout=StringIO())
        # only the 50% student falls below the course's 55% threshold (66.7% does not)
        self.assertEqual({x.recipient_id for x in of(T.LOW_ATTENDANCE)}, {self.students[0].user.pk})
        Notification.objects.all().delete()
        call_command("send_low_attendance_warnings", "--min-sessions=5", stdout=StringIO())
        self.assertFalse(of(T.LOW_ATTENDANCE).exists())  # nobody has 5 closed sessions yet
        CourseEnrolment.objects.filter(student=self.students[0]).update(status="DROPPED")
        AttendanceRule.objects.all().delete()
        call_command("send_low_attendance_warnings", stdout=StringIO())
        self.assertNotIn(self.students[0].user.pk, {x.recipient_id for x in of(T.LOW_ATTENDANCE)})  # dropped student is not nagged

    def test_closing_a_session_triggers_a_warning_for_the_course(self):
        live = self.open_session()
        with self.captureOnCommitCallbacks(execute=True):
            self.c_lec.post(f"{SESSIONS}{live.pk}/close/")
        warned = of(T.LOW_ATTENDANCE, self.students[0].user)
        self.assertEqual(warned.count(), 1)
        self.assertIn(self.course.code, warned.get().body)
        self.assertEqual(of(T.LOW_ATTENDANCE, self.students[1].user).count(), 0)


class NotificationCentreTests(World, TestCase):
    def setUp(self):
        self.build()
        self.u0, self.u1 = self.students[0].user, self.students[1].user
        for i in range(3):
            ns.notify([self.u0], T.SESSION_OPENED, f"Open {i}", "body", {"i": i})
        ns.notify([self.u0], T.ATTENDANCE_RECORDED, "Recorded", "body")
        ns.notify([self.u1], T.SESSION_OPENED, "Someone else's", "private")

    def test_list_is_own_newest_first_and_paginated(self):
        r = self.c_stu[0].get(NOTI)
        self.assertEqual(r.status_code, 200)
        j = r.json()
        self.assertEqual(j["pagination"]["count"], 4)
        times = [n["created_at"] for n in j["data"]]
        self.assertEqual(times, sorted(times, reverse=True))
        self.assertNotIn("Someone else's", str(j))
        self.assertEqual(set(j["data"][0]), {"id", "type", "title", "body", "payload", "read", "read_at", "created_at"})

    def test_unread_count_filters_and_mark_read(self):
        self.assertEqual(self.c_stu[0].get(f"{NOTI}unread-count/").json()["data"], {"unread": 4})
        first = self.c_stu[0].get(NOTI, {"type": "ATTENDANCE_RECORDED"}).json()["data"][0]
        r = self.c_stu[0].post(f"{NOTI}{first['id']}/read/")
        self.assertEqual((r.status_code, r.json()["data"]["read"]), (200, True))
        stamp = r.json()["data"]["read_at"]
        self.assertEqual(self.c_stu[0].post(f"{NOTI}{first['id']}/read/").json()["data"]["read_at"], stamp)  # idempotent
        self.assertEqual(self.c_stu[0].get(f"{NOTI}unread-count/").json()["data"], {"unread": 3})
        self.assertEqual(self.c_stu[0].get(NOTI, {"unread": "true"}).json()["pagination"]["count"], 3)
        self.assertEqual(self.c_stu[0].get(NOTI, {"unread": "false"}).json()["pagination"]["count"], 1)  # history stays after reading
        self.assertEqual(self.c_stu[0].get(NOTI, {"search": "Open 1"}).json()["pagination"]["count"], 1)

    def test_read_all(self):
        self.assertEqual(self.c_stu[0].post(f"{NOTI}read-all/").json()["data"], {"updated": 4})
        self.assertEqual(self.c_stu[0].post(f"{NOTI}read-all/").json()["data"], {"updated": 0})
        self.assertEqual(self.c_stu[1].get(f"{NOTI}unread-count/").json()["data"], {"unread": 1})  # others unaffected

    def test_other_users_notifications_are_inaccessible(self):
        other = Notification.objects.get(recipient=self.u1)
        self.assertEqual(self.c_stu[0].get(f"{NOTI}{other.pk}/").status_code, 404)
        self.assertEqual(self.c_stu[0].post(f"{NOTI}{other.pk}/read/").status_code, 404)
        other.refresh_from_db()
        self.assertIsNone(other.read_at)

    def test_clients_cannot_create_edit_or_delete(self):
        mine = Notification.objects.filter(recipient=self.u0).first()
        self.assertEqual(self.c_stu[0].post(NOTI, {"title": "x"}, format="json").status_code, 405)
        self.assertEqual(self.c_stu[0].patch(f"{NOTI}{mine.pk}/", {"title": "x"}, format="json").status_code, 405)
        self.assertEqual(self.c_stu[0].delete(f"{NOTI}{mine.pk}/").status_code, 405)
        self.assertEqual(APIClient().get(NOTI).status_code, 401)
        self.assertEqual(APIClient().get(f"{NOTI}unread-count/").status_code, 401)

    def test_every_role_has_a_notification_centre(self):
        for c in (self.c_lec, self.c_admin, self.c_acad, self.c_aud):
            self.assertEqual(c.get(f"{NOTI}unread-count/").json()["data"], {"unread": 0})


class AnnouncementTests(World, TestCase):
    def setUp(self):
        self.build()
        self.course_b = Course.objects.create(code="BUS101", title="Business", department=self.dept_b, programme=self.prog_b, semester=self.sem)

    def send(self, client, **body):
        body.setdefault("title", "Notice")
        body.setdefault("body", "Please read.")
        return client.post(ANN, body, format="json")

    def test_super_admin_to_all_students_excludes_inactive_users(self):
        self.s_out.user.is_active = False
        self.s_out.user.save()
        r = self.send(self.c_admin, audience_role="STUDENT")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["data"]["recipient_count"], 3)
        got = of(T.ANNOUNCEMENT)
        self.assertEqual({n.recipient_id for n in got}, {s.user.pk for s in self.students})
        self.assertEqual((got[0].title, got[0].body, got[0].payload["from"]), ("Notice", "Please read.", self.admin.full_name))
        ev = AuditEvent.objects.get(action="ANNOUNCEMENT_PUBLISHED")
        self.assertEqual((ev.metadata["recipients"], ev.actor_id), (3, self.admin.pk))

    def test_everyone_and_department_and_course_audiences(self):
        everyone = self.send(self.c_admin).json()["data"]["recipient_count"]
        self.assertEqual(everyone, User.objects.filter(is_active=True).count())
        dept = self.send(self.c_admin, department=str(self.dept.pk)).json()["data"]["recipient_count"]
        self.assertEqual(dept, 4 + 2 + 1)  # students, lecturers, the department's academic administrator
        course = self.send(self.c_admin, course=str(self.course.pk)).json()["data"]["recipient_count"]
        self.assertEqual(course, 3 + 1)  # enrolled students and the assigned lecturer
        students_only = self.send(self.c_admin, course=str(self.course.pk), audience_role="STUDENT").json()["data"]["recipient_count"]
        self.assertEqual(students_only, 3)

    def test_academic_admin_is_limited_to_their_scope(self):
        self.assertEqual(self.send(self.c_acad, department=str(self.dept.pk)).status_code, 201)
        self.assertEqual(self.send(self.c_acad, course=str(self.course.pk)).status_code, 201)
        for body in ({"department": str(self.dept_b.pk)}, {"course": str(self.course_b.pk)}, {}, {"audience_role": "STUDENT"}):
            self.assertEqual(self.send(self.c_acad, **body).status_code, 403, body)
        self.assertEqual(Announcement.objects.count(), 2)

    def test_lecturer_may_only_message_students_of_their_own_courses(self):
        r = self.send(self.c_lec, course=str(self.course.pk))
        self.assertEqual((r.status_code, r.json()["data"]["recipient_count"]), (201, 3))
        self.assertEqual({n.recipient_id for n in of(T.ANNOUNCEMENT)}, {s.user.pk for s in self.students})
        for body in ({"course": str(self.course_b.pk)}, {"department": str(self.dept.pk)}, {}, {"course": str(self.course.pk), "audience_role": "LECTURER"}):
            self.assertEqual(self.send(self.c_lec, **body).status_code, 403, body)
        CourseAssignment.objects.filter(course=self.course).update(ended_at=NOW())
        self.assertEqual(self.send(self.c_lec, course=str(self.course.pk)).status_code, 403)

    def test_students_auditors_and_anonymous_cannot_publish(self):
        for c in (self.c_stu[0], self.c_aud, self.c_out):
            self.assertEqual(self.send(c, course=str(self.course.pk)).status_code, 403)
        self.assertEqual(self.send(APIClient()).status_code, 401)
        self.assertFalse(Announcement.objects.exists())

    def test_validation(self):
        self.assertEqual(self.c_admin.post(ANN, {"title": "", "body": "x"}, format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(ANN, {"title": "x"}, format="json").status_code, 400)
        self.assertEqual(self.send(self.c_admin, audience_role="SUPER_ADMIN").status_code, 400)
        self.assertEqual(self.send(self.c_admin, course=str(self.course.pk), department=str(self.dept_b.pk)).status_code, 400)
        self.assertEqual(self.send(self.c_admin, title="x" * 201).status_code, 400)

    def test_recipients_see_it_in_their_centre_and_announcements_are_immutable(self):
        r = self.send(self.c_lec, course=str(self.course.pk), title="Class moved", body="Room 5")
        aid = r.json()["data"]["id"]
        note = self.c_stu[1].get(NOTI, {"type": "ANNOUNCEMENT"}).json()["data"][0]
        self.assertEqual((note["title"], note["body"]), ("Class moved", "Room 5"))
        self.assertEqual(self.c_out.get(f"{NOTI}unread-count/").json()["data"], {"unread": 0})
        for method in (self.c_lec.patch, self.c_lec.put):
            self.assertEqual(method(f"{ANN}{aid}/", {"title": "x"}, format="json").status_code, 405)
        self.assertEqual(self.c_lec.delete(f"{ANN}{aid}/").status_code, 405)

    def test_authors_see_their_own_announcements_and_super_admin_sees_all(self):
        mine = self.send(self.c_lec, course=str(self.course.pk)).json()["data"]["id"]
        other = self.send(self.c_acad, department=str(self.dept.pk)).json()["data"]["id"]
        self.assertEqual([a["id"] for a in self.c_lec.get(ANN).json()["data"]], [mine])
        self.assertEqual(self.c_lec.get(f"{ANN}{other}/").status_code, 404)
        self.assertEqual({a["id"] for a in self.c_admin.get(ANN).json()["data"]}, {mine, other})
        self.assertEqual(self.c_stu[0].get(ANN).status_code, 403)


class AuditApiTests(Helpers, TestCase):
    def setUp(self):
        self.build()
        self.c_admin.post("/api/v1/departments/", {"name": "Law", "code": "LAW"}, format="json")
        APIClient().post("/api/v1/auth/login/", {"email": self.lec.user.email, "password": "wrong-password-1"}, format="json")
        APIClient().post("/api/v1/auth/login/", {"email": self.lec.user.email, "password": "Synthetic-Pass-123"}, format="json")

    def test_only_super_admin_and_auditor_can_read(self):
        for c in (self.c_admin, self.c_aud):
            self.assertEqual(c.get(AUD).status_code, 200)
        for c in (self.c_acad, self.c_lec, self.c_stu[0]):
            self.assertEqual(c.get(AUD).status_code, 403)
            self.assertEqual(c.get(f"{AUD}actions/").status_code, 403)
        self.assertEqual(APIClient().get(AUD).status_code, 401)

    def test_event_fields_and_filters(self):
        j = self.c_aud.get(AUD).json()
        self.assertEqual(set(j["data"][0]), {"id", "created_at", "actor", "actor_label", "action", "target_type", "target_id", "outcome", "ip_address", "metadata"})
        count = lambda **p: self.c_aud.get(AUD, p).json()["pagination"]["count"]  # noqa: E731
        self.assertEqual(count(action="DEPARTMENT_CREATED"), 1)
        self.assertEqual(count(action_prefix="LOGIN"), 2)
        self.assertEqual(count(outcome="FAILURE"), 1)
        self.assertEqual(count(actor=str(self.admin.pk)), 1)
        self.assertEqual(count(actor_email=self.lec.user.email[:6]), 2)
        self.assertEqual(count(target_type="Department"), 1)
        self.assertEqual(count(search="DEPARTMENT"), 1)
        self.assertEqual(count(date_from=(NOW() + timedelta(days=1)).isoformat()), 0)
        self.assertEqual(count(date_to=(NOW() + timedelta(days=1)).isoformat()), AuditEvent.objects.count())
        newest = self.c_aud.get(AUD).json()["data"]
        self.assertEqual([e["created_at"] for e in newest], sorted((e["created_at"] for e in newest), reverse=True))

    def test_actions_menu(self):
        rows = {r["action"]: r["count"] for r in self.c_admin.get(f"{AUD}actions/").json()["data"]}
        self.assertEqual((rows["LOGIN_FAILED"], rows["LOGIN_SUCCESS"], rows["DEPARTMENT_CREATED"]), (1, 1, 1))

    def test_no_write_access_exists(self):
        ev = AuditEvent.objects.first()
        before = AuditEvent.objects.count()
        for c in (self.c_admin, self.c_aud):
            self.assertEqual(c.post(AUD, {"action": "FORGED"}, format="json").status_code, 405)
            self.assertEqual(c.patch(f"{AUD}{ev.pk}/", {"action": "FORGED"}, format="json").status_code, 405)
            self.assertEqual(c.put(f"{AUD}{ev.pk}/", {}, format="json").status_code, 405)
            self.assertEqual(c.delete(f"{AUD}{ev.pk}/").status_code, 405)
        self.assertEqual(AuditEvent.objects.count(), before)
        ev.refresh_from_db()
        self.assertNotEqual(ev.action, "FORGED")

    def test_record_revision_history_for_reviewers(self):
        rec = self.rec(self.closed(days_ago=1), self.students[0], "ABSENT", method="SYSTEM")
        self.correct(self.c_lec, rec, "PRESENT")
        j = self.c_aud.get(REV).json()
        self.assertEqual(j["pagination"]["count"], 1)
        row = j["data"][0]
        self.assertEqual((row["previous_status"], row["new_status"], row["actor_name"], row["course_code"]), ("ABSENT", "PRESENT", self.lec.user.full_name, self.course.code))
        self.assertEqual(self.c_admin.get(REV, {"record__student": str(self.students[0].pk)}).json()["pagination"]["count"], 1)
        self.assertEqual(self.c_admin.get(REV, {"record__student": str(self.students[1].pk)}).json()["pagination"]["count"], 0)
        for c in (self.c_lec, self.c_acad, self.c_stu[0]):
            self.assertEqual(c.get(REV).status_code, 403)
        self.assertEqual(self.c_aud.post(REV, {}, format="json").status_code, 405)

    def test_the_auditor_cannot_change_any_attendance_data(self):
        s = self.open_session()
        rec = self.rec(self.closed(days_ago=1), self.students[0], "ABSENT", method="SYSTEM")
        attempts = [
            self.c_aud.post(MANUAL, {"session": str(s.pk), "student": str(self.students[0].pk), "status": "PRESENT", "reason": "forced entry"}, format="json"),
            self.c_aud.post(f"{REC}{rec.pk}/correct/", {"status": "PRESENT", "reason": "forced change"}, format="json"),
            self.c_aud.post(f"{SESSIONS}{s.pk}/close/"), self.c_aud.post(f"{SESSIONS}{s.pk}/qr/"),
            self.c_aud.post("/api/v1/users/", {"email": "x@example.test", "full_name": "X"}, format="json"),
            self.c_aud.post("/api/v1/attendance/rules/", {"token_ttl_seconds": 60}, format="json"),
            self.c_aud.post(ANN, {"title": "x", "body": "y"}, format="json"),
        ]
        self.assertEqual([a.status_code for a in attempts], [403] * 7)
        rec.refresh_from_db()
        self.assertEqual((rec.status, AttendanceRecordRevision.objects.count()), ("ABSENT", 0))

    def test_audit_dashboard(self):
        d = self.c_aud.get("/api/v1/analytics/audit/", {"days": 7}).json()["data"]
        self.assertEqual((d["days"], len(d["trend"])), (7, 7))
        self.assertEqual((d["security"]["failed_logins"], d["by_outcome"]["FAILURE"]), (1, 1))
        self.assertGreaterEqual(d["events"], 3)
        self.assertEqual(d["trend"][-1]["total"], d["events"])
        self.assertTrue(any(a["action"] == "LOGIN_SUCCESS" for a in d["top_actions"]))
        self.assertNotIn("email", str(d).lower().replace("user_changes", ""))  # counts only, no personal data
        self.assertEqual(self.c_admin.get("/api/v1/analytics/audit/").status_code, 200)
        for c in (self.c_acad, self.c_lec, self.c_stu[0]):
            self.assertEqual(c.get("/api/v1/analytics/audit/").status_code, 403)
        self.assertEqual(self.c_aud.get("/api/v1/analytics/audit/", {"days": "x"}).status_code, 400)


class AuditCompletenessTests(Helpers, TestCase):
    """Every activity the specification says must be audited actually produces an audit event."""

    REQUIRED = {
        "login attempts": {"LOGIN_SUCCESS", "LOGIN_FAILED"},
        "account creation": {"USER_CREATED", "STUDENT_CREATED", "LECTURER_CREATED"},
        "role changes": {"ROLE_ASSIGNED", "ROLE_REVOKED"},
        "course creation and assignment": {"COURSE_CREATED", "COURSE_ASSIGNMENT_CREATED"},
        "session opening and closure": {"SESSION_OPENED", "SESSION_CLOSED"},
        "QR token issuance": {"QR_DISPLAY_STARTED"},
        "attendance submissions": {"ATTENDANCE_CHECK_IN"},
        "invalid attendance attempts": {"ATTENDANCE_CHECK_IN_REJECTED"},
        "manual attendance entries": {"ATTENDANCE_MANUAL_ENTRY"},
        "attendance corrections": {"ATTENDANCE_CORRECTED", "CORRECTION_REQUESTED", "CORRECTION_APPROVED"},
        "report exports": {"REPORT_EXPORTED"},
        "administrative configuration changes": {"ATTENDANCE_RULE_CREATED", "ACADEMIC_YEAR_ACTIVATED", "DEPARTMENT_UPDATED"},
    }

    def setUp(self):
        self.build()

    def test_every_required_activity_is_audited_with_actor_target_time_and_outcome(self):
        # login attempts
        APIClient().post("/api/v1/auth/login/", {"email": self.admin.email, "password": "bad-password-1"}, format="json")
        APIClient().post("/api/v1/auth/login/", {"email": self.admin.email, "password": "Synthetic-Pass-123"}, format="json")
        # account creation and role changes
        u = self.c_admin.post("/api/v1/users/", {"email": "audit.target@example.test", "full_name": "Audit Target"}, format="json").json()["data"]["id"]
        self.assertEqual(self.c_admin.post(f"/api/v1/users/{u}/roles/", {"role": "AUDIT_REVIEWER"}, format="json").status_code, 201)
        self.assertEqual(self.c_admin.post(f"/api/v1/users/{u}/roles/revoke/", {"role": "AUDIT_REVIEWER"}, format="json").status_code, 200)
        self.assertEqual(self.c_acad.post("/api/v1/students/", {"email": "new.stu@example.test", "full_name": "New Stu", "registration_number": "NEW-1",
                                                               "programme": str(self.prog.pk), "year_of_study": 1}, format="json").status_code, 201)
        self.assertEqual(self.c_acad.post("/api/v1/lecturers/", {"email": "new.lec@example.test", "full_name": "New Lec", "staff_id": "NEW-L1",
                                                                "department": str(self.dept.pk)}, format="json").status_code, 201)
        # course creation and assignment
        c = self.c_admin.post("/api/v1/courses/", {"code": "AUD101", "title": "Audit", "department": str(self.dept.pk), "programme": str(self.prog.pk),
                                                   "year_of_study": 1, "semester": str(self.sem.pk), "credit_units": 3}, format="json")
        self.assertEqual(c.status_code, 201, c.content)
        self.assertEqual(self.c_admin.post(ASSIGN, {"course": c.json()["data"]["id"], "lecturer": str(self.lec2.pk)}, format="json").status_code, 201)
        # session, QR, check-ins, manual entry, closure
        s = self.session()
        self.assertEqual(self.c_lec.post(f"{SESSIONS}{s.pk}/open/").status_code, 200)
        payload = self.c_lec.post(f"{SESSIONS}{s.pk}/qr/").json()["data"]["payload"]
        self.assertEqual(self.scan(self.c_stu[0], payload).status_code, 201)
        self.assertEqual(self.scan(self.c_stu[2], "KUQR1.invalid-token-value").status_code, 400)
        self.assertEqual(self.c_lec.post(MANUAL, {"session": str(s.pk), "student": str(self.students[1].pk), "status": "MANUAL_ENTRY", "reason": "No smartphone"}, format="json").status_code, 201)
        closed = self.c_lec.post(f"{SESSIONS}{s.pk}/close/")
        self.assertEqual(closed.status_code, 200)
        # corrections
        rec = AttendanceRecord.objects.get(session=s, student=self.students[2])
        self.assertEqual(self.correct(self.c_lec, rec, "EXCUSED").status_code, 200)
        self.assertEqual(self.request_correction(self.c_stu[2], rec, "PRESENT").status_code, 201)
        req = self.c_lec.get(COR).json()["data"][0]["id"]
        self.assertEqual(self.c_lec.post(f"{COR}{req}/review/", {"decision": "APPROVE"}, format="json").status_code, 200)
        # report export and configuration changes
        self.assertEqual(self.c_lec.get("/api/v1/reports/courses/", {"course": str(self.course.pk), "output": "pdf"}).status_code, 200)
        self.assertEqual(self.c_admin.post("/api/v1/attendance/rules/", {"token_ttl_seconds": 45, "refresh_interval_seconds": 30}, format="json").status_code, 201)
        self.assertEqual(self.c_admin.post(f"/api/v1/academic-years/{self.year.pk}/activate/").status_code, 200)
        self.assertEqual(self.c_admin.patch(f"/api/v1/departments/{self.dept.pk}/", {"description": "Updated"}, format="json").status_code, 200)

        seen = set(AuditEvent.objects.values_list("action", flat=True))
        missing = {area: sorted(actions - seen) for area, actions in self.REQUIRED.items() if actions - seen}
        self.assertEqual(missing, {})
        for ev in AuditEvent.objects.exclude(action__startswith="LOGIN"):
            self.assertTrue(ev.actor_label, ev.action)  # who
            self.assertTrue(ev.action)  # what
            self.assertIsNotNone(ev.created_at)  # when
            self.assertIn(ev.outcome, AuditEvent.Outcome.values)  # outcome
        object_events = AuditEvent.objects.filter(action__in={"USER_CREATED", "COURSE_CREATED", "SESSION_OPENED", "ATTENDANCE_CHECK_IN", "ATTENDANCE_CORRECTED"})
        self.assertTrue(all(e.target_type and e.target_id for e in object_events))  # target
        meta = AuditEvent.objects.get(action="SESSION_CLOSED").metadata
        self.assertGreaterEqual(meta["qr_tokens_issued"], 1)  # token rotations are summarised at closure


class RetentionTests(Helpers, TestCase):
    def setUp(self):
        self.build()
        self.old = NOW() - timedelta(days=400)

    def age(self, model, pk, days):
        model.objects.filter(pk=pk).update(created_at=NOW() - timedelta(days=days))

    def test_purge_applies_retention_and_never_touches_audit_or_attendance_history(self):
        closed = self.closed(days_ago=60)
        live = self.open_session()
        rec = self.rec(closed, self.students[0], "ABSENT", method="SYSTEM")
        self.correct(self.c_admin, rec, "PRESENT")
        old_attempt = CheckInAttempt.objects.create(session=closed, student=self.students[0], outcome="EXPIRED")
        new_attempt = CheckInAttempt.objects.create(session=closed, student=self.students[0], outcome="EXPIRED")
        self.age(CheckInAttempt, old_attempt.pk, 200)
        old_tok = QRToken.objects.create(session=closed, token_hash="a" * 64, expires_at=NOW())
        live_tok = QRToken.objects.create(session=live, token_hash="b" * 64, expires_at=NOW() + timedelta(seconds=30))
        new_tok = QRToken.objects.create(session=closed, token_hash="c" * 64, expires_at=NOW())
        self.age(QRToken, old_tok.pk, 45)
        self.age(QRToken, live_tok.pk, 45)  # old, but its session is still open
        ns.notify([self.students[0].user], T.ANNOUNCEMENT, "old", "x")
        ns.notify([self.students[0].user], T.ANNOUNCEMENT, "recent", "x")
        old_note = Notification.objects.get(title="old")
        self.age(Notification, old_note.pk, 400)
        audit_before = AuditEvent.objects.count()
        revisions_before = AttendanceRecordRevision.objects.count()
        records_before = AttendanceRecord.objects.count()

        out = StringIO()
        call_command("purge_old_records", "--dry-run", stdout=out)
        self.assertIn("Would delete 1 check in attempts, 1 qr tokens, 1 notifications", out.getvalue())
        self.assertEqual((CheckInAttempt.objects.count(), QRToken.objects.count(), Notification.objects.count()), (2, 3, 2))
        self.assertEqual(AuditEvent.objects.count(), audit_before)  # a dry run writes nothing

        call_command("purge_old_records", stdout=StringIO())
        self.assertEqual(list(CheckInAttempt.objects.values_list("pk", flat=True)), [new_attempt.pk])
        self.assertEqual(set(QRToken.objects.values_list("pk", flat=True)), {live_tok.pk, new_tok.pk})
        self.assertEqual(list(Notification.objects.values_list("title", flat=True)), ["recent"])
        self.assertEqual(AuditEvent.objects.count(), audit_before + 1)
        ev = AuditEvent.objects.get(action="RETENTION_PURGE")
        self.assertEqual((ev.actor_label, ev.metadata), ("system", {"check_in_attempts": 1, "qr_tokens": 1, "notifications": 1}))
        self.assertEqual((AttendanceRecordRevision.objects.count(), AttendanceRecord.objects.count()), (revisions_before, records_before))

    def test_retention_periods_come_from_settings(self):
        from django.test import override_settings

        a = CheckInAttempt.objects.create(session=self.closed(days_ago=1), student=self.students[0], outcome="INVALID")
        self.age(CheckInAttempt, a.pk, 20)
        call_command("purge_old_records", stdout=StringIO())
        self.assertTrue(CheckInAttempt.objects.filter(pk=a.pk).exists())  # 20 days < the 180-day default
        with override_settings(RETENTION_CHECKIN_ATTEMPT_DAYS=10):
            call_command("purge_old_records", stdout=StringIO())
        self.assertFalse(CheckInAttempt.objects.filter(pk=a.pk).exists())
