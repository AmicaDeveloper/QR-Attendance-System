import shutil
import tempfile
from datetime import timedelta
from io import BytesIO, StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import load_workbook
from pypdf import PdfReader
from rest_framework.test import APIClient

from apps.accounts.models import RoleCode
from apps.attendance.models import AttendanceRecord
from apps.audit_logs.models import AuditEvent
from apps.core.throttles import ReportThrottle
from apps.courses.models import Course, CourseAssignment
from apps.enrolments.models import CourseEnrolment
from apps.qr_sessions.models import AttendanceSession
from apps.reports import builders
from apps.reports.models import ReportExport

from .factories import client_for, give_role, make_lecturer, make_student
from .test_phase6_qr import NOW
from .test_phase7_records import COR
from .test_phase8_dashboards import Dash

REP, EXP = "/api/v1/reports/", "/api/v1/reports/export/"


def pdf_of(resp):
    assert resp.status_code == 200, resp.content[:300]
    reader = PdfReader(BytesIO(resp.content))
    return reader, "\n".join(p.extract_text() for p in reader.pages)


def xlsx_of(resp):
    assert resp.status_code == 200, resp.content[:300]
    return load_workbook(BytesIO(resp.content))


def sheet_rows(ws):
    return [[c.value for c in row] for row in ws.iter_rows()]


class ReportBase(Dash):
    def go(self, client, rtype, output="json", **params):
        return client.get(f"{REP}{rtype}/", {"output": output, **params})

    def json(self, client, rtype, **params):
        r = self.go(client, rtype, "json", **params)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()["data"]

    def table(self, report, title_start):
        return next(t for t in report["tables"] if t["title"].startswith(title_start))


