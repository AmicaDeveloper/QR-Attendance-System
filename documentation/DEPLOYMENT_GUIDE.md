# Production Deployment Guide: Supabase + Vercel

This repository contains a Django REST API and a React/Vite SPA. Deploy with only these providers:

| Component | Service |
|---|---|
| PostgreSQL database | Supabase |
| Django API | Vercel Python Functions |
| Scheduled jobs | Supabase Cron + Vault |
| React frontend | Vercel |

Create **two Vercel projects** from the same Git repository: one for the API (`backend/`) and one for the frontend (`frontend/`). The frontend project proxies `/api/...` to the API project so browser API calls remain same-origin, including the HttpOnly refresh-token cookie.

The app's authentication and roles remain Django-managed. Supabase is used for PostgreSQL, not Supabase Auth. Do not copy Supabase `anon` or `service_role` keys into this application.

> This is a proposed attendance system. Get institutional approval, security review, privacy/retention sign-off, and authorization to process real student data before production use.

## Important production limitation: persistent files

The current Django `FileField` storage uses local disk. Vercel Functions do not provide durable writable project storage, so export-file saves may fail or files may disappear between invocations; uploaded import files are also **not usable as durable storage on Vercel as-is**. The regular report endpoint that generates and returns a file in the same request is not affected in the same way. Before enabling file-backed exports/imports for real users, configure a private Supabase Storage bucket and integrate it as Django's file storage backend; that integration is not yet implemented in this repository.

## 1. Create Supabase PostgreSQL

1. Create a Supabase project in a region close to the Vercel API Function region.
2. In Supabase, open **Connect** and choose the **Transaction pooler** (Supavisor, port `6543`).
3. Copy the PostgreSQL URI. Its format is:

   ```text
   postgresql://postgres.<project-ref>:<URL-encoded-db-password>@<pooler-host>:6543/postgres?sslmode=require
   ```

4. Add this URI as the API Vercel project's `DATABASE_URL` secret. Use the URI from Supabase instead of the direct database connection. URL-encode reserved characters in the database password.

Production settings enforce SSL for remote PostgreSQL and disable persistent connections, server-side cursors, and psycopg prepared statements for the transaction pooler.

## 2. Deploy the Django API to Vercel

1. In Vercel, import the repository as a new project named **`kuqr-api`**. If the `kuqr-api.vercel.app` domain is unavailable or Vercel assigns a different domain, update the frontend rewrite and CSP in [frontend/vercel.json](../frontend/vercel.json) to that API project's production origin.
2. Set **Root Directory** to `backend`.
3. Use Vercel's Django/Python framework detection. The repository has `backend/manage.py`, `backend/requirements.txt`, and `backend/config/wsgi.py`. Keep Vercel's automatic Python dependency installation and Django build behavior; do **not** run migrations as part of the build.
4. The Python version is pinned to 3.12 in `backend/.python-version`. `backend/vercel.json` sets a 300-second Function maximum duration. Scheduled jobs are run by Supabase Cron, not Vercel Cron.
5. Add these variables to the API project's **Production** environment:

   | Variable | Value |
   |---|---|
   | `DJANGO_SETTINGS_MODULE` | `config.settings.production` |
   | `DJANGO_SECRET_KEY` | Long random secret; keep stable between deployments |
   | `DATABASE_URL` | Supabase Transaction pooler URI |
   | `DB_USE_POOLER` | `True` |
   | `DB_CONN_MAX_AGE` | `0` |
   | `DJANGO_ALLOWED_HOSTS` | API project host and frontend project host (e.g. `kuqr-api.vercel.app,kuqr-attendance.vercel.app`), plus any custom domains, comma-separated, no scheme |
   | `FRONTEND_URL` | Frontend production origin, e.g. `https://kuqr-attendance.vercel.app` |
   | `CORS_ALLOWED_ORIGINS` | Frontend production origin(s), comma-separated |
   | `CSRF_TRUSTED_ORIGINS` | Frontend production origin(s), comma-separated and including `https://` |
   | `NUM_PROXIES` | `1` |
   | `CELERY_TASK_ALWAYS_EAGER` | `True` |
   | `CRON_SECRET` | Random secret of at least 16 characters, letters/numbers only; store the same value in Supabase Vault |
   | `EMAIL_BACKEND` | `django.core.mail.backends.smtp.EmailBackend` |
   | `EMAIL_HOST` | Your SMTP provider hostname |
   | `EMAIL_PORT` | `587` |
   | `EMAIL_HOST_USER` | Your SMTP username |
   | `EMAIL_HOST_PASSWORD` | SMTP password/app password; secret |
   | `EMAIL_USE_TLS` | `True` |
   | `DEFAULT_FROM_EMAIL` | Verified sender, e.g. `KU Attendance <no-reply@example.edu>` |

   Vercel supplies `VERCEL_URL` automatically; production settings add that host to Django's allowed hosts. Retain `DJANGO_ALLOWED_HOSTS` for the stable project/custom API domains. Do not set `DEBUG=True`.
