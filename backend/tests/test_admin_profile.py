import io

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Role, RoleCode, User

from .factories import PASSWORD, client_for, make_lecturer, make_structure, make_student, user_with_role

LOGIN = "/api/v1/auth/login/"
PROFILE = "/api/v1/auth/profile/"
AVATAR = "/api/v1/auth/profile/avatar/"
CHANGE_PASSWORD = "/api/v1/auth/change-password/"


def png_bytes(size=(600, 400), color=(20, 120, 60)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


class AdminProfileTests(TestCase):
    def setUp(self):
        cache.clear()
        for code, _ in RoleCode.choices:
            Role.objects.get_or_create(code=code)
        self.admin = user_with_role(RoleCode.SUPER_ADMIN)
        self.admin.email = "admin@ku.ac.ug"
        self.admin.set_password("AdminPass12345!")
        self.admin.save()
        self.client_admin = client_for(self.admin)

    def login(self, identifier, password):
        return APIClient().post(LOGIN, {"email": identifier, "password": password}, format="json")

    def test_admin_edits_name_phone_bio_username_and_email(self):
        res = self.client_admin.patch(PROFILE, {"full_name": "Dree Admin", "phone": "+256700000001", "bio": "System owner", "username": "Dree.Admin", "email": "dree@ku.ac.ug"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.full_name, "Dree Admin")
        self.assertEqual(self.admin.bio, "System owner")
        self.assertEqual(self.admin.username, "dree.admin")  # stored lowercase
        self.assertEqual(self.admin.email, "dree@ku.ac.ug")

    def test_new_username_and_email_can_be_used_to_sign_in(self):
        self.client_admin.patch(PROFILE, {"username": "dree", "email": "dree@ku.ac.ug"}, format="json")
        self.assertEqual(self.login("dree", "AdminPass12345!").status_code, 200)
        self.assertEqual(self.login("DREE", "AdminPass12345!").status_code, 200)
        self.assertEqual(self.login("dree@ku.ac.ug", "AdminPass12345!").status_code, 200)
        # the legacy alias stops working once a username is chosen
        self.assertEqual(self.login("admin", "AdminPass12345!").status_code, 401)

    def test_legacy_admin_alias_works_before_a_username_is_chosen(self):
        self.assertEqual(self.login("admin", "AdminPass12345!").status_code, 200)
        self.assertEqual(self.login("admin@ku.ac.ug", "AdminPass12345!").status_code, 200)

    def test_password_change_replaces_the_default_password(self):
        self.client_admin.patch(PROFILE, {"username": "dree"}, format="json")
        res = self.client_admin.post(CHANGE_PASSWORD, {"old_password": "AdminPass12345!", "new_password": "Brand-New-Passw0rd!"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(self.login("dree", "Brand-New-Passw0rd!").status_code, 200)
        self.assertEqual(self.login("dree", "AdminPass12345!").status_code, 401)  # seeded default no longer works

    def test_username_validation(self):
        for bad in ("ab", "has space", "a@b.com", "bad/char"):
            res = self.client_admin.patch(PROFILE, {"username": bad}, format="json")
            self.assertEqual(res.status_code, 400, bad)

    def test_username_cannot_clash_with_other_accounts_or_sign_in_ids(self):
        dept, prog, *_ = make_structure()
        student = make_student(dept, prog)
        lecturer = make_lecturer(dept)
        other = user_with_role(RoleCode.SUPER_ADMIN)
        other.username = "taken.name"
        other.save()
        for clash in (student.registration_number, lecturer.staff_id, "taken.name", "TAKEN.NAME"):
            res = self.client_admin.patch(PROFILE, {"username": clash}, format="json")
            self.assertEqual(res.status_code, 400, clash)

    def test_email_must_be_unique(self):
        other = user_with_role(RoleCode.LECTURER)
        res = self.client_admin.patch(PROFILE, {"email": other.email}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_non_admins_cannot_change_username_or_email_but_can_edit_bio(self):
        dept, prog, *_ = make_structure()
        student = make_student(dept, prog)
        original_email = student.user.email
        c = client_for(student.user)
        res = c.patch(
            PROFILE,
            {"username": "sneaky", "email": "new@example.test", "bio": "Year 2 BSc", "phone": "+256700000009"},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.content)
        student.user.refresh_from_db()
        self.assertEqual(student.user.bio, "Year 2 BSc")
        self.assertEqual(student.user.email, original_email)
        self.assertIsNone(student.user.username)

    def test_profile_photo_upload_is_resized_and_removable(self):
        up = SimpleUploadedFile("me.png", png_bytes(), content_type="image/png")
        res = self.client_admin.post(AVATAR, {"image": up}, format="multipart")
        self.assertEqual(res.status_code, 200, res.content)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.avatar.startswith("data:image/jpeg;base64,"))
        body = res.json()
        data = body.get("data", body)
        self.assertTrue(data["avatar"].startswith("data:image/jpeg;base64,"))
        res = self.client_admin.delete(AVATAR)
        self.assertEqual(res.status_code, 200)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.avatar, "")

    def test_profile_photo_rejects_non_images_and_missing_files(self):
        fake = SimpleUploadedFile("evil.png", b"<script>alert(1)</script>", content_type="image/png")
        self.assertEqual(self.client_admin.post(AVATAR, {"image": fake}, format="multipart").status_code, 400)
        self.assertEqual(self.client_admin.post(AVATAR, {}, format="multipart").status_code, 400)

    def test_profile_photo_requires_sign_in(self):
        up = SimpleUploadedFile("me.png", png_bytes(), content_type="image/png")
        self.assertEqual(APIClient().post(AVATAR, {"image": up}, format="multipart").status_code, 401)
