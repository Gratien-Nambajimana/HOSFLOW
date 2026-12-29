from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class AuditLog(models.Model):
    """One line in the logbook: who did what, to which record, and when.

    Never store names, phone numbers or search words here. The record's ID is
    enough to trace an action.
    """

    class Action(models.TextChoices):
        CREATED = 'created', _('Created')
        VIEWED = 'viewed', _('Viewed')
        UPDATED = 'updated', _('Updated')
        SEARCHED = 'searched', _('Searched')
        HIDDEN = 'hidden', _('Hidden')
        RESTORED = 'restored', _('Restored')
        CALLED = 'called', _('Called')
        STARTED = 'started', _('Started')
        FINISHED = 'finished', _('Finished')
        MISSED = 'missed', _('Did not come')
        CANCELLED = 'cancelled', _('Cancelled')
        MARKED_URGENT = 'marked_urgent', _('Marked urgent')
        UNMARKED_URGENT = 'unmarked_urgent', _('Marked not urgent')
        LOGGED_IN = 'logged_in', _('Logged in')
        LOGGED_OUT = 'logged_out', _('Logged out')
        REFUSED = 'refused', _('Access refused')

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_('staff member'),
        on_delete=models.PROTECT,
        related_name='+',
    )
    action = models.CharField(_('action'), max_length=20, choices=Action.choices)
    record_type = models.CharField(_('record type'), max_length=100)
    # Empty for a search, which is not about one record.
    record_id = models.PositiveBigIntegerField(_('record ID'), null=True, blank=True)
    changed_fields = models.JSONField(_('changed fields'), default=list, blank=True)
    # A code chosen from a list, never free text, which could hold private details.
    reason = models.CharField(_('reason'), max_length=30, blank=True)
    created_at = models.DateTimeField(_('time'), auto_now_add=True)

    class Meta:
        verbose_name = _('audit entry')
        verbose_name_plural = _('audit entries')
        ordering = ['-created_at', '-pk']
        indexes = [
            models.Index(fields=['record_type', 'record_id'], name='audit_record_idx'),
        ]

    def __str__(self):
        return f'{self.action} {self.record_type} {self.record_id or ""}'.strip()

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise TypeError('Audit entries cannot be changed.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError('Audit entries cannot be deleted.')
