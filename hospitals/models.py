from django.db import models
from django.utils.translation import gettext_lazy as _


class Hospital(models.Model):
    """A hospital using HOSFLOW.

    Each hospital has its own installation, so there is normally one row.
    Linking records to it, instead of hard-coding a name, lets the same code
    be installed at another hospital.
    """

    name = models.CharField(_('name'), max_length=200, unique=True)
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)

    class Meta:
        verbose_name = _('hospital')
        verbose_name_plural = _('hospitals')
        ordering = ['name']

    def __str__(self):
        return self.name
