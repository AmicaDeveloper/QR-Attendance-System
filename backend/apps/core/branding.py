"""Server-side image processing and serializers for institutional logo and login background slides."""
import base64
import io

from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from .models import LoginSlide, SiteBranding

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 50_000_000
MAX_SLIDES = 12


def _open_verified_image(uploaded, field="image"):
    if uploaded.size > MAX_UPLOAD_BYTES:
        raise ValidationError({field: "Image must be 8 MB or smaller."})
    try:
        probe = Image.open(uploaded)
        probe.verify()
        uploaded.seek(0)
        img = Image.open(uploaded)
        if img.format not in ("JPEG", "PNG", "WEBP"):
            raise ValidationError({field: "Use a JPEG, PNG or WebP image."})
        if img.width * img.height > MAX_PIXELS:
            raise ValidationError({field: "Image dimensions are too large."})
        return ImageOps.exif_transpose(img)
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise ValidationError({field: "This file is not a valid image."})


def _square_png_bytes(rgba_img, size):
    """Fit logo cleanly inside a square canvas for PWA/launcher icons."""
    canvas = Image.new("RGBA", (size, size), (20, 40, 75, 255))
    inner = int(size * 0.82)
    thumb = rgba_img.copy()
    thumb.thumbnail((inner, inner), Image.LANCZOS)
    x = (size - thumb.width) // 2
    y = (size - thumb.height) // 2
    canvas.paste(thumb, (x, y), thumb)
    buf = io.BytesIO()
    canvas.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def process_logo_upload(uploaded):
    """Return (logo_data_url, icon_192_b64, icon_512_b64) preserving transparency."""
    img = _open_verified_image(uploaded, field="image").convert("RGBA")
    display = img.copy()
    display.thumbnail((420, 220), Image.LANCZOS)
    buf = io.BytesIO()
    display.save(buf, format="PNG", optimize=True)
    logo_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    icon_192 = base64.b64encode(_square_png_bytes(img, 192)).decode("ascii")
    icon_512 = base64.b64encode(_square_png_bytes(img, 512)).decode("ascii")
    return logo_url, icon_192, icon_512


def process_slide_upload(uploaded):
    """Return a crisp panoramic JPEG data URL optimized for fullscreen login backgrounds."""
    img = _open_verified_image(uploaded, field="image").convert("RGB")
    img.thumbnail((1600, 1000), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class LoginSlideSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoginSlide
        fields = ["id", "title", "image", "sort_order", "is_active", "created_at"]
        read_only_fields = ["id", "image", "created_at"]


class SiteBrandingUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteBranding
        fields = ["loading_text", "launching_text", "slide_interval_seconds"]

    def validate_slide_interval_seconds(self, value):
        if not 3 <= value <= 60:
            raise serializers.ValidationError("Slide interval must be between 3 and 60 seconds.")
        return value
