import base64
import hmac
import os
from io import StringIO

from django.core.management import call_command
from django.db import connection
from django.db.models import Max
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.views.decorators.http import require_GET
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers as drf_serializers
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsSuperAdmin
from apps.audit_logs import services as audit

from .branding import (
    MAX_SLIDES,
    LoginSlideSerializer,
    SiteBrandingUpdateSerializer,
    process_logo_upload,
    process_slide_upload,
)
from .models import LoginSlide, SiteBranding


CRON_COMMANDS = {
    "close-expired-sessions": "close_expired_sessions",
    "send-low-attendance-warnings": "send_low_attendance_warnings",
    "purge-expired-exports": "purge_expired_exports",
    "purge-old-records": "purge_old_records",
}


@require_GET
def run_scheduled_command(request, command_name):
    secret = os.environ.get("CRON_SECRET", "")
    if not secret:
        return JsonResponse({"success": False, "error": "Cron endpoint is not configured."}, status=503)
    if not hmac.compare_digest(request.headers.get("Authorization", ""), f"Bearer {secret}"):
        return JsonResponse({"success": False, "error": "Unauthorized."}, status=401)

    command = CRON_COMMANDS.get(command_name)
    if command is None:
        return JsonResponse({"success": False, "error": "Unknown scheduled command."}, status=404)

    output = StringIO()
    call_command(command, stdout=output)
    response = JsonResponse({"success": True, "command": command, "output": output.getvalue()})
    response["Cache-Control"] = "no-store"
    return response


