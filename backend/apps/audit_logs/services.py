"""Single entry point for writing audit events. Never put secrets (passwords, tokens) in metadata."""
from rest_framework.throttling import BaseThrottle

from .models import AuditEvent

FORBIDDEN_KEYS = {"password", "old_password", "new_password", "token", "refresh", "access", "secret"}


def client_ip(request):
    if request is None:
        return None
    return BaseThrottle().get_ident(request) or None


def record(*, action, request=None, actor=None, actor_label="", target=None, outcome=AuditEvent.Outcome.SUCCESS, metadata=None):
    meta = {k: v for k, v in (metadata or {}).items() if k.lower() not in FORBIDDEN_KEYS}
    if actor is None and request is not None and getattr(request, "user", None) is not None and request.user.is_authenticated:
        actor = request.user
    if actor is not None and not actor_label:
        actor_label = actor.email
    return AuditEvent.objects.create(
        actor=actor,
        actor_label=actor_label[:254],
        action=action,
        target_type=target.__class__.__name__ if target is not None else "",
        target_id=str(target.pk) if target is not None else "",
        outcome=outcome,
        ip_address=client_ip(request),
        metadata=meta,
    )