class CatalogAndGeneralTests(ReportBase, TestCase):
    def setUp(self):
        self.data()

    def types(self, client):
        return {r["type"] for r in client.get(REP).json()["data"]["reports"]}

    def test_catalog_depends_on_role(self):
        self.assertEqual(self.types(self.c_stu[0]), {"students"})
        self.assertEqual(self.types(self.c_lec), {"students", "courses", "sessions", "absenteeism", "late", "corrections"})
        self.assertEqual(self.types(self.c_aud), {"audit"})
        self.assertEqual(self.types(self.c_acad), set(builders.REPORTS) - {"audit"})
        self.assertEqual(self.types(self.c_admin), set(builders.REPORTS))
        self.assertEqual(len(builders.REPORTS), 11)
        self.assertEqual(APIClient().get(REP).status_code, 401)

    def test_role_restrictions_on_every_report(self):
        for rtype, spec in builders.REPORTS.items():
            for name, client, role in (("student", self.c_stu[0], RoleCode.STUDENT), ("lecturer", self.c_lec, RoleCode.LECTURER), ("auditor", self.c_aud, RoleCode.AUDIT_REVIEWER),
                                       ("academic", self.c_acad, RoleCode.ACADEMIC_ADMIN), ("admin", self.c_admin, RoleCode.SUPER_ADMIN)):
                if role not in spec.roles:
                    self.assertEqual(self.go(client, rtype).status_code, 403, f"{name} -> {rtype}")
        self.assertEqual(APIClient().get(f"{REP}courses/").status_code, 401)

    def test_input_validation(self):
        self.assertEqual(self.go(self.c_admin, "nonsense").status_code, 404)
        self.assertEqual(self.go(self.c_admin, "courses", "docx", course=str(self.course.pk)).status_code, 400)
        self.assertEqual(self.go(self.c_admin, "courses", course="not-a-uuid").status_code, 400)
        self.assertEqual(self.go(self.c_admin, "courses").status_code, 400)  # course required
        self.assertEqual(self.go(self.c_admin, "courses", course=str(self.course.pk), bogus="1").status_code, 400)
        self.assertEqual(self.go(self.c_admin, "courses", course=str(self.course.pk), date_from="garbage").status_code, 400)
        self.assertEqual(self.go(self.c_admin, "audit", outcome="WRONG").status_code, 400)

    def test_default_output_is_pdf(self):
        r = self.c_lec.get(f"{REP}courses/", {"course": str(self.course.pk)})
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))

    def test_pdf_has_institutional_structure(self):
        r = self.go(self.c_lec, "courses", "pdf", course=str(self.course.pk))
        self.assertIn("attachment; filename=\"attendance-courses-", r["Content-Disposition"])
        self.assertEqual((r["Cache-Control"], r["X-Content-Type-Options"]), ("no-store", "nosniff"))
        reader, text = pdf_of(r)
        for expected in ("Kampala University", "proposed", "Course Attendance Report", "Period:", "Generated:", "By:", self.lec.user.full_name, "Page 1 of",
                         "Reference", "not an official university record", "Authorisation", "Signature:", "Lecturer / Course Coordinator", "Head of Department",
                         "Attendance percentage", "70.0%", self.course.code):
            self.assertIn(expected, text)
        self.assertGreaterEqual(len(reader.pages), 1)
        self.assertEqual(reader.metadata.title, "Course Attendance Report")

    def test_excel_export_structure(self):
        wb = xlsx_of(self.go(self.c_lec, "courses", "xlsx", course=str(self.course.pk)))
        self.assertEqual(wb.sheetnames[0], "Summary")
        self.assertIn("Attendance by session", wb.sheetnames)
        text = str(sheet_rows(wb["Summary"]))
        for expected in ("Kampala University", "Course Attendance Report", "Attendance percentage", "70.0%"):
            self.assertIn(expected, text)
        rows = sheet_rows(wb["Attendance by session"])
        self.assertEqual(rows[0][:2], ["Date", "Session"])
        self.assertEqual(len(rows), 5)  # header + 4 sessions
        self.assertEqual(wb["Attendance by session"].freeze_panes, "A2")

    def test_json_preview_matches_pdf_numbers(self):
        d = self.json(self.c_lec, "courses", course=str(self.course.pk))
        self.assertEqual(dict(map(tuple, d["summary"]))["Attendance percentage"], "70.0%")
        self.assertEqual(len(self.table(d, "Attendance by session")["rows"]), 4)

    def test_file_exports_are_audited_without_personal_data(self):
        self.go(self.c_lec, "courses", "pdf", course=str(self.course.pk))
        self.go(self.c_lec, "courses", "xlsx", course=str(self.course.pk))
        self.go(self.c_lec, "courses", "json", course=str(self.course.pk))  # preview: not a file export
        evs = list(AuditEvent.objects.filter(action="REPORT_EXPORTED").order_by("created_at"))
        self.assertEqual([e.metadata["output"] for e in evs], ["pdf", "xlsx"])
        self.assertEqual((evs[0].actor_id, evs[0].metadata["report"]), (self.lec.user.pk, "courses"))
        self.assertGreater(evs[0].metadata["bytes"], 1000)
        self.assertEqual(len(evs[0].metadata["reference"]), 12)
        blob = str(evs[0].metadata)
        for s in self.students:
            self.assertNotIn(s.user.full_name, blob)

    def test_wide_reports_use_landscape(self):
        reader, _ = pdf_of(self.go(self.c_admin, "corrections", "pdf"))
        box = reader.pages[0].mediabox
        self.assertGreater(box.width, box.height)
        reader, _ = pdf_of(self.go(self.c_lec, "sessions", "pdf", session=str(self.sessions[0].pk)))
        self.assertGreater(reader.pages[0].mediabox.height, reader.pages[0].mediabox.width)

    def test_rate_limit(self):
        with mock.patch.object(ReportThrottle, "THROTTLE_RATES", {"reports": "2/min"}):
            codes = [self.go(self.c_lec, "courses", "json", course=str(self.course.pk)).status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])

    def test_truncation_is_visible_not_silent(self):
        with mock.patch.object(builders, "DETAIL_LIMIT", 3):
            d = self.json(self.c_lec, "courses", course=str(self.course.pk), detail="true")
        t = self.table(d, "Attendance records")
        self.assertEqual(len(t["rows"]), 3)
        self.assertIn("Showing the first 3 rows", t["note"])

    def test_pdf_pagination_for_long_tables_and_pdf_row_cap_note(self):
        from apps.reports import render_pdf

        with mock.patch.object(render_pdf, "PDF_DETAIL_LIMIT", 5):
            _, text = pdf_of(self.go(self.c_lec, "courses", "pdf", course=str(self.course.pk), detail="true"))
        self.assertIn("Showing the first 5 of 12 rows", text.replace("\n", " "))


