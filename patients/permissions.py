from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import UserPassesTestMixin
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache

Role = get_user_model().Role
PATIENT_ROLES = {Role.RECEPTIONIST, Role.NURSE}


def can_access_patients(user):
    return (
        user.is_authenticated
        and user.hospital_id is not None
        and user.role in PATIENT_ROLES
    )


@method_decorator(never_cache, name='dispatch')
class PatientAccessMixin(UserPassesTestMixin):
    """Visitors are sent to log in; staff without a suitable role get "403".

    never_cache stops the Back button from showing patients after logout.
    """

    def test_func(self):
        return can_access_patients(self.request.user)
