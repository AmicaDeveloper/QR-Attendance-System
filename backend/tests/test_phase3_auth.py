from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import User
from apps.audit_logs.models import AuditEvent
from apps.core.throttles import LoginThrottle, PasswordResetThrottle

from .factories import PASSWORD, make_user

LOGIN = "/api/v1/auth/login/"
REFRESH = "/api/v1/auth/refresh/"
LOGOUT = "/api/v1/auth/logout/"
PROFILE = "/api/v1/auth/profile/"
RESET = "/api/v1/auth/password-reset/"
RESET_CONFIRM = "/api/v1/auth/password-reset/confirm/"
CHANGE = "/api/v1/auth/change-password/"


class AuthBase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = make_user("auth")

    def login(self, email=None, password=PASSWORD, client=None):
        return (client or self.client).post(LOGIN, {"email": email or self.user.email, "password": password}, format="json")

    def auth(self, client, token):
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")


class LoginTests(AuthBase):
    def test_login_success_returns_access_user_and_httponly_cookie(self):
        r = self.login()
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["success"])
        self.assertIn("access", body["data"])
        self.assertEqual(body["data"]["user"]["email"], self.user.email)
        self.assertNotIn("refresh", body["data"])
        cookie = r.cookies["kuqr_refresh"]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["path"], "/api/v1/auth/")
        self.assertEqual(cookie["samesite"], "Lax")

    def test_login_email_is_case_insensitive(self):
        self.assertEqual(self.login(email=self.user.email.upper()).status_code, 200)

    def test_wrong_password_and_unknown_email_give_identical_errors(self):
        a = self.login(password="wrong-password-1")
        b = self.login(email="nobody@example.test")
        self.assertEqual(a.status_code, 401)
        self.assertEqual(a.json(), b.json())
        self.assertEqual(a.json()["error"]["code"], "invalid_credentials")

    def test_inactive_user_cannot_login(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertEqual(self.login().status_code, 401)

    def test_missing_fields_rejected(self):
        self.assertEqual(self.client.post(LOGIN, {"email": "a@b.test"}, format="json").status_code, 400)

    def test_lockout_after_max_failures_even_with_correct_password(self):
        for _ in range(5):
            self.assertEqual(self.login(password="bad-password-1").status_code, 401)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_locked)
        r = self.login()  # correct password, but locked
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"]["code"], "invalid_credentials")
        self.assertTrue(AuditEvent.objects.filter(action="ACCOUNT_LOCKED", target_id=str(self.user.pk)).exists())

    def test_lockout_expires(self):
        User.objects.filter(pk=self.user.pk).update(locked_until=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.login().status_code, 200)

    def test_success_resets_failed_counter(self):
        for _ in range(3):
            self.login(password="bad-password-1")
        self.assertEqual(self.login().status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.failed_login_count, 0)

    def test_login_attempts_are_audited_without_passwords(self):
        self.login(password="bad-password-1")
        self.login()
        actions = set(AuditEvent.objects.values_list("action", flat=True))
        self.assertTrue({"LOGIN_FAILED", "LOGIN_SUCCESS"} <= actions)
        for ev in AuditEvent.objects.all():
            self.assertNotIn("bad-password-1", str(ev.metadata))
            self.assertNotIn(PASSWORD, str(ev.metadata))

    def test_login_rate_limit_by_ip(self):
        with mock.patch.object(LoginThrottle, "THROTTLE_RATES", {"login": "3/min"}):
            codes = [self.login(password="bad-password-1").status_code for _ in range(5)]
        self.assertEqual(codes[:3], [401, 401, 401])
        self.assertEqual(codes[3:], [429, 429])

    def test_error_envelope_shape(self):
        j = self.login(password="x").json()
        self.assertFalse(j["success"])
        self.assertEqual(set(j["error"]), {"code", "message", "details"})