class StudentReportTests(ReportBase, TestCase):
    def setUp(self):
        self.data()

    def test_student_gets_only_their_own_report(self):
        d = self.json(self.c_stu[0], "students")
        self.assertEqual(dict(map(tuple, d["info"]))["Registration number"], self.students[0].registration_number)
        self.assertEqual(dict(map(tuple, d["summary"]))["Attendance percentage"], "50.0%")
        self.assertEqual(len(self.table(d, "Attendance records")["rows"]), 4)
        self.assertEqual(self.table(d, "Attendance by course")["rows"][0][0], self.course.code)
        reader, text = pdf_of(self.go(self.c_stu[0], "students", "pdf"))
        self.assertIn(self.students[0].user.full_name, text)
        self.assertIn("50.0%", text)
        for other in (self.students[1], self.students[2], self.sb[0]):
            self.assertNotIn(other.registration_number, text)
            self.assertNotIn(other.user.full_name, text)

    def test_student_cannot_request_someone_elses_report(self):
        self.assertEqual(self.go(self.c_stu[0], "students", student=str(self.students[1].pk)).status_code, 404)
        self.assertEqual(self.go(self.c_stu[0], "students", student=str(self.students[0].pk)).status_code, 200)

    def test_staff_access_is_scoped(self):
        sid = str(self.students[0].pk)
        for client, code in ((self.c_lec, 200), (self.c_acad, 200), (self.c_admin, 200), (self.c_lec2, 404), (self.c_acad_b, 404), (self.c_lec_b, 404)):
            self.assertEqual(self.go(client, "students", student=sid).status_code, code)
        self.assertEqual(self.go(self.c_admin, "students").status_code, 400)  # staff must name a student
        self.assertEqual(self.go(self.c_admin, "students", student="00000000-0000-0000-0000-000000000000").status_code, 404)

    def test_lecturer_sees_only_their_courses_in_a_students_report(self):
        other_course = Course.objects.create(code="CSC555", title="Other", department=self.dept, programme=self.prog, semester=self.sem)
        lec_x = give_role(make_lecturer(self.dept).user, RoleCode.LECTURER).lecturer_profile
        CourseAssignment.objects.create(course=other_course, lecturer=lec_x)
        CourseEnrolment.objects.create(student=self.students[0], course=other_course)
        start = NOW() - timedelta(days=1, hours=2)
        s = AttendanceSession.objects.create(course=other_course, lecturer=lec_x, created_by=lec_x.user, status="CLOSED", scheduled_start=start,
                                             scheduled_end=start + timedelta(hours=1), closed_at=start + timedelta(hours=1))
        self.rec(s, self.students[0], "ABSENT", method="SYSTEM")
        mine = self.json(self.c_lec, "students", student=str(self.students[0].pk))
        self.assertEqual(len(self.table(mine, "Attendance records")["rows"]), 4)
        self.assertNotIn("CSC555", str(mine))
        full = self.json(self.c_admin, "students", student=str(self.students[0].pk))
        self.assertEqual(len(self.table(full, "Attendance records")["rows"]), 5)

    def test_filters_apply(self):
        d = self.json(self.c_stu[0], "students", date_from=(NOW() - timedelta(days=2, hours=12)).isoformat())
        self.assertEqual(dict(map(tuple, d["summary"]))["Attendance percentage"], "100.0%")


