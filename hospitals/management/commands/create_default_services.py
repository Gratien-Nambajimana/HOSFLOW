from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from hospitals.models import Hospital, Service

DEFAULT_SERVICES = [
    # ticket letter, English, Kinyarwanda, French
    ('A', 'Consultation', 'Kwisuzumisha', 'Consultation'),
    ('B', 'Laboratory', 'Laboratwari', 'Laboratoire'),
    ('C', 'Pharmacy', 'Farumasi', 'Pharmacie'),
]


class Command(BaseCommand):
    help = 'Add the first services to a new hospital. Safe to run again.'

    def handle(self, *args, **options):
        try:
            hospital = Hospital.objects.get()
        except Hospital.DoesNotExist:
            raise CommandError('Add the hospital in /admin/ first.')
        except Hospital.MultipleObjectsReturned:
            raise CommandError('This command expects exactly one hospital.')

        for letter, name, name_rw, name_fr in DEFAULT_SERVICES:
            try:
                with transaction.atomic():
                    service, created = Service.objects.get_or_create(
                        hospital=hospital,
                        name=name,
                        defaults={
                            'ticket_letter': letter,
                            'name_rw': name_rw,
                            'name_fr': name_fr,
                        },
                    )
            except IntegrityError:
                self.stderr.write(f'{name}: skipped, letter {letter} is already used')
                continue
            self.stdout.write(f'{service}: {"added" if created else "already exists"}')
