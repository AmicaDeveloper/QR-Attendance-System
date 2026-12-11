# Production Deployment Guide: Supabase + Vercel

This project has **three pieces** in production:

| Part | Hosted on | Project / Purpose |
|---|---|---|
| PostgreSQL database | **Supabase** | Stores all attendance, users, and branding data |
| Django REST API | **Vercel** (`backend/` root) | Existing project **`qr-attendance-system`** (`https://qr-attendance-system-azure.vercel.app`) |
| React frontend | **Vercel** (`frontend/` root) | Existing project **`qr-attendance-system-tp4u`** (`https://qr-attendance-system-tp4u.vercel.app`) |
| Scheduled jobs | **Supabase Cron + Vault** | Calls the Django `/api/v1/cron/...` endpoints on schedule |

The frontend proxies `/api/...` to the backend project (`frontend/vercel.json`) so authentication cookies stay same-origin. Authentication is Django-managed (do **not** use Supabase Auth or put Supabase `anon`/`service_role` keys in this app).

> This is a proposed attendance system. Obtain institutional approval, security review, and privacy sign-off before processing real student data.

---

## 1. Two Supabase Connection Strings (Why There Are Two)

In Supabase, open **Connect → Connection String → URI** and note the two pooler modes:

| Variable | Supabase Mode | Port | Used for |
|---|---|---:|---|
| `DATABASE_URL` | **Transaction pooler** | `6543` | Running the deployed Django API on Vercel |
| `MIGRATION_DATABASE_URL` | **Session pooler** (or Direct if IPv6 works) | `5432` | Running migrations and creating the first Super Admin from your PC |

Format (replace `<project-ref>`, `<URL-encoded-password>`, and `<pooler-host>` with your Supabase values):

```text
postgresql://postgres.<project-ref>:<URL-encoded-password>@<pooler-host>:6543/postgres?sslmode=require
```

> URL-encode special characters in the password (`@` → `%40`, `#` → `%23`, `&` → `%26`, `+` → `%2B`).

---

## 2. Vercel Environment Variables Checklist

### A. Backend Vercel Project (`qr-attendance-system`, Root Directory: `backend`)

| Variable | Value |
|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.production` |
| `DJANGO_SECRET_KEY` | Long random secret (50+ characters, keep stable) |
| `DATABASE_URL` | Supabase **Transaction pooler** URI (port `6543`) |
| `DB_USE_POOLER` | `True` |
| `DB_CONN_MAX_AGE` | `0` |
| `DJANGO_ALLOWED_HOSTS` | `qr-attendance-system-azure.vercel.app,qr-attendance-system-tp4u.vercel.app` |
| `FRONTEND_URL` | `https://qr-attendance-system-tp4u.vercel.app` |
| `CORS_ALLOWED_ORIGINS` | `https://qr-attendance-system-tp4u.vercel.app` |
| `CSRF_TRUSTED_ORIGINS` | `https://qr-attendance-system-tp4u.vercel.app` |
| `NUM_PROXIES` | `1` |
| `CELERY_TASK_ALWAYS_EAGER` | `True` |
| `CRON_SECRET` | Random secret (16+ alphanumeric characters; must match Supabase Vault) |

Optional SMTP variables (only needed for password-reset emails):
`EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST`, `EMAIL_PORT=587`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS=True`, `DEFAULT_FROM_EMAIL`.

> `DJANGO_ALLOWED_HOSTS` must include both the API domain and the frontend domain (`qr-attendance-system-tp4u.vercel.app`) because Vercel's proxy forwards the frontend host header. If you add/change Vercel env vars, **redeploy** the backend project for changes to take effect.

### B. Frontend Vercel Project (`qr-attendance-system-tp4u`, Root Directory: `frontend`)

- **Framework Preset:** `Vite` | **Build Command:** `npm run build` | **Output Directory:** `dist`
- **Environment Variables:** Leave `VITE_API_BASE_URL` **unset** (the frontend defaults to `/api/v1` and [frontend/vercel.json](../frontend/vercel.json) proxies requests to `https://qr-attendance-system-azure.vercel.app`).

---

## 3. Run Database Migrations (From Your PC)

