from datetime import timedelta

from django.db import transaction
from django.db.utils import DatabaseError
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from apps.accounts.models import RoleCode
from apps.attendance import corrections
from apps.attendance.models import AttendanceCorrectionRequest, AttendanceRecord, AttendanceRecordRevision
from apps.audit_logs.models import AuditEvent
from apps.courses.models import Course, CourseAssignment
from apps.enrolments.models import CourseEnrolment
from apps.qr_sessions.models import AttendanceRule, AttendanceSession

from .factories import client_for, give_role, make_student
from .test_phase6_qr import NOW, SESSIONS, World

REC, COR, STATS, MANUAL = "/api/v1/attendance/records/", "/api/v1/attendance/corrections/", "/api/v1/attendance/statistics/", "/api/v1/attendance/records/manual/"


class Helpers(World):
    def closed(self, days_ago=0, course=None, **kw):
        start = NOW() - timedelta(days=days_ago, hours=2)
        return AttendanceSession.objects.create(course=course or self.course, lecturer=self.lec, created_by=self.lec.user, status="CLOSED",
                                                scheduled_start=start, scheduled_end=start + timedelta(hours=1), opened_at=start,
                                                closed_at=start + timedelta(hours=1), **kw)

    def rec(self, session, student, status="PRESENT", method="QR", outcome="ACCEPTED", **kw):
        if method == "MANUAL":
            kw.setdefault("operator", self.lec.user)
            kw.setdefault("reason", "Camera failure")
        if method == "SYSTEM":
            outcome = "SYSTEM"
        return AttendanceRecord.objects.create(session=session, student=student, course=session.course, status=status, method=method,
                                               validation_outcome=outcome, **kw)

    def correct(self, client, rec, status="PRESENT", reason="Verified against the paper register"):
        return client.post(f"{REC}{rec.pk}/correct/", {"status": status, "reason": reason}, format="json")

    def request_correction(self, client, rec, status="PRESENT", reason="I was present but my phone had no data"):
        return client.post(COR, {"record": str(rec.pk), "requested_status": status, "reason": reason}, format="json")


