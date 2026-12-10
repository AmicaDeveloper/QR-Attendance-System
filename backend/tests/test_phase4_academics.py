from datetime import date

from django.core.cache import cache
from django.test import TestCase

from apps.academics.models import AcademicYear, Semester
from apps.accounts.models import RoleCode
from apps.audit_logs.models import AuditEvent
from apps.courses.models import Course, CourseAssignment
from apps.departments.models import Department
from apps.enrolments.models import CourseEnrolment
from apps.programmes.models import Programme

from .factories import client_for, make_lecturer, make_session, make_structure, make_student, user_with_role

DEPTS, PROGS, YEARS, SEMS, COURSES, ASSIGN = (f"/api/v1/{p}/" for p in ("departments", "programmes", "academic-years", "semesters", "courses", "course-assignments"))


class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.dept_a, self.prog_a, self.year, self.sem, self.course_a = make_structure()
        self.dept_b = Department.objects.create(name="Business", code="BUS")
        self.prog_b = Programme.objects.create(name="BBA", code="BBA", department=self.dept_b)
        self.course_b = Course.objects.create(code="BUS101", title="Intro Business", department=self.dept_b, programme=self.prog_b, semester=self.sem)
        self.admin = user_with_role(RoleCode.SUPER_ADMIN)
        self.acad_a = user_with_role(RoleCode.ACADEMIC_ADMIN, self.dept_a)
        self.lecturer = make_lecturer(self.dept_a)
        from .factories import give_role
        give_role(self.lecturer.user, RoleCode.LECTURER)
        self.student = make_student(self.dept_a, self.prog_a)
        give_role(self.student.user, RoleCode.STUDENT)
        self.auditor = user_with_role(RoleCode.AUDIT_REVIEWER)
        self.c_admin, self.c_acad, self.c_lec, self.c_stu, self.c_aud = (
            client_for(u) for u in (self.admin, self.acad_a, self.lecturer.user, self.student.user, self.auditor))

    def audited(self, action):
        return AuditEvent.objects.filter(action=action).exists()


