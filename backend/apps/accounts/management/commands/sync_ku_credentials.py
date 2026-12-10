"""Synchronize Kampala University standardized credentials for students, lecturers, and admin."""
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.db import transaction

from apps.accounts.models import Role, RoleCode, UserRole
from apps.accounts.services import (
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_STAFF_PASSWORD,
    DEFAULT_STUDENT_PASSWORD,
)
from apps.lecturers.models import LecturerProfile
from apps.students.models import StudentProfile


class Command(BaseCommand):
    help = "Synchronize standardized credentials: admin@ku.ac.ug (AdminPass12345!), students (student123), lecturers (staff123)."

    def handle(self, *args, **options):
        User = get_user_model()
        with transaction.atomic():
            # 1. Ensure Super Admin admin@ku.ac.ug exists and has correct password
            super_role, _ = Role.objects.get_or_create(code=RoleCode.SUPER_ADMIN, defaults={"description": "Super Administrator"})
            admin = User.objects.filter(email__iexact="admin@ku.ac.ug").first()
            if not admin:
                admin = User.objects.create_superuser(
                    email="admin@ku.ac.ug",
                    password=DEFAULT_ADMIN_PASSWORD,
                    full_name="KU System Administrator",
                )
                UserRole.objects.get_or_create(user=admin, role=super_role)
                self.stdout.write(self.style.SUCCESS("Created admin@ku.ac.ug with password AdminPass12345!"))
            else:
                admin.set_password(DEFAULT_ADMIN_PASSWORD)
                admin.is_active = True
                admin.is_staff = True
                admin.is_superuser = True
                admin.failed_login_count = 0
                admin.locked_until = None
                admin.must_change_password = False
                admin.save()
                UserRole.objects.get_or_create(user=admin, role=super_role)
                self.stdout.write(self.style.SUCCESS("Updated admin@ku.ac.ug password to AdminPass12345! and unlocked account."))

            # 2. Synchronize all student passwords to student123
            students = StudentProfile.objects.select_related("user").all()
            stu_count = 0
            for sp in students:
                sp.user.set_password(DEFAULT_STUDENT_PASSWORD)
                sp.user.is_active = True
                sp.user.failed_login_count = 0
                sp.user.locked_until = None
                sp.user.must_change_password = False
                sp.user.save()
                stu_count += 1
            self.stdout.write(self.style.SUCCESS(f"Synchronized {stu_count} student accounts to 'student123'."))

            # 3. Synchronize all lecturer passwords to staff123
            lecturers = LecturerProfile.objects.select_related("user").all()
            lec_count = 0
            for lp in lecturers:
                lp.user.set_password(DEFAULT_STAFF_PASSWORD)
                lp.user.is_active = True
                lp.user.failed_login_count = 0
                lp.user.locked_until = None
                lp.user.must_change_password = False
                lp.user.save()
                lec_count += 1
            self.stdout.write(self.style.SUCCESS(f"Synchronized {lec_count} lecturer accounts to 'staff123'."))
