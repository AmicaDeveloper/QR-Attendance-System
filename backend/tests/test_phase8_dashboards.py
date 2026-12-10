import json
from datetime import datetime, time, timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import RoleCode
from apps.attendance.models import AttendanceRecord
from apps.audit_logs.models import AuditEvent
from apps.courses.models import Course, CourseAssignment
from apps.enrolments.models import CourseEnrolment
from apps.qr_sessions.models import AttendanceRule, AttendanceSession, CheckInAttempt

from .factories import client_for, give_role, make_lecturer, make_student, user_with_role
from .test_phase6_qr import NOW
from .test_phase7_records import Helpers, COR

ADMIN, ACAD, LEC, STU = (f"/api/v1/analytics/{r}/" for r in ("admin", "academic", "lecturer", "student"))


class Dash(Helpers):
    """Known dataset. Course A (dept A): 4 closed sessions; course B (dept B): 2 closed sessions.
    a: P P A A | b: P L E M | c: P PR A P | d: P P | e: A A   (P present, L late, E excused, M manual, PR pending review, A absent)
    Course A: total 12, attended 7, excused 1, pending 1 -> 7/10 = 70.0.   Course B: 2/4 = 50.0.   All: 9/14 = 64.3."""

    def data(self):
        self.build()
        self.sessions = [self.closed(days_ago=d) for d in (1, 2, 3, 4)]
        a, b, c = self.students
        for s, st in zip(self.sessions, ("PRESENT", "PRESENT", "ABSENT", "ABSENT")):
            self.rec(s, a, st, method="SYSTEM" if st == "ABSENT" else "QR")
        for s, st in zip(self.sessions, ("PRESENT", "LATE", "EXCUSED", "MANUAL_ENTRY")):
            self.rec(s, b, st, method="MANUAL" if st == "MANUAL_ENTRY" else "QR")
        for s, st in zip(self.sessions, ("PRESENT", "PENDING_REVIEW", "ABSENT", "PRESENT")):
            self.rec(s, c, st, method="SYSTEM" if st == "ABSENT" else "QR")
        self.course_b = Course.objects.create(code="BUS101", title="Intro Business", department=self.dept_b, programme=self.prog_b, semester=self.sem)
        self.lec_b = give_role(make_lecturer(self.dept_b).user, RoleCode.LECTURER).lecturer_profile
        CourseAssignment.objects.create(course=self.course_b, lecturer=self.lec_b)
        self.c_lec_b = client_for(self.lec_b.user)
        self.sb = []
        for _ in range(2):
            st = give_role(make_student(self.dept_b, self.prog_b).user, RoleCode.STUDENT).student_profile
            CourseEnrolment.objects.create(student=st, course=self.course_b)
            self.sb.append(st)
        self.b_sessions = []
        for d in (1, 2):
            start = NOW() - timedelta(days=d, hours=2)
            s = AttendanceSession.objects.create(course=self.course_b, lecturer=self.lec_b, created_by=self.lec_b.user, status="CLOSED", scheduled_start=start,
                                                 scheduled_end=start + timedelta(hours=1), opened_at=start, closed_at=start + timedelta(hours=1))
            self.rec(s, self.sb[0], "PRESENT")
            self.rec(s, self.sb[1], "ABSENT", method="SYSTEM")
            self.b_sessions.append(s)

    def get(self, client, url, **params):
        r = client.get(url, params)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()["data"]


