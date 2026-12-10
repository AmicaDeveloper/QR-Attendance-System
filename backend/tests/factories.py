"""Synthetic test data helpers (no real student data)."""
import itertools
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.academics.models import AcademicYear, Semester
from apps.courses.models import Course
from apps.departments.models import Department
from apps.lecturers.models import LecturerProfile
from apps.programmes.models import Programme
from apps.qr_sessions.models import AttendanceSession
from apps.students.models import StudentProfile

_n = itertools.count(1)
User = get_user_model()


def make_user(prefix="user"):
    i = next(_n)
    return User.objects.create_user(email=f"{prefix}{i}@example.test", password="Synthetic-Pass-123", full_name=f"{prefix.title()} {i}")


def make_structure():
    dept = Department.objects.create(name="Computing", code=f"CS{next(_n)}")
    prog = Programme.objects.create(name="BSc Computer Science", code=f"BSCS{next(_n)}", department=dept)
    year = AcademicYear.objects.create(label=f"{2100 + next(_n)}/{2101 + next(_n)}", start_date=date(2026, 8, 1), end_date=date(2027, 7, 31))
    sem = Semester.objects.create(academic_year=year, number=1, start_date=date(2026, 8, 1), end_date=date(2026, 12, 15))
    course = Course.objects.create(code=f"CSC{next(_n)}", title="Intro", department=dept, programme=prog, semester=sem)
    return dept, prog, year, sem, course


def make_student(dept, prog):
    return StudentProfile.objects.create(user=make_user("stu"), registration_number=f"REG{next(_n)}", programme=prog, department=dept)


def make_lecturer(dept):
    return LecturerProfile.objects.create(user=make_user("lec"), staff_id=f"STF{next(_n)}", department=dept)


def make_session(course, lecturer, creator):
    now = timezone.now()
    return AttendanceSession.objects.create(
        course=course, lecturer=lecturer, scheduled_start=now, scheduled_end=now + timedelta(hours=2), created_by=creator
    )


PASSWORD = "Synthetic-Pass-123"


def give_role(user, code, department=None):
    from apps.accounts.models import Role, UserRole

    UserRole.objects.create(user=user, role=Role.objects.get(code=code), department=department)
    user.__dict__.pop("_role_codes", None)
    return user


def user_with_role(code, department=None, prefix=None):
    return give_role(make_user(prefix or code.lower()), code, department)


def client_for(user):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import AccessToken

    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
    return c