class RecordVisibilityTests(Helpers, TestCase):
    def setUp(self):
        self.build()
        self.s = self.closed()
        self.r0, self.r1, self.r2 = (self.rec(self.s, st, status) for st, status in zip(self.students, ("PRESENT", "ABSENT", "LATE")))
        self.rec_other_dept = None

    def ids(self, client, **params):
        return {r["id"] for r in client.get(REC, params).json()["data"]}

    def test_visibility_by_role(self):
        all_ids = {str(r.pk) for r in (self.r0, self.r1, self.r2)}
        self.assertEqual(self.ids(self.c_admin), all_ids)
        self.assertEqual(self.ids(self.c_lec), all_ids)
        self.assertEqual(self.ids(self.c_acad), all_ids)
        self.assertEqual(self.ids(self.c_lec2), set())
        self.assertEqual(self.ids(self.c_acad_b), set())
        self.assertEqual(self.ids(self.c_stu[0]), {str(self.r0.pk)})
        self.assertEqual(self.c_aud.get(REC).status_code, 403)

    def test_student_cannot_read_another_students_record(self):
        self.assertEqual(self.c_stu[0].get(f"{REC}{self.r1.pk}/").status_code, 404)
        self.assertEqual(self.c_stu[0].get(f"{REC}{self.r0.pk}/").status_code, 200)
        self.assertEqual(self.c_out.get(f"{REC}{self.r0.pk}/").status_code, 404)

    def test_unassigned_lecturer_and_other_department_cannot_open_record(self):
        for c in (self.c_lec2, self.c_acad_b):
            self.assertEqual(c.get(f"{REC}{self.r0.pk}/").status_code, 404)

    def test_assignment_ending_removes_lecturer_access(self):
        CourseAssignment.objects.filter(course=self.course).update(ended_at=NOW())
        self.assertEqual(self.ids(self.c_lec), set())

    def test_records_are_read_only_through_the_api(self):
        url = f"{REC}{self.r0.pk}/"
        self.assertEqual(self.c_admin.post(REC, {"status": "PRESENT"}, format="json").status_code, 405)
        self.assertEqual(self.c_admin.patch(url, {"status": "ABSENT"}, format="json").status_code, 405)
        self.assertEqual(self.c_admin.delete(url).status_code, 405)
        self.assertEqual(self.c_admin.put(url, {}, format="json").status_code, 405)

    def test_filters_and_search(self):
        self.assertEqual(self.ids(self.c_lec, status="ABSENT"), {str(self.r1.pk)})
        self.assertEqual(self.ids(self.c_lec, student=str(self.students[2].pk)), {str(self.r2.pk)})
        self.assertEqual(self.ids(self.c_lec, search=self.students[0].registration_number), {str(self.r0.pk)})
        self.assertEqual(self.ids(self.c_lec, session=str(self.s.pk), method="QR"), {str(self.r0.pk), str(self.r1.pk), str(self.r2.pk)} - set())
        future = (NOW() + timedelta(days=1)).isoformat()
        self.assertEqual(self.ids(self.c_lec, date_from=future), set())

    def test_student_view_hides_operator_and_actor_names(self):
        self.correct(self.c_lec, self.r1)
        staff = self.c_lec.get(f"{REC}{self.r1.pk}/").json()["data"]
        student = self.c_stu[1].get(f"{REC}{self.r1.pk}/").json()["data"]
        self.assertEqual(staff["operator_name"], self.lec.user.full_name)
        self.assertEqual(staff["revisions"][0]["actor_name"], self.lec.user.full_name)
        self.assertNotIn("operator_name", student)
        self.assertNotIn("actor_name", student["revisions"][0])
        self.assertEqual((student["revisions"][0]["previous_status"], student["revisions"][0]["new_status"]), ("ABSENT", "PRESENT"))

    def test_pending_correction_flag(self):
        self.request_correction(self.c_stu[1], self.r1)
        data = {r["id"]: r for r in self.c_lec.get(REC).json()["data"]}
        self.assertTrue(data[str(self.r1.pk)]["pending_correction"])
        self.assertFalse(data[str(self.r0.pk)]["pending_correction"])


