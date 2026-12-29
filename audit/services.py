from .models import AuditLog


def record(user, action, model, record_id=None, changed_fields=(), reason=''):
    """Add one entry to the audit log. Pass field names, never their values."""
    return AuditLog.objects.create(
        user=user,
        action=action,
        record_type=model._meta.label_lower,
        record_id=record_id,
        changed_fields=list(changed_fields),
        reason=reason,
    )
