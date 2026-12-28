from django.db import IntegrityError
from django.test import TestCase

from .models import Hospital


class HospitalTests(TestCase):
    def test_shows_its_name(self):
        self.assertEqual(str(Hospital(name='Test Hospital')), 'Test Hospital')

    def test_name_must_be_unique(self):
        Hospital.objects.create(name='Test Hospital')
        with self.assertRaises(IntegrityError):
            Hospital.objects.create(name='Test Hospital')
