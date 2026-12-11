"""Run approved production setup commands with the migration-only database URL.

Loads optional values from `.env.local` (never from local dev `.env`) while giving priority
to variables already set in the current shell / `vercel env run`.
"""
import os
import secrets
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ALLOWED_COMMANDS = {
    "check_connection",
    "showmigrations",
    "migrate",
    "createcachetable",
    "bootstrap_superadmin",
}


def _load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = argv[0] if argv else ""
    extra_args = argv[1:]

    if command not in ALLOWED_COMMANDS:
        raise SystemExit(
            "Pass one of: check_connection, showmigrations, migrate, createcachetable, bootstrap_superadmin."
        )

    _load_env_file(BASE_DIR / ".env.local")

    database_url = (os.environ.get("MIGRATION_DATABASE_URL") or "").strip()
    if not database_url:
        raise SystemExit(
            "MIGRATION_DATABASE_URL is required.\n"
            "In PowerShell, set it first with your Supabase Session Pooler URI (port 5432):\n"
            '  $env:MIGRATION_DATABASE_URL = "postgresql://postgres.<ref>:<password>@<host>:5432/postgres?sslmode=require"'
        )
    if any(ch.isspace() for ch in database_url):
        raise SystemExit(
            "MIGRATION_DATABASE_URL contains spaces. Remove any spaces (for example around '@' or ':') "
            "and use a dot between 'postgres' and your project ref: postgresql://postgres.<project-ref>:<password>@<host>:5432/postgres?sslmode=require"
        )

    # Ensure production settings are used and local dev `.env` cannot leak secrets or dev DB URLs.
    os.environ["DATABASE_URL"] = database_url
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.production"
    os.environ.setdefault("DJANGO_SECRET_KEY", secrets.token_urlsafe(50))
    os.environ.setdefault("BOOTSTRAP_ADMIN_EMAIL", "")
    os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "")
    os.environ.setdefault("BOOTSTRAP_ADMIN_NAME", "")

    if command == "check_connection":
        import django

        django.setup()
        from django.db import connection

        connection.ensure_connection()
        print("Database connection successful.")
        connection.close()
        return

    from django.core.management import execute_from_command_line

    args = ["manage.py", command, *extra_args]
    if command == "migrate" and "--no-input" not in extra_args and "--noinput" not in extra_args:
        args.append("--no-input")
    if (
        command == "bootstrap_superadmin"
        and "--prompt" not in extra_args
        and not os.environ.get("BOOTSTRAP_ADMIN_EMAIL")
        and not any(a.startswith("--email") for a in extra_args)
        and sys.stdin.isatty()
    ):
        args.append("--prompt")

    execute_from_command_line(args)


if __name__ == "__main__":
    main()
