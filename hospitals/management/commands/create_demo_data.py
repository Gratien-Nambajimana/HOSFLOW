import secrets

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from hospitals.models import Hospital, Room, Service
from navigation.models import Directions
from notifications.models import Announcement
from patients.models import Patient
from patients.services import register_patient
from queues.services import issue_ticket

STAFF = [
    ('demo_reception', User.Role.RECEPTIONIST, []),
    ('demo_nurse', User.Role.NURSE, ['Consultation', 'Laboratory']),
    ('demo_doctor', User.Role.DOCTOR, ['Consultation']),
    ('demo_pharmacy', User.Role.SERVICE_STAFF, ['Pharmacy']),
    ('demo_admin', User.Role.ADMINISTRATOR, []),
]
PATIENTS = [('Demo', 'Alpha', 'rw'), ('Demo', 'Bravo', 'en'), ('Demo', 'Charlie', 'fr')]


class Command(BaseCommand):
    help = 'Add invented staff, rooms and patients for trying HOSFLOW.'

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('Demo data is only for development (DEBUG=True).')
        if User.objects.filter(username='demo_reception').exists():
            raise CommandError('Demo data already exists.')

        if not Hospital.objects.exists():
            Hospital.objects.create(name='Demo Hospital')
        call_command('create_default_services', stdout=self.stdout, stderr=self.stderr)
        hospital = Hospital.objects.get()
        services = {s.name: s for s in Service.objects.filter(hospital=hospital)}

        for i, name in enumerate(['Consultation', 'Laboratory', 'Pharmacy'], start=1):
            service = services[name]
            Room.objects.get_or_create(
                hospital=hospital, name=f'Room {i}', defaults={'service': service}
            )
            Directions.objects.get_or_create(service=service, defaults={
                'place': f'Building A, door {i}',
                'steps': f'Walk straight from the entrance.\nStop at door {i}.',
            })
        Announcement.objects.get_or_create(
            hospital=hospital, text='Please keep your ticket with you.',
            defaults={'text_fr': 'Veuillez garder votre ticket avec vous.'},
        )

        # A new password each time: a fixed one would be known to everybody.
        password = secrets.token_urlsafe(9)
        for username, role, names in STAFF:
            user = User.objects.create_user(
                username, password=password, role=role, hospital=hospital
            )
            user.services.set([services[name] for name in names])

        reception = User.objects.get(username='demo_reception')
        for family, given, language in PATIENTS:
            patient = register_patient(
                Patient(family_name=family, given_name=given, preferred_language=language),
                reception,
            )
            issue_ticket(reception, patient.pk, services['Consultation'])

        names = ', '.join(username for username, _role, _services in STAFF)
        self.stdout.write(f'\nAccounts: {names}\nPassword for all: {password}')
        self.stdout.write('Write it down: it is not shown again.')
