from django.db import models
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
