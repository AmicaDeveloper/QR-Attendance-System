from io import BytesIO
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.accounts.models import RoleCode, User
from apps.audit_logs.models import AuditEvent
from apps.core import csv_import
from apps.courses.models import Course, CourseAssignment
from apps.departments.models import Department
from apps.enrolments.models import CourseEnrolment
from apps.lecturers.models import LecturerProfile
from apps.programmes.models import Programme
from apps.students.models import StudentProfile

from .factories import PASSWORD, client_for, give_role, make_lecturer, make_structure, make_student, user_with_role

STU, LEC, ENR = "/api/v1/students/", "/api/v1/lecturers/", "/api/v1/enrolments/"


def csv_file(text, name="data.csv"):
    return SimpleUploadedFile(name, text.encode("utf-8"), content_type="text/csv")


def sheet(response):
    ws = load_workbook(BytesIO(response.content)).active
    return [[c.value for c in row] for row in ws.iter_rows()]


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.dept_a, self.prog_a, self.year, self.sem, self.course_a = make_structure()
        self.dept_b = Department.objects.create(name="Business", code="BUS")
        self.prog_b = Programme.objects.create(name="BBA", code="BBA", department=self.dept_b)
        self.course_b = Course.objects.create(code="BUS101", title="Intro Business", department=self.dept_b, programme=self.prog_b, semester=self.sem)
        self.admin = user_with_role(RoleCode.SUPER_ADMIN)
        self.acad_a = user_with_role(RoleCode.ACADEMIC_ADMIN, self.dept_a)
        self.lecturer = give_role(make_lecturer(self.dept_a).user, RoleCode.LECTURER).lecturer_profile
        self.student = make_student(self.dept_a, self.prog_a)
        give_role(self.student.user, RoleCode.STUDENT)
        self.student_b = make_student(self.dept_b, self.prog_b)
        give_role(self.student_b.user, RoleCode.STUDENT)
        self.auditor = user_with_role(RoleCode.AUDIT_REVIEWER)
        self.c_admin, self.c_acad, self.c_lec, self.c_stu, self.c_aud = (
            client_for(u) for u in (self.admin, self.acad_a, self.lecturer.user, self.student.user, self.auditor))

    def audited(self, action):
        return AuditEvent.objects.filter(action=action).exists()

    def new_student(self, **kw):
        d = {"email": "new.student@example.test", "full_name": "New Student", "registration_number": "2026/u/001",
             "programme": str(self.prog_a.pk), "year_of_study": 1}
        d.update(kw)
        return d


