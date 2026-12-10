"""QR token primitives. Only the SHA-256 hash is stored; the raw token exists only inside the displayed QR code.
The QR payload contains no personal data: just a version prefix and an unguessable random string."""
import base64
import hashlib
import io
import secrets
from datetime import timedelta

import qrcode
from django.utils import timezone

from .models import QRToken

PREFIX = "KUQR1."
MAX_PAYLOAD_LENGTH = 128


def hash_token(raw):
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def extract_raw(payload):
    """Return the raw token from a scanned payload, or None if it is not plausibly ours (the server still verifies the hash)."""
    if not isinstance(payload, str):
        return None
    payload = payload.strip()
    if not payload or len(payload) > MAX_PAYLOAD_LENGTH or not payload.startswith(PREFIX):
        return None
    raw = payload[len(PREFIX):]
    return raw if raw and all(c.isalnum() or c in "-_" for c in raw) else None


def issue_token(session, rule):
    raw = secrets.token_urlsafe(32)  # 256 bits from the OS CSPRNG
    now = timezone.now()
    token = QRToken.objects.create(session=session, token_hash=hash_token(raw), expires_at=now + timedelta(seconds=rule.token_ttl_seconds))
    return PREFIX + raw, token


def render_png_data_url(payload):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=3)
    qr.add_data(payload)
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
