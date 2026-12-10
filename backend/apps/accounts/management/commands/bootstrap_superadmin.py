"""Create the initial super administrator from environment variables (no credentials in source)."""
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Role, RoleCode, UserRole
from apps.audit_logs.models import AuditEvent


class Command(BaseCommand):
    help = "Create the first super administrator from BOOTSTRAP_ADMIN_EMAIL / BOOTSTRAP_ADMIN_PASSWORD."

    def handle(self, *args, **options):
        User = get_user_model()
        email = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "")
        name = os.environ.get("BOOTSTRAP_ADMIN_NAME", "System Administrator")
        if not email or not password:
            raise CommandError("Set BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD in the environment.")
        if User.objects.filter(user_roles__role__code=RoleCode.SUPER_ADMIN).exists():
            self.stdout.write("A super administrator already exists; nothing to do.")
            return
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages))
        with transaction.atomic():
            user = User.objects.create_superuser(email=email, password=password, full_name=name)
            UserRole.objects.create(user=user, role=Role.objects.get(code=RoleCode.SUPER_ADMIN))
            AuditEvent.objects.create(actor=user, actor_label=email, action="ACCOUNT_BOOTSTRAP", target_type="User", target_id=str(user.pk))
        self.stdout.write(self.style.SUCCESS(f"Super administrator {email} created."))
