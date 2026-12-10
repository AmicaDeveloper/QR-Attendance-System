from datetime import timedelta
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, RoleCode, User
from apps.academics.models import Semester
from apps.courses.models import CourseAssignment
from apps.enrolments.models import CourseEnrolment
from apps.lecturers.models import LecturerProfile
from apps.qr_sessions.models import AttendanceSession, CheckInAttempt, QRToken
from apps.qr_sessions import tokens
from apps.students.models import StudentProfile

from .factories import PASSWORD, client_for, give_role, make_lecturer, make_structure, make_student, user_with_role

LOGIN = "/api/v1/auth/login/"
CHECKIN = "/api/v1/attendance/check-in/"
STUDENTS = "/api/v1/students/"


class KULoginAndDeviceTests(TestCase):
    def setUp(self):
        cache.clear()
        for code, _ in RoleCode.choices:
            Role.objects.get_or_create(code=code)
        self.dept, self.prog, self.year, self.sem, self.course = make_structure()
        today = timezone.localdate()
        Semester.objects.filter(pk=self.sem.pk).update(start_date=today - timedelta(days=30), end_date=today + timedelta(days=60))

        # Admin user
        self.admin = user_with_role(RoleCode.SUPER_ADMIN)
        self.admin.email = "admin@ku.ac.ug"
        self.admin.set_password(PASSWORD)
        self.admin.save()

        # Lecturer user with Staff ID
        lec_user = User.objects.create_user(
            email="lec.mukasa@ku.ac.ug",
            password=PASSWORD,
            full_name="Dr. Mukasa John",
        )
        self.lecturer = LecturerProfile.objects.create(
            user=lec_user,
            department=self.dept,
            staff_id="STAFF/KU/2026/01",
        )
        give_role(lec_user, RoleCode.LECTURER)
        CourseAssignment.objects.create(course=self.course, lecturer=self.lecturer)

        # Student 1 with Reg No and Student No
        stu1_user = User.objects.create_user(
            email="student1@student.ku.ac.ug",
            password=PASSWORD,
            full_name="Kato Paul",
        )
        self.student1 = StudentProfile.objects.create(
            user=stu1_user,
            department=self.dept,
            programme=self.prog,
            registration_number="KU0049922023",
            student_no="BCSIT/04/028D/AUG/2026",
            year_of_study=2,
        )
        give_role(stu1_user, RoleCode.STUDENT)
        CourseEnrolment.objects.create(student=self.student1, course=self.course)

        # Student 2
        stu2_user = User.objects.create_user(
            email="student2@student.ku.ac.ug",
            password=PASSWORD,
            full_name="Babirye Grace",
        )
        self.student2 = StudentProfile.objects.create(
            user=stu2_user,
            department=self.dept,
            programme=self.prog,
            registration_number="KU0049922025",
            student_no="BCSIT/04/029D/AUG/2026",
            year_of_study=1,
        )
        give_role(stu2_user, RoleCode.STUDENT)
        CourseEnrolment.objects.create(student=self.student2, course=self.course)

        self.client = APIClient()
        self.c_admin = client_for(self.admin)
        self.c_lec = client_for(lec_user)
        self.c_stu1 = client_for(stu1_user)
        self.c_stu2 = client_for(stu2_user)

    def test_student_can_login_with_registration_number_case_insensitively(self):
        # Upper case with student123
        r1 = self.client.post(LOGIN, {"email": "KU0049922023", "password": "student123"}, format="json")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["data"]["user"]["email"], "student1@student.ku.ac.ug")

        # Lower case with student123
        r2 = self.client.post(LOGIN, {"email": "ku0049922023", "password": "student123"}, format="json")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["data"]["user"]["email"], "student1@student.ku.ac.ug")

    def test_lecturer_can_login_with_staff_id_case_insensitively(self):
        # Upper case with staff123
        r1 = self.client.post(LOGIN, {"email": "STAFF/KU/2026/01", "password": "staff123"}, format="json")
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["data"]["user"]["email"], "lec.mukasa@ku.ac.ug")

        # Lower case with staff123
        r2 = self.client.post(LOGIN, {"email": "staff/ku/2026/01", "password": "staff123"}, format="json")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["data"]["user"]["email"], "lec.mukasa@ku.ac.ug")

    def test_admin_can_login_with_email_and_admin_alias(self):
        # Full institutional email
        r1 = self.client.post(LOGIN, {"email": "admin@ku.ac.ug", "password": "AdminPass12345!"}, format="json")
        self.assertEqual(r1.status_code, 200)

        # Alias 'admin'
        r2 = self.client.post(LOGIN, {"email": "admin", "password": "AdminPass12345!"}, format="json")
        self.assertEqual(r2.status_code, 200)

    def test_lecturer_multiple_courses_across_multiple_years(self):
        from apps.courses.models import Course
        # Course 1: Year 1 (YR1)
        c_yr1 = Course.objects.create(code="CSC1101", title="Prog I", department=self.dept, programme=self.prog, semester=self.sem, year_of_study=1)
        # Course 2: Year 2 (YR2)
        c_yr2 = Course.objects.create(code="CSC2101", title="Data Structures", department=self.dept, programme=self.prog, semester=self.sem, year_of_study=2)
        # Course 3: Year 3 (YR3)
        c_yr3 = Course.objects.create(code="CSC3101", title="Software Eng", department=self.dept, programme=self.prog, semester=self.sem, year_of_study=3)
        # Course 4: Year 4 (YR4)
        c_yr4 = Course.objects.create(code="CSC4101", title="Cloud Computing", department=self.dept, programme=self.prog, semester=self.sem, year_of_study=4)

        # Assign lecturer to all 4 courses across YR1 to YR4
        CourseAssignment.objects.create(course=c_yr1, lecturer=self.lecturer)
        CourseAssignment.objects.create(course=c_yr2, lecturer=self.lecturer)
        CourseAssignment.objects.create(course=c_yr3, lecturer=self.lecturer)
        CourseAssignment.objects.create(course=c_yr4, lecturer=self.lecturer)

        # Lecturer can see all assigned courses
        r_courses = self.c_lec.get("/api/v1/courses/")
        self.assertEqual(r_courses.status_code, 200)
        codes = [c["code"] for c in r_courses.json()["data"]]
        self.assertIn("CSC1101", codes)
        self.assertIn("CSC2101", codes)
        self.assertIn("CSC3101", codes)
        self.assertIn("CSC4101", codes)

        # Lecturer can schedule classes for different years
        now = timezone.now()
        r_s1 = self.c_lec.post("/api/v1/attendance/sessions/", {
            "course": str(c_yr1.pk),
            "title": "Year 1 Class",
            "scheduled_start": (now + timedelta(hours=1)).isoformat(),
            "scheduled_end": (now + timedelta(hours=2)).isoformat(),
        }, format="json")
        self.assertEqual(r_s1.status_code, 201)
        self.assertEqual(r_s1.json()["data"]["year_of_study"], 1)

        r_s2 = self.c_lec.post("/api/v1/attendance/sessions/", {
            "course": str(c_yr2.pk),
            "title": "Year 2 Class",
            "scheduled_start": (now + timedelta(hours=3)).isoformat(),
            "scheduled_end": (now + timedelta(hours=4)).isoformat(),
        }, format="json")
        self.assertEqual(r_s2.status_code, 201)
        self.assertEqual(r_s2.json()["data"]["year_of_study"], 2)

        # Filter sessions by year_of_study
        r_filter_yr1 = self.c_lec.get("/api/v1/attendance/sessions/?year_of_study=1")
        self.assertEqual(r_filter_yr1.status_code, 200)
        sessions_yr1 = r_filter_yr1.json()["data"]
        self.assertTrue(all(s["year_of_study"] == 1 for s in sessions_yr1))

    def test_invalid_credentials_rejected(self):
        r = self.client.post(LOGIN, {"email": "KU9999999999", "password": "WrongPassword!"}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_student_no_validation_min_length(self):
        # student_no under 22 characters must be rejected
        payload = {
            "registration_number": "KU0055552026",
            "student_no": "SHORT/01/2026",  # Only 13 characters (< 22)
            "full_name": "Test Student",
            "programme": str(self.prog.pk),
            "year_of_study": 1,
        }
        r = self.c_admin.post(STUDENTS, payload, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("student_no", str(r.json()))

    def test_student_auto_generates_email_when_blank(self):
        payload = {
            "registration_number": "KU0088882026",
            "student_no": "BCSIT/04/099D/AUG/2026",  # 22 chars
            "full_name": "Auto Email Student",
            "programme": str(self.prog.pk),
            "year_of_study": 1,
        }
        r = self.c_admin.post(STUDENTS, payload, format="json")
        self.assertEqual(r.status_code, 201)
        data = r.json()["data"]
        self.assertEqual(data["email"], "ku0088882026@student.ku.ac.ug")

    def _open_session_and_get_token(self):
        now = timezone.now()
        session = AttendanceSession.objects.create(
            course=self.course,
            lecturer=self.lecturer,
            created_by=self.lecturer.user,
            scheduled_start=now - timedelta(minutes=5),
            scheduled_end=now + timedelta(minutes=55),
            opened_at=now - timedelta(minutes=2),
            status=AttendanceSession.Status.OPEN,
        )
        r = self.c_lec.post(f"/api/v1/attendance/sessions/{session.pk}/qr/")
        return session, r.json()["data"]["payload"]

    def test_device_binding_flow_and_anti_proxy_restriction(self):
        session, raw_token = self._open_session_and_get_token()

        phone_a = "device-uuid-phone-a-1111"
        phone_b = "device-uuid-phone-b-2222"

        # 1. Student 1 checks in on phone_a: SUCCESS & device is bound
        r1 = self.c_stu1.post(CHECKIN, {
            "token": raw_token,
            "device_id": phone_a,
            "device_info": "Samsung Galaxy A54",
        }, format="json")
        self.assertEqual(r1.status_code, 201)
        self.student1.refresh_from_db()
        self.assertEqual(self.student1.device_id, phone_a)
        self.assertEqual(self.student1.device_info, "Samsung Galaxy A54")
        self.assertIsNotNone(self.student1.device_registered_at)

        # 2. Student 1 attempts to check in again on phone_b (different phone)
        # Even with another token, same student cannot use a different phone
        raw_token2 = self.c_lec.post(f"/api/v1/attendance/sessions/{session.pk}/qr/").json()["data"]["payload"]
        r2 = self.c_stu1.post(CHECKIN, {
            "token": raw_token2,
            "device_id": phone_b,
            "device_info": "Infinix Note 30",
        }, format="json")
        self.assertEqual(r2.status_code, 403)
        self.assertEqual(r2.json()["error"]["code"], "device_mismatch")

        # 3. Student 2 (coursemate) attempts to use phone_a (Student 1's phone) to scan: REJECTED!
        # Anti-proxy: friends cannot log in and scan using the same phone
        raw_token3 = self.c_lec.post(f"/api/v1/attendance/sessions/{session.pk}/qr/").json()["data"]["payload"]
        r3 = self.c_stu2.post(CHECKIN, {
            "token": raw_token3,
            "device_id": phone_a,
            "device_info": "Samsung Galaxy A54",
        }, format="json")
        self.assertEqual(r3.status_code, 403)
        self.assertEqual(r3.json()["error"]["code"], "device_in_use")

        # 4. Student 2 uses their own phone_b: SUCCESS
        raw_token4 = self.c_lec.post(f"/api/v1/attendance/sessions/{session.pk}/qr/").json()["data"]["payload"]
        r4 = self.c_stu2.post(CHECKIN, {
            "token": raw_token4,
            "device_id": phone_b,
            "device_info": "Infinix Note 30",
        }, format="json")
        self.assertEqual(r4.status_code, 201)
        self.student2.refresh_from_db()
        self.assertEqual(self.student2.device_id, phone_b)

        # 5. Admin resets Student 1's device binding
        reset_url = f"{STUDENTS}{self.student1.pk}/reset-device/"
        r_reset = self.c_admin.post(reset_url)
        self.assertEqual(r_reset.status_code, 200)
        self.student1.refresh_from_db()
        self.assertIsNone(self.student1.device_id)

        # Close session 1 before opening session 2
        session.status = AttendanceSession.Status.CLOSED
        session.save()

        # 6. Now Student 1 can bind a new phone (phone_c)
        phone_c = "device-uuid-phone-c-3333"
        # Create a new session for clean check-in
        now = timezone.now()
        session2 = AttendanceSession.objects.create(
            course=self.course,
            lecturer=self.lecturer,
            created_by=self.lecturer.user,
            scheduled_start=now - timedelta(minutes=1),
            scheduled_end=now + timedelta(minutes=59),
            opened_at=now,
            status=AttendanceSession.Status.OPEN,
        )
        raw_token5 = self.c_lec.post(f"/api/v1/attendance/sessions/{session2.pk}/qr/").json()["data"]["payload"]
        r5 = self.c_stu1.post(CHECKIN, {
            "token": raw_token5,
            "device_id": phone_c,
            "device_info": "Tecno Camon 20",
        }, format="json")
        self.assertEqual(r5.status_code, 201)
        self.student1.refresh_from_db()
        self.assertEqual(self.student1.device_id, phone_c)