6. In Vercel's Function settings, choose the region nearest the Supabase database. Add a custom API domain only if needed; if used, add it to `DJANGO_ALLOWED_HOSTS` and update the frontend rewrite.
7. Deploy the API project and verify `https://kuqr-api.vercel.app/api/v1/health/` reports `"database": "ok"`.

### Apply schema migrations

Run migrations from an authorized workstation with the API project linked and production environment variables loaded through Vercel CLI. From the `backend` directory:

```powershell
vercel link --project kuqr-api
vercel env run -e production -- python manage.py migrate --no-input
vercel env run -e production -- python manage.py createcachetable
```

Migrations are deliberately a separate, controlled operation rather than a side effect of a Vercel build. Re-run `migrate` after deploying application changes that add migrations. Create the database cache table once; if it already exists, do not try to create it again.

## 3. Deploy the React frontend to Vercel

1. Import the same Git repository as a second Vercel project, for example **`kuqr-attendance`**.
2. Set **Root Directory** to `frontend`.
3. Configure the Vite build:

   | Setting | Value |
   |---|---|
   | Framework preset | Vite |
   | Build command | `npm run build` |
   | Output directory | `dist` |
   | Install command | `npm install` |

4. `frontend/vercel.json` rewrites `/api/...` to `https://kuqr-api.vercel.app/api/...`. The same file's Content Security Policy includes the API origin. If Vercel assigns another API domain, update both the rewrites and `connect-src`, then redeploy the frontend.
5. Leave `VITE_API_BASE_URL` unset or empty; the client defaults to `/api/v1` and uses the same-origin rewrite. Do not set database credentials, Django secrets, SMTP credentials, `CRON_SECRET`, or Supabase private keys in any `VITE_*` variable.
6. Add the final frontend production domain to the API project's `FRONTEND_URL`, `CORS_ALLOWED_ORIGINS`, and `CSRF_TRUSTED_ORIGINS`. Include preview domains only if they should be permitted to access production data.

## 4. Create the initial Super Administrator

After migrations have completed, temporarily add these as **Production-only secret variables** in the API Vercel project:

```dotenv
BOOTSTRAP_ADMIN_EMAIL=admin@example.edu
BOOTSTRAP_ADMIN_PASSWORD=<unique-strong-password>
BOOTSTRAP_ADMIN_NAME=KU System Administrator
```

Run the bootstrap command from the `backend` directory:

```powershell
vercel env run -e production -- python manage.py bootstrap_superadmin
```

The password must pass Django's validators: at least 10 characters, not numeric-only/common, and not too similar to the account details. After success, remove all three bootstrap variables from Vercel and redeploy. The command creates one Django user, grants the `SUPER_ADMIN` app role and Django superuser/staff status, and records an audit event. It will not replace an existing Super Administrator.

1. Sign in at the frontend Vercel URL using the configured email and initial password.
2. Change the password immediately.
3. In **Admin → User Accounts**, create separate named staff accounts and grant minimum required roles:
   - `SUPER_ADMIN`: full system administration; reserve for a small number of trusted operators.
   - `ACADEMIC_ADMIN`: department-scoped academic administration.
   - `LECTURER`: lecturer workflows.
   - `STUDENT`: student workflows.
   - `AUDIT_REVIEWER`: privacy/audit review.
4. Do not create the administrator in Supabase Auth or assign roles with SQL/frontend-only changes. Django checks permissions server-side; the dashboard role controls also audit grants.

## 5. Supabase scheduled jobs