class AdminDashboardTests(Dash, TestCase):
    def setUp(self):
        self.data()

    def test_totals_come_from_the_database(self):
        t = self.get(self.c_admin, ADMIN)["totals"]
        self.assertEqual(t, {"students": 6, "lecturers": 3, "departments": 2, "programmes": 2, "courses": 2, "attendance_sessions": 6})

    def test_attendance_summary_and_distribution(self):
        d = self.get(self.c_admin, ADMIN)
        a = d["attendance"]
        self.assertEqual((a["total"], a["present"], a["late"], a["manual_entry"], a["excused"], a["absent"], a["pending_review"]), (16, 7, 1, 1, 1, 5, 1))
        self.assertEqual((a["attended"], a["rate"], a["sessions"]), (9, 64.3, 6))
        self.assertEqual(sum(x["count"] for x in d["distribution"]), 16)
        self.assertEqual({x["status"]: x["count"] for x in d["distribution"]}["absent"], 5)
        self.assertEqual(d["sessions_by_status"], {"SCHEDULED": 0, "OPEN": 0, "CLOSED": 6, "CANCELLED": 0})

    def test_department_comparison(self):
        rows = {r["code"]: r for r in self.get(self.c_admin, ADMIN)["by_department"]}
        self.assertEqual((rows[self.dept.code]["rate"], rows["BUS"]["rate"]), (70.0, 50.0))
        self.assertEqual((rows[self.dept.code]["total"], rows["BUS"]["total"]), (12, 4))

    def test_filters(self):
        self.assertEqual(self.get(self.c_admin, ADMIN, course=str(self.course.pk))["attendance"]["total"], 12)
        self.assertEqual(self.get(self.c_admin, ADMIN, department=str(self.dept_b.pk))["attendance"]["rate"], 50.0)
        self.assertEqual(self.get(self.c_admin, ADMIN, semester=str(self.sem.pk))["attendance"]["total"], 16)
        self.assertEqual(self.get(self.c_admin, ADMIN, programme=str(self.prog_b.pk))["attendance"]["total"], 4)
        recent = self.get(self.c_admin, ADMIN, course=str(self.course.pk), date_from=(NOW() - timedelta(days=2, hours=12)).isoformat())["attendance"]
        self.assertEqual((recent["total"], recent["rate"], recent["sessions"]), (6, 100.0, 2))  # sessions 1 and 2 only
        up_to = self.get(self.c_admin, ADMIN, course=str(self.course.pk), date_to=(NOW() - timedelta(days=2, hours=12)).isoformat())["attendance"]
        self.assertEqual(up_to["sessions"], 2)  # sessions 3 and 4 only

    def test_empty_period_returns_zeros_not_errors(self):
        far = (NOW() + timedelta(days=500)).date().isoformat()
        d = self.get(self.c_admin, ADMIN, date_from=far)
        self.assertEqual((d["attendance"]["total"], d["attendance"]["rate"], d["by_department"]), (0, None, []))

    def test_usage_trend_is_built_from_records(self):
        d = self.get(self.c_admin, ADMIN, days=7)["usage_trend"]
        self.assertEqual(len(d), 7)
        today = d[-1]
        self.assertEqual((today["check_ins"], today["manual_entries"]), (10, 1))  # QR records and the one manual entry
        self.assertEqual(sum(x["sessions_closed"] for x in d), 6)
        self.assertEqual(sum(x["check_ins"] for x in d[:-1]), 0)

    def test_figures_follow_the_data(self):
        before = self.get(self.c_admin, ADMIN)["attendance"]["total"]
        s = self.closed(days_ago=5)
        self.rec(s, self.students[0], "PRESENT")
        after = self.get(self.c_admin, ADMIN)["attendance"]
        self.assertEqual((after["total"], after["sessions"]), (before + 1, 7))

    def test_recent_activity_shows_admin_changes_without_noise_or_ips(self):
        self.c_admin.post("/api/v1/departments/", {"name": "Law", "code": "LAW"}, format="json")
        APIClient().post("/api/v1/auth/login/", {"email": self.admin.email, "password": "Synthetic-Pass-123"}, format="json")
        rows = self.get(self.c_admin, ADMIN)["recent_activity"]
        actions = [r["action"] for r in rows]
        self.assertIn("DEPARTMENT_CREATED", actions)
        self.assertFalse(any(a.startswith(("LOGIN", "ATTENDANCE_CHECK_IN")) for a in actions))
        self.assertEqual(set(rows[0]), {"at", "actor", "action", "target_type", "outcome"})
        self.assertLessEqual(len(rows), 10)

    def test_pending_corrections_count(self):
        rec = AttendanceRecord.objects.get(session=self.sessions[2], student=self.students[0])
        self.c_stu[0].post(COR, {"record": str(rec.pk), "requested_status": "PRESENT", "reason": "I was present all along"}, format="json")
        self.assertEqual(self.get(self.c_admin, ADMIN)["pending_corrections"], 1)

    def test_only_super_admin(self):
        for c in (self.c_acad, self.c_lec, self.c_stu[0], self.c_aud):
            self.assertEqual(c.get(ADMIN).status_code, 403)
        self.assertEqual(APIClient().get(ADMIN).status_code, 401)

    def test_bad_parameters(self):
        for params in ({"course": "nope"}, {"date_from": "garbage"}, {"days": "x"}, {"semester": "123"}):
            self.assertEqual(self.c_admin.get(ADMIN, params).status_code, 400, params)


