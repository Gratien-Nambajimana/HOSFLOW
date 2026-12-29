from django.contrib.auth import get_user_model
from django.test import TestCase

from hospitals.models import Hospital
from patients.models import Patient
from patients.services import register_patient

User = get_user_model()


class PatientTestCase(TestCase):
    """Two hospitals and invented staff, shared by all patient tests."""

    @classmethod
    def setUpTestData(cls):
        cls.hospital = Hospital.objects.create(name='Test Hospital A')
        cls.other_hospital = Hospital.objects.create(name='Test Hospital B')
        cls.receptionist = cls.staff('reception-a', User.Role.RECEPTIONIST)
        cls.other_receptionist = cls.staff(
            'reception-b', User.Role.RECEPTIONIST, cls.other_hospital
        )

    @classmethod
    def staff(cls, username, role, hospital=None):
        return User.objects.create_user(
            username, role=role, hospital=hospital or cls.hospital
        )

    def register(self, user=None, reviewed=(), **fields):
        fields = {'family_name': 'Testfamily', 'given_name': 'Testgiven'} | fields
        return register_patient(Patient(**fields), user or self.receptionist, reviewed)

    def form_data(self, **changes):
        return {
            'family_name': 'Testfamily',
            'given_name': 'Testgiven',
            'date_of_birth': '1990-05-17',
            'sex': 'female',
            'phone': '0788 123 456',
            'preferred_language': 'rw',
        } | changes
