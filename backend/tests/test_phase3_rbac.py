from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import RoleCode, User, UserRole
from apps.accounts.permissions import department_scope, role_codes
from apps.audit_logs.models import AuditEvent

from .factories import PASSWORD, give_role, make_structure, make_user, user_with_role

USERS = "/api/v1/users/"


def client_for(user):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
    return c


class RbacBase(TestCase):
    def setUp(self):
        cache.clear()
        self.dept, *_ = make_structure()
        self.admin = user_with_role(RoleCode.SUPER_ADMIN)
        self.academic = user_with_role(RoleCode.ACADEMIC_ADMIN, department=self.dept)
        self.lecturer = user_with_role(RoleCode.LECTURER)
        self.student = user_with_role(RoleCode.STUDENT)
        self.auditor = user_with_role(RoleCode.AUDIT_REVIEWER)
        self.target = make_user("target")
        self.admin_client = client_for(self.admin)


class UserEndpointAccessTests(RbacBase):
    def test_anonymous_gets_401(self):
        self.assertEqual(APIClient().get(USERS).status_code, 401)

    def test_non_super_admin_roles_are_forbidden_everywhere(self):
        for u in (self.academic, self.lecturer, self.student, self.auditor):
            c = client_for(u)
            with self.subTest(role=sorted(role_codes(u))):
                self.assertEqual(c.get(USERS).status_code, 403)
                self.assertEqual(c.get(f"{USERS}{self.target.pk}/").status_code, 403)  # IDOR on another account
                self.assertEqual(c.post(USERS, {"email": "x@example.test", "full_name": "X"}, format="json").status_code, 403)
                self.assertEqual(c.patch(f"{USERS}{self.target.pk}/", {"full_name": "Hacked"}, format="json").status_code, 403)
                self.assertEqual(c.post(f"{USERS}{self.target.pk}/deactivate/").status_code, 403)
                self.assertEqual(c.post(f"{USERS}{self.target.pk}/roles/", {"role": "SUPER_ADMIN"}, format="json").status_code, 403)
        self.target.refresh_from_db()
        self.assertNotEqual(self.target.full_name, "Hacked")
        self.assertTrue(self.target.is_active)
        self.assertFalse(self.target.user_roles.exists())

    def test_forbidden_error_uses_standard_envelope(self):
        j = client_for(self.student).get(USERS).json()
        self.assertFalse(j["success"])
        self.assertEqual(j["error"]["code"], "permission_denied")

    def test_lecturer_cannot_self_escalate(self):
        c = client_for(self.lecturer)
        r = c.post(f"{USERS}{self.lecturer.pk}/roles/", {"role": "SUPER_ADMIN"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(role_codes(User.objects.get(pk=self.lecturer.pk)), {"LECTURER"})

    def test_role_removed_takes_effect_on_next_request(self):
        c = client_for(self.academic)
        UserRole.objects.filter(user=self.admin).delete()  # unrelated; ensure admin still isolated
        UserRole.objects.filter(user=self.academic).delete()
        self.assertEqual(c.get(USERS).status_code, 403)


class UserManagementTests(RbacBase):
    def test_list_is_paginated_filterable_and_searchable(self):
        r = self.admin_client.get(USERS, {"role": "STUDENT"})
        self.assertEqual(r.status_code, 200)
        j = r.json()
        self.assertEqual(j["pagination"]["count"], 1)
        self.assertEqual(j["data"][0]["email"], self.student.email)
        r = self.admin_client.get(USERS, {"search": self.target.email})
        self.assertEqual(r.json()["pagination"]["count"], 1)

    def test_create_user_has_unusable_password_and_sends_setup_email(self):
        r = self.admin_client.post(USERS, {"email": "New.Person@Example.test", "full_name": "New Person",
                                           "roles": [{"role": "ACADEMIC_ADMIN", "department": str(self.dept.pk)}]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        u = User.objects.get(email="new.person@example.test")
        self.assertFalse(u.has_usable_password())
        self.assertTrue(u.must_change_password)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("reset-password?uid=", mail.outbox[0].body)
        self.assertNotIn("password", str(r.json()["data"]).replace("must_change_password", ""))
        self.assertTrue(AuditEvent.objects.filter(action="USER_CREATED", target_id=str(u.pk), actor=self.admin).exists())

    def test_create_rejects_duplicate_email_and_bad_role_scope(self):
        dup = self.admin_client.post(USERS, {"email": self.target.email.upper(), "full_name": "Dup"}, format="json")
        self.assertEqual(dup.status_code, 400)
        no_dept = self.admin_client.post(USERS, {"email": "a1@example.test", "full_name": "A", "roles": [{"role": "ACADEMIC_ADMIN"}]}, format="json")
        self.assertEqual(no_dept.status_code, 400)
        scoped_wrong = self.admin_client.post(USERS, {"email": "a2@example.test", "full_name": "A",
                                                      "roles": [{"role": "LECTURER", "department": str(self.dept.pk)}]}, format="json")
        self.assertEqual(scoped_wrong.status_code, 400)
        self.assertFalse(User.objects.filter(email__in=["a1@example.test", "a2@example.test"]).exists())

    def test_update_user_details_and_audit(self):
        r = self.admin_client.patch(f"{USERS}{self.target.pk}/", {"full_name": "Renamed", "is_active": False, "is_superuser": True}, format="json")
        self.assertEqual(r.status_code, 200)
        self.target.refresh_from_db()
        self.assertEqual(self.target.full_name, "Renamed")
        self.assertTrue(self.target.is_active)
        self.assertFalse(self.target.is_superuser)
        self.assertTrue(AuditEvent.objects.filter(action="USER_UPDATED").exists())

    def test_assign_and_revoke_role_with_audit(self):
        r = self.admin_client.post(f"{USERS}{self.target.pk}/roles/", {"role": "LECTURER"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.admin_client.post(f"{USERS}{self.target.pk}/roles/", {"role": "LECTURER"}, format="json").status_code, 400)
        r = self.admin_client.post(f"{USERS}{self.target.pk}/roles/revoke/", {"role": "LECTURER"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.admin_client.post(f"{USERS}{self.target.pk}/roles/revoke/", {"role": "LECTURER"}, format="json").status_code, 400)
        self.assertEqual(set(AuditEvent.objects.filter(target_id=str(self.target.pk)).values_list("action", flat=True)), {"ROLE_ASSIGNED", "ROLE_REVOKED"})

    def test_cannot_revoke_last_or_own_super_admin_role(self):
        r = self.admin_client.post(f"{USERS}{self.admin.pk}/roles/revoke/", {"role": "SUPER_ADMIN"}, format="json")
        self.assertEqual(r.status_code, 400)
        second = user_with_role(RoleCode.SUPER_ADMIN)
        r = self.admin_client.post(f"{USERS}{self.admin.pk}/roles/revoke/", {"role": "SUPER_ADMIN"}, format="json")
        self.assertEqual(r.status_code, 400)  # still blocked: cannot revoke own role
        r = self.admin_client.post(f"{USERS}{second.pk}/roles/revoke/", {"role": "SUPER_ADMIN"}, format="json")
        self.assertEqual(r.status_code, 200)

    def test_deactivate_blocks_access_and_refresh_immediately(self):
        login = APIClient()
        r = login.post("/api/v1/auth/login/", {"email": self.target.email, "password": PASSWORD}, format="json")
        access = r.json()["data"]["access"]
        raw = r.cookies["kuqr_refresh"].value
        self.assertEqual(self.admin_client.post(f"{USERS}{self.target.pk}/deactivate/").status_code, 200)
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(c.get("/api/v1/auth/profile/").status_code, 401)
        c2 = APIClient()
        c2.cookies["kuqr_refresh"] = raw
        self.assertEqual(c2.post("/api/v1/auth/refresh/").status_code, 401)
        self.assertEqual(APIClient().post("/api/v1/auth/login/", {"email": self.target.email, "password": PASSWORD}, format="json").status_code, 401)
        self.assertEqual(self.admin_client.post(f"{USERS}{self.target.pk}/activate/").status_code, 200)
        self.assertEqual(APIClient().post("/api/v1/auth/login/", {"email": self.target.email, "password": PASSWORD}, format="json").status_code, 200)

    def test_cannot_deactivate_self_or_last_super_admin(self):
        self.assertEqual(self.admin_client.post(f"{USERS}{self.admin.pk}/deactivate/").status_code, 400)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_unlock_account(self):
        c = APIClient()
        for _ in range(5):
            c.post("/api/v1/auth/login/", {"email": self.target.email, "password": "bad-password-1"}, format="json")
        self.target.refresh_from_db()
        self.assertTrue(self.target.is_locked)
        self.assertEqual(self.admin_client.post(f"{USERS}{self.target.pk}/unlock/").status_code, 200)
        self.assertEqual(c.post("/api/v1/auth/login/", {"email": self.target.email, "password": PASSWORD}, format="json").status_code, 200)

    def test_admin_can_trigger_password_reset_email(self):
        self.assertEqual(self.admin_client.post(f"{USERS}{self.target.pk}/send-password-reset/").status_code, 200)
        self.assertEqual(mail.outbox[-1].to, [self.target.email])


class PermissionHelperTests(RbacBase):
    def test_role_codes(self):
        self.assertEqual(role_codes(self.student), {"STUDENT"})
        self.assertEqual(role_codes(None), set())

    def test_department_scope(self):
        self.assertIsNone(department_scope(self.admin))
        self.assertEqual(department_scope(self.academic), {self.dept.pk})
        self.assertEqual(department_scope(self.lecturer), set())
        self.assertEqual(department_scope(self.student), set())

    def test_academic_admin_scope_is_only_assigned_departments(self):
        other_dept, *_ = make_structure()
        self.assertNotIn(other_dept.pk, department_scope(self.academic))

    def test_multiple_roles_combine(self):
        give_role(self.lecturer, RoleCode.AUDIT_REVIEWER)
        self.assertEqual(role_codes(User.objects.get(pk=self.lecturer.pk)), {"LECTURER", "AUDIT_REVIEWER"})
