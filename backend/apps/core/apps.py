from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    label = "core"

    def ready(self):
        from django.db.backends.base.operations import BaseDatabaseOperations
        from django.db.backends.signals import connection_created

        _orig_execute_sql_flush = BaseDatabaseOperations.execute_sql_flush

        def _custom_execute_sql_flush(self, sql_list):
            if self.connection.vendor == "sqlite":
                tables = ["attendance_attendancerecordrevision", "audit_logs_auditevent"]
                with self.connection.cursor() as cur:
                    for t in tables:
                        cur.execute(f"DROP TRIGGER IF EXISTS {t}_no_update;")
                        cur.execute(f"DROP TRIGGER IF EXISTS {t}_no_delete;")
                try:
                    return _orig_execute_sql_flush(self, sql_list)
                finally:
                    with self.connection.cursor() as cur:
                        for t in tables:
                            cur.execute(
                                f"CREATE TRIGGER IF NOT EXISTS {t}_no_update BEFORE UPDATE ON {t} BEGIN SELECT RAISE(ABORT, '{t} rows are append-only'); END;"
                            )
                            cur.execute(
                                f"CREATE TRIGGER IF NOT EXISTS {t}_no_delete BEFORE DELETE ON {t} BEGIN SELECT RAISE(ABORT, '{t} rows are append-only'); END;"
                            )
            return _orig_execute_sql_flush(self, sql_list)

        BaseDatabaseOperations.execute_sql_flush = _custom_execute_sql_flush

        def _configure_sqlite(sender, connection, **kwargs):
            if connection.vendor == "sqlite":
                with connection.cursor() as cursor:
                    cursor.execute("PRAGMA busy_timeout = 60000;")

        connection_created.connect(_configure_sqlite)