The API project has no Vercel Cron entries, so its five-minute and hourly schedules do not trigger Vercel Hobby's once-per-day Cron restriction. Supabase Cron sends HTTP requests to the protected Django endpoints using `CRON_SECRET`.

1. In Supabase, enable the `pg_cron`, `pg_net`, and `supabase_vault` extensions (the Vault extension may appear as `vault` in the dashboard).
2. In **Vault**, create a secret named exactly `vercel_cron_secret`. Its value must be identical to `CRON_SECRET` in the Vercel API project's Production environment. Use the Vault UI; do not put the secret value in the SQL file or commit it.
3. In the Supabase SQL Editor, run [`supabase/cron_jobs.sql`](../supabase/cron_jobs.sql). It schedules the four jobs below and retrieves the bearer secret from Vault at execution time. The named jobs are upserted if the script is run again.
4. If the Vercel API domain is not `kuqr-api.vercel.app`, replace that host in `supabase/cron_jobs.sql` before running it.

| Job | UTC schedule | Django command |
|---|---:|---|
| Close expired attendance sessions | Every 5 minutes | `close_expired_sessions` |
| Send low-attendance warnings | Daily at 15:00 (18:00 EAT) | `send_low_attendance_warnings` |
| Purge expired exports | Hourly | `purge_expired_exports` |
| Purge old records | Sunday at 02:00 | `purge_old_records` |

`pg_net` queues each HTTP request asynchronously. Supabase Cron history confirms the request was queued; inspect `net._http_response` for the HTTP status and response body to confirm the Django endpoint completed successfully. The Vercel Function is limited to 300 seconds, so monitor `purge_old_records` as data grows.

## 6. Environment file examples

Set production values in the Vercel API project's environment settings, not in Git:

```dotenv
DJANGO_SETTINGS_MODULE=config.settings.production
DJANGO_SECRET_KEY=<random-stable-secret>
DATABASE_URL=<supabase-transaction-pooler-uri>
DB_USE_POOLER=True
DB_CONN_MAX_AGE=0
DJANGO_ALLOWED_HOSTS=kuqr-api.vercel.app,kuqr-attendance.vercel.app
FRONTEND_URL=https://kuqr-attendance.vercel.app
CORS_ALLOWED_ORIGINS=https://kuqr-attendance.vercel.app
CSRF_TRUSTED_ORIGINS=https://kuqr-attendance.vercel.app
NUM_PROXIES=1
CELERY_TASK_ALWAYS_EAGER=True
CRON_SECRET=<random-secret-at-least-16-characters>
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=<smtp-host>
EMAIL_PORT=587
EMAIL_HOST_USER=<smtp-user>
EMAIL_HOST_PASSWORD=<smtp-secret>
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=KU Attendance <no-reply@example.edu>
```

`BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`, and `BOOTSTRAP_ADMIN_NAME` are temporary and should be removed after the bootstrap command. `REDIS_URL` is not required for this setup because Celery tasks run eagerly in the Function invocation.

Frontend production does not normally need environment variables:

```dotenv
# Leave empty/unset; the frontend uses its Vercel rewrite to reach the Django project.
VITE_API_BASE_URL=

# Local Vite development only.
VITE_DEV_API_TARGET=http://localhost:8000
```

## 7. Smoke tests and operations

1. **Database/API:** open `https://kuqr-api.vercel.app/api/v1/health/` and confirm the successful response reports `"database": "ok"`.
2. **Frontend/API rewrite:** sign in at the frontend domain. Confirm requests use its `/api/v1/...` path and the dashboard loads.
3. **Cookie refresh:** allow the session to remain open past the access-token lifetime and verify refresh continues through the same-origin proxy.
4. **Admin RBAC:** verify the first user can access admin functions and a student account cannot access administrative API operations.
5. **QR flow:** open a lecturer attendance session, scan its short-lived QR code as an enrolled student, and confirm the attendance record appears.
6. **Cron and email:** inspect Supabase Cron history and `net._http_response` after a scheduled run; test SMTP delivery with a controlled recipient before enabling institutional notifications.
7. **Backups:** verify Supabase backup/PITR retention for the selected plan and test restoring a backup before relying on it. Database migrations may not be reversible; plan rollback with the database state in mind.

Rotate exposed database, SMTP, Django, and cron secrets promptly, then redeploy affected Vercel projects. Limit Supabase project access and keep the database password and service credentials out of browser bundles.