class AcademicDashboardTests(Dash, TestCase):
    def setUp(self):
        self.data()

    def test_department_scope_and_figures(self):
        d = self.get(self.c_acad, ACAD)
        self.assertEqual([x["code"] for x in d["departments"]], [self.dept.code])
        dep = d["departments"][0]
        self.assertEqual((dep["students"], dep["lecturers"], dep["programmes"], dep["courses"]), (4, 2, 1, 1))
        self.assertEqual((dep["attendance"]["rate"], dep["attendance"]["total"]), (70.0, 12))
        self.assertEqual((d["attendance"]["total"], d["attendance"]["rate"]), (12, 70.0))
        self.assertEqual([(p["code"], p["rate"]) for p in d["programmes"]], [(self.prog.code, 70.0)])
        course = d["courses"][0]
        self.assertEqual((course["code"], course["enrolled"], course["rate"], course["threshold"], course["below_threshold"]), (self.course.code, 3, 70.0, 75, True))
        self.assertNotIn("BUS101", json.dumps(d, default=str))

    def test_other_department_admin_sees_only_theirs(self):
        d = self.get(self.c_acad_b, ACAD)
        self.assertEqual([(x["code"], x["attendance"]["rate"]) for x in d["departments"]], [("BUS", 50.0)])
        self.assertNotIn(self.course.code, json.dumps(d, default=str))

    def test_super_admin_sees_everything_and_can_narrow(self):
        d = self.get(self.c_admin, ACAD)
        self.assertEqual({x["code"] for x in d["departments"]}, {self.dept.code, "BUS"})
        narrowed = self.get(self.c_admin, ACAD, department=str(self.dept_b.pk))
        self.assertEqual([x["code"] for x in narrowed["departments"]], ["BUS"])

    def test_cannot_request_another_departments_data(self):
        self.assertEqual(self.c_acad.get(ACAD, {"department": str(self.dept_b.pk)}).status_code, 403)

    def test_lecturer_session_statistics(self):
        rows = {r["staff_id"]: r for r in self.get(self.c_admin, ACAD)["lecturers"]}
        a, b = rows[self.lec.staff_id], rows[self.lec_b.staff_id]
        self.assertEqual((a["sessions"], a["closed"], a["open"], a["average_attendance_rate"]), (4, 4, 0, 70.0))
        self.assertEqual((b["sessions"], b["closed"], b["average_attendance_rate"]), (2, 2, 50.0))
        self.assertEqual([r["staff_id"] for r in self.get(self.c_acad, ACAD)["lecturers"]], [self.lec.staff_id])

    def test_exceptions_panel(self):
        rec = AttendanceRecord.objects.get(session=self.sessions[2], student=self.students[0])
        self.c_stu[0].post(COR, {"record": str(rec.pk), "requested_status": "PRESENT", "reason": "I was present all along"}, format="json")
        for outcome in ("EXPIRED", "EXPIRED", "DUPLICATE", "ACCEPTED"):
            CheckInAttempt.objects.create(session=self.sessions[0], student=self.students[0], outcome=outcome)
        CheckInAttempt.objects.create(session=None, student=self.students[0], outcome="INVALID")
        e = self.get(self.c_acad, ACAD)["exceptions"]
        self.assertEqual((e["pending_corrections"], e["records_pending_review"], e["manual_entries"]), (1, 1, 1))
        self.assertIsNotNone(e["oldest_pending_correction"])
        self.assertEqual(e["rejected_check_ins"], {"EXPIRED": 2, "DUPLICATE": 1})
        self.assertEqual(self.get(self.c_acad_b, ACAD)["exceptions"]["pending_corrections"], 0)

    def test_students_requiring_follow_up(self):
        f = self.get(self.c_acad, ACAD)["follow_up"]
        self.assertEqual([(s["registration_number"], s["rate"]) for s in f["students"]], [(self.students[0].registration_number, 50.0), (self.students[2].registration_number, 66.7)])
        self.assertEqual((f["total"], f["min_sessions"]), (2, 3))
        both = self.get(self.c_admin, ACAD, min_sessions=2)["follow_up"]["students"]
        self.assertEqual(both[0]["rate"], 0.0)  # the department-B student with 0% appears once the minimum is lowered
        AttendanceRule.objects.create(course=self.course, low_attendance_threshold=60)
        self.assertEqual([s["registration_number"] for s in self.get(self.c_acad, ACAD)["follow_up"]["students"]], [self.students[0].registration_number])

    def test_access(self):
        for c in (self.c_lec, self.c_stu[0], self.c_aud):
            self.assertEqual(c.get(ACAD).status_code, 403)


