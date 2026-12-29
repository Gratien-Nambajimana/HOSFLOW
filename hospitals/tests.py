from io import StringIO

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Hospital, Room, Service


class HospitalTests(TestCase):
    def test_shows_its_name(self):
        self.assertEqual(str(Hospital(name='Test Hospital')), 'Test Hospital')

    def test_name_must_be_unique(self):
        Hospital.objects.create(name='Test Hospital')
        with self.assertRaises(IntegrityError):
            Hospital.objects.create(name='Test Hospital')


class ServiceAndRoomTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hospital = Hospital.objects.create(name='Test Hospital')
        cls.other_hospital = Hospital.objects.create(name='Other Hospital')
        cls.service = Service.objects.create(
            hospital=cls.hospital,
            name='Laboratory',
            name_fr='Laboratoire',
            ticket_letter='B',
        )

    def test_name_uses_the_language_or_falls_back(self):
        self.assertEqual(self.service.name_in('fr'), 'Laboratoire')
        self.assertEqual(self.service.name_in('rw'), 'Laboratory')
        self.assertEqual(self.service.name_in('en'), 'Laboratory')

    def test_two_services_cannot_share_a_letter(self):
        with self.assertRaises(IntegrityError):
            Service.objects.create(
                hospital=self.hospital, name='Pharmacy', ticket_letter='B'
            )

    def test_other_hospital_can_use_the_same_letter(self):
        Service.objects.create(
            hospital=self.other_hospital, name='Laboratory', ticket_letter='B'
        )

    def test_letter_must_be_one_capital(self):
        for letter in ('b', '1', '', 'É', 'BB'):
            service = Service(hospital=self.hospital, name='X', ticket_letter=letter)
            with self.subTest(letter=letter), self.assertRaises(ValidationError):
                service.full_clean()

    def test_two_rooms_cannot_share_a_name(self):
        room = {'hospital': self.hospital, 'service': self.service, 'name': 'Room 3'}
        Room.objects.create(**room)
        with self.assertRaises(IntegrityError):
            Room.objects.create(**room)

    def test_room_and_service_must_be_in_the_same_hospital(self):
        room = Room(hospital=self.other_hospital, service=self.service, name='Room 3')
        with self.assertRaises(ValidationError) as caught:
            room.full_clean()
        self.assertIn('service', caught.exception.message_dict)

    def test_service_with_rooms_cannot_be_deleted(self):
        Room.objects.create(
            hospital=self.hospital, service=self.service, name='Room 3'
        )
        with self.assertRaises(ProtectedError):
            self.service.delete()

    def test_superuser_can_add_a_room_in_the_admin(self):
        self.client.force_login(get_user_model().objects.create_superuser('setup'))
        for page in ('service', 'room'):
            url = reverse(f'admin:hospitals_{page}_changelist')
            self.assertEqual(self.client.get(url).status_code, 200)
        data = {'hospital': self.hospital.pk, 'service': self.service.pk,
                'name': 'Room 3', 'is_active': 'on'}
        url = reverse('admin:hospitals_room_add')
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(self.client.post(url, data).status_code, 200)  # same name
        self.assertEqual(Room.objects.count(), 1)


class DefaultServicesTests(TestCase):
    def run_command(self):
        errors = StringIO()
        call_command('create_default_services', stdout=StringIO(), stderr=errors)
        return errors.getvalue()

    def test_adds_three_services_once(self):
        Hospital.objects.create(name='Test Hospital')
        self.run_command()
        self.run_command()
        self.assertEqual(
            list(Service.objects.values_list('ticket_letter', flat=True)),
            ['A', 'B', 'C'],
        )

    def test_keeps_existing_services(self):
        hospital = Hospital.objects.create(name='Test Hospital')
        Service.objects.create(hospital=hospital, name='Dental', ticket_letter='A')
        self.assertIn('Consultation: skipped', self.run_command())
        self.assertEqual(Service.objects.get(ticket_letter='A').name, 'Dental')
        self.assertEqual(Service.objects.count(), 3)

    def test_needs_a_hospital(self):
        with self.assertRaises(CommandError):
            self.run_command()


class DemoDataTests(TestCase):
    @override_settings(DEBUG=True)
    def test_creates_a_working_demo_once(self):
        output = StringIO()
        call_command('create_demo_data', stdout=output)
        User = get_user_model()
        password = output.getvalue().split('Password for all: ')[1].split()[0]
        self.assertTrue(User.objects.get(username='demo_nurse').check_password(password))
        self.assertEqual(Service.objects.get(ticket_letter='A').tickets.count(), 3)
        with self.assertRaises(CommandError):
            call_command('create_demo_data', stdout=output)

    def test_refused_on_a_real_server(self):
        with self.assertRaises(CommandError):
            call_command('create_demo_data', stdout=StringIO())
