from django.db import migrations

ROLES = [
    ("SUPER_ADMIN", "Super Administrator"),
    ("ACADEMIC_ADMIN", "Academic / Department Administrator"),
    ("LECTURER", "Lecturer"),
    ("STUDENT", "Student"),
    ("AUDIT_REVIEWER", "Privacy / Audit Reviewer"),
]


def seed(apps, schema_editor):
    Role = apps.get_model("accounts", "Role")
    for code, desc in ROLES:
        Role.objects.get_or_create(code=code, defaults={"description": desc})


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