class TokenTests(AuthBase):
    def test_refresh_rotates_and_old_token_is_rejected(self):
        r = self.login()
        old_cookie = r.cookies["kuqr_refresh"].value
        r2 = self.client.post(REFRESH)
        self.assertEqual(r2.status_code, 200)
        self.assertIn("access", r2.json()["data"])
        new_cookie = r2.cookies["kuqr_refresh"].value
        self.assertNotEqual(old_cookie, new_cookie)
        replay = APIClient()
        replay.cookies["kuqr_refresh"] = old_cookie
        self.assertEqual(replay.post(REFRESH).status_code, 401)  # token replay

    def test_refresh_requires_cookie_and_ignores_body(self):
        r = self.login()
        raw = r.cookies["kuqr_refresh"].value
        fresh = APIClient()
        self.assertEqual(fresh.post(REFRESH, {"refresh": raw}, format="json").status_code, 401)

    def test_garbage_cookie_rejected(self):
        c = APIClient()
        c.cookies["kuqr_refresh"] = "not-a-token"
        self.assertEqual(c.post(REFRESH).status_code, 401)

    def test_logout_blacklists_refresh_and_clears_cookie(self):
        r = self.login()
        raw = r.cookies["kuqr_refresh"].value
        out = self.client.post(LOGOUT)
        self.assertEqual(out.status_code, 200)
        self.assertEqual(out.cookies["kuqr_refresh"].value, "")
        c = APIClient()
        c.cookies["kuqr_refresh"] = raw
        self.assertEqual(c.post(REFRESH).status_code, 401)
        self.assertTrue(AuditEvent.objects.filter(action="LOGOUT").exists())

    def test_logout_without_session_is_harmless(self):
        self.assertEqual(APIClient().post(LOGOUT).status_code, 200)

    def test_expired_access_token_rejected(self):
        tok = AccessToken.for_user(self.user)
        tok.set_exp(from_time=timezone.now() - timedelta(hours=1), lifetime=timedelta(minutes=1))
        self.auth(self.client, str(tok))
        self.assertEqual(self.client.get(PROFILE).status_code, 401)

    def test_tampered_access_token_rejected(self):
        tok = str(AccessToken.for_user(self.user))
        self.auth(self.client, tok[:-3] + ("abc" if not tok.endswith("abc") else "xyz"))
        self.assertEqual(self.client.get(PROFILE).status_code, 401)

    def test_unauthenticated_profile_is_401(self):
        self.assertEqual(self.client.get(PROFILE).status_code, 401)

    def test_deactivated_user_loses_access_and_refresh_immediately(self):
        r = self.login()
        access = r.json()["data"]["access"]
        raw = r.cookies["kuqr_refresh"].value
        from apps.accounts import services
        services.revoke_all_refresh_tokens(self.user)
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.auth(self.client, access)
        self.assertEqual(self.client.get(PROFILE).status_code, 401)
        c = APIClient()
        c.cookies["kuqr_refresh"] = raw
        self.assertEqual(c.post(REFRESH).status_code, 401)