class CourseSessionReportTests(ReportBase, TestCase):
    def setUp(self):
        self.data()

    def test_course_report_contents(self):
        d = self.json(self.c_lec, "courses", course=str(self.course.pk))
        info = dict(map(tuple, d["info"]))
        self.assertEqual((info["Enrolled students"], info["Lecturer(s)"]), (3, self.lec.user.full_name))
        students = self.table(d, "Attendance by student")
        flags = {r[0]: r[-1] for r in students["rows"]}
        self.assertEqual(flags[self.students[0].registration_number], "Yes")  # 50% < 75%
        self.assertEqual(flags[self.students[1].registration_number], "No")  # 100%
        self.assertNotIn("Attendance records", [t["title"] for t in d["tables"]])
        detail = self.json(self.c_lec, "courses", course=str(self.course.pk), detail="true")
        self.assertEqual(len(self.table(detail, "Attendance records")["rows"]), 12)

    def test_course_access(self):
        cid = str(self.course.pk)
        for client, code in ((self.c_lec, 200), (self.c_acad, 200), (self.c_admin, 200), (self.c_lec2, 404), (self.c_acad_b, 404), (self.c_stu[0], 403), (self.c_aud, 403)):
            self.assertEqual(self.go(client, "courses", course=cid).status_code, code)

    def test_single_session_roster(self):
        d = self.json(self.c_lec, "sessions", session=str(self.sessions[2].pk))
        rows = {r[0]: r for r in self.table(d, "Student attendance")["rows"]}
        self.assertEqual(rows[self.students[0].registration_number][2], "Absent")
        self.assertEqual(rows[self.students[1].registration_number][2], "Excused")
        self.assertEqual(len(rows), 3)
        self.assertEqual(dict(map(tuple, d["info"]))["Status"], "Closed")

    def test_open_session_shows_students_without_a_record(self):
        live = self.open_session()
        self.rec(live, self.students[0], "PRESENT")
        d = self.json(self.c_lec, "sessions", session=str(live.pk))
        rows = {r[0]: r[2] for r in self.table(d, "Student attendance")["rows"]}
        self.assertEqual(rows[self.students[0].registration_number], "Present")
        self.assertEqual(rows[self.students[1].registration_number], "No record yet")
        self.assertTrue(any("still open" in n for n in d["notes"]))

    def test_manual_entries_show_their_reason(self):
        d = self.json(self.c_lec, "sessions", session=str(self.sessions[3].pk))
        row = next(r for r in self.table(d, "Student attendance")["rows"] if r[0] == self.students[1].registration_number)
        self.assertEqual((row[2], row[3], row[5]), ("Manual entry", "Manual entry", "Camera failure"))

    def test_session_access_and_lecturer_mode(self):
        sid = str(self.sessions[0].pk)
        for client, code in ((self.c_lec, 200), (self.c_acad, 200), (self.c_admin, 200), (self.c_lec2, 404), (self.c_acad_b, 404), (self.c_stu[0], 403)):
            self.assertEqual(self.go(client, "sessions", session=sid).status_code, code)
        own = self.json(self.c_lec, "sessions")  # a lecturer defaults to their own sessions
        t = self.table(own, "Sessions")
        self.assertEqual(len(t["rows"]), 4)
        self.assertEqual(dict(map(tuple, own["summary"]))["Average attendance (closed sessions)"], "70.0%")
        self.assertEqual(self.go(self.c_admin, "sessions").status_code, 400)  # admins must say which lecturer
        self.assertEqual(len(self.table(self.json(self.c_admin, "sessions", lecturer=str(self.lec_b.pk)), "Sessions")["rows"]), 2)
        self.assertEqual(self.go(self.c_lec2, "sessions", lecturer=str(self.lec.pk)).status_code, 404)
        self.assertEqual(self.go(self.c_acad_b, "sessions", lecturer=str(self.lec.pk)).json()["data"]["tables"][0]["rows"], [])  # nothing in their scope