class LecturerDashboardTests(Dash, TestCase):
    def setUp(self):
        self.data()

    def test_course_figures(self):
        d = self.get(self.c_lec, LEC)
        self.assertEqual((d["attendance"]["total"], d["attendance"]["rate"], d["total_enrolled_students"]), (12, 70.0, 3))
        c = d["courses"][0]
        self.assertEqual((c["code"], c["enrolled"], c["sessions_closed"], c["attended"], c["rate"], c["below_threshold"]), (self.course.code, 3, 4, 7, 70.0, True))
        self.assertEqual(len(d["courses"]), 1)
        self.assertNotIn("BUS101", json.dumps(d, default=str))

    def test_trend_is_per_session_in_date_order(self):
        t = self.get(self.c_lec, LEC)["trend"]
        self.assertEqual([x["rate"] for x in t], [66.7, 0.0, 100.0, 100.0])  # oldest session first
        self.assertEqual([x["total"] for x in t], [3, 3, 3, 3])
        limited = self.get(self.c_lec, LEC, trend_limit=2)["trend"]
        self.assertEqual([x["rate"] for x in limited], [100.0, 100.0])  # the two most recent

    def test_active_sessions_and_today_classes(self):
        live = self.open_session()
        self.rec(live, self.students[0], "PRESENT")
        local_9 = timezone.make_aware(datetime.combine(timezone.localdate(), time(9, 0)))
        AttendanceSession.objects.create(course=self.course, lecturer=self.lec, created_by=self.lec.user, title="Today test", scheduled_start=local_9, scheduled_end=local_9 + timedelta(hours=1))
        tomorrow = local_9 + timedelta(days=1)
        AttendanceSession.objects.create(course=self.course, lecturer=self.lec, created_by=self.lec.user, title="Tomorrow test", scheduled_start=tomorrow, scheduled_end=tomorrow + timedelta(hours=1))
        d = self.get(self.c_lec, LEC)
        self.assertEqual([(s["id"], s["attended"], s["enrolled"], s["rate"]) for s in d["active_sessions"]], [(str(live.pk), 1, 3, 33.3)])
        titles = [s["title"] for s in d["today_classes"]]
        self.assertIn("Today test", titles)
        self.assertNotIn("Tomorrow test", titles)

    def test_recent_sessions_are_past_ordered_and_exclude_cancelled(self):
        AttendanceSession.objects.create(course=self.course, lecturer=self.lec, created_by=self.lec.user, status="CANCELLED", title="Cancelled",
                                         scheduled_start=NOW() - timedelta(hours=5), scheduled_end=NOW() - timedelta(hours=4))
        AttendanceSession.objects.create(course=self.course, lecturer=self.lec, created_by=self.lec.user, title="Future",
                                         scheduled_start=NOW() + timedelta(days=2), scheduled_end=NOW() + timedelta(days=2, hours=1))
        rows = self.get(self.c_lec, LEC)["recent_sessions"]
        titles = [r["title"] for r in rows]
        self.assertNotIn("Cancelled", titles)
        self.assertNotIn("Future", titles)
        starts = [r["scheduled_start"] for r in rows]
        self.assertEqual(starts, sorted(starts, reverse=True))
        self.assertEqual(len(rows), 4)

    def test_low_attendance_students(self):
        f = self.get(self.c_lec, LEC)["follow_up"]
        self.assertEqual([s["registration_number"] for s in f["students"]], [self.students[0].registration_number, self.students[2].registration_number])

    def test_filters(self):
        d = self.get(self.c_lec, LEC, date_from=(NOW() - timedelta(days=2, hours=12)).isoformat())
        self.assertEqual((d["attendance"]["total"], d["attendance"]["sessions"]), (6, 2))

    def test_isolation_between_lecturers(self):
        d = self.get(self.c_lec_b, LEC)
        self.assertEqual([c["code"] for c in d["courses"]], ["BUS101"])
        self.assertEqual((d["attendance"]["total"], d["attendance"]["rate"], d["total_enrolled_students"]), (4, 50.0, 2))
        self.assertNotIn(self.students[0].registration_number, json.dumps(d, default=str))
        empty = self.get(self.c_lec2, LEC)
        self.assertEqual((empty["courses"], empty["attendance"]["total"], empty["trend"], empty["total_enrolled_students"]), ([], 0, [], 0))

    def test_course_assignment_end_removes_data(self):
        CourseAssignment.objects.filter(course=self.course).update(ended_at=NOW())
        self.assertEqual(self.get(self.c_lec, LEC)["attendance"]["total"], 0)

    def test_access(self):
        for c in (self.c_admin, self.c_acad, self.c_stu[0], self.c_aud):
            self.assertEqual(c.get(LEC).status_code, 403)


