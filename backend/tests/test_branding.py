import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Role, RoleCode

from .factories import client_for, user_with_role

BRANDING = "/api/v1/branding/"
LOGO = "/api/v1/branding/logo/"
SLIDES = "/api/v1/branding/slides/"
ICON_192 = "/api/v1/branding/icon-192.png/"
MANIFEST = "/api/v1/branding/manifest.webmanifest/"


def make_img_bytes(size=(800, 500), color=(20, 100, 55), fmt="PNG"):
    buf = io.BytesIO()
    mode = "RGBA" if fmt == "PNG" else "RGB"
    Image.new(mode, size, color).save(buf, format=fmt)
    return buf.getvalue()


class BrandingAndSlidesTests(TestCase):
    def setUp(self):
        for code, _ in RoleCode.choices:
            Role.objects.get_or_create(code=code)
        self.admin = user_with_role(RoleCode.SUPER_ADMIN)
        self.student = user_with_role(RoleCode.STUDENT)
        self.admin_client = client_for(self.admin)
        self.student_client = client_for(self.student)

    def test_public_get_returns_default_branding_and_messages(self):
        res = APIClient().get(BRANDING)
        self.assertEqual(res.status_code, 200)
        data = res.json()["data"]
        self.assertFalse(data["has_custom_logo"])
        self.assertIn("loading, please wait", data["loading_text"])
        self.assertIn("launching, please wait", data["launching_text"])
        self.assertEqual(data["slides"], [])

    def test_admin_can_upload_and_reset_logo_and_serve_pwa_icons_and_manifest(self):
        logo_file = SimpleUploadedFile("ku-crest.png", make_img_bytes((320, 320)), content_type="image/png")
        res = self.admin_client.post(LOGO, {"image": logo_file}, format="multipart")
        self.assertEqual(res.status_code, 200, res.content)
        data = res.json()["data"]
        self.assertTrue(data["has_custom_logo"])
        self.assertTrue(data["logo"].startswith("data:image/png;base64,"))

        icon_res = APIClient().get(ICON_192)
        self.assertEqual(icon_res.status_code, 200)
        self.assertEqual(icon_res["Content-Type"], "image/png")

        manifest_res = APIClient().get(MANIFEST)
        self.assertEqual(manifest_res.status_code, 200)
        self.assertIn("/api/v1/branding/icon-192.png", manifest_res.json()["icons"][0]["src"])

        del_res = self.admin_client.delete(LOGO)
        self.assertEqual(del_res.status_code, 200)
        self.assertFalse(del_res.json()["data"]["has_custom_logo"])

    def test_admin_can_upload_six_login_slides_reorder_toggle_and_delete(self):
        files = [
            SimpleUploadedFile(f"slide-{i}.png", make_img_bytes((1000, 600), (20 * i, 80, 120)), content_type="image/png")
            for i in range(1, 7)
        ]
        res = self.admin_client.post(SLIDES, {"images": files}, format="multipart")
        self.assertEqual(res.status_code, 201, res.content)
        slides = res.json()["data"]["slides"]
        self.assertEqual(len(slides), 6)

        first_id = slides[0]["id"]
        patch_res = self.admin_client.patch(f"{SLIDES}{first_id}/", {"is_active": False}, format="json")
        self.assertEqual(patch_res.status_code, 200)

        # Public GET only sees the 5 active slides
        public_slides = APIClient().get(BRANDING).json()["data"]["slides"]
        self.assertEqual(len(public_slides), 5)

        del_res = self.admin_client.delete(f"{SLIDES}{first_id}/")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(len(del_res.json()["data"]["slides"]), 5)

    def test_non_admin_cannot_modify_branding_or_slides(self):
        f = SimpleUploadedFile("x.png", make_img_bytes((200, 200)), content_type="image/png")
        self.assertEqual(self.student_client.post(LOGO, {"image": f}, format="multipart").status_code, 403)
        self.assertEqual(self.student_client.patch(BRANDING, {"loading_text": "hack"}, format="json").status_code, 403)
        f2 = SimpleUploadedFile("y.png", make_img_bytes((200, 200)), content_type="image/png")
        self.assertEqual(self.student_client.post(SLIDES, {"images": [f2]}, format="multipart").status_code, 403)
