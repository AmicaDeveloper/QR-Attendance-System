"""In-app notifications. Creation is deferred until the surrounding transaction commits (so rolled-back actions notify nobody)
and failures are logged, never raised, so a notification problem cannot break attendance recording."""
import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import Notification

log = logging.getLogger(__name__)
BATCH = 1000
Type = Notification.Type


def notify(recipients, type_, title, body="", payload=None, dedupe_key=None, dedupe_minutes=0):
    """Create one notification per recipient (ids or users). With dedupe_key/minutes, skip recipients who already got the same
    notification recently. Returns the number created."""
    ids = {getattr(r, "pk", r) for r in recipients}
    ids.discard(None)
    if not ids:
        return 0
    payload = dict(payload or {})
    if dedupe_key:
        payload["dedupe"] = dedupe_key
        if dedupe_minutes:
            since = timezone.now() - timedelta(minutes=dedupe_minutes)
            ids -= set(Notification.objects.filter(recipient_id__in=ids, type=type_, payload__dedupe=dedupe_key, created_at__gte=since).values_list("recipient_id", flat=True))
    rows = [Notification(recipient_id=i, type=type_, title=title[:200], body=body, payload=payload) for i in ids]
    Notification.objects.bulk_create(rows, batch_size=BATCH)
    return len(rows)


def notify_each(items, type_):
    """items: iterable of (user_id, title, body, payload) with individual content."""
    rows = [Notification(recipient_id=uid, type=type_, title=title[:200], body=body, payload=payload or {}) for uid, title, body, payload in items]
    Notification.objects.bulk_create(rows, batch_size=BATCH)
    return len(rows)


def later(fn):
    """Run fn after the current transaction commits (immediately in autocommit); swallow and log any error."""
    def run():
        try:
            fn()
        except Exception:  # noqa: BLE001
            log.exception("Notification failed")

    transaction.on_commit(run)
