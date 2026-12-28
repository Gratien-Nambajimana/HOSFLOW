from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    """A person who logs in to HOSFLOW. Patients never have accounts."""

    class Role(models.TextChoices):
        RECEPTIONIST = 'receptionist', _('Receptionist')
        NURSE = 'nurse', _('Nurse')
        DOCTOR = 'doctor', _('Doctor')
        ADMINISTRATOR = 'administrator', _('Administrator')

    # PROTECT: a hospital cannot be deleted while it still has staff.
    hospital = models.ForeignKey(
        'hospitals.Hospital',
        verbose_name=_('hospital'),
        on_delete=models.PROTECT,
        related_name='staff',
        null=True,
        blank=True,
    )
    role = models.CharField(
        _('role'), max_length=20, choices=Role.choices, blank=True
    )

    class Meta(AbstractUser.Meta):
        constraints = [
            # Superusers are technical accounts that set up the system, so
            # only they may exist without a hospital and role.
            models.CheckConstraint(
                condition=Q(is_superuser=True)
                | (Q(hospital__isnull=False) & ~Q(role='')),
                name='staff_have_hospital_and_role',
                violation_error_message=_(
                    'Staff members must have a hospital and a role.'
                ),
            ),
        ]
