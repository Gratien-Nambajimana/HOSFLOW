from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver

from .models import AuditLog
from .services import record


@receiver(user_logged_in)
def log_login(sender, user, **kwargs):
    record(user, AuditLog.Action.LOGGED_IN, user, user.pk)


@receiver(user_logged_out)
def log_logout(sender, user, **kwargs):
    if user is not None:
        record(user, AuditLog.Action.LOGGED_OUT, user, user.pk)
