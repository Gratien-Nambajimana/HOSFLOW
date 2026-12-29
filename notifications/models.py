from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Announcement(models.Model):
    """A general message on the waiting-room screen. Never about one patient."""

    hospital = models.ForeignKey(
        'hospitals.Hospital',
        verbose_name=_('hospital'),
        on_delete=models.CASCADE,
        related_name='announcements',
    )
    text = models.CharField(
        _('text'),
        max_length=200,
        help_text=_('Everyone can read this. Never write about a patient.'),
    )
    text_rw = models.CharField(_('text in Kinyarwanda'), max_length=200, blank=True)
    text_fr = models.CharField(_('text in French'), max_length=200, blank=True)
    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('announcement')
        verbose_name_plural = _('announcements')
        ordering = ['pk']

    def __str__(self):
        return self.text

    @property
    def all_texts(self):
        return [t for t in (self.text_rw, self.text, self.text_fr) if t]


class SmsMessage(models.Model):
    """One SMS that is waiting, sent or given up.

    It holds no phone number and no text: both are read from the patient at
    the moment of sending, so there is no second copy to protect.
    """

    class Kind(models.TextChoices):
        TICKET = 'ticket', _('Ticket given')
        SOON = 'soon', _('Turn is near')

    class Status(models.TextChoices):
        PENDING = 'pending', _('To be sent')
        SENDING = 'sending', _('Being sent')
        SENT = 'sent', _('Sent')
        FAILED = 'failed', _('Failed')
        DROPPED = 'dropped', _('No longer needed')

    ticket = models.ForeignKey(
        'queues.Ticket',
        verbose_name=_('ticket'),
        on_delete=models.PROTECT,
        related_name='sms_messages',
    )
    kind = models.CharField(_('message'), max_length=10, choices=Kind.choices)
    status = models.CharField(
        _('status'), max_length=10, choices=Status.choices, default=Status.PENDING
    )
    attempts = models.PositiveSmallIntegerField(_('attempts'), default=0)
    next_attempt_at = models.DateTimeField(_('next attempt'), default=timezone.now)
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    sent_at = models.DateTimeField(_('sent at'), null=True, blank=True)

    class Meta:
        verbose_name = _('SMS message')
        verbose_name_plural = _('SMS messages')
        ordering = ['-created_at', '-pk']
        constraints = [
            models.UniqueConstraint(
                fields=['ticket', 'kind'], name='one_sms_of_each_kind'
            ),
        ]
        indexes = [
            models.Index(fields=['status', 'next_attempt_at'], name='sms_due_idx'),
        ]

    def __str__(self):
        return f'{self.ticket} {self.kind}'