class StudentDashboardTests(Dash, TestCase):
    def setUp(self):
        self.data()

    def test_personal_figures(self):
        d = self.get(self.c_stu[0], STU)
        a = d["attendance"]
        self.assertEqual((a["total"], a["attended"], a["absent"], a["late"], a["excused"], a["rate"]), (4, 2, 2, 0, 0, 50.0))
        self.assertEqual((d["courses"][0]["course_code"], d["courses"][0]["rate"], d["courses"][0]["below_threshold"]), (self.course.code, 50.0, True))
        self.assertEqual(d["low_attendance_courses"], [self.course.code])
        self.assertEqual(sum(w["total"] for w in d["trend"]), 4)

    def test_excused_and_pending_do_not_count_against_the_student(self):
        b, c = self.get(self.c_stu[1], STU)["attendance"], self.get(self.c_stu[2], STU)["attendance"]
        self.assertEqual((b["late"], b["excused"], b["manual_entry"], b["attended"], b["rate"]), (1, 1, 1, 3, 100.0))
        self.assertEqual((c["pending_review"], c["rate"]), (1, 66.7))

    def test_recent_activity_and_open_sessions(self):
        live = self.open_session()
        d = self.get(self.c_stu[0], STU)
        self.assertEqual([s["session"] for s in d["open_sessions"]], [str(live.pk)])
        self.rec(live, self.students[0], "PRESENT")
        d = self.get(self.c_stu[0], STU)
        self.assertEqual(d["open_sessions"], [])  # already checked in
        self.assertEqual(len(d["recent_activity"]), 5)
        times = [r["recorded_at"] for r in d["recent_activity"]]
        self.assertEqual(times, sorted(times, reverse=True))

    def test_student_sees_only_own_data(self):
        text = json.dumps(self.get(self.c_stu[0], STU), default=str)
        for other in (self.students[1], self.students[2], self.sb[0]):
            self.assertNotIn(other.registration_number, text)
            self.assertNotIn(other.user.full_name, text)
        self.assertNotIn("BUS101", text)

    def test_pending_requests_counter(self):
        rec = AttendanceRecord.objects.get(session=self.sessions[2], student=self.students[0])
        self.c_stu[0].post(COR, {"record": str(rec.pk), "requested_status": "PRESENT", "reason": "I was present all along"}, format="json")
        self.assertEqual(self.get(self.c_stu[0], STU)["pending_correction_requests"], 1)
        self.assertEqual(self.get(self.c_stu[1], STU)["pending_correction_requests"], 0)

    def test_new_student_with_no_sessions_gets_empty_state(self):
        fresh = give_role(make_student(self.dept, self.prog).user, RoleCode.STUDENT).student_profile
        CourseEnrolment.objects.create(student=fresh, course=self.course)
        d = self.get(client_for(fresh.user), STU)
        self.assertEqual((d["attendance"]["total"], d["attendance"]["rate"], d["trend"], d["recent_activity"]), (0, None, [], []))
        self.assertEqual((d["courses"][0]["course_code"], d["courses"][0]["rate"], d["courses"][0]["below_threshold"]), (self.course.code, None, False))

    def test_filters(self):
        d = self.get(self.c_stu[0], STU, date_from=(NOW() - timedelta(days=2, hours=12)).isoformat())
        self.assertEqual((d["attendance"]["total"], d["attendance"]["rate"]), (2, 100.0))
        self.assertEqual(self.get(self.c_stu[0], STU, course=str(self.course_b.pk))["attendance"]["total"], 0)

    def test_dropped_course_leaves_the_course_list_but_history_remains_in_totals(self):
        CourseEnrolment.objects.filter(student=self.students[0]).update(status="DROPPED")
        d = self.get(self.c_stu[0], STU)
        self.assertEqual((d["courses"], d["attendance"]["total"]), ([], 4))

    def test_access(self):
        for c in (self.c_admin, self.c_acad, self.c_lec, self.c_aud):
            self.assertEqual(c.get(STU).status_code, 403)
        no_profile = client_for(user_with_role(RoleCode.STUDENT))
        self.assertEqual(no_profile.get(STU).status_code, 400)
        self.assertEqual(APIClient().get(STU).status_code, 401)