class ManualEntryTests(Helpers, TestCase):
    def setUp(self):
        self.build()
        self.s = self.open_session()

    def body(self, student=None, status="MANUAL_ENTRY", reason="Camera not working on phone", session=None):
        return {"session": str((session or self.s).pk), "student": str((student or self.students[0]).pk), "status": status, "reason": reason}

    def test_lecturer_records_manual_entry_that_is_clearly_marked(self):
        r = self.c_lec.post(MANUAL, self.body(), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        rec = AttendanceRecord.objects.get()
        self.assertEqual((rec.method, rec.validation_outcome, rec.status, rec.operator_id, rec.reason),
                         ("MANUAL", "MANUAL", "MANUAL_ENTRY", self.lec.user.pk, "Camera not working on phone"))
        self.assertLess(abs((rec.recorded_at - NOW()).total_seconds()), 5)
        d = r.json()["data"]
        self.assertEqual((d["method"], d["operator_name"]), ("MANUAL", self.lec.user.full_name))
        self.assertTrue(AuditEvent.objects.filter(action="ATTENDANCE_MANUAL_ENTRY", actor=self.lec.user).exists())

    def test_manual_entry_shows_in_live_view_and_counts_as_attended(self):
        self.c_lec.post(MANUAL, self.body(), format="json")
        d = self.c_lec.get(f"{SESSIONS}{self.s.pk}/live/").json()["data"]
        self.assertEqual((d["manual"], d["absent"], d["attendance_percentage"]), (1, 2, 33.3))
        self.assertEqual(d["recent"][0]["method"], "MANUAL")

    def test_validation(self):
        self.assertEqual(self.c_lec.post(MANUAL, self.body(reason="no"), format="json").status_code, 400)
        self.assertEqual(self.c_lec.post(MANUAL, self.body(reason=""), format="json").status_code, 400)
        self.assertEqual(self.c_lec.post(MANUAL, self.body(status="ABSENT"), format="json").status_code, 400)
        self.assertEqual(self.c_lec.post(MANUAL, self.body(status="BOGUS"), format="json").status_code, 400)
        self.assertEqual(self.c_lec.post(MANUAL, self.body(student=self.s_out), format="json").status_code, 400)  # not enrolled
        CourseEnrolment.objects.filter(student=self.students[1]).update(status="DROPPED")
        self.assertEqual(self.c_lec.post(MANUAL, self.body(student=self.students[1]), format="json").status_code, 400)
        self.assertEqual(AttendanceRecord.objects.count(), 0)

    def test_duplicate_gets_conflict_pointing_to_the_existing_record(self):
        self.assertEqual(self.c_lec.post(MANUAL, self.body(), format="json").status_code, 201)
        r = self.c_lec.post(MANUAL, self.body(), format="json")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "record_exists"))
        self.assertEqual(AttendanceRecord.objects.count(), 1)

    def test_session_state_rules(self):
        sched = self.session(start=120, end=180)
        cancelled = self.session(start=300, end=360, status="CANCELLED")
        for s in (sched, cancelled):
            self.assertEqual(self.c_lec.post(MANUAL, self.body(session=s), format="json").status_code, 400)

    def test_who_may_record(self):
        self.assertEqual(self.c_lec2.post(MANUAL, self.body(), format="json").status_code, 403)  # not assigned
        self.assertEqual(self.c_acad_b.post(MANUAL, self.body(), format="json").status_code, 403)  # other department
        for c in (self.c_stu[0], self.c_aud):
            self.assertEqual(c.post(MANUAL, self.body(), format="json").status_code, 403)
        self.assertEqual(self.c_acad.post(MANUAL, self.body(student=self.students[1]), format="json").status_code, 201)
        self.assertEqual(self.c_admin.post(MANUAL, self.body(student=self.students[2]), format="json").status_code, 201)
        self.assertEqual(AttendanceRecord.objects.count(), 2)

    def test_closed_session_window(self):
        old = self.closed(days_ago=30)  # default window is 14 days
        self.assertEqual(self.c_lec.post(MANUAL, self.body(session=old), format="json").status_code, 400)
        self.assertEqual(self.c_acad.post(MANUAL, self.body(session=old), format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(MANUAL, self.body(session=old), format="json").status_code, 201)  # super admin override
        recent = self.closed(days_ago=2)
        self.assertEqual(self.c_lec.post(MANUAL, self.body(session=recent), format="json").status_code, 201)

    def test_closed_session_with_system_absence_requires_correction_instead(self):
        s = self.closed()
        self.rec(s, self.students[0], "ABSENT", method="SYSTEM")
        r = self.c_lec.post(MANUAL, self.body(session=s), format="json")
        self.assertEqual(r.status_code, 409)

    def test_manual_present_counts_the_same_as_qr_in_statistics(self):
        s1, s2 = self.closed(days_ago=1), self.closed(days_ago=2)
        self.rec(s1, self.students[0], "PRESENT")
        self.rec(s2, self.students[0], "MANUAL_ENTRY", method="MANUAL")
        row = self.c_lec.get(STATS, {"group_by": "student", "student": str(self.students[0].pk)}).json()["data"]["groups"][0]
        self.assertEqual((row["attended"], row["rate"]), (2, 100.0))


class DirectCorrectionTests(Helpers, TestCase):
    def setUp(self):
        self.build()
        self.s = self.closed(days_ago=1)
        self.r = self.rec(self.s, self.students[0], "ABSENT", method="SYSTEM")

    def test_correction_keeps_complete_history(self):
        original_time = self.r.recorded_at
        resp = self.correct(self.c_lec, self.r, "PRESENT", "Verified against the paper register")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.r.refresh_from_db()
        self.assertEqual((self.r.status, self.r.validation_outcome, self.r.method, self.r.operator_id), ("PRESENT", "CORRECTED", "SYSTEM", self.lec.user.pk))
        self.assertEqual(self.r.recorded_at, original_time)
        rev = AttendanceRecordRevision.objects.get()
        self.assertEqual((rev.previous_status, rev.new_status, rev.actor_id, rev.reason), ("ABSENT", "PRESENT", self.lec.user.pk, "Verified against the paper register"))
        self.assertLess(abs((rev.created_at - NOW()).total_seconds()), 5)
        self.assertTrue(AuditEvent.objects.filter(action="ATTENDANCE_CORRECTED", metadata__from="ABSENT", metadata__to="PRESENT").exists())
        self.assertEqual(len(resp.json()["data"]["revisions"]), 1)

    def test_multiple_changes_form_an_ordered_chain_preserving_the_original(self):
        self.correct(self.c_lec, self.r, "PRESENT")
        self.correct(self.c_acad, self.r, "EXCUSED", reason="Medical note provided to the department")
        self.correct(self.c_admin, self.r, "PENDING_REVIEW", reason="Flagged for further review")
        chain = [(x.previous_status, x.new_status) for x in AttendanceRecordRevision.objects.order_by("created_at")]
        self.assertEqual(chain, [("ABSENT", "PRESENT"), ("PRESENT", "EXCUSED"), ("EXCUSED", "PENDING_REVIEW")])

    def test_revision_history_cannot_be_altered_even_with_raw_sql(self):
        self.correct(self.c_lec, self.r)
        with self.assertRaises(DatabaseError), transaction.atomic():
            AttendanceRecordRevision.objects.update(reason="tampered")
        with self.assertRaises(DatabaseError), transaction.atomic():
            AttendanceRecordRevision.objects.all().delete()

    def test_validation(self):
        self.assertEqual(self.correct(self.c_lec, self.r, "ABSENT").status_code, 400)  # same status
        self.assertEqual(self.correct(self.c_lec, self.r, "PRESENT", reason="x").status_code, 400)
        self.assertEqual(self.correct(self.c_lec, self.r, "NOPE").status_code, 400)
        self.assertEqual(AttendanceRecordRevision.objects.count(), 0)

    def test_authorisation(self):
        self.assertEqual(self.correct(self.c_lec2, self.r).status_code, 404)
        self.assertEqual(self.correct(self.c_acad_b, self.r).status_code, 404)
        self.assertEqual(self.correct(self.c_stu[0], self.r).status_code, 403)
        self.assertEqual(self.correct(self.c_aud, self.r).status_code, 403)
        self.assertEqual(self.correct(self.c_out, self.r).status_code, 403)
        self.r.refresh_from_db()
        self.assertEqual(self.r.status, "ABSENT")

    def test_correction_window(self):
        old = self.rec(self.closed(days_ago=40), self.students[1], "ABSENT", method="SYSTEM")
        self.assertEqual(self.correct(self.c_lec, old).status_code, 400)
        self.assertEqual(self.correct(self.c_acad, old).status_code, 400)
        self.assertEqual(self.correct(self.c_admin, old).status_code, 200)
        AttendanceRule.objects.create(course=self.course, correction_window_days=60)
        older = self.rec(self.closed(days_ago=45), self.students[2], "ABSENT", method="SYSTEM")
        self.assertEqual(self.correct(self.c_lec, older).status_code, 200)

    def test_lecturer_whose_assignment_ended_cannot_correct(self):
        CourseAssignment.objects.filter(course=self.course).update(ended_at=NOW())
        self.assertEqual(self.correct(self.c_lec, self.r).status_code, 404)


class CorrectionRequestTests(Helpers, TestCase):
    def setUp(self):
        self.build()
        self.s = self.closed(days_ago=1)
        self.r = self.rec(self.s, self.students[0], "ABSENT", method="SYSTEM")
        self.r_other = self.rec(self.s, self.students[1], "ABSENT", method="SYSTEM")

    def review(self, client, req_id, decision="APPROVE", note=""):
        return client.post(f"{COR}{req_id}/review/", {"decision": decision, "note": note}, format="json")

    def test_student_submits_and_lecturer_approves_with_full_trail(self):
        r = self.request_correction(self.c_stu[0], self.r)
        self.assertEqual(r.status_code, 201, r.content)
        req = AttendanceCorrectionRequest.objects.get()
        self.assertEqual((req.status, req.requested_by_id, req.requested_status), ("PENDING", self.students[0].user.pk, "PRESENT"))
        self.assertTrue(AuditEvent.objects.filter(action="CORRECTION_REQUESTED").exists())
        a = self.review(self.c_lec, req.pk, "APPROVE", "Seen on the CCTV")
        self.assertEqual(a.status_code, 200, a.content)
        self.r.refresh_from_db(); req.refresh_from_db()
        self.assertEqual((self.r.status, self.r.validation_outcome), ("PRESENT", "CORRECTED"))
        self.assertEqual((req.status, req.reviewed_by_id, req.review_note), ("APPROVED", self.lec.user.pk, "Seen on the CCTV"))
        self.assertIsNotNone(req.reviewed_at)
        rev = AttendanceRecordRevision.objects.get()
        self.assertEqual((rev.previous_status, rev.new_status, rev.actor_id, rev.correction_request_id), ("ABSENT", "PRESENT", self.lec.user.pk, req.pk))
        self.assertTrue(AuditEvent.objects.filter(action="CORRECTION_APPROVED").exists())

    def test_rejection_requires_a_reason_and_leaves_record_unchanged(self):
        self.request_correction(self.c_stu[0], self.r)
        req = AttendanceCorrectionRequest.objects.get()
        self.assertEqual(self.review(self.c_lec, req.pk, "REJECT", "").status_code, 400)
        self.assertEqual(self.review(self.c_lec, req.pk, "REJECT", "No evidence of attendance").status_code, 200)
        self.r.refresh_from_db(); req.refresh_from_db()
        self.assertEqual((self.r.status, req.status, AttendanceRecordRevision.objects.count()), ("ABSENT", "REJECTED", 0))
        self.assertEqual(self.request_correction(self.c_stu[0], self.r).status_code, 201)  # may ask again after a rejection

    def test_request_validation(self):
        self.assertEqual(self.request_correction(self.c_stu[0], self.r, reason="short").status_code, 400)
        self.assertEqual(self.request_correction(self.c_stu[0], self.r, status="ABSENT").status_code, 400)
        self.assertEqual(self.request_correction(self.c_stu[0], self.r, status="MANUAL_ENTRY").status_code, 400)
        present = self.rec(self.closed(days_ago=2), self.students[0], "PRESENT")
        self.assertEqual(self.request_correction(self.c_stu[0], present, status="PRESENT").status_code, 400)  # no change
        self.assertEqual(self.request_correction(self.c_stu[0], self.r).status_code, 201)
        self.assertEqual(self.request_correction(self.c_stu[0], self.r, status="EXCUSED").status_code, 400)  # one pending at a time
        self.assertEqual(AttendanceCorrectionRequest.objects.count(), 1)

    def test_cannot_request_for_someone_elses_record_or_open_session_or_outside_window(self):
        r = self.request_correction(self.c_stu[0], self.r_other)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"]["details"]["record"], "Record not found.")
        missing = self.c_stu[0].post(COR, {"record": "00000000-0000-0000-0000-000000000000", "requested_status": "PRESENT", "reason": "I was present all along"}, format="json")
        self.assertEqual(missing.json()["error"]["details"], r.json()["error"]["details"])  # no existence oracle
        live = self.open_session()
        open_rec = self.rec(live, self.students[0], "LATE")
        self.assertEqual(self.request_correction(self.c_stu[0], open_rec, status="PRESENT").status_code, 400)
        old = self.rec(self.closed(days_ago=40), self.students[0], "ABSENT", method="SYSTEM")
        self.assertEqual(self.request_correction(self.c_stu[0], old).status_code, 400)
        self.assertEqual(AttendanceCorrectionRequest.objects.count(), 0)

    def test_only_students_submit(self):
        for c in (self.c_lec, self.c_acad, self.c_admin, self.c_aud):
            self.assertEqual(self.request_correction(c, self.r).status_code, 403)

    def test_visibility_of_requests(self):
        self.request_correction(self.c_stu[0], self.r)
        self.request_correction(self.c_stu[1], self.r_other)
        ids = lambda c: len(c.get(COR).json()["data"])  # noqa: E731
        self.assertEqual((ids(self.c_stu[0]), ids(self.c_stu[1]), ids(self.c_stu[2])), (1, 1, 0))
        self.assertEqual((ids(self.c_lec), ids(self.c_acad), ids(self.c_admin)), (2, 2, 2))
        self.assertEqual((ids(self.c_lec2), ids(self.c_acad_b)), (0, 0))
        self.assertEqual(self.c_aud.get(COR).status_code, 403)
        mine = self.c_stu[0].get(COR).json()["data"][0]
        self.assertNotIn("reviewed_by_name", mine)
        other = AttendanceCorrectionRequest.objects.get(requested_by=self.students[1].user)
        self.assertEqual(self.c_stu[0].get(f"{COR}{other.pk}/").status_code, 404)

    def test_review_permissions(self):
        self.request_correction(self.c_stu[0], self.r)
        req = AttendanceCorrectionRequest.objects.get()
        self.assertEqual(self.review(self.c_stu[0], req.pk).status_code, 403)  # cannot approve own request
        self.assertEqual(self.review(self.c_stu[1], req.pk).status_code, 403)
        self.assertEqual(self.review(self.c_aud, req.pk).status_code, 403)
        self.assertEqual(self.review(self.c_lec2, req.pk).status_code, 404)
        self.assertEqual(self.review(self.c_acad_b, req.pk).status_code, 404)
        req.refresh_from_db()
        self.assertEqual(req.status, "PENDING")
        self.assertEqual(self.review(self.c_acad, req.pk).status_code, 200)

    def test_staff_member_who_is_also_a_student_cannot_approve_own_request(self):
        self.lec.user.student_profile = None  # noqa: placeholder to keep intent explicit
        staff_student = make_student(self.dept, self.prog)
        give_role(staff_student.user, RoleCode.STUDENT)
        give_role(staff_student.user, RoleCode.LECTURER)
        from apps.lecturers.models import LecturerProfile
        lp = LecturerProfile.objects.create(user=staff_student.user, staff_id="DUAL-1", department=self.dept)
        CourseAssignment.objects.create(course=self.course, lecturer=lp, is_primary=False)
        CourseEnrolment.objects.create(student=staff_student, course=self.course)
        rec = self.rec(self.s, staff_student, "ABSENT", method="SYSTEM")
        c = client_for(staff_student.user)
        self.assertEqual(self.request_correction(c, rec).status_code, 201)
        req = AttendanceCorrectionRequest.objects.get(requested_by=staff_student.user)
        r = self.review(c, req.pk)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.review(self.c_lec, req.pk).status_code, 200)  # someone else can

    def test_cannot_review_twice(self):
        self.request_correction(self.c_stu[0], self.r)
        req = AttendanceCorrectionRequest.objects.get()
        self.assertEqual(self.review(self.c_lec, req.pk).status_code, 200)
        self.assertEqual(self.review(self.c_acad, req.pk, "REJECT", "Changed my mind").status_code, 400)
        self.assertEqual(AttendanceRecordRevision.objects.count(), 1)

    def test_approval_after_record_already_fixed_does_not_duplicate_history(self):
        self.request_correction(self.c_stu[0], self.r)
        req = AttendanceCorrectionRequest.objects.get()
        self.correct(self.c_lec, self.r, "PRESENT")
        self.assertEqual(self.review(self.c_acad, req.pk).status_code, 200)
        self.assertEqual(AttendanceRecordRevision.objects.count(), 1)

    def test_withdraw(self):
        self.request_correction(self.c_stu[0], self.r)
        req = AttendanceCorrectionRequest.objects.get()
        self.assertEqual(self.c_stu[1].post(f"{COR}{req.pk}/withdraw/").status_code, 404)
        self.assertEqual(self.c_lec.post(f"{COR}{req.pk}/withdraw/").status_code, 403)
        self.assertEqual(self.c_stu[0].post(f"{COR}{req.pk}/withdraw/").status_code, 200)
        self.assertEqual(self.c_stu[0].post(f"{COR}{req.pk}/withdraw/").status_code, 400)
        self.assertEqual(self.review(self.c_lec, req.pk).status_code, 400)  # cannot review a withdrawn request
        self.assertEqual(self.request_correction(self.c_stu[0], self.r).status_code, 201)

    def test_requests_cannot_be_edited_or_deleted(self):
        self.request_correction(self.c_stu[0], self.r)
        req = AttendanceCorrectionRequest.objects.get()
        self.assertIn(self.c_stu[0].patch(f"{COR}{req.pk}/", {"requested_status": "EXCUSED"}, format="json").status_code, (403, 405))
        self.assertIn(self.c_stu[0].delete(f"{COR}{req.pk}/").status_code, (403, 405))
        self.assertEqual(self.c_admin.patch(f"{COR}{req.pk}/", {"requested_status": "EXCUSED"}, format="json").status_code, 405)
        req.refresh_from_db()
        self.assertEqual((req.requested_status, req.status), ("PRESENT", "PENDING"))