class AggregateReportTests(ReportBase, TestCase):
    def setUp(self):
        self.data()

    def test_department_report_and_scope(self):
        d = self.json(self.c_acad, "departments", department=str(self.dept.pk))
        self.assertEqual(dict(map(tuple, d["summary"]))["Attendance percentage"], "70.0%")
        self.assertEqual(self.table(d, "Attendance by programme")["rows"][0][0], self.prog.code)
        follow = self.table(d, "Students below")
        self.assertEqual([r[0] for r in follow["rows"]], [self.students[0].registration_number, self.students[2].registration_number])
        self.assertEqual(self.go(self.c_acad, "departments", department=str(self.dept_b.pk)).status_code, 404)
        self.assertEqual(self.go(self.c_admin, "departments", department=str(self.dept_b.pk)).status_code, 200)
        self.assertEqual(self.go(self.c_lec, "departments", department=str(self.dept.pk)).status_code, 403)

    def test_programme_report(self):
        d = self.json(self.c_acad, "programmes", programme=str(self.prog.pk))
        self.assertEqual(dict(map(tuple, d["summary"]))["Attendance percentage"], "70.0%")
        self.assertEqual(self.table(d, "Attendance by year")["rows"][0][0], "Year 1")
        self.assertEqual(self.go(self.c_acad, "programmes", programme=str(self.prog_b.pk)).status_code, 404)

    def test_semester_and_academic_year_reports_are_scoped(self):
        full = self.json(self.c_admin, "semesters", semester=str(self.sem.pk))
        self.assertEqual({r[0] for r in self.table(full, "Attendance by department")["rows"]}, {self.dept.code, "BUS"})
        self.assertEqual(dict(map(tuple, full["summary"]))["Attendance percentage"], "64.3%")
        scoped = self.json(self.c_acad, "semesters", semester=str(self.sem.pk))
        self.assertEqual({r[0] for r in self.table(scoped, "Attendance by department")["rows"]}, {self.dept.code})
        year = self.json(self.c_admin, "academic-years", academic_year=str(self.year.pk))
        self.assertEqual(self.table(year, "Attendance by semester")["rows"][0][0], "Semester 1")
        self.assertEqual(dict(map(tuple, year["summary"]))["Records"], 16)
        self.assertEqual(self.go(self.c_admin, "academic-years").status_code, 400)

    def test_absenteeism(self):
        self.assertEqual(self.table(self.json(self.c_admin, "absenteeism"), "Students by absences")["rows"], [])  # default minimum is 3
        d = self.json(self.c_admin, "absenteeism", min_absences=2)
        self.assertEqual({r[0] for r in self.table(d, "Students by absences")["rows"]}, {self.students[0].registration_number, self.sb[1].registration_number})
        lec = self.json(self.c_lec, "absenteeism", min_absences=2)
        self.assertEqual([r[0] for r in self.table(lec, "Students by absences")["rows"]], [self.students[0].registration_number])
        self.assertEqual(self.go(self.c_admin, "absenteeism", min_absences="x").status_code, 400)

    def test_late_report(self):
        d = self.json(self.c_lec, "late")
        self.assertEqual([r[0] for r in self.table(d, "Late arrivals by student")["rows"]], [self.students[1].registration_number])
        rec = self.table(d, "Late arrival records")["rows"]
        self.assertEqual((len(rec), rec[0][2]), (1, self.students[1].registration_number))
        self.assertEqual(self.table(self.json(self.c_lec_b, "late"), "Late arrival records")["rows"], [])

    def test_corrections_and_exceptions_report_is_scoped(self):
        rec = AttendanceRecord.objects.get(session=self.sessions[2], student=self.students[0])
        self.c_stu[0].post(COR, {"record": str(rec.pk), "requested_status": "PRESENT", "reason": "I was present all along"}, format="json")
        self.c_lec.post(f"/api/v1/attendance/records/{AttendanceRecord.objects.get(session=self.sessions[3], student=self.students[0]).pk}/correct/",
                        {"status": "PRESENT", "reason": "Verified on the paper register"}, format="json")
        d = self.json(self.c_lec, "corrections")
        s = dict(map(tuple, d["summary"]))
        self.assertEqual((s["Correction requests"], s["Pending"], s["Manual entries"], s["Status changes recorded"]), (1, 1, 1, 1))
        self.assertEqual(self.table(d, "Status change")["rows"][0][3:5], ["Absent", "Present"])
        self.assertEqual(dict(map(tuple, self.json(self.c_lec_b, "corrections")["summary"]))["Correction requests"], 0)
        self.assertEqual(dict(map(tuple, self.json(self.c_acad_b, "corrections")["summary"]))["Manual entries"], 0)
        recent = self.json(self.c_lec, "corrections", date_from=(NOW() + timedelta(days=1)).isoformat())
        self.assertEqual(dict(map(tuple, recent["summary"]))["Correction requests"], 0)


