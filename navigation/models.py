from django.db import models
from django.utils.translation import gettext_lazy as _


class Directions(models.Model):
    """How to walk from the main entrance to a service.

    Everyone can read these. Only services with directions are listed, so
    leave out any service that should not be shown publicly.
    """

    service = models.OneToOneField(
        'hospitals.Service',
        verbose_name=_('service'),
        on_delete=models.CASCADE,
        related_name='directions',
    )
    place = models.CharField(
        _('place'), max_length=60, help_text=_('Short, such as "Building B, floor 1".')
    )
    steps = models.TextField(
        _('steps'), help_text=_('From the main entrance. Write one step on each line.')
    )
    steps_rw = models.TextField(_('steps in Kinyarwanda'), blank=True)
    steps_fr = models.TextField(_('steps in French'), blank=True)

    class Meta:
        verbose_name = _('directions')
        verbose_name_plural = _('directions')
        ordering = ['service']

    def __str__(self):
        return str(self.service)

    def steps_in(self, language):
        """The steps as a list, in "rw" or "fr", or in the main language."""
        text = {'rw': self.steps_rw, 'fr': self.steps_fr}.get(language) or self.steps
        return [line.strip() for line in text.splitlines() if line.strip()]
