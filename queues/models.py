from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from patients.models import Patient


class Visit(models.Model):
    """One patient's day at the hospital. It can include several tickets."""

    # Empty when the hospital uses "queue only": nobody knows who it is.
    patient = models.ForeignKey(
        Patient,
        verbose_name=_('patient'),
        on_delete=models.PROTECT,
        related_name='visits',
        null=True,
        blank=True,
    )
    # Used only without a patient, who has a preferred language of their own.
    ticket_language = models.CharField(
        _('ticket language'), max_length=2, choices=Patient.Language.choices, blank=True
    )
    # Identifies one opened form, so a double click cannot give two tickets.
    form_token = models.UUIDField(null=True, unique=True, editable=False)
    date = models.DateField(_('date'))

    class Meta:
        verbose_name = _('visit')
        verbose_name_plural = _('visits')
        ordering = ['-date']
        constraints = [
            models.UniqueConstraint(
                fields=['patient', 'date'], name='one_visit_per_patient_per_day'
            ),
        ]

    def __str__(self):
        return f'{self.patient or "–"} {self.date}'

    @property
    def language(self):
        return self.patient.preferred_language if self.patient else self.ticket_language

    @property
    def language_name(self):
        return Patient.Language(self.language).label


class Ticket(models.Model):
    """One place in one queue, such as A-042."""

    class Status(models.TextChoices):
        WAITING = 'waiting', _('Waiting')
        CALLED = 'called', _('Called')
        SERVING = 'serving', _('Being served')
        FINISHED = 'finished', _('Finished')
        MISSED = 'missed', _('Did not come')
        CANCELLED = 'cancelled', _('Cancelled')

    OPEN_STATUSES = [Status.WAITING, Status.CALLED, Status.SERVING]

    hospital = models.ForeignKey(
        'hospitals.Hospital',
        verbose_name=_('hospital'),
        on_delete=models.PROTECT,
        related_name='tickets',
    )
    visit = models.ForeignKey(
        Visit,
        verbose_name=_('visit'),
        on_delete=models.PROTECT,
        related_name='tickets',
    )
    service = models.ForeignKey(
        'hospitals.Service',
        verbose_name=_('service'),
        on_delete=models.PROTECT,
        related_name='tickets',
    )
    date = models.DateField(_('date'))
    # Copied from the service: a printed ticket must stay correct even if the
    # service is given another letter later.
    letter = models.CharField(_('letter'), max_length=1)
    number = models.PositiveIntegerField(_('number'))
    status = models.CharField(
        _('status'), max_length=10, choices=Status.choices, default=Status.WAITING
    )
    # Set only by a nurse or doctor. Software must never decide this.
    is_urgent = models.BooleanField(_('urgent'), default=False)
    room = models.ForeignKey(
        'hospitals.Room',
        verbose_name=_('room'),
        on_delete=models.PROTECT,
        related_name='tickets',
        null=True,
        blank=True,
    )
    called_at = models.DateTimeField(_('first called at'), null=True, blank=True)
    # Changes when the patient is called again, so the screen shows it again.
    announced_at = models.DateTimeField(_('last called at'), null=True, blank=True)
    started_at = models.DateTimeField(_('started at'), null=True, blank=True)
    finished_at = models.DateTimeField(_('finished at'), null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_('issued by'),
        on_delete=models.PROTECT,
        related_name='+',
    )
    created_at = models.DateTimeField(_('issued at'), auto_now_add=True)

    class Meta:
        verbose_name = _('ticket')
        verbose_name_plural = _('tickets')
        ordering = ['created_at', 'pk']
        constraints = [
            models.UniqueConstraint(
                fields=['hospital', 'date', 'letter', 'number'],
                name='unique_ticket_per_day',
            ),
            models.UniqueConstraint(
                fields=['visit', 'service'],
                condition=Q(status__in=['waiting', 'called', 'serving']),
                name='one_open_ticket_per_service',
            ),
            models.UniqueConstraint(
                fields=['room', 'date'],
                condition=Q(status__in=['called', 'serving']),
                name='one_patient_per_room',
            ),
        ]

    @property
    def reference(self):
        return f'{self.letter}-{self.number:03d}'

    def __str__(self):
        return self.reference