class HealthView(APIView):
    """Unauthenticated liveness and database connectivity check."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    serializer_class = None
    throttle_classes: list = []

    @extend_schema(responses=inline_serializer("Health", {"success": drf_serializers.BooleanField(), "data": drf_serializers.DictField()}))
    def get(self, request):
        try:
            with connection.cursor() as cur:
                cur.execute("SELECT 1")
            db = "ok"
        except Exception:  # noqa: BLE001 - never leak details
            db = "unavailable"
        code = 200 if db == "ok" else 503
        return Response({"success": db == "ok", "data": {"status": "ok" if db == "ok" else "degraded", "database": db}}, status=code)


def _branding_payload(*, include_inactive=False):
    b = SiteBranding.current()
    qs = LoginSlide.objects.all() if include_inactive else LoginSlide.objects.filter(is_active=True)
    return {
        "logo": b.logo or "",
        "has_custom_logo": bool(b.logo),
        "loading_text": b.loading_text,
        "launching_text": b.launching_text,
        "slide_interval_seconds": b.slide_interval_seconds,
        "slides": LoginSlideSerializer(qs, many=True).data,
    }


class BrandingView(APIView):
    """Public GET for login/splash branding; Super Admin PATCH for loading/launching messages & timer."""

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated(), IsSuperAdmin()]

    def get_authenticators(self):
        if self.request and self.request.method == "GET" and "HTTP_AUTHORIZATION" not in self.request.META:
            return []
        return super().get_authenticators()

    def get(self, request):
        include_all = bool(request.user and request.user.is_authenticated and IsSuperAdmin().has_permission(request, self))
        return Response(_branding_payload(include_inactive=include_all))

    def patch(self, request):
        b = SiteBranding.current()
        ser = SiteBrandingUpdateSerializer(b, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        audit.record(action="BRANDING_UPDATED", request=request, target=b, metadata={"fields": sorted(ser.validated_data)})
        return Response(_branding_payload(include_inactive=True))


class BrandingLogoView(APIView):
    """Upload or reset the institutional logo (also generates PWA launcher icons)."""

    permission_classes = [IsAuthenticated, IsSuperAdmin]
    parser_classes = [MultiPartParser]

    def post(self, request):
        upload = request.FILES.get("image")
        if upload is None:
            raise ValidationError({"image": "Choose a logo image to upload."})
        logo_url, icon_192, icon_512 = process_logo_upload(upload)
        b = SiteBranding.current()
        b.logo = logo_url
        b.icon_192 = icon_192
        b.icon_512 = icon_512
        b.save(update_fields=["logo", "icon_192", "icon_512", "updated_at"])
        audit.record(action="BRANDING_LOGO_UPDATED", request=request, target=b)
        return Response(_branding_payload(include_inactive=True))

    def delete(self, request):
        b = SiteBranding.current()
        b.logo = ""
        b.icon_192 = ""
        b.icon_512 = ""
        b.save(update_fields=["logo", "icon_192", "icon_512", "updated_at"])
        audit.record(action="BRANDING_LOGO_CLEARED", request=request, target=b)
        return Response(_branding_payload(include_inactive=True))


class BrandingSlideListCreateView(APIView):
    """Upload one or multiple login background slides (supports 5+ slides, up to 12)."""

    permission_classes = [IsAuthenticated, IsSuperAdmin]
    parser_classes = [MultiPartParser]

    def post(self, request):
        files = request.FILES.getlist("images") or ([request.FILES["image"]] if "image" in request.FILES else [])
        if not files:
            raise ValidationError({"image": "Choose at least one slide image to upload."})
        existing_count = LoginSlide.objects.count()
        if existing_count + len(files) > MAX_SLIDES:
            raise ValidationError({"image": f"You can store up to {MAX_SLIDES} login slides. Remove an older slide first."})
        title = (request.data.get("title") or "").strip()[:120]
        next_order = (LoginSlide.objects.aggregate(m=Max("sort_order"))["m"] or 0) + 1
        created = []
        for idx, f in enumerate(files):
            data_url = process_slide_upload(f)
            slide = LoginSlide.objects.create(
                title=title or f"Campus Slide {next_order + idx}",
                image=data_url,
                sort_order=next_order + idx,
                is_active=True,
            )
            created.append(str(slide.pk))
        audit.record(action="BRANDING_SLIDES_ADDED", request=request, metadata={"count": len(created), "slides": created})
        return Response(_branding_payload(include_inactive=True), status=status.HTTP_201_CREATED)


class BrandingSlideDetailView(APIView):
    """Update order/title/active status or delete a login background slide."""

    permission_classes = [IsAuthenticated, IsSuperAdmin]

    def _get(self, pk):
        try:
            return LoginSlide.objects.get(pk=pk)
        except LoginSlide.DoesNotExist:
            raise NotFound("Slide not found.")

    def patch(self, request, pk):
        slide = self._get(pk)
        ser = LoginSlideSerializer(slide, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        audit.record(action="BRANDING_SLIDE_UPDATED", request=request, target=slide)
        return Response(_branding_payload(include_inactive=True))

    def delete(self, request, pk):
        slide = self._get(pk)
        sid = str(slide.pk)
        slide.delete()
        audit.record(action="BRANDING_SLIDE_DELETED", request=request, metadata={"slide_id": sid})
        return Response(_branding_payload(include_inactive=True))


def branding_icon_view(request, size):
    """Serve the admin-configured PWA/favicon PNG icon, or redirect to default static icon."""
    b = SiteBranding.current()
    raw_b64 = b.icon_192 if size == 192 else b.icon_512
    if not raw_b64:
        return HttpResponseRedirect(f"/icons/icon-{size}.png")
    binary = base64.b64decode(raw_b64)
    res = HttpResponse(binary, content_type="image/png")
    res["Cache-Control"] = "public, max-age=300"
    return res


def branding_manifest_view(request):
    """Serve Web App Manifest using the admin's custom logo icons when configured."""
    b = SiteBranding.current()
    if b.icon_192 and b.icon_512:
        icons = [
            {"src": "/api/v1/branding/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/api/v1/branding/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/api/v1/branding/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ]
        shortcut_icon = "/api/v1/branding/icon-192.png"
    else:
        icons = [
            {"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ]
        shortcut_icon = "/icons/icon-192.png"
    manifest = {
        "name": "Kampala University QR Attendance",
        "short_name": "KU Attendance",
        "description": "QR-code attendance management for students, lecturers and administrators (proposed system).",
        "id": "/",
        "start_url": "/?source=pwa",
        "scope": "/",
        "display": "standalone",
        "display_override": ["window-controls-overlay", "standalone", "minimal-ui"],
        "orientation": "any",
        "background_color": "#000000",
        "theme_color": "#14284b",
        "lang": "en",
        "dir": "ltr",
        "categories": ["education", "productivity"],
        "icons": icons,
        "shortcuts": [
            {"name": "Scan QR code", "short_name": "Scan", "url": "/student/scan", "icons": [{"src": shortcut_icon, "sizes": "192x192"}]},
            {"name": "Sign in", "short_name": "Sign in", "url": "/login", "icons": [{"src": shortcut_icon, "sizes": "192x192"}]},
        ],
    }
    res = JsonResponse(manifest, content_type="application/manifest+json")
    res["Cache-Control"] = "no-cache"
    return res
