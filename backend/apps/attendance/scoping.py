"""Who may see or manage which attendance records. Used by every endpoint that touches records."""
from django.db.models import Q

from apps.accounts.models import RoleCode
from apps.accounts.permissions import department_scope, role_codes
from apps.courses.models import CourseAssignment


def assigned_course_ids(user):
    return CourseAssignment.objects.filter(lecturer__user=user, ended_at__isnull=True).values("course_id")


def scope_records(qs, user, prefix=""):
    """Restrict a queryset of records (prefix='' ) or record-related rows (prefix='record__') to what the user may read."""
    codes = role_codes(user)
    if RoleCode.SUPER_ADMIN in codes:
        return qs
    q = Q(pk__in=[])
    if RoleCode.ACADEMIC_ADMIN in codes:
        q |= Q(**{f"{prefix}course__department_id__in": department_scope(user)})
    if RoleCode.LECTURER in codes:
        q |= Q(**{f"{prefix}course_id__in": assigned_course_ids(user)})
    if RoleCode.STUDENT in codes:
        q |= Q(**{f"{prefix}student__user": user})
    return qs.filter(q)


def can_manage_course(user, course):
    """May the user change attendance for this course? Super admin; academic admin in scope; actively assigned lecturer."""
    codes = role_codes(user)
    if RoleCode.SUPER_ADMIN in codes:
        return True
    if RoleCode.ACADEMIC_ADMIN in codes and course.department_id in (department_scope(user) or set()):
        return True
    if RoleCode.LECTURER in codes:
        return CourseAssignment.objects.filter(course=course, lecturer__user=user, ended_at__isnull=True).exists()
    return False