class StatisticsTests(Helpers, TestCase):
    def setUp(self):
        self.build()
        self.sessions = [self.closed(days_ago=d) for d in (1, 2, 3, 4)]
        a, b, c = self.students
        for s, status in zip(self.sessions, ("PRESENT", "PRESENT", "ABSENT", "ABSENT")):  # a: 2/4
            self.rec(s, a, status, method="SYSTEM" if status == "ABSENT" else "QR")
        for s, status in zip(self.sessions, ("PRESENT", "LATE", "EXCUSED", "MANUAL_ENTRY")):  # b: 3 attended, 1 excused
            self.rec(s, b, status, method="MANUAL" if status == "MANUAL_ENTRY" else "QR")
        for s, status in zip(self.sessions, ("PRESENT", "PENDING_REVIEW", "ABSENT", "PRESENT")):  # c: pending excluded
            self.rec(s, c, status, method="SYSTEM" if status == "ABSENT" else "QR")

    def get(self, client, **params):
        r = client.get(STATS, params)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()["data"]

    def test_summary_definition(self):
        d = self.get(self.c_lec)
        s = d["summary"]
        self.assertEqual((s["total"], s["present"], s["late"], s["manual_entry"], s["excused"], s["absent"], s["pending_review"], s["sessions"]), (12, 5, 1, 1, 1, 3, 1, 4))
        self.assertEqual((s["attended"], s["rate"]), (7, round(100 * 7 / 10, 1)))  # excused and pending leave the denominator

    def test_group_by_student_and_rates(self):
        rows = {r["student__registration_number"]: r for r in self.get(self.c_lec, group_by="student")["groups"]}
        self.assertEqual(rows[self.students[0].registration_number]["rate"], 50.0)
        self.assertEqual(rows[self.students[1].registration_number]["rate"], 100.0)  # 3 attended / (4 - 1 excused)
        self.assertEqual(rows[self.students[2].registration_number]["rate"], round(100 * 2 / 3, 1))

    def test_low_attendance_flag_and_sort(self):
        d = self.get(self.c_lec, group_by="student_course", sort="rate")
        self.assertEqual(d["groups"][0]["student__registration_number"], self.students[0].registration_number)
        self.assertTrue(d["groups"][0]["below_threshold"])
        self.assertFalse(d["groups"][-1]["below_threshold"])
        low = self.get(self.c_lec, group_by="student_course", below_threshold="true")["groups"]
        self.assertEqual({r["student__registration_number"] for r in low}, {self.students[0].registration_number, self.students[2].registration_number})
        AttendanceRule.objects.create(course=self.course, low_attendance_threshold=40)
        self.assertEqual(self.get(self.c_lec, group_by="student_course", below_threshold="true")["groups"], [])

    def test_group_by_course_and_session(self):
        c = self.get(self.c_admin)["groups"]
        self.assertEqual([(g["course__code"], g["total"]) for g in c], [(self.course.code, 12)])
        s = self.get(self.c_admin, group_by="session")["groups"]
        self.assertEqual(len(s), 4)
        self.assertEqual(s[0]["session__scheduled_start"] >= s[-1]["session__scheduled_start"], True)

    def test_open_sessions_are_not_counted(self):
        live = self.open_session()
        self.rec(live, self.students[0], "PRESENT")
        self.assertEqual(self.get(self.c_lec)["summary"]["total"], 12)

    def test_filters(self):
        d = self.get(self.c_lec, student=str(self.students[0].pk))
        self.assertEqual(d["summary"]["total"], 4)
        recent = self.get(self.c_lec, date_from=(NOW() - timedelta(days=2, hours=12)).isoformat())
        self.assertEqual(recent["summary"]["sessions"], 2)
        self.assertEqual(self.get(self.c_lec, status="ABSENT")["summary"]["total"], 3)

    def test_scoping(self):
        self.assertEqual(self.get(self.c_lec2)["summary"]["total"], 0)
        self.assertEqual(self.get(self.c_acad_b)["summary"]["total"], 0)
        self.assertEqual(self.get(self.c_acad)["summary"]["total"], 12)
        mine = self.get(self.c_stu[0])
        self.assertEqual((mine["summary"]["total"], mine["summary"]["rate"]), (4, 50.0))
        self.assertEqual(self.get(self.c_stu[0], group_by="student")["groups"][0]["student__registration_number"], self.students[0].registration_number)
        self.assertEqual(self.get(self.c_stu[0], student=str(self.students[1].pk))["summary"]["total"], 0)  # cannot widen scope by filter
        self.assertEqual(self.c_aud.get(STATS).status_code, 403)
        from rest_framework.test import APIClient
        self.assertEqual(APIClient().get(STATS).status_code, 401)

    def test_student_response_omits_internal_student_id(self):
        row = self.get(self.c_stu[0], group_by="student")["groups"][0]
        self.assertNotIn("student_id", row)

    def test_invalid_group(self):
        self.assertEqual(self.c_lec.get(STATS, {"group_by": "nonsense"}).status_code, 400)

    def test_corrections_flow_into_statistics(self):
        rec = AttendanceRecord.objects.get(session=self.sessions[2], student=self.students[0])
        self.correct(self.c_lec, rec, "PRESENT")
        row = {r["student__registration_number"]: r for r in self.get(self.c_lec, group_by="student")["groups"]}[self.students[0].registration_number]
        self.assertEqual(row["rate"], 75.0)


class ConcurrentReviewTests(Helpers, TransactionTestCase):
    def test_two_reviewers_approving_at_once_apply_the_change_once(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor

        from django.db import connection

        self.build()
        s = self.closed(days_ago=1)
        rec = self.rec(s, self.students[0], "ABSENT", method="SYSTEM")
        req = corrections.submit_request(user=self.students[0].user, record_id=rec.pk, requested_status="PRESENT", reason="I was there, honestly")
        if connection.vendor == "sqlite":
            self.skipTest("Concurrent select_for_update requires PostgreSQL")
        barrier = threading.Barrier(2)

        def approve(reviewer):
            try:
                barrier.wait(timeout=10)
                corrections.review_request(reviewer=reviewer, request_id=req.pk, approve=True, note="ok")
                return "ok"
            except Exception as exc:  # noqa: BLE001
                return type(exc).__name__
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [f.result() for f in [pool.submit(approve, self.lec.user), pool.submit(approve, self.admin)]]
        self.assertEqual(sorted(results), ["ValidationError", "ok"])
        self.assertEqual(AttendanceRecordRevision.objects.filter(record=rec).count(), 1)
        rec.refresh_from_db()
        self.assertEqual(rec.status, "PRESENT")