class DepartmentTests(Base):
    def test_read_access_by_role(self):
        for c, code in ((self.c_admin, 200), (self.c_acad, 200), (self.c_lec, 200), (self.c_stu, 200), (self.c_aud, 403)):
            self.assertEqual(c.get(DEPTS).status_code, code)
        from rest_framework.test import APIClient
        self.assertEqual(APIClient().get(DEPTS).status_code, 401)

    def test_super_admin_creates_and_code_is_normalised_and_unique(self):
        r = self.c_admin.post(DEPTS, {"name": "Law", "code": "law"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["data"]["code"], "LAW")
        self.assertEqual(self.c_admin.post(DEPTS, {"name": "Law 2", "code": "LAW"}, format="json").status_code, 400)
        self.assertTrue(self.audited("DEPARTMENT_CREATED"))

    def test_only_super_admin_may_create(self):
        for c in (self.c_acad, self.c_lec, self.c_stu):
            self.assertEqual(c.post(DEPTS, {"name": "X", "code": "XX"}, format="json").status_code, 403)
        self.assertFalse(Department.objects.filter(code="XX").exists())

    def test_academic_admin_edits_own_department_descriptive_fields_only(self):
        r = self.c_acad.patch(f"{DEPTS}{self.dept_a.pk}/", {"description": "Updated", "code": "HACK", "is_active": False, "admin": str(self.acad_a.pk)}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.dept_a.refresh_from_db()
        self.assertEqual(self.dept_a.description, "Updated")
        self.assertNotEqual(self.dept_a.code, "HACK")
        self.assertTrue(self.dept_a.is_active)
        self.assertIsNone(self.dept_a.admin)

    def test_academic_admin_cannot_edit_other_department(self):
        r = self.c_acad.patch(f"{DEPTS}{self.dept_b.pk}/", {"description": "Hijack"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.dept_b.refresh_from_db()
        self.assertEqual(self.dept_b.description, "")

    def test_admin_assignment_requires_matching_role(self):
        bad = self.c_admin.patch(f"{DEPTS}{self.dept_b.pk}/", {"admin": str(self.acad_a.pk)}, format="json")
        self.assertEqual(bad.status_code, 400)
        good = self.c_admin.patch(f"{DEPTS}{self.dept_a.pk}/", {"admin": str(self.acad_a.pk)}, format="json")
        self.assertEqual(good.status_code, 200)
        self.assertEqual(self.c_admin.post(DEPTS, {"name": "N", "code": "NN", "admin": str(self.acad_a.pk)}, format="json").status_code, 400)

    def test_lecturer_and_student_cannot_write(self):
        for c in (self.c_lec, self.c_stu):
            self.assertEqual(c.patch(f"{DEPTS}{self.dept_a.pk}/", {"name": "Z"}, format="json").status_code, 403)

    def test_search_and_counts(self):
        r = self.c_admin.get(DEPTS, {"search": "BUS"}).json()
        self.assertEqual(r["pagination"]["count"], 1)
        self.assertEqual((r["data"][0]["programme_count"], r["data"][0]["course_count"]), (1, 1))
        created = self.c_admin.post(DEPTS, {"name": "Law", "code": "LAW2"}, format="json").json()["data"]
        self.assertEqual((created["programme_count"], created["course_count"]), (0, 0))


class ProgrammeTests(Base):
    payload = lambda self, dept, code="NEW1": {"name": "New Programme", "code": code, "department": str(dept.pk), "duration_years": 4, "qualification_level": "BACHELOR"}  # noqa: E731

    def test_academic_admin_creates_in_own_department_only(self):
        self.assertEqual(self.c_acad.post(PROGS, self.payload(self.dept_a), format="json").status_code, 201)
        r = self.c_acad.post(PROGS, self.payload(self.dept_b, "NEW2"), format="json")
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Programme.objects.filter(code="NEW2").exists())

    def test_academic_admin_cannot_modify_or_move_programmes_across_departments(self):
        self.assertEqual(self.c_acad.patch(f"{PROGS}{self.prog_b.pk}/", {"name": "Hijack"}, format="json").status_code, 403)
        self.assertEqual(self.c_acad.patch(f"{PROGS}{self.prog_a.pk}/", {"department": str(self.dept_b.pk)}, format="json").status_code, 403)
        self.prog_a.refresh_from_db()
        self.assertEqual(self.prog_a.department_id, self.dept_a.pk)

    def test_validation(self):
        bad = self.payload(self.dept_a)
        self.assertEqual(self.c_admin.post(PROGS, {**bad, "duration_years": 12}, format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(PROGS, {**bad, "code": self.prog_a.code.lower()}, format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(PROGS, {**bad, "qualification_level": "WIZARD"}, format="json").status_code, 400)

    def test_filtering(self):
        r = self.c_stu.get(PROGS, {"department": str(self.dept_b.pk)}).json()
        self.assertEqual([p["code"] for p in r["data"]], ["BBA"])

    def test_student_and_lecturer_cannot_write(self):
        for c in (self.c_lec, self.c_stu, self.c_aud):
            self.assertIn(c.post(PROGS, self.payload(self.dept_a, "ZZ9"), format="json").status_code, (403,))


class AcademicCalendarTests(Base):
    def test_year_label_and_dates_validated(self):
        ok = {"label": "2030/2031", "start_date": "2030-08-01", "end_date": "2031-07-31"}
        self.assertEqual(self.c_admin.post(YEARS, ok, format="json").status_code, 201)
        self.assertEqual(self.c_admin.post(YEARS, {**ok, "label": "2030-2031"}, format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(YEARS, {**ok, "label": "2040/2043"}, format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(YEARS, {**ok, "label": "2050/2051", "end_date": "2030-01-01"}, format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(YEARS, {**ok, "label": "2060/2061"}, format="json").status_code, 400)  # overlaps 2030/2031

    def test_is_active_cannot_be_set_directly_and_activation_is_exclusive(self):
        y2 = AcademicYear.objects.create(label="2150/2151", start_date=date(2150, 8, 1), end_date=date(2151, 7, 1))
        self.c_admin.patch(f"{YEARS}{y2.pk}/", {"is_active": True}, format="json")
        y2.refresh_from_db()
        self.assertFalse(y2.is_active)
        self.assertEqual(self.c_admin.post(f"{YEARS}{self.year.pk}/activate/").status_code, 200)
        self.assertEqual(self.c_admin.post(f"{YEARS}{y2.pk}/activate/").status_code, 200)
        self.year.refresh_from_db()
        self.assertFalse(self.year.is_active)
        self.assertEqual(AcademicYear.objects.filter(is_active=True).count(), 1)
        self.assertTrue(self.audited("ACADEMIC_YEAR_ACTIVATED"))

    def test_semester_rules(self):
        base = {"academic_year": str(self.year.pk), "number": 2, "start_date": "2027-01-10", "end_date": "2027-05-30"}
        self.assertEqual(self.c_admin.post(SEMS, base, format="json").status_code, 201)
        self.assertEqual(self.c_admin.post(SEMS, base, format="json").status_code, 400)  # duplicate number
        self.assertEqual(self.c_admin.post(SEMS, {**base, "number": 3, "start_date": "2027-03-01", "end_date": "2027-06-30"}, format="json").status_code, 400)  # overlap
        self.assertEqual(self.c_admin.post(SEMS, {**base, "number": 3, "start_date": "2028-01-01", "end_date": "2028-05-01"}, format="json").status_code, 400)  # outside year
        self.assertEqual(self.c_admin.post(SEMS, {**base, "number": 9}, format="json").status_code, 400)

    def test_semester_activation_requires_active_year_and_is_exclusive(self):
        r = self.c_admin.post(f"{SEMS}{self.sem.pk}/activate/")
        self.assertEqual(r.status_code, 400)
        self.c_admin.post(f"{YEARS}{self.year.pk}/activate/")
        self.assertEqual(self.c_admin.post(f"{SEMS}{self.sem.pk}/activate/").status_code, 200)
        s2 = Semester.objects.create(academic_year=self.year, number=2, start_date=date(2027, 1, 10), end_date=date(2027, 5, 30))
        self.assertEqual(self.c_admin.post(f"{SEMS}{s2.pk}/activate/").status_code, 200)
        self.sem.refresh_from_db()
        self.assertFalse(self.sem.is_active)

    def test_only_super_admin_writes_but_everyone_reads(self):
        payload = {"label": "2070/2071", "start_date": "2070-08-01", "end_date": "2071-07-31"}
        for c in (self.c_acad, self.c_lec, self.c_stu, self.c_aud):
            self.assertEqual(c.post(YEARS, payload, format="json").status_code, 403)
            self.assertEqual(c.post(f"{YEARS}{self.year.pk}/activate/").status_code, 403)
        for c in (self.c_acad, self.c_lec, self.c_stu):
            self.assertEqual(c.get(YEARS).status_code, 200)
            self.assertEqual(c.get(SEMS).status_code, 200)


class CourseTests(Base):
    def payload(self, dept, prog, **kw):
        return {"code": "csc999", "title": "New Course", "department": str(dept.pk), "programme": str(prog.pk),
                "year_of_study": 1, "semester": str(self.sem.pk), "credit_units": 3, **kw}

    def test_create_normalises_code_and_audits(self):
        r = self.c_admin.post(COURSES, self.payload(self.dept_a, self.prog_a), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["data"]["code"], "CSC999")
        self.assertTrue(self.audited("COURSE_CREATED"))

    def test_validation_rules(self):
        p = self.payload(self.dept_a, self.prog_a)
        self.assertEqual(self.c_admin.post(COURSES, self.payload(self.dept_a, self.prog_b), format="json").status_code, 400)  # programme/department mismatch
        self.assertEqual(self.c_admin.post(COURSES, {**p, "year_of_study": 9}, format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(COURSES, {**p, "credit_units": 99}, format="json").status_code, 400)
        self.assertEqual(self.c_admin.post(COURSES, {**p, "code": self.course_a.code.lower()}, format="json").status_code, 400)  # duplicate in semester

    def test_academic_admin_scope_on_create_list_and_object_access(self):
        self.assertEqual(self.c_acad.post(COURSES, self.payload(self.dept_a, self.prog_a), format="json").status_code, 201)
        self.assertEqual(self.c_acad.post(COURSES, self.payload(self.dept_b, self.prog_b, code="BUS999"), format="json").status_code, 403)
        codes = {c["code"] for c in self.c_acad.get(COURSES).json()["data"]}
        self.assertIn(self.course_a.code, codes)
        self.assertNotIn("BUS101", codes)
        self.assertEqual(self.c_acad.get(f"{COURSES}{self.course_b.pk}/").status_code, 404)  # no existence leak
        self.assertEqual(self.c_acad.patch(f"{COURSES}{self.course_b.pk}/", {"title": "X"}, format="json").status_code, 404)

    def test_lecturer_sees_only_assigned_courses_and_cannot_write(self):
        self.assertEqual(self.c_lec.get(COURSES).json()["pagination"]["count"], 0)
        CourseAssignment.objects.create(course=self.course_a, lecturer=self.lecturer)
        data = self.c_lec.get(COURSES).json()["data"]
        self.assertEqual([c["code"] for c in data], [self.course_a.code])
        self.assertEqual(data[0]["assigned_lecturers"][0]["name"], self.lecturer.user.full_name)
        self.assertEqual(self.c_lec.get(f"{COURSES}{self.course_b.pk}/").status_code, 404)
        self.assertEqual(self.c_lec.patch(f"{COURSES}{self.course_a.pk}/", {"title": "X"}, format="json").status_code, 403)

    def test_student_sees_only_actively_enrolled_courses(self):
        self.assertEqual(self.c_stu.get(COURSES).json()["pagination"]["count"], 0)
        enr = CourseEnrolment.objects.create(student=self.student, course=self.course_a)
        self.assertEqual(self.c_stu.get(COURSES).json()["pagination"]["count"], 1)
        CourseEnrolment.objects.filter(pk=enr.pk).update(status="DROPPED")
        self.assertEqual(self.c_stu.get(COURSES).json()["pagination"]["count"], 0)
        self.assertEqual(self.c_stu.post(COURSES, self.payload(self.dept_a, self.prog_a), format="json").status_code, 403)

    def test_auditor_has_no_course_access(self):
        self.assertEqual(self.c_aud.get(COURSES).status_code, 403)

    def test_filters_and_search(self):
        r = self.c_admin.get(COURSES, {"department": str(self.dept_b.pk)}).json()
        self.assertEqual([c["code"] for c in r["data"]], ["BUS101"])
        self.assertEqual(self.c_admin.get(COURSES, {"search": "Intro Business"}).json()["pagination"]["count"], 1)

    def test_structure_frozen_once_course_in_use(self):
        make_session(self.course_a, self.lecturer, self.lecturer.user)
        other_sem = Semester.objects.create(academic_year=self.year, number=2, start_date=date(2027, 1, 10), end_date=date(2027, 5, 30))
        r = self.c_admin.patch(f"{COURSES}{self.course_a.pk}/", {"semester": str(other_sem.pk)}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.c_admin.patch(f"{COURSES}{self.course_a.pk}/", {"title": "Renamed"}, format="json").status_code, 200)

    def test_no_hard_delete(self):
        self.assertEqual(self.c_admin.delete(f"{COURSES}{self.course_a.pk}/").status_code, 405)


class AssignmentTests(Base):
    def test_assign_validate_and_audit(self):
        p = {"course": str(self.course_a.pk), "lecturer": str(self.lecturer.pk)}
        self.assertEqual(self.c_acad.post(ASSIGN, p, format="json").status_code, 201)
        self.assertEqual(self.c_acad.post(ASSIGN, p, format="json").status_code, 400)  # duplicate active
        lec2 = make_lecturer(self.dept_a)
        self.assertEqual(self.c_acad.post(ASSIGN, {**p, "lecturer": str(lec2.pk)}, format="json").status_code, 400)  # second primary
        self.assertEqual(self.c_acad.post(ASSIGN, {**p, "lecturer": str(lec2.pk), "is_primary": False}, format="json").status_code, 201)
        self.assertTrue(self.audited("COURSE_ASSIGNMENT_CREATED"))

    def test_academic_admin_cannot_assign_outside_scope(self):
        r = self.c_acad.post(ASSIGN, {"course": str(self.course_b.pk), "lecturer": str(self.lecturer.pk)}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertFalse(CourseAssignment.objects.exists())

    def test_inactive_lecturer_rejected(self):
        self.lecturer.user.is_active = False
        self.lecturer.user.save()
        self.assertEqual(self.c_admin.post(ASSIGN, {"course": str(self.course_a.pk), "lecturer": str(self.lecturer.pk)}, format="json").status_code, 400)

    def test_end_assignment_then_reassign(self):
        a = CourseAssignment.objects.create(course=self.course_a, lecturer=self.lecturer)
        self.assertEqual(self.c_acad.post(f"{ASSIGN}{a.pk}/end/").status_code, 200)
        self.assertEqual(self.c_acad.post(f"{ASSIGN}{a.pk}/end/").status_code, 400)
        self.assertEqual(self.c_acad.post(ASSIGN, {"course": str(self.course_a.pk), "lecturer": str(self.lecturer.pk)}, format="json").status_code, 201)
        self.assertTrue(self.audited("COURSE_ASSIGNMENT_ENDED"))

    def test_academic_admin_cannot_end_other_department_assignment(self):
        a = CourseAssignment.objects.create(course=self.course_b, lecturer=self.lecturer)
        self.assertEqual(self.c_acad.post(f"{ASSIGN}{a.pk}/end/").status_code, 404)
        a.refresh_from_db()
        self.assertIsNone(a.ended_at)

    def test_lecturer_sees_only_own_assignments_and_cannot_write(self):
        mine = CourseAssignment.objects.create(course=self.course_a, lecturer=self.lecturer)
        other = make_lecturer(self.dept_a)
        CourseAssignment.objects.create(course=self.course_b, lecturer=other)
        ids = [a["id"] for a in self.c_lec.get(ASSIGN).json()["data"]]
        self.assertEqual(ids, [str(mine.pk)])
        self.assertEqual(self.c_lec.post(ASSIGN, {"course": str(self.course_a.pk), "lecturer": str(other.pk)}, format="json").status_code, 403)
        self.assertEqual(self.c_lec.post(f"{ASSIGN}{mine.pk}/end/").status_code, 403)

    def test_student_and_auditor_forbidden(self):
        for c in (self.c_stu, self.c_aud):
            self.assertEqual(c.get(ASSIGN).status_code, 403)
