import datetime
import unicodedata

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

MAX_AGE_YEARS = 130


def validate_name(value):
    """Allow letters in any language, plus spaces, hyphens, dots, apostrophes."""
    has_letter = any(c.isalpha() for c in value)
    if not has_letter or not all(c.isalpha() or c in " -.'’" for c in value):
        raise ValidationError(
            _('Use only letters, spaces, hyphens, dots and apostrophes.')
        )


def comparison_key(name):
    """Reduce a name to plain letters: "Émilien", "EMILIEN" become "emilien"."""
    letters = unicodedata.normalize('NFKD', name)
    return ''.join(c for c in letters if c.isalpha()).casefold()


class Patient(models.Model):
    """Who a person is. Never store diagnoses, results or urgency here."""

    class Sex(models.TextChoices):
        FEMALE = 'female', _('Female')
        MALE = 'male', _('Male')

    class Language(models.TextChoices):
        KINYARWANDA = 'rw', 'Ikinyarwanda'
        ENGLISH = 'en', 'English'
        FRENCH = 'fr', 'Français'

    class HideReason(models.TextChoices):
        DUPLICATE = 'duplicate', _('Duplicate of another record')
        MISTAKE = 'mistake', _('Registered by mistake')

    hospital = models.ForeignKey(
        'hospitals.Hospital',
        verbose_name=_('hospital'),
        on_delete=models.PROTECT,
        related_name='patients',
    )
    # Set by services.register_patient, shown to people as "P-000123".
    number = models.PositiveIntegerField(_('patient number'), editable=False)

    family_name = models.CharField(
        _('family name'), max_length=100, blank=True, validators=[validate_name]
    )
    given_name = models.CharField(
        _('given name'), max_length=100, blank=True, validators=[validate_name]
    )
    # Filled in by save(), so that searches ignore accents and capitals.
    family_name_key = models.CharField(max_length=400, blank=True, editable=False)
    given_name_key = models.CharField(max_length=400, blank=True, editable=False)
    is_unidentified = models.BooleanField(
        _('identity unknown'),
        default=False,
        help_text=_('For example, an unconscious patient. Names can be added later.'),
    )
    date_of_birth = models.DateField(_('date of birth'), null=True, blank=True)
    is_birth_date_estimated = models.BooleanField(
        _('date of birth is estimated'), default=False
    )
    sex = models.CharField(_('sex'), max_length=10, choices=Sex.choices, blank=True)
    phone = models.CharField(
        _('phone number'),
        max_length=16,
        blank=True,
        # International format. Rwandan numbers have 9 digits after +250.
        validators=[RegexValidator(r'^\+(250[0-9]{9}|(?!250)[1-9][0-9]{7,14})\Z')],
    )
    sms_consent = models.BooleanField(
        _('agrees to receive SMS'),
        default=False,
        help_text=_('Ask the patient first. Messages contain only the ticket number.'),
    )
    preferred_language = models.CharField(
        _('preferred language'),
        max_length=2,
        choices=Language.choices,
        default=Language.KINYARWANDA,
    )

    is_active = models.BooleanField(_('active'), default=True, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_('registered by'),
        on_delete=models.PROTECT,
        related_name='+',
        editable=False,
    )
    created_at = models.DateTimeField(_('registered at'), auto_now_add=True)
    # Goes up with every edit, to notice when two people edit at once.
    version = models.PositiveIntegerField(default=1, editable=False)
    # Identifies one opened form, so a double click cannot register twice.
    form_token = models.UUIDField(null=True, unique=True, editable=False)

    class Meta:
        verbose_name = _('patient')
        verbose_name_plural = _('patients')
        ordering = ['family_name', 'given_name', 'number']
        constraints = [
            models.UniqueConstraint(
                fields=['hospital', 'number'], name='unique_patient_number'
            ),
            models.CheckConstraint(
                condition=Q(is_unidentified=True)
                | (~Q(family_name='') & ~Q(given_name='')),
                name='identified_patient_has_names',
                violation_error_message=_(
                    'Enter both names, or mark the identity as unknown.'
                ),
            ),
        ]

    @property
    def reference(self):
        return f'P-{self.number:06d}'

    @property
    def full_name(self):
        return f'{self.family_name} {self.given_name}'.strip()

    def __str__(self):
        # The reference only, so a name never slips into a log.
        return self.reference

    def save(self, *args, update_fields=None, **kwargs):
        self.family_name_key = comparison_key(self.family_name)
        self.given_name_key = comparison_key(self.given_name)
        if update_fields is not None:
            update_fields = {*update_fields, 'family_name_key', 'given_name_key'}
        super().save(*args, update_fields=update_fields, **kwargs)

    def clean(self):
        errors = {}
        if self.is_unidentified and self.family_name and self.given_name:
            errors['is_unidentified'] = _(
                'Both names are filled in, so untick "identity unknown".'
            )
        if self.sms_consent and not self.phone:
            errors['sms_consent'] = _('Enter a phone number, or untick this box.')
        if self.date_of_birth:
            today = timezone.localdate()
            oldest = today - datetime.timedelta(days=MAX_AGE_YEARS * 366)
            if self.date_of_birth > today:
                errors['date_of_birth'] = _('The date of birth cannot be in the future.')
            elif self.date_of_birth < oldest:
                errors['date_of_birth'] = _('Check the year of birth.')
        elif self.is_birth_date_estimated:
            errors['date_of_birth'] = _('Enter the estimated date of birth.')
        if errors:
            raise ValidationError(errors)
