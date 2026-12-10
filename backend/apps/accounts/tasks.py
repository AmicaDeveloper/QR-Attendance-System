import logging

from celery import shared_task

from .models import User

log = logging.getLogger(__name__)


@shared_task
def send_setup_email_task(user_id):
    from . import services

    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user is None:
        return
    try:
        services.send_password_reset_email(user, setup=True)
    except Exception:  # noqa: BLE001 - account creation must not fail because mail is down; admins can resend
        log.exception("Setup email failed for user %s", user_id)
