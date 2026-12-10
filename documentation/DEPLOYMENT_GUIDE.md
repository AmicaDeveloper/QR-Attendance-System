# Production Deployment Guide
## Proposed QR-Code University Attendance Management System — Kampala University (Uganda)

> [!IMPORTANT]
> **Institutional Context & Pre-Deployment Notice:**
> This system is designed and documented as a proposed attendance management solution for Kampala University, Uganda. Prior to real institutional deployment across university campuses (e.g., Ggaba Main Campus, Jinja, Luweero, etc.), institutional data governance approval, security audits, and formal network authorization must be secured.

---

## 1. System Architecture Overview

The system is deployed using a decoupled, production-hardened cloud architecture:

```mermaid
flowchart TD
    Client["Client Browsers & Phones\n(Desktop/Mobile Chrome, Safari, Edge)"]
    Vercel["Vercel CDN Edge Network\n(React 19 SPA + Pure CSS + Html5Qrcode)"]
    RenderWeb["Render Web Service\n(Django 5 + Gunicorn + WhiteNoise)"]
    RenderDB[("Render Managed PostgreSQL 16\n(Strict Triggers & Append-Only Tables)")]
    RenderCron["Render Scheduled Cron Tasks\n(Session Seal, Purge, Warning Sweeps)"]

    Client -->|"HTTPS (Static Assets)"| Vercel
    Client -->|"REST API / JWT Auth"| RenderWeb
    Vercel -.->|"API Proxy (/api/v1/)"| RenderWeb
    RenderWeb -->|"Database Pooling (psycopg3)"| RenderDB
    RenderCron -->|"Django Management Commands"| RenderDB
```

