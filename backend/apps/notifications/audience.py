"""Who receives an announcement."""
from django.db.models import Q

from apps.accounts.models import RoleCode, User
from apps.courses.models import CourseAssignment
from apps.enrolments.models import CourseEnrolment


def resolve_audience(*, role="", department=None, course=None):
    """Active user ids for an announcement. Course > department > everyone; `role` narrows the result."""
    users = User.objects.filter(is_active=True)
    if course is not None:
        students = CourseEnrolment.objects.filter(course=course, status="ACTIVE").values("student__user_id")
        lecturers = CourseAssignment.objects.filter(course=course, ended_at__isnull=True).values("lecturer__user_id")
        users = users.filter(Q(pk__in=students) | Q(pk__in=lecturers))
    elif department is not None:
        users = users.filter(Q(student_profile__department=department) | Q(lecturer_profile__department=department)
                             | Q(user_roles__role__code=RoleCode.ACADEMIC_ADMIN, user_roles__department=department))
    if role:
        users = users.filter(user_roles__role__code=role)
    return set(users.values_list("pk", flat=True).distinct())
