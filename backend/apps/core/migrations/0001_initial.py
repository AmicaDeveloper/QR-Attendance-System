import uuid
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="SiteBranding",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("key", models.CharField(default="default", max_length=32, unique=True)),
                ("logo", models.TextField(blank=True)),
                ("icon_192", models.TextField(blank=True)),
                ("icon_512", models.TextField(blank=True)),
                ("loading_text", models.CharField(default="QR Attendance system loading, please wait...", max_length=160)),
                ("launching_text", models.CharField(default="QR Attendance system for Kampala University launching, please wait...", max_length=160)),
                ("slide_interval_seconds", models.PositiveSmallIntegerField(default=6)),
            ],
            options={
                "verbose_name": "Site branding",
                "verbose_name_plural": "Site branding",
            },
        ),
        migrations.CreateModel(
            name="LoginSlide",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("title", models.CharField(blank=True, max_length=120)),
                ("image", models.TextField()),
                ("sort_order", models.PositiveSmallIntegerField(default=0)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={
                "ordering": ["sort_order", "created_at"],
            },
        ),
    ]