class StudentTests(Base):
    def test_create_builds_account_role_profile_and_sends_setup_email(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.c_admin.post(STU, self.new_student(), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        u = User.objects.get(email="new.student@example.test")
        self.assertFalse(u.has_usable_password())
        self.assertTrue(u.must_change_password)
        self.assertTrue(u.user_roles.filter(role__code="STUDENT").exists())
        p = u.student_profile
        self.assertEqual((p.registration_number, p.department_id), ("2026/U/001", self.dept_a.pk))
        self.assertEqual([m.to for m in mail.outbox], [[u.email]])
        self.assertNotIn("password", str(r.json()["data"]).lower().replace("must_change_password", ""))
        self.assertTrue(self.audited("STUDENT_CREATED"))

    def test_setup_link_lets_student_set_password_and_login(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.c_admin.post(STU, self.new_student(), format="json")
        line = next(l for l in mail.outbox[0].body.splitlines() if "reset-password?" in l)
        params = dict(p.split("=") for p in line.split("?", 1)[1].split("&"))
        c = APIClient()
        self.assertEqual(c.post("/api/v1/auth/password-reset/confirm/", {**params, "new_password": "Student-Str0ng-Pw!"}, format="json").status_code, 200)
        r = c.post("/api/v1/auth/login/", {"email": "new.student@example.test", "password": "Student-Str0ng-Pw!"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(r.json()["data"]["user"]["student_id"])

    def test_duplicates_and_bad_data_rejected_without_orphan_users(self):
        before = User.objects.count()
        ok = self.new_student()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.c_admin.post(STU, ok, format="json").status_code, 201)
        n = User.objects.count()
        self.assertEqual(n, before + 1)
        self.assertEqual(self.c_admin.post(STU, self.new_student(email="other@example.test", registration_number="2026/U/001"), format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(STU, self.new_student(registration_number="2026/U/002"), format="json").status_code, 400)  # email dup
        self.assertEqual(self.c_admin.post(STU, self.new_student(email="y@example.test", registration_number="X9", year_of_study=9), format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(STU, self.new_student(email="not-an-email"), format="json").status_code, 400)
        self.assertEqual(User.objects.count(), n)

    def test_academic_admin_scope(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.c_acad.post(STU, self.new_student(), format="json").status_code, 201)
        n = User.objects.count()
        r = self.c_acad.post(STU, self.new_student(email="b@example.test", registration_number="B1", programme=str(self.prog_b.pk)), format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(User.objects.count(), n)
        regs = {s["registration_number"] for s in self.c_acad.get(STU).json()["data"]}
        self.assertIn(self.student.registration_number, regs)
        self.assertNotIn(self.student_b.registration_number, regs)
        self.assertEqual(self.c_acad.get(f"{STU}{self.student_b.pk}/").status_code, 404)
        self.assertEqual(self.c_acad.patch(f"{STU}{self.student_b.pk}/", {"full_name": "X"}, format="json").status_code, 404)
        self.assertEqual(self.c_acad.post(f"{STU}{self.student_b.pk}/deactivate/").status_code, 404)

    def test_academic_admin_cannot_move_student_to_other_department(self):
        r = self.c_acad.patch(f"{STU}{self.student.pk}/", {"programme": str(self.prog_b.pk)}, format="json")
        self.assertEqual(r.status_code, 403)
        self.student.refresh_from_db()
        self.assertEqual(self.student.department_id, self.dept_a.pk)

    def test_update_syncs_department_with_programme_and_validates(self):
        r = self.c_admin.patch(f"{STU}{self.student.pk}/", {"programme": str(self.prog_b.pk), "full_name": "Renamed", "phone": "+256700111222"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.student.refresh_from_db()
        self.assertEqual(self.student.department_id, self.dept_b.pk)
        self.assertEqual((self.student.user.full_name, self.student.user.phone), ("Renamed", "+256700111222"))
        self.assertEqual(self.c_admin.patch(f"{STU}{self.student.pk}/", {"registration_number": self.student_b.registration_number.lower()}, format="json").status_code, 400)

    def test_student_sees_only_self_and_cannot_write(self):
        self.assertEqual(self.c_stu.get(f"{STU}me/").json()["data"]["registration_number"], self.student.registration_number)
        self.assertEqual([s["id"] for s in self.c_stu.get(STU).json()["data"]], [str(self.student.pk)])
        self.assertEqual(self.c_stu.get(f"{STU}{self.student_b.pk}/").status_code, 404)
        self.assertEqual(self.c_stu.patch(f"{STU}{self.student.pk}/", {"year_of_study": 3}, format="json").status_code, 403)
        self.assertEqual(self.c_stu.post(STU, self.new_student(), format="json").status_code, 403)

    def test_lecturer_and_auditor_have_no_student_directory_access(self):
        for c in (self.c_lec, self.c_aud):
            self.assertEqual(c.get(STU).status_code, 403)
            self.assertEqual(c.get(f"{STU}export/").status_code, 403)

    def test_deactivate_activate_and_resend_setup(self):
        login = APIClient()
        r = login.post("/api/v1/auth/login/", {"email": self.student.user.email, "password": PASSWORD}, format="json")
        raw = r.cookies["kuqr_refresh"].value
        self.assertEqual(self.c_acad.post(f"{STU}{self.student.pk}/deactivate/").status_code, 200)
        c = APIClient()
        c.cookies["kuqr_refresh"] = raw
        self.assertEqual(c.post("/api/v1/auth/refresh/").status_code, 401)
        self.assertEqual(login.post("/api/v1/auth/login/", {"email": self.student.user.email, "password": PASSWORD}, format="json").status_code, 401)
        self.assertEqual(self.c_acad.post(f"{STU}{self.student.pk}/activate/").status_code, 200)
        self.assertEqual(self.c_acad.post(f"{STU}{self.student.pk}/resend-setup/").status_code, 200)
        self.assertEqual(mail.outbox[-1].to, [self.student.user.email])

    def test_search_and_filter(self):
        r = self.c_admin.get(STU, {"search": self.student_b.registration_number}).json()
        self.assertEqual(r["pagination"]["count"], 1)
        r = self.c_admin.get(STU, {"department": str(self.dept_a.pk)}).json()
        self.assertEqual([s["id"] for s in r["data"]], [str(self.student.pk)])

    def test_export_scoped_audited_and_formula_safe(self):
        self.student.user.full_name = "=HYPERLINK(\"http://evil\",\"x\")"
        self.student.user.save()
        r = self.c_acad.get(f"{STU}export/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("spreadsheetml", r["Content-Type"])
        rows = sheet(r)
        self.assertEqual(rows[0][0], "Registration number")
        self.assertEqual(len(rows), 2)  # header + own-department student only
        self.assertTrue(rows[1][1].startswith("'="))
        self.assertTrue(AuditEvent.objects.filter(action="STUDENT_LIST_EXPORTED", metadata__rows=1).exists())
        self.assertEqual(self.c_stu.get(f"{STU}export/").status_code, 403)


class LecturerTests(Base):
    payload = {"email": "new.lec@example.test", "full_name": "New Lecturer", "staff_id": "stf-77"}

    def test_create_scope_and_duplicates(self):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.c_acad.post(LEC, {**self.payload, "department": str(self.dept_a.pk)}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        u = User.objects.get(email="new.lec@example.test")
        self.assertTrue(u.user_roles.filter(role__code="LECTURER").exists())
        self.assertEqual(u.lecturer_profile.staff_id, "STF-77")
        self.assertEqual(len(mail.outbox), 1)
        n = User.objects.count()
        self.assertEqual(self.c_acad.post(LEC, {**self.payload, "email": "x@example.test", "department": str(self.dept_b.pk), "staff_id": "S2"}, format="json").status_code, 403)
        self.assertEqual(self.c_admin.post(LEC, {**self.payload, "email": "x@example.test", "department": str(self.dept_a.pk)}, format="json").status_code, 400)  # staff id dup
        self.assertEqual(User.objects.count(), n)

    def test_visibility(self):
        other = give_role(make_lecturer(self.dept_b).user, RoleCode.LECTURER).lecturer_profile
        self.assertEqual([l["id"] for l in self.c_lec.get(LEC).json()["data"]], [str(self.lecturer.pk)])
        self.assertEqual(self.c_lec.get(f"{LEC}{other.pk}/").status_code, 404)
        self.assertEqual(self.c_acad.get(f"{LEC}{other.pk}/").status_code, 404)
        self.assertEqual(self.c_lec.patch(f"{LEC}{self.lecturer.pk}/", {"full_name": "X"}, format="json").status_code, 403)
        for c in (self.c_stu, self.c_aud):
            self.assertEqual(c.get(LEC).status_code, 403)

    def test_deactivate_and_export(self):
        self.assertEqual(self.c_lec.get(f"{LEC}export/").status_code, 403)
        self.assertEqual(self.c_acad.post(f"{LEC}{self.lecturer.pk}/deactivate/").status_code, 200)
        self.lecturer.user.refresh_from_db()
        self.assertFalse(self.lecturer.user.is_active)
        rows = sheet(self.c_acad.get(f"{LEC}export/"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][-1], "Inactive")


class EnrolmentTests(Base):
    def enrol(self, client, student=None, course=None):
        return client.post(ENR, {"student": str((student or self.student).pk), "course": str((course or self.course_a).pk)}, format="json")

    def test_enrol_duplicate_drop_and_reactivate(self):
        r = self.enrol(self.c_acad)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.enrol(self.c_acad).status_code, 400)
        eid = r.json()["data"]["id"]
        self.assertEqual(self.c_acad.post(f"{ENR}{eid}/drop/").status_code, 200)
        self.assertEqual(self.c_acad.post(f"{ENR}{eid}/drop/").status_code, 400)
        again = self.enrol(self.c_acad)
        self.assertEqual(again.status_code, 201)
        self.assertEqual(again.json()["data"]["id"], eid)
        self.assertEqual(CourseEnrolment.objects.count(), 1)
        self.assertEqual({"ENROLMENT_CREATED", "ENROLMENT_DROPPED", "ENROLMENT_REACTIVATED"}, set(AuditEvent.objects.filter(action__startswith="ENROLMENT").values_list("action", flat=True)))

    def test_scope_and_validation(self):
        self.assertEqual(self.enrol(self.c_acad, course=self.course_b).status_code, 403)
        self.assertEqual(CourseEnrolment.objects.count(), 0)
        self.student.user.is_active = False
        self.student.user.save()
        self.assertEqual(self.enrol(self.c_admin).status_code, 400)
        self.student.user.is_active = True
        self.student.user.save()
        Course.objects.filter(pk=self.course_a.pk).update(is_active=False)
        self.assertEqual(self.enrol(self.c_admin).status_code, 400)

    def test_cross_department_enrolment_cannot_be_dropped_by_other_admin(self):
        e = CourseEnrolment.objects.create(student=self.student_b, course=self.course_b)
        self.assertEqual(self.c_acad.post(f"{ENR}{e.pk}/drop/").status_code, 404)
        e.refresh_from_db()
        self.assertEqual(e.status, "ACTIVE")

    def test_student_sees_only_own_and_cannot_write(self):
        mine = CourseEnrolment.objects.create(student=self.student, course=self.course_a)
        CourseEnrolment.objects.create(student=self.student_b, course=self.course_b)
        self.assertEqual([e["id"] for e in self.c_stu.get(ENR).json()["data"]], [str(mine.pk)])
        self.assertEqual(self.enrol(self.c_stu, student=self.student_b, course=self.course_b).status_code, 403)
        self.assertEqual(self.c_stu.post(f"{ENR}{mine.pk}/drop/").status_code, 403)
        self.assertEqual(self.c_stu.get(f"{ENR}export/").status_code, 403)

    def test_lecturer_sees_roster_of_assigned_courses_with_minimal_fields(self):
        CourseAssignment.objects.create(course=self.course_a, lecturer=self.lecturer)
        CourseEnrolment.objects.create(student=self.student, course=self.course_a)
        CourseEnrolment.objects.create(student=self.student_b, course=self.course_b)
        data = self.c_lec.get(ENR).json()["data"]
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["student_registration_number"], self.student.registration_number)
        self.assertNotIn("email", data[0])
        self.assertNotIn("phone", data[0])
        self.assertEqual(self.c_lec.get(ENR, {"course": str(self.course_b.pk)}).json()["pagination"]["count"], 0)
        self.assertEqual(self.enrol(self.c_lec).status_code, 403)
        self.assertEqual(self.c_aud.get(ENR).status_code, 403)

    def test_bulk_by_registration_numbers(self):
        inactive = make_student(self.dept_a, self.prog_a)
        inactive.user.is_active = False
        inactive.user.save()
        body = {"course": str(self.course_a.pk), "registration_numbers": [self.student.registration_number.lower(), "GHOST-1", inactive.registration_number]}
        r = self.c_acad.post(f"{ENR}bulk/", body, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        d = r.json()["data"]
        self.assertEqual((d["enrolled"], d["already_enrolled"]), (1, 0))
        self.assertEqual(sorted(d["not_found_or_inactive"]), sorted(["GHOST-1", inactive.registration_number.upper()]))
        r2 = self.c_acad.post(f"{ENR}bulk/", body, format="json")
        self.assertEqual((r2.status_code, r2.json()["data"]["enrolled"], r2.json()["data"]["already_enrolled"]), (200, 0, 1))
        self.assertTrue(self.audited("ENROLMENT_BULK"))

    def test_bulk_cohort_and_rules(self):
        s2 = make_student(self.dept_a, self.prog_a)
        s2.year_of_study = 2
        s2.save()
        r = self.c_acad.post(f"{ENR}bulk/", {"course": str(self.course_a.pk), "programme": str(self.prog_a.pk), "year_of_study": 1}, format="json")
        self.assertEqual(r.json()["data"]["enrolled"], 1)
        r = self.c_acad.post(f"{ENR}bulk/", {"course": str(self.course_a.pk), "programme": str(self.prog_a.pk)}, format="json")
        self.assertEqual((r.json()["data"]["enrolled"], r.json()["data"]["already_enrolled"]), (1, 1))
        self.assertEqual(self.c_acad.post(f"{ENR}bulk/", {"course": str(self.course_b.pk), "programme": str(self.prog_a.pk)}, format="json").status_code, 403)
        self.assertEqual(self.c_acad.post(f"{ENR}bulk/", {"course": str(self.course_a.pk), "programme": str(self.prog_b.pk)}, format="json").status_code, 403)
        self.assertEqual(self.c_acad.post(f"{ENR}bulk/", {"course": str(self.course_a.pk)}, format="json").status_code, 400)
        both = {"course": str(self.course_a.pk), "programme": str(self.prog_a.pk), "registration_numbers": ["A"]}
        self.assertEqual(self.c_acad.post(f"{ENR}bulk/", both, format="json").status_code, 400)

    def test_export_scoped(self):
        CourseEnrolment.objects.create(student=self.student, course=self.course_a)
        CourseEnrolment.objects.create(student=self.student_b, course=self.course_b)
        rows = sheet(self.c_acad.get(f"{ENR}export/"))
        self.assertEqual([r[2] for r in rows[1:]], [self.course_a.code])


class ImportTests(Base):
    HEADER = "email,full_name,registration_number,programme_code,year_of_study,phone\n"

    def post(self, client, text, url=f"{STU}import/", **extra):
        with self.captureOnCommitCallbacks(execute=True):
            return client.post(url, {"file": csv_file(text), **extra}, format="multipart")

    def test_dry_run_validates_but_writes_nothing(self):
        text = self.HEADER + f"a@example.test,A One,R-1,{self.prog_a.code},1,\nb@example.test,B Two,R-2,{self.prog_a.code},2,0700\n"
        before = (User.objects.count(), StudentProfile.objects.count())
        r = self.post(self.c_admin, text, dry_run="true")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()["data"]
        self.assertEqual((d["total_rows"], d["valid_rows"], d["dry_run"], d["imported"], d["errors"]), (2, 2, True, False, []))
        self.assertEqual((User.objects.count(), StudentProfile.objects.count()), before)
        self.assertEqual(len(mail.outbox), 0)

    def test_strict_mode_is_all_or_nothing_with_row_errors(self):
        text = self.HEADER + (f"a@example.test,A One,R-1,{self.prog_a.code},1,\n"
                              f"bad-email,B Two,R-2,{self.prog_a.code},1,\n"
                              "c@example.test,C Three,R-3,NOPE,1,\n"
                              f"d@example.test,D Four,R-1,{self.prog_a.code},1,\n"  # duplicate within the file
                              f"e@example.test,E Five,R-5,{self.prog_a.code},x,\n")
        before = User.objects.count()
        r = self.post(self.c_admin, text)
        self.assertEqual(r.status_code, 400)
        err = r.json()["error"]
        self.assertEqual(err["code"], "import_failed")
        self.assertIs(err["details"]["dry_run"], False)  # real JSON types, not strings
        self.assertIsInstance(err["details"]["errors"][0]["row"], int)
        rows_with_errors = {e["row"] for e in err["details"]["errors"]}
        self.assertEqual(rows_with_errors, {3, 4, 5, 6})  # header is row 1
        self.assertEqual(User.objects.count(), before)
        self.assertEqual(len(mail.outbox), 0)

    def test_skip_invalid_imports_valid_rows_and_emails_only_those(self):
        text = self.HEADER + f"a@example.test,A One,R-1,{self.prog_a.code},1,\nbad,B,R-2,{self.prog_a.code},1,\nc@example.test,C,R-3,{self.prog_a.code},2,\n"
        r = self.post(self.c_admin, text, skip_invalid="true")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()["data"]
        self.assertEqual((d["valid_rows"], d["invalid_rows"], d["imported"]), (2, 1, True))
        self.assertEqual(sorted(StudentProfile.objects.filter(registration_number__startswith="R-").values_list("registration_number", flat=True)), ["R-1", "R-3"])
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["a@example.test", "c@example.test"])

    def test_academic_admin_scope_enforced_per_row(self):
        text = self.HEADER + f"a@example.test,A,R-1,{self.prog_a.code},1,\nb@example.test,B,R-2,{self.prog_b.code},1,\n"
        r = self.post(self.c_acad, text)
        self.assertEqual(r.status_code, 400)
        self.assertEqual({e["row"] for e in r.json()["error"]["details"]["errors"]}, {3})
        self.assertFalse(StudentProfile.objects.filter(registration_number__in=["R-1", "R-2"]).exists())

    def test_file_validation(self):
        self.assertEqual(self.c_admin.post(f"{STU}import/", {}, format="multipart").status_code, 400)
        self.assertEqual(self.post(self.c_admin, "email,full_name\nx@example.test,X\n").status_code, 400)  # missing columns
        self.assertEqual(self.post(self.c_admin, self.HEADER).status_code, 400)  # no rows
        bad = SimpleUploadedFile("x.csv", b"\xff\xfe\x00bad", content_type="text/csv")
        self.assertEqual(self.c_admin.post(f"{STU}import/", {"file": bad}, format="multipart").status_code, 400)
        with mock.patch.object(csv_import, "MAX_ROWS", 2):
            text = self.HEADER + "".join(f"u{i}@example.test,U,R-{i},{self.prog_a.code},1,\n" for i in range(3))
            self.assertEqual(self.post(self.c_admin, text).status_code, 400)
        with mock.patch.object(csv_import, "MAX_BYTES", 10):
            self.assertEqual(self.post(self.c_admin, self.HEADER).status_code, 400)

    def test_non_admins_cannot_import(self):
        text = self.HEADER + f"a@example.test,A,R-1,{self.prog_a.code},1,\n"
        for c in (self.c_stu, self.c_lec, self.c_aud):
            self.assertEqual(self.post(c, text).status_code, 403)
        self.assertFalse(StudentProfile.objects.filter(registration_number="R-1").exists())

    def test_import_audit_has_counts_not_personal_data(self):
        self.post(self.c_admin, self.HEADER + f"a@example.test,A One,R-1,{self.prog_a.code},1,\n")
        ev = AuditEvent.objects.get(action="STUDENT_IMPORT")
        self.assertEqual(ev.metadata["valid_rows"], 1)
        self.assertNotIn("a@example.test", str(ev.metadata))
        self.assertNotIn("A One", str(ev.metadata))

    def test_lecturer_import(self):
        header = "email,full_name,staff_id,department_code\n"
        r = self.post(self.c_acad, header + f"l1@example.test,L One,S-1,{self.dept_a.code}\nl2@example.test,L Two,S-2,{self.dept_b.code}\n", url=f"{LEC}import/", skip_invalid="true")
        d = r.json()["data"]
        self.assertEqual((d["valid_rows"], d["invalid_rows"]), (1, 1))
        self.assertTrue(LecturerProfile.objects.filter(staff_id="S-1").exists())
        self.assertFalse(LecturerProfile.objects.filter(staff_id="S-2").exists())

    def test_enrolment_import(self):
        text = (f"registration_number,course_code\n{self.student.registration_number},{self.course_a.code.lower()}\n"
                f"GHOST,{self.course_a.code}\n{self.student.registration_number},NOPE1\n")
        r = self.post(self.c_acad, text, url=f"{ENR}import/", semester=str(self.sem.pk), skip_invalid="true")
        d = r.json()["data"]
        self.assertEqual((d["valid_rows"], d["invalid_rows"]), (1, 2))
        self.assertEqual(CourseEnrolment.objects.count(), 1)
        self.assertEqual(self.post(self.c_acad, text, url=f"{ENR}import/").status_code, 400)  # semester missing
        out = self.post(self.c_acad, f"registration_number,course_code\n{self.student_b.registration_number},{self.course_b.code}\n", url=f"{ENR}import/", semester=str(self.sem.pk))
        self.assertEqual(out.status_code, 400)  # other department's course: out of scope
