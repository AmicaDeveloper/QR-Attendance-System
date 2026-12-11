# KU QR-Code Attendance Management System (proposed)

A proposed QR-code student attendance system for a Kampala University use case. It is **not** an officially approved or deployed
university system; institutional policies, retention periods and integrations must be reviewed and configured before real use.
A QR scan shows that an authenticated account submitted a valid, short-lived code. It is **not** proof of physical presence.

```
ku-qr-attendance/
├── backend/       Django 5.2 + DRF + PostgreSQL API (15 apps under apps/, tests in tests/)
├── frontend/      React 19 + Vite, pure CSS, React Router, Axios, Recharts, html5-qrcode (tests beside the code)
├── scripts/       Checks that run against a live stack (student journey, lecturer contract check, QR decode check)
├── documentation/ API / schema / deployment / user guide / test report (completed in the final phases)
└── README.md
```

## Run locally
Backend (needs PostgreSQL; copy `backend/.env.example` to `backend/.env` and set the values):
```
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
python manage.py migrate
python manage.py seed_demo_data --password '<a strong demo password>'     # SYNTHETIC data, DEBUG only
python manage.py runserver
```
Frontend (proxies `/api` to the backend, so the browser sees one origin):
```
cd frontend && npm install && npm run dev        # http://localhost:5173
```
Create the first real administrator with `python manage.py bootstrap_superadmin` (reads `BOOTSTRAP_ADMIN_*` from the environment).

## Test
```
cd backend  && python manage.py test tests --settings=config.settings.testing     # needs PostgreSQL
cd frontend && npm test
```

## Deploy to Supabase and Vercel
- **Database:** Supabase PostgreSQL using its Supavisor Transaction Pooler (port 6543). Production Django settings require SSL and disable persistent connections, server-side cursors, and psycopg prepared statements for pooler compatibility.
- **Backend:** Vercel Django/Python Function. Create a Vercel project with **Root Directory** `backend`; `backend/vercel.json` configures function duration. Run database migrations and the one-time administrator bootstrap with production Vercel environment variables using the Vercel CLI.
- **Frontend:** Create a separate Vercel project with **Root Directory** `frontend`. Keep `VITE_API_BASE_URL` unset; `frontend/vercel.json` proxies `/api/v1/...` to the backend Vercel project.
- **Scheduled jobs:** Supabase Cron invokes secret-protected Django endpoints on Vercel. This keeps the five-minute/hourly schedules without Vercel Cron plan limits; configure `supabase/cron_jobs.sql` and store the shared token in Supabase Vault.

See [documentation/DEPLOYMENT_GUIDE.md](documentation/DEPLOYMENT_GUIDE.md) for exact project setup, environment variables, admin bootstrap, cron schedules, verification steps, and the serverless file-storage limitation.
