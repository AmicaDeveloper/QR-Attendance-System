"""Generic, safe CSV import: size/row limits, header validation, per-row savepoints, dry-run, all-or-nothing or skip-invalid.
The uploaded file is parsed in memory and never stored (it contains personal data)."""
import csv
import io

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2000


class ImportFailed(ValidationError):
    """Strict-mode failure. `payload` keeps the report's real types (DRF would stringify numbers and booleans)."""

    default_code = "import_failed"

    def __init__(self, payload):
        super().__init__(detail="Import failed. No records were created.")
        self.payload = payload


def parse_csv(upload, required_columns):
    if upload is None:
        raise ValidationError({"file": "A CSV file is required."})
    if upload.size > MAX_BYTES:
        raise ValidationError({"file": "File is too large (limit 2 MB)."})
    try:
        text = upload.read().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValidationError({"file": "File must be UTF-8 encoded CSV."})
    reader = csv.DictReader(io.StringIO(text))
    headers = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in required_columns if c not in headers]
    if missing:
        raise ValidationError({"file": f"Missing required column(s): {', '.join(missing)}."})
    reader.fieldnames = headers
    rows = []
    for i, raw in enumerate(reader, start=2):  # row 1 is the header
        row = {k: (v or "").strip() for k, v in raw.items() if k}
        if not any(row.values()):
            continue
        rows.append((i, row))
        if len(rows) > MAX_ROWS:
            raise ValidationError({"file": f"Too many rows (limit {MAX_ROWS})."})
    if not rows:
        raise ValidationError({"file": "The file contains no data rows."})
    return rows


def flatten(detail):
    """Turn DRF/Django validation detail into a list of 'field: message' strings."""
    out = []
    if isinstance(detail, dict):
        for key, val in detail.items():
            for msg in flatten(val):
                out.append(msg if key in ("non_field_errors", "detail") else f"{key}: {msg}")
    elif isinstance(detail, (list, tuple)):
        for item in detail:
            out.extend(flatten(item))
    else:
        out.append(str(detail))
    return out


def run_import(rows, handler, *, dry_run=False, skip_invalid=False):
    """Run handler(row) for each row inside savepoints. Returns a report dict; raises ImportFailed in strict mode."""
    created, errors = 0, []
    with transaction.atomic():
        for number, row in rows:
            try:
                with transaction.atomic():
                    handler(row)
                created += 1
            except ValidationError as exc:
                errors.extend({"row": number, "message": m} for m in flatten(exc.detail))
            except PermissionDenied:
                errors.append({"row": number, "message": "Outside your authorised scope."})
            except DjangoValidationError as exc:
                errors.extend({"row": number, "message": m} for m in exc.messages)
        if dry_run or (errors and not skip_invalid):
            transaction.set_rollback(True)  # discards writes and queued on_commit emails
    report = {
        "total_rows": len(rows),
        "valid_rows": created,
        "invalid_rows": len({e["row"] for e in errors}),
        "dry_run": dry_run,
        "imported": bool(created) and not dry_run and (skip_invalid or not errors),
        "errors": errors[:200],
        "errors_truncated": len(errors) > 200,
    }
    if errors and not dry_run and not skip_invalid:
        raise ImportFailed(report)
    return report