Vercel does not run migrations during build. Run them once (and after any schema update) from your local PowerShell using your Supabase **Session pooler** URL (port `5432`).

```powershell
cd C:\Users\ojuka\ku-qr-attendance\backend

# Paste your Supabase Session Pooler URI (port 5432) — lives only in this PowerShell session:
$env:MIGRATION_DATABASE_URL = "postgresql://postgres.<project-ref>:<URL-encoded-password>@<pooler-host>:5432/postgres?sslmode=require"

# 1. Verify connection to Supabase
..\.venv\Scripts\python.exe run_migration_command.py check_connection

# 2. Apply all Django migrations (creates tables, triggers, and seeds the 5 roles)
..\.venv\Scripts\python.exe run_migration_command.py migrate

# 3. Create the shared rate-limit / cache table (safe if it already exists)
..\.venv\Scripts\python.exe run_migration_command.py createcachetable

# 4. (Optional) Confirm every migration shows [X]
..\.venv\Scripts\python.exe run_migration_command.py showmigrations
```

`run_migration_command.py` ignores your local dev `.env`, automatically uses `config.settings.production`, and never leaves database passwords saved on disk.

---

## 4. Create the Initial Super Administrator

Right after `migrate` succeeds (in the same PowerShell window where `$env:MIGRATION_DATABASE_URL` is still set), run:

```powershell
..\.venv\Scripts\python.exe run_migration_command.py bootstrap_superadmin
```

It will prompt you interactively in the terminal for:
1. **Super administrator email** (e.g. `admin@ku.ac.ug`)
2. **Full name** (e.g. `Kampala University Administrator`)
3. **Password** (minimum 10 characters, not common or numeric-only; typed hidden)

*(Alternatively, you can pass `--email`, `--name`, and `--password`, or set `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` / `BOOTSTRAP_ADMIN_NAME` in the shell.)*

Then clear the temporary variable from your PowerShell session:

```powershell
Remove-Item Env:MIGRATION_DATABASE_URL
```

Afterward:
1. Sign in at `https://qr-attendance-system-tp4u.vercel.app/login` with your new Super Admin email and password.
2. Under **Admin → Profile settings**, you can optionally set a login **Username**, upload your photo/bio, set the **System Logo**, and upload **5+ Login Background Slides**.

---

## 5. Supabase Scheduled Cron Jobs

1. In Supabase **Database → Extensions**, enable `pg_cron`, `pg_net`, and `supabase_vault` (or `vault`).
2. In Supabase **Integrations / Project Settings → Vault**, create a secret named **`vercel_cron_secret`** whose value matches `CRON_SECRET` in Vercel.
3. Open Supabase **SQL Editor** and run [`supabase/cron_jobs.sql`](../supabase/cron_jobs.sql).

| Job | Schedule (UTC) | Purpose |
|---|---|---|
| `kuqr-close-expired-sessions` | `*/5 * * * *` | Closes forgotten open attendance sessions |
| `kuqr-send-low-attendance-warnings` | `0 15 * * *` | Daily 18:00 EAT low-attendance alerts |
| `kuqr-purge-expired-exports` | `0 * * * *` | Cleans up expired export records |
| `kuqr-purge-old-records` | `0 2 * * 0` | Weekly retention cleanup |

---

## 6. Post-Deployment Verification

1. **API Health:** Open `https://qr-attendance-system-azure.vercel.app/api/v1/health/` → should return `{"success": true, "data": {"status": "ok", "database": "ok"}}`.
2. **Database Tables Ready:** Open `https://qr-attendance-system-azure.vercel.app/api/v1/branding/` → should return `200 OK` JSON (returns `500` if migrations have not been run yet).
3. **Frontend Proxy & Login:** Open `https://qr-attendance-system-tp4u.vercel.app/login` and sign in with your bootstrapped Super Admin credentials.

---

## Known Serverless Storage Limitation

The current Django `FileField` storage writes to local disk, which is ephemeral in Vercel Functions. The synchronous PDF/Excel report download endpoints work per-request, while persistent file-backed exports/imports require integrating a private Supabase Storage bucket before production roll-out.
