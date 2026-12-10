from django.db import migrations

from apps.core.triggers import append_only


class Migration(migrations.Migration):
    dependencies = [("audit_logs", "0001_initial")]
    operations = [append_only("audit_logs_auditevent")]