class AuditReportTests(ReportBase, TestCase):
    def setUp(self):
        self.data()

    def test_audit_report_for_admin_and_auditor_only(self):
        self.c_admin.post("/api/v1/departments/", {"name": "Law", "code": "LAW"}, format="json")
        for client in (self.c_admin, self.c_aud):
            d = self.json(client, "audit")
            events = self.table(d, "Audit events")["rows"]
            self.assertTrue(any(r[2] == "DEPARTMENT_CREATED" for r in events))
            self.assertEqual(self.table(d, "Audit events")["columns"], ["Time", "Actor", "Action", "Target", "Outcome"])  # no IP, no metadata
        for client in (self.c_acad, self.c_lec, self.c_stu[0]):
            self.assertEqual(self.go(client, "audit").status_code, 403)

    def test_filters(self):
        self.c_admin.post("/api/v1/departments/", {"name": "Law", "code": "LAW"}, format="json")
        d = self.json(self.c_admin, "audit", action="DEPARTMENT_CREATED")
        rows = self.table(d, "Audit events")["rows"]
        self.assertTrue(rows and all(r[2] == "DEPARTMENT_CREATED" for r in rows))
        self.assertEqual(self.table(self.json(self.c_admin, "audit", action="NO_SUCH_ACTION"), "Audit events")["rows"], [])
        self.assertEqual(self.table(self.json(self.c_admin, "audit", actor=self.admin.email[:8]), "Audit events")["rows"] != [], True)

    def test_audit_pdf_is_generated_and_the_export_itself_is_audited(self):
        _, text = pdf_of(self.go(self.c_aud, "audit", "pdf"))
        self.assertIn("Administrative Audit Report", text)
        self.assertIn("Privacy / Audit Reviewer", text)
        self.assertTrue(AuditEvent.objects.filter(action="REPORT_EXPORTED", actor=self.auditor, metadata__report="audit").exists())


class SafetyTests(ReportBase, TestCase):
    def setUp(self):
        self.data()

    def test_formula_injection_is_neutralised_in_excel(self):
        self.students[0].user.full_name = "=HYPERLINK(\"http://evil.example\",\"click\")"
        self.students[0].user.save()
        wb = xlsx_of(self.go(self.c_lec, "courses", "xlsx", course=str(self.course.pk)))
        cells = [c for ws in wb for row in ws.iter_rows() for c in row if isinstance(c.value, str) and "HYPERLINK" in c.value]
        self.assertTrue(cells)
        self.assertTrue(all(c.value.startswith("'=") for c in cells))

    def test_markup_and_special_characters_do_not_break_the_pdf(self):
        self.students[0].user.full_name = "O'Brien <b>&amp; Sons</b> <script>x</script> Müller"
        self.students[0].user.save()
        AttendanceRecord.objects.filter(student=self.students[1], session=self.sessions[3]).update(reason="x" * 500)
        _, text = pdf_of(self.go(self.c_lec, "courses", "pdf", course=str(self.course.pk), detail="true"))
        self.assertIn("O'Brien", text)
        self.assertIn("<script>", text)  # shown literally, not interpreted
        r = self.go(self.c_lec, "sessions", "pdf", session=str(self.sessions[3].pk))
        _, text = pdf_of(r)
        self.assertNotIn("x" * 400, text.replace("\n", ""))  # long cells are truncated

    def test_empty_period_produces_a_valid_report(self):
        far = (NOW() + timedelta(days=400)).date().isoformat()
        reader, text = pdf_of(self.go(self.c_lec, "courses", "pdf", course=str(self.course.pk), date_from=far))
        self.assertIn("No records for this selection", text)
        wb = xlsx_of(self.go(self.c_lec, "courses", "xlsx", course=str(self.course.pk), date_from=far))
        self.assertEqual(len(sheet_rows(wb["Attendance by session"])), 1)

    def test_period_is_printed_on_the_report(self):
        _, text = pdf_of(self.go(self.c_lec, "courses", "pdf", course=str(self.course.pk), date_from="2020-01-01", date_to="2020-12-31"))
        self.assertIn("01 Jan 2020", text)
        self.assertIn("31 Dec 2020", text)


