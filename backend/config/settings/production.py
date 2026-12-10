import os

from .base import *  # noqa

DEBUG = False

# Render injects RENDER_EXTERNAL_HOSTNAME automatically; allow it so health checks and API requests succeed.
_render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
if _render_host:
    if _render_host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS = [*ALLOWED_HOSTS, _render_host]
    _render_origin = f"https://{_render_host}"
    if _render_origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS = [*CSRF_TRUSTED_ORIGINS, _render_origin]

# Supabase PostgreSQL (and remote Postgres) production hardening:
# - Require SSL for remote hosts (Supabase requires sslmode=require).
# - For Supabase Supavisor Transaction Pooler (port 6543 / pooler.supabase.com), disable persistent
#   connections, server-side cursors, and psycopg3 prepared statements so pooling never errors.
_db = DATABASES["default"]
if _db.get("ENGINE", "").endswith("postgresql"):
    _host = str(_db.get("HOST") or "")
    _port = str(_db.get("PORT") or "")
    _opts = dict(_db.get("OPTIONS") or {})
    if _host and _host not in ("localhost", "127.0.0.1", "::1"):
        _opts.setdefault("sslmode", "require")
    _use_pooler = env.bool(
        "DB_USE_POOLER",
        default=("pooler.supabase.com" in _host or _port == "6543"),
    )
    if _use_pooler:
        _db["CONN_MAX_AGE"] = 0
        _db["DISABLE_SERVER_SIDE_CURSORS"] = True
        _opts["prepare_threshold"] = None
    _db["OPTIONS"] = _opts

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
