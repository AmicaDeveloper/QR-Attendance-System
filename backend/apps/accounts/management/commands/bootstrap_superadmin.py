"""Create the initial super administrator from environment variables, CLI flags, or interactive prompt."""
import getpass
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, transaction

from apps.accounts.models import Role, RoleCode, UserRole
from apps.audit_logs.models import AuditEvent


class Command(BaseCommand):
    help = "Create the first super administrator from BOOTSTRAP_ADMIN_* env vars, flags, or --prompt."

    def add_arguments(self, parser):
        parser.add_argument("--email", help="Super administrator email address.")
        parser.add_argument("--password", help="Super administrator password (min 10 chars).")
        parser.add_argument("--name", help="Super administrator full name.")
        parser.add_argument(
            "--prompt",
            action="store_true",
            help="Prompt interactively for email, full name, and password if not provided.",
        )

    def handle(self, *args, **options):
        User = get_user_model()
        try:
            already_exists = User.objects.filter(user_roles__role__code=RoleCode.SUPER_ADMIN).exists()
        except DatabaseError as exc:
            raise CommandError("Database tables are not ready. Run migrations first (`migrate`).") from exc

        if already_exists:
            self.stdout.write("A super administrator already exists; nothing to do.")
            return

        email = (options.get("email") or os.environ.get("BOOTSTRAP_ADMIN_EMAIL") or "").strip().lower()
        password = options.get("password") or os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or ""
        name = (options.get("name") or os.environ.get("BOOTSTRAP_ADMIN_NAME") or "").strip()

        if options.get("prompt"):
            if not email:
                email = input("Super administrator email: ").strip().lower()
            if not name:
                name = input("Full name [System Administrator]: ").strip()
            if not password:
                p1 = getpass.getpass("Password (min 10 characters): ")
                p2 = getpass.getpass("Confirm password: ")
                if p1 != p2:
                    raise CommandError("Passwords do not match.")
                password = p1

        name = name or "System Administrator"

        if not email or not password:
            raise CommandError("Set BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD in the environment (or pass --prompt).")

        if User.objects.filter(email__iexact=email).exists():
            raise CommandError(f"A user with email '{email}' already exists.")

        candidate = User(email=email, full_name=name)
        try:
            validate_password(password, user=candidate)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages))

        try:
            role = Role.objects.get(code=RoleCode.SUPER_ADMIN)
        except Role.DoesNotExist as exc:
            raise CommandError("Role SUPER_ADMIN is missing. Run migrations first (`migrate`).") from exc

        with transaction.atomic():
            user = User.objects.create_superuser(email=email, password=password, full_name=name)
            UserRole.objects.create(user=user, role=role)
            AuditEvent.objects.create(
                actor=user,
                actor_label=email,
                action="ACCOUNT_BOOTSTRAP",
                target_type="User",
                target_id=str(user.pk),
            )
        self.stdout.write(self.style.SUCCESS(f"Super administrator {email} created."))
