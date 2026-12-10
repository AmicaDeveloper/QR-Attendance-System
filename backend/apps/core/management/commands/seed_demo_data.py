"""Create SYNTHETIC demo data for local development and manual testing. Refuses to run unless DEBUG is on (or --force).
Never use real student data here."""
import random
from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.academics.models import AcademicYear, Semester
from apps.accounts.models import Role, RoleCode, User, UserRole
from apps.attendance.models import AttendanceRecord
from apps.courses.models import Course, CourseAssignment
from apps.departments.models import Department
from apps.enrolments.models import CourseEnrolment
from apps.lecturers.models import LecturerProfile
from apps.programmes.models import Programme
from apps.qr_sessions.models import AttendanceSession
from apps.students.models import StudentProfile


class Command(BaseCommand):
    help = "Create synthetic demo users, courses, sessions and attendance (development only)."

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True, help="Password given to every demo account.")
        parser.add_argument("--force", action="store_true")

    @transaction.atomic
    def handle(self, *args, password, force, **options):
        if not (settings.DEBUG or force):
            raise CommandError("Refusing to seed demo data outside DEBUG. Use --force only on a disposable database.")
        if User.objects.filter(email="admin@demo.test").exists():
            self.stdout.write("Demo data already exists.")
            return
        rng = random.Random(7)
        today = timezone.localdate()

        def user(email, name, role, dept=None):
            u = User.objects.create_user(email=email, password=password, full_name=name)
            UserRole.objects.create(user=u, role=Role.objects.get(code=role), department=dept)
            return u

        dept = Department.objects.create(name="Computing and Informatics", code="CIT")
        dept2 = Department.objects.create(name="Business Administration", code="BUS")
        prog = Programme.objects.create(name="BSc Computer Science", code="BSCS", department=dept, duration_years=3)
        year = AcademicYear.objects.create(label=f"{today.year}/{today.year + 1}", start_date=today - timedelta(days=90), end_date=today + timedelta(days=270), is_active=True)
        sem = Semester.objects.create(academic_year=year, number=1, start_date=today - timedelta(days=60), end_date=today + timedelta(days=60), is_active=True)

        admin = User.objects.create_superuser(email="admin@demo.test", password=password, full_name="Demo Administrator")
        UserRole.objects.create(user=admin, role=Role.objects.get(code=RoleCode.SUPER_ADMIN))
        user("academic@demo.test", "Demo Academic Admin", RoleCode.ACADEMIC_ADMIN, dept)
        user("auditor@demo.test", "Demo Audit Reviewer", RoleCode.AUDIT_REVIEWER)
        lec_user = user("lecturer@demo.test", "Demo Lecturer", RoleCode.LECTURER)
        lec = LecturerProfile.objects.create(user=lec_user, staff_id="STF-001", department=dept)

        courses = [Course.objects.create(code=c, title=t, department=dept, programme=prog, year_of_study=1, semester=sem, credit_units=3)
                   for c, t in (("CSC101", "Introduction to Computing"), ("CSC102", "Programming Fundamentals"))]
        for c in courses:
            CourseAssignment.objects.create(course=c, lecturer=lec)

        students = []
        for i in range(1, 7):
            u = user(f"student{i}@demo.test", f"Demo Student {i}", RoleCode.STUDENT)
            s = StudentProfile.objects.create(user=u, registration_number=f"DEMO/{i:03d}", programme=prog, department=dept, year_of_study=1)
            students.append(s)
            for c in courses:
                CourseEnrolment.objects.create(student=s, course=c)

        for c in courses:
            for d in range(1, 7):
                start = timezone.now() - timedelta(days=d * 3, hours=3)
                sess = AttendanceSession.objects.create(course=c, lecturer=lec, created_by=lec_user, title=f"Lecture {7 - d}", status="CLOSED", scheduled_start=start,
                                                        scheduled_end=start + timedelta(hours=1), opened_at=start, closed_at=start + timedelta(hours=1))
                for s in students:
                    roll = rng.random()
                    status = "PRESENT" if roll < 0.7 else "LATE" if roll < 0.8 else "ABSENT"
                    AttendanceRecord.objects.create(session=sess, student=s, course=c, status=status, method="SYSTEM" if status == "ABSENT" else "QR",
                                                    validation_outcome="SYSTEM" if status == "ABSENT" else "ACCEPTED", recorded_at=start + timedelta(minutes=rng.randint(1, 20)))
        self.stdout.write(self.style.SUCCESS("Demo data created: admin@demo.test, academic@demo.test, lecturer@demo.test, auditor@demo.test, student1..6@demo.test"))