class PasswordFlowTests(AuthBase):
    def _link_params(self):
        body = mail.outbox[-1].body
        line = next(l for l in body.splitlines() if "reset-password?" in l)
        qs = line.split("?", 1)[1]
        return dict(p.split("=") for p in qs.split("&"))

    def test_reset_request_same_response_for_known_and_unknown(self):
        a = self.client.post(RESET, {"email": self.user.email}, format="json")
        b = self.client.post(RESET, {"email": "ghost@example.test"}, format="json")
        self.assertEqual(a.status_code, 200)
        self.assertEqual(a.json(), b.json())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])

    def test_reset_not_sent_to_inactive_user(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.client.post(RESET, {"email": self.user.email}, format="json")
        self.assertEqual(len(mail.outbox), 0)

    def test_reset_confirm_changes_password_unlocks_and_revokes_sessions(self):
        r = self.login()
        raw = r.cookies["kuqr_refresh"].value
        User.objects.filter(pk=self.user.pk).update(locked_until=timezone.now() + timedelta(minutes=10))
        self.client.post(RESET, {"email": self.user.email}, format="json")
        params = self._link_params()
        new = "Brand-New-Passw0rd!"
        ok = self.client.post(RESET_CONFIRM, {**params, "new_password": new}, format="json")
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.login(password=PASSWORD).status_code, 401)
        self.assertEqual(self.login(password=new).status_code, 200)
        c = APIClient()
        c.cookies["kuqr_refresh"] = raw
        self.assertEqual(c.post(REFRESH).status_code, 401)

    def test_reset_token_is_single_use(self):
        self.client.post(RESET, {"email": self.user.email}, format="json")
        params = self._link_params()
        self.assertEqual(self.client.post(RESET_CONFIRM, {**params, "new_password": "Another-Str0ng-Pw!"}, format="json").status_code, 200)
        self.assertEqual(self.client.post(RESET_CONFIRM, {**params, "new_password": "Third-Str0ng-Pw!!"}, format="json").status_code, 400)

    def test_reset_rejects_bad_token_bad_uid_and_weak_password(self):
        self.client.post(RESET, {"email": self.user.email}, format="json")
        p = self._link_params()
        self.assertEqual(self.client.post(RESET_CONFIRM, {"uid": p["uid"], "token": "bad-token", "new_password": "Str0ng-Pass-123!"}, format="json").status_code, 400)
        self.assertEqual(self.client.post(RESET_CONFIRM, {"uid": "zzzz", "token": p["token"], "new_password": "Str0ng-Pass-123!"}, format="json").status_code, 400)
        weak = self.client.post(RESET_CONFIRM, {**p, "new_password": "12345678"}, format="json")
        self.assertEqual(weak.status_code, 400)
        self.assertIn("new_password", weak.json()["error"]["details"])

    def test_reset_request_is_rate_limited(self):
        with mock.patch.object(PasswordResetThrottle, "THROTTLE_RATES", {"password_reset": "2/hour"}):
            codes = [self.client.post(RESET, {"email": self.user.email}, format="json").status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])

    def test_change_password_flow(self):
        r = self.login()
        self.auth(self.client, r.json()["data"]["access"])
        old_raw = r.cookies["kuqr_refresh"].value
        bad = self.client.post(CHANGE, {"old_password": "nope-nope-1", "new_password": "Changed-Passw0rd!"}, format="json")
        self.assertEqual(bad.status_code, 400)
        weak = self.client.post(CHANGE, {"old_password": PASSWORD, "new_password": "short"}, format="json")
        self.assertEqual(weak.status_code, 400)
        ok = self.client.post(CHANGE, {"old_password": PASSWORD, "new_password": "Changed-Passw0rd!"}, format="json")
        self.assertEqual(ok.status_code, 200)
        c = APIClient()
        c.cookies["kuqr_refresh"] = old_raw
        self.assertEqual(c.post(REFRESH).status_code, 401)
        self.assertEqual(self.login(password="Changed-Passw0rd!", client=APIClient()).status_code, 200)

    def test_change_password_requires_authentication(self):
        self.assertEqual(self.client.post(CHANGE, {"old_password": "a", "new_password": "b"}, format="json").status_code, 401)


class ProfileTests(AuthBase):
    def test_get_and_update_own_profile_only_name_and_phone(self):
        r = self.login()
        self.auth(self.client, r.json()["data"]["access"])
        self.assertEqual(self.client.get(PROFILE).json()["data"]["email"], self.user.email)
        r = self.client.patch(PROFILE, {"full_name": "New Name", "phone": "+256700000000", "is_active": False,
                                        "email": "evil@example.test", "is_staff": True, "must_change_password": True}, format="json")
        self.assertEqual(r.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual((self.user.full_name, self.user.phone), ("New Name", "+256700000000"))
        self.assertTrue(self.user.is_active)
        self.assertFalse(self.user.is_staff)
        self.assertNotEqual(self.user.email, "evil@example.test")
