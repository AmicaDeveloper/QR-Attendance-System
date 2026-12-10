"""Server-side RBAC. Frontend role checks are cosmetic; every protected view uses these."""
from rest_framework.permissions import BasePermission

from .models import RoleCode


def role_codes(user):
    """Set of role codes held by the user (cached on the user instance for the request)."""
    if not user or not user.is_authenticated:
        return set()
    cached = getattr(user, "_role_codes", None)
    if cached is None:
        cached = set(user.user_roles.values_list("role__code", flat=True))
        if user.is_superuser:
            cached.add(RoleCode.SUPER_ADMIN)
        user._role_codes = cached
    return cached


def make_role_permission(*codes, name=None):
    allowed = frozenset(codes)

    class _RolePermission(BasePermission):
        message = "You do not have permission to perform this action."

        def has_permission(self, request, view):
            return bool(role_codes(request.user) & allowed)

    _RolePermission.__name__ = name or "Has" + "Or".join(c.title().replace("_", "") for c in codes)
    return _RolePermission


IsSuperAdmin = make_role_permission(RoleCode.SUPER_ADMIN, name="IsSuperAdmin")
IsAcademicAdmin = make_role_permission(RoleCode.ACADEMIC_ADMIN, name="IsAcademicAdmin")
IsLecturer = make_role_permission(RoleCode.LECTURER, name="IsLecturer")
IsStudent = make_role_permission(RoleCode.STUDENT, name="IsStudent")
IsAuditReviewer = make_role_permission(RoleCode.AUDIT_REVIEWER, name="IsAuditReviewer")
IsAdminStaff = make_role_permission(RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN, name="IsAdminStaff")


def department_scope(user):
    """None = unrestricted (super admin). Otherwise the set of department ids the user may manage."""
    codes = role_codes(user)
    if RoleCode.SUPER_ADMIN in codes:
        return None
    if RoleCode.ACADEMIC_ADMIN in codes:
        ids = set(
            user.user_roles.filter(role__code=RoleCode.ACADEMIC_ADMIN, department__isnull=False).values_list("department_id", flat=True)
        )
        ids |= set(user.administered_departments.values_list("id", flat=True))
        return ids
    return set()


def ensure_department_in_scope(user, department_id):
    """Raise 403 if the user may not manage the given department (super admins are unrestricted)."""
    from rest_framework.exceptions import PermissionDenied

    scope = department_scope(user)
    if scope is not None and department_id not in scope:
        raise PermissionDenied("This department is outside your authorised scope.")