class QueryEfficiencyTests(Dash, TestCase):
    """The number of queries must not grow with the amount of data (no N+1)."""

    def setUp(self):
        self.data()

    def count(self, client, url):
        with CaptureQueriesContext(connection) as ctx:
            self.assertEqual(client.get(url).status_code, 200)
        return len(ctx)

    def grow(self):
        for i in range(8):
            course = Course.objects.create(code=f"EXTRA{i}", title="Extra", department=self.dept, programme=self.prog, semester=self.sem)
            CourseAssignment.objects.create(course=course, lecturer=self.lec)
            students = []
            for _ in range(5):
                st = give_role(make_student(self.dept, self.prog).user, RoleCode.STUDENT).student_profile
                CourseEnrolment.objects.create(student=st, course=course)
                students.append(st)
            for d in range(1, 4):
                start = NOW() - timedelta(days=d, hours=2)
                s = AttendanceSession.objects.create(course=course, lecturer=self.lec, created_by=self.lec.user, status="CLOSED", scheduled_start=start,
                                                     scheduled_end=start + timedelta(hours=1), closed_at=start + timedelta(hours=1))
                for st in students:
                    self.rec(s, st, "PRESENT" if d % 2 else "ABSENT", method="QR" if d % 2 else "SYSTEM")
            AttendanceRule.objects.create(course=course, low_attendance_threshold=60)

    def test_query_counts_do_not_grow_with_data(self):
        targets = [(self.c_admin, ADMIN), (self.c_acad, ACAD), (self.c_lec, LEC), (self.c_stu[0], STU)]
        before = [self.count(c, u) for c, u in targets]
        self.grow()
        after = [self.count(c, u) for c, u in targets]
        self.assertEqual(before, after)
        self.assertTrue(all(n < 45 for n in after), after)