- **Frontend Hosting:** [Vercel](https://vercel.com) (Global CDN edge network, automated branch previews, zero-downtime rollouts).
- **Backend Service:** [Render](https://render.com) (Docker/Python 3.14 Native Web Service, auto-restart, SSL management).
- **Database:** [Render Managed PostgreSQL](https://render.com/docs/databases) (PostgreSQL 16 with automatic daily snapshots and point-in-time recovery).
- **Scheduled Automation:** Render Cron Jobs executing decoupled Django management commands.

---

## 2. Infrastructure Prerequisites

Before commencing deployment, ensure you possess:
1. **GitHub Repository:** Full administrative access to the repository containing `backend/` and `frontend/`.
2. **Render Account:** Verified account on [render.com](https://render.com).
3. **Vercel Account:** Verified account on [vercel.com](https://vercel.com).
4. **Institutional Credentials / SMTP Gateway:** Access to an institutional SMTP server or transactional provider (e.g., SendGrid, Mailgun, Amazon SES) for account recovery and low-attendance warnings.

---

## 3. Backend Deployment (Render)

You can deploy the backend using the Infrastructure-as-Code Blueprint (`backend/render.yaml`) or manually via the Render Dashboard.

### Option A: Automated Deployment via Blueprint (`render.yaml`)

1. Connect your GitHub repository to Render.
2. In the Render Dashboard, select **New +** > **Blueprint**.
3. Select the repository and designate `backend/render.yaml` as the blueprint file.
4. Render will parse the services and databases defined in the blueprint:
   - PostgreSQL Database: `ku-attendance-db`
   - Web Service: `ku-attendance-api`
   - 4x Cron Tasks: `ku-close-expired-sessions`, `ku-send-low-attendance-warnings`, `ku-purge-expired-exports`, `ku-purge-old-records`
5. Supply the required secret values when prompted (see Environment Variables below).
6. Click **Apply**.

---

### Option B: Manual Configuration Step-by-Step

#### Step 1: Provision Render PostgreSQL
1. In the Render Dashboard, click **New +** > **PostgreSQL**.
2. Fill in the details:
   - **Name:** `ku-attendance-db`
   - **Database:** `ku_attendance`
   - **User:** `ku_attendance_user`
   - **Region:** Frankfurt (EU Central) or closest region with optimal latency to Uganda (e.g., London / Frankfurt).
   - **Plan:** *Starter* or *Standard* (Standard is recommended for production database backups).
3. Click **Create Database**. Note the **Internal Database URL** for the web service.

#### Step 2: Provision Web Service
1. In the Render Dashboard, click **New +** > **Web Service**.
2. Select your GitHub repository.
3. Configure the service settings:
   - **Name:** `ku-attendance-api`
   - **Root Directory:** `backend`
   - **Environment:** `Python`
   - **Region:** Match your database region (e.g., Frankfurt).
   - **Branch:** `main`
   - **Build Command:** `./build.sh`
   - **Start Command:** `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 3 --threads 2 --timeout 120`
   - **Plan:** *Starter* (Minimum 512MB RAM required for ReportLab PDF compilation and concurrent check-in bursts).

#### Step 3: Configure Backend Environment Variables

In the **Environment** tab of the web service, configure the following variables:

| Variable Name | Required | Example / Recommended Value | Description |
|---|---|---|---|
| `DJANGO_SETTINGS_MODULE` | Yes | `config.settings.production` | Enables production security policies |
| `DJANGO_DEBUG` | Yes | `False` | Disables verbose debug tracebacks |
| `DJANGO_SECRET_KEY` | Yes | *(Generate 64+ char random string)* | Cryptographic signing key |
| `DATABASE_URL` | Yes | `postgresql://user:pass@host/ku_attendance` | Internal Render PostgreSQL URL |
| `NUM_PROXIES` | Yes | `1` | Informs Django it operates behind 1 reverse proxy (Render edge) |
| `CORS_ALLOWED_ORIGINS` | Yes | `https://ku-qr-attendance.vercel.app` | Comma-separated allowed frontend origins |
| `CSRF_TRUSTED_ORIGINS` | Yes | `https://ku-qr-attendance.vercel.app,https://ku-attendance-api.onrender.com` | Comma-separated trusted HTTPS origins |
| `BOOTSTRAP_ADMIN_EMAIL` | Yes | `sysadmin@ku.ac.ug` | Email for initial Super Administrator bootstrap |
| `BOOTSTRAP_ADMIN_PASSWORD` | Yes | *(Strong 16+ char passphrase)* | Initial bootstrap password (must be rotated on login) |
| `BOOTSTRAP_ADMIN_NAME` | No | `KU System Administrator` | Initial full name display |
| `EMAIL_BACKEND` | Yes | `django.core.mail.backends.smtp.EmailBackend` | Production email delivery backend |
| `EMAIL_HOST` | Yes | `smtp.mailgun.org` | Institutional SMTP server host |
| `EMAIL_PORT` | Yes | `587` | SMTP port (typically 587 for TLS) |
| `EMAIL_HOST_USER` | Yes | `postmaster@ku.ac.ug` | SMTP authentication username |
| `EMAIL_HOST_PASSWORD` | Yes | *(SMTP Secret)* | SMTP authentication credential |
| `EMAIL_USE_TLS` | Yes | `True` | Enable TLS encryption |
| `DEFAULT_FROM_EMAIL` | Yes | `Kampala University Attendance <no-reply@ku.ac.ug>` | From header on notifications |

> [!CAUTION]
> Never set `DJANGO_DEBUG=True` in production. Debug mode exposes confidential database settings, session cookies, and cryptographic secrets.

---

### Step 4: Configure Background Maintenance (Render Cron Jobs)

To ensure unattended system reliability, create 4 separate **Cron Jobs** in Render linked to the same repository and environment:

1. **Auto-Seal Overdue Attendance Sessions:**
   - **Name:** `ku-close-expired-sessions`
   - **Schedule:** `*/15 * * * *` (Runs every 15 minutes)
   - **Command:** `python backend/manage.py close_expired_sessions`
   - **Purpose:** Automatically marks unattended students as absent once the lecture scheduled end time has elapsed.

2. **Automated Low-Attendance Warnings:**
   - **Name:** `ku-send-low-attendance-warnings`
   - **Schedule:** `0 6 * * *` (Daily at 06:00 UTC / 09:00 EAT)
   - **Command:** `python backend/manage.py send_low_attendance_warnings`
   - **Purpose:** Checks enrolled students against course thresholds (e.g. 75%) and issues notification alerts.

3. **Purge Expired Report Downloads:**
   - **Name:** `ku-purge-expired-exports`
   - **Schedule:** `0 * * * *` (Hourly)
   - **Command:** `python backend/manage.py purge_expired_exports`
   - **Purpose:** Cleans up temporary PDF and Excel export files older than 24 hours to preserve storage.

4. **Retention Data Cleanup:**
   - **Name:** `ku-purge-old-records`
   - **Schedule:** `0 2 * * 0` (Weekly on Sunday at 02:00 UTC)
   - **Command:** `python backend/manage.py purge_old_records`
   - **Purpose:** Enforces institutional data retention policies in accordance with Ugandan data privacy guidelines.

---

## 4. Frontend Deployment (Vercel)

The frontend is an optimized Vite React 19 Single Page Application built with **pure CSS** and zero Tailwind dependencies.

### Step 1: Connect Repository to Vercel
1. In the Vercel Dashboard, click **Add New...** > **Project**.
2. Select your repository.
3. Configure the build parameters:
   - **Framework Preset:** `Vite`
   - **Root Directory:** `frontend`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
   - **Install Command:** `npm install`

### Step 2: Configure Environment Variables

Under the project **Environment Variables** in Vercel, define:

| Variable Name | Value | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | `https://ku-attendance-api.onrender.com/api/v1` | Points frontend Axios client directly to backend API |

> [!NOTE]
> The included `frontend/vercel.json` already contains fallback reverse-proxy rules routing `/api/v1/:path*` to `https://ku-attendance-api.onrender.com/api/v1/:path*` to mitigate third-party cookie restrictions and provide same-origin compatibility where desirable.

### Step 3: Verify Security Headers in `vercel.json`

Verify that `frontend/vercel.json` enforces essential browser security policies:
```json
{
  "headers": [
    {
      "source": "/(.*)",
      "headers": [
        { "key": "X-Frame-Options", "value": "DENY" },
        { "key": "X-Content-Type-Options", "value": "nosniff" },
        { "key": "Referrer-Policy", "value": "strict-origin-when-cross-origin" },
        { "key": "Permissions-Policy", "value": "camera=(self)" }
      ]
    }
  ],
  "rewrites": [
    { "source": "/api/v1/:path*", "destination": "https://ku-attendance-api.onrender.com/api/v1/:path*" },
    { "source": "/(.*)", "destination": "/index.html" }
  ]
}
```
- `Permissions-Policy: camera=(self)` is mandatory so that mobile and desktop browsers permit student camera access for QR scanning on the attendance page while barring untrusted embedded contexts.

---

## 5. Post-Deployment Verification & Smoke Tests

After both services have deployed successfully, perform the following verification protocol:

### Test 1: Service Health Check
Run a curl probe against the production backend:
```bash
curl -I https://ku-attendance-api.onrender.com/api/v1/health/
```
**Expected Response:** HTTP 200 OK with `{"status": "healthy", "database": "connected"}`.

### Test 2: Initial Super Administrator Authentication
1. Open your Vercel URL: `https://ku-qr-attendance.vercel.app`
2. Log in using `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD`.
3. Verify automatic redirection to the `/admin` portal.
4. Verify the dashboard statistics card renders and the unread notification badge loads.
5. Immediately navigate to **Profile** and update the bootstrap password.

### Test 3: Static Asset Serving (WhiteNoise)
Verify that static assets (e.g. Django Rest Framework browsable API styles or custom static files) return HTTP 200 with appropriate caching headers:
```bash
curl -I https://ku-attendance-api.onrender.com/static/rest_framework/css/bootstrap.min.css
```
**Expected Response:** HTTP 200 with `Cache-Control: max-age=31536000, public, immutable`.

### Test 4: Live QR-Code Generation & Scanner Verification
1. Sign in as a Lecturer.
2. Navigate to an assigned course and click **Create Session** > **Open Attendance**.
3. Confirm that:
   - A dynamic QR code renders on screen.
   - The countdown bar rotates and generates a new code every 25 seconds.
   - Projector mode expands to full screen upon pressing **Projector mode**.
4. Log in on a smartphone as an enrolled Student.
5. Open `/student/scan`, allow camera permissions, and point the camera at the lecturer's screen.
6. Verify instant check-in confirmation and check that the lecturer's live counter updates within 4 seconds.

### Test 5: Report Generation (ReportLab)
1. In the Lecturer or Academic Admin portal, select **Reports** > **Course Attendance Report**.
2. Request a **PDF Export**.
3. Confirm that the browser triggers download of a cleanly formatted PDF document containing the official university header and tabular student breakdown.

---

## 6. Disaster Recovery & Maintenance

### Database Backups
- Render Managed PostgreSQL creates automatic daily backups retained for 7 days (Starter plan) or 30 days (Standard plan).
- Manual on-demand backups can be initiated prior to institutional upgrades:
  ```bash
  # Example pg_dump from an authorized administrative workstation
  pg_dump "$DATABASE_URL" --format=c --file=ku_attendance_pre_upgrade.dump
  ```

### Rollback Strategy
- **Frontend:** Vercel allows instant 1-click redeployment of any previous immutable deployment hash.
- **Backend:** Render allows rolling back to any preceding successful build deployment via the **Deploys** tab.
