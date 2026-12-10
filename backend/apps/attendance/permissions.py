from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import RoleCode
from apps.accounts.permissions import department_scope, role_codes

from .services import can_operate

READ_ROLES = {RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN, RoleCode.LECTURER, RoleCode.STUDENT}
WRITE_ROLES = {RoleCode.SUPER_ADMIN, RoleCode.ACADEMIC_ADMIN, RoleCode.LECTURER}
OPERATOR_ACTIONS = {"open", "close", "qr"}


class SessionPermission(BasePermission):
    """Reads: any data role (rows filtered in the queryset). Open/close/QR: super admin or assigned lecturer only.
    Create/edit/cancel: those plus academic admins within their departments."""

    def has_permission(self, request, view):
        # Students may read session metadata, but never the live roster (names and registration numbers of classmates).
        roles = READ_ROLES if request.method in SAFE_METHODS and getattr(view, "action", None) != "live" else WRITE_ROLES
        return bool(role_codes(request.user) & roles)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if view.action in OPERATOR_ACTIONS:
            return can_operate(request.user, obj)
        scope = department_scope(request.user)
        if scope is None or obj.course.department_id in scope:
            return True
        return can_operate(request.user, obj)
