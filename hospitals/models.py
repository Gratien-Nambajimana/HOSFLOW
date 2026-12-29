from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class Hospital(models.Model):
    """A hospital using HOSFLOW.

    Each hospital has its own installation, so there is normally one row.
    Linking records to it, instead of hard-coding a name, lets the same code
    be installed at another hospital.
    """

    name = models.CharField(_('name'), max_length=200, unique=True)
    registers_patients = models.BooleanField(
        _('register patients'),
        default=True,
        help_text=_(
            'Untick for "queue only": tickets are given without asking who the '
            'patient is. Existing patient records are kept but cannot be opened.'
        ),
    )
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)

    class Meta:
        verbose_name = _('hospital')
        verbose_name_plural = _('hospitals')
        ordering = ['name']

    def __str__(self):
        return self.name


class Service(models.Model):
    """Something patients queue for, such as Consultation.

    To close a service, make it inactive, so that old tickets stay readable.
    """

    hospital = models.ForeignKey(
        Hospital,
        verbose_name=_('hospital'),
        on_delete=models.PROTECT,
        related_name='services',
    )
    name = models.CharField(_('name'), max_length=100)
    name_rw = models.CharField(_('name in Kinyarwanda'), max_length=100, blank=True)
    name_fr = models.CharField(_('name in French'), max_length=100, blank=True)
    ticket_letter = models.CharField(
        _('ticket letter'),
        max_length=1,
        validators=[RegexValidator(r'^[A-Z]\Z', _('Use one capital letter, A to Z.'))],
        help_text=_('Tickets for this service start with this letter, such as A-042.'),
    )
    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('service')
        verbose_name_plural = _('services')
        ordering = ['ticket_letter']
        constraints = [
            models.UniqueConstraint(
                fields=['hospital', 'name'], name='unique_service_name'
            ),
            models.UniqueConstraint(
                fields=['hospital', 'ticket_letter'], name='unique_ticket_letter'
            ),
        ]

    def __str__(self):
        return f'{self.ticket_letter} – {self.name}'

    def name_in(self, language):
        """The name in "rw" or "fr", or the main name if it is not filled in."""
        return {'rw': self.name_rw, 'fr': self.name_fr}.get(language) or self.name


class Room(models.Model):
    """Where patients of one service are called to. Shown on public screens."""

    hospital = models.ForeignKey(
        Hospital,
        verbose_name=_('hospital'),
        on_delete=models.PROTECT,
        related_name='rooms',
    )
    service = models.ForeignKey(
        Service,
        verbose_name=_('service'),
        on_delete=models.PROTECT,
        related_name='rooms',
    )
    name = models.CharField(
        _('name'),
        max_length=30,
        help_text=_(
            'Everyone in the waiting room sees this. Use a neutral name such as '
            '"Room 3", never the name of an illness.'
        ),
    )
    is_active = models.BooleanField(_('active'), default=True)

    class Meta:
        verbose_name = _('room')
        verbose_name_plural = _('rooms')
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['hospital', 'name'], name='unique_room_name'
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        if (
            self.service_id
            and self.hospital_id
            and self.service.hospital_id != self.hospital_id
        ):
            raise ValidationError(
                {'service': _('Choose a service of the same hospital.')}
            )