class ExportJobTests(ReportBase, TestCase):
    def setUp(self):
        self.data()
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = override_settings(MEDIA_ROOT=self.tmp)
        patcher.enable()
        self.addCleanup(patcher.disable)

    def create(self, client, report="courses", output="pdf", params=None):
        return client.post(EXP, {"report": report, "output": output, "params": params if params is not None else {"course": str(self.course.pk)}}, format="json")

    def test_create_download_and_audit(self):
        r = self.create(self.c_lec)
        self.assertEqual(r.status_code, 201, r.content)
        job = r.json()["data"]
        self.assertEqual((job["status"], job["output"], job["report"]), ("DONE", "PDF", "courses"))
        self.assertGreater(job["bytes"], 1000)
        self.assertGreater(job["rows"], 0)
        self.assertTrue(job["download_url"])
        dl = self.c_lec.get(job["download_url"])
        self.assertEqual(dl.status_code, 200)
        self.assertEqual((dl["Content-Type"], dl["Cache-Control"]), ("application/pdf", "no-store"))
        body = b"".join(dl.streaming_content)
        self.assertTrue(body.startswith(b"%PDF"))
        self.assertIn("Course Attendance Report", "\n".join(p.extract_text() for p in PdfReader(BytesIO(body)).pages))
        self.assertTrue(AuditEvent.objects.filter(action="REPORT_EXPORTED", metadata__async=True).exists())
        self.assertTrue(AuditEvent.objects.filter(action="REPORT_DOWNLOADED", actor=self.lec.user).exists())

    def test_excel_job(self):
        job = self.create(self.c_lec, output="xlsx").json()["data"]
        body = b"".join(self.c_lec.get(job["download_url"]).streaming_content)
        self.assertIn("Summary", load_workbook(BytesIO(body)).sheetnames)

    def test_jobs_are_private_to_the_requester(self):
        job = self.create(self.c_lec).json()["data"]
        for client in (self.c_admin, self.c_acad, self.c_lec2, self.c_stu[0]):
            self.assertEqual(client.get(f"{EXP}{job['id']}/").status_code, 404)
            self.assertEqual(client.get(job["download_url"]).status_code, 404)
        self.assertEqual([j["id"] for j in self.c_lec.get(EXP).json()["data"]], [job["id"]])
        self.assertEqual(self.c_admin.get(EXP).json()["data"], [])
        self.assertEqual(APIClient().get(EXP).status_code, 401)
        self.assertEqual(self.c_lec.get(f"{EXP}not-a-uuid/").status_code, 404)

    def test_rejected_up_front(self):
        self.assertEqual(self.create(self.c_stu[0], report="courses").status_code, 403)
        self.assertEqual(self.create(self.c_lec, report="audit").status_code, 403)
        self.assertEqual(self.create(self.c_lec, report="nonsense").status_code, 400)
        self.assertEqual(self.create(self.c_lec, output="docx").status_code, 400)
        self.assertEqual(self.create(self.c_lec, params={"bogus": "1"}).status_code, 400)
        self.assertEqual(ReportExport.objects.count(), 0)

    def test_scope_is_enforced_inside_the_job(self):
        r = self.create(self.c_lec2)
        job = r.json()["data"]
        self.assertEqual((r.status_code, job["status"], job["error"]), (201, "FAILED", "Course not found."))
        self.assertIsNone(job["download_url"])
        self.assertEqual(self.c_lec2.get(f"{EXP}{job['id']}/download/").status_code, 400)

    def test_missing_required_parameter_fails_the_job_with_a_clear_message(self):
        job = self.create(self.c_lec, params={}).json()["data"]
        self.assertEqual(job["status"], "FAILED")
        self.assertIn("course", job["error"])

    def test_expiry_and_purge_remove_personal_data(self):
        job = self.create(self.c_lec).json()["data"]
        obj = ReportExport.objects.get(pk=job["id"])
        path = obj.file.path
        import os

        self.assertTrue(os.path.exists(path))
        ReportExport.objects.filter(pk=obj.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.c_lec.get(f"{EXP}{obj.pk}/").json()["data"]["status"], "EXPIRED")
        self.assertEqual(self.c_lec.get(f"{EXP}{obj.pk}/download/").status_code, 400)
        call_command("purge_expired_exports", stdout=StringIO())
        self.assertFalse(os.path.exists(path))
        self.assertEqual(ReportExport.objects.get(pk=obj.pk).file.name in (None, ""), True)

    def test_retention_is_set_from_settings(self):
        job = ReportExport.objects.get(pk=self.create(self.c_lec).json()["data"]["id"])
        delta = job.expires_at - timezone.now()
        self.assertTrue(timedelta(hours=23) < delta <= timedelta(hours=24))
