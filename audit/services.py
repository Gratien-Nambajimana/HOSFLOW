from .models import AuditLog


def record(user, action, target, record_id=None, changed_fields=(), reason=''):
    """Add one entry to the audit log. Pass field names, never their values.

    `target` is a model, or the name of a page for a refused attempt.
    """
    return AuditLog.objects.create(
        user=user,
        action=action,
        record_type=target if isinstance(target, str) else target._meta.label_lower,
        record_id=record_id,
        changed_fields=list(changed_fields),
        reason=reason,
    )
