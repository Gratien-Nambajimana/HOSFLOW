import datetime
from unittest import mock

from django.db import IntegrityError, transaction
from django.urls import reverse

from audit.models import AuditLog
from hospitals.models import Service
from patients.models import Patient
from patients.tests.base import PatientTestCase, User

from .models import Ticket, Visit
from .services import issue_ticket
from .texts import TICKET_TEXTS


def give(patient):
    return reverse('queues:ticket_create', args=[patient.pk])


class QueueTestCase(PatientTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.consultation = Service.objects.create(
            hospital=cls.hospital, name='Consultation', name_rw='Izina-rw',
            name_fr='Nom-fr', ticket_letter='A',
        )
        cls.laboratory = Service.objects.create(
            hospital=cls.hospital, name='Laboratory', ticket_letter='B'
        )
        cls.other_service = Service.objects.create(
            hospital=cls.other_hospital, name='Consultation', ticket_letter='A'
        )

    def setUp(self):
        self.patient = self.register(phone='+250788123456')
        self.second = self.register(family_name='Another', given_name='Person')

    def issue(self, patient=None, service=None, user=None):
        return issue_ticket(
            user or self.receptionist,
            (patient or self.patient).pk,
            service or self.consultation,
        )

    def on(self, date):
        return mock.patch('queues.services.timezone.localdate', return_value=date)


class IssueTicketTests(QueueTestCase):
    def test_each_service_counts_separately(self):
        references = [
            self.issue()[0].reference,
            self.issue(self.second)[0].reference,
            self.issue(service=self.laboratory)[0].reference,
        ]
        self.assertEqual(references, ['A-001', 'A-002', 'B-001'])

    def test_several_tickets_belong_to_one_visit(self):
        self.issue()
        self.issue(service=self.laboratory)
        self.assertEqual(Visit.objects.get().tickets.count(), 2)

    def test_numbers_restart_each_day(self):
        with self.on(datetime.date(2030, 1, 1)):
            self.issue()
            self.issue(self.second)
        with self.on(datetime.date(2030, 1, 2)):
            # Yesterday's ticket was never closed and must not block today.
            ticket, created = self.issue()
        self.assertTrue(created)
        self.assertEqual(ticket.reference, 'A-001')
        self.assertEqual(Visit.objects.filter(patient=self.patient).count(), 2)

    def test_open_ticket_is_returned_again(self):
        ticket, _ = self.issue()
        for status in Ticket.OPEN_STATUSES:
            Ticket.objects.update(status=status)
            with self.subTest(status=status):
                self.assertEqual(self.issue(), (ticket, False))

    def test_new_ticket_after_finishing_or_missing(self):
        for number, status in enumerate(['finished', 'missed'], start=2):
            self.issue()
            Ticket.objects.update(status=status)
            self.assertEqual(self.issue()[0].number, number)

    def test_database_refuses_two_open_tickets(self):
        ticket, _ = self.issue()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Ticket.objects.create(
                hospital=self.hospital, visit=ticket.visit, service=ticket.service,
                date=ticket.date, letter='A', number=99, created_by=self.receptionist,
            )

    def test_hospitals_count_separately(self):
        self.issue()
        patient = self.register(user=self.other_receptionist)
        ticket, _ = self.issue(patient, self.other_service, self.other_receptionist)
        self.assertEqual(ticket.reference, 'A-001')

    def test_changing_the_letter_keeps_old_tickets(self):
        ticket, _ = self.issue()
        self.consultation.ticket_letter = 'Z'
        self.consultation.save()
        ticket.refresh_from_db()
        self.assertEqual(ticket.reference, 'A-001')
        self.assertEqual(self.issue(self.second)[0].reference, 'Z-001')

    def test_only_a_new_ticket_is_logged(self):
        ticket, _ = self.issue()
        self.issue()
        entry = AuditLog.objects.get(record_type='queues.ticket')
        self.assertEqual(
            (entry.user, entry.action, entry.record_id),
            (self.receptionist, 'created', ticket.pk),
        )

    def test_unreachable_patients_are_refused(self):
        with self.assertRaises(Patient.DoesNotExist):
            self.issue(user=self.other_receptionist, service=self.other_service)
        Patient.objects.filter(pk=self.patient.pk).update(is_active=False)
        with self.assertRaises(Patient.DoesNotExist):
            self.issue()
        self.assertFalse(Visit.objects.exists())


class TicketPageTests(QueueTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.receptionist)

    def post(self, service=None, patient=None):
        return self.client.post(
            give(patient or self.patient),
            {'service': (service or self.consultation).pk},
        )

    def test_give_a_ticket_from_the_patient_page(self):
        page = self.client.get(reverse('patients:detail', args=[self.patient.pk]))
        self.assertContains(page, give(self.patient))
        response = self.post()
        ticket = Ticket.objects.get()
        self.assertRedirects(response, reverse('queues:ticket', args=[ticket.pk]))
        self.assertContains(self.client.get(give(self.patient)), 'A-001')

    def test_double_click_gives_one_ticket(self):
        self.post()
        response = self.client.post(
            give(self.patient), {'service': self.consultation.pk}, follow=True
        )
        self.assertContains(response, 'already has a ticket')
        self.assertEqual(Ticket.objects.count(), 1)

    def test_ticket_does_not_say_who_the_patient_is(self):
        response = self.client.get(self.post().url)
        self.assertContains(response, 'A-001')
        for private in ('Testfamily', 'Testgiven', '788123456', self.patient.reference):
            self.assertNotContains(response, private)

    def test_ticket_uses_the_patients_language(self):
        url = self.post().url
        names = {'rw': 'Izina-rw', 'en': 'Consultation', 'fr': 'Nom-fr'}
        for language, name in names.items():
            Patient.objects.update(preferred_language=language)
            with self.subTest(language=language):
                response = self.client.get(url)
                self.assertContains(response, name)
                self.assertContains(response, TICKET_TEXTS[language]['wait'])

    def test_every_patient_language_has_ticket_texts(self):
        self.assertEqual(set(TICKET_TEXTS), set(Patient.Language.values))

    def test_closed_missing_or_foreign_service_is_refused(self):
        self.laboratory.is_active = False
        self.laboratory.save()
        for value in (self.laboratory.pk, self.other_service.pk, '', 'x'):
            with self.subTest(value=value):
                response = self.client.post(give(self.patient), {'service': value})
                self.assertIn('service', response.context['form'].errors)
        self.assertFalse(Ticket.objects.exists())

    def test_other_hospital_gets_not_found(self):
        url = self.post().url
        self.client.force_login(self.other_receptionist)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(give(self.patient)).status_code, 404)
        self.assertEqual(self.post(self.other_service).status_code, 404)

    def test_only_receptionists_and_nurses(self):
        url = self.post().url
        self.client.logout()
        self.assertRedirects(self.client.get(url), f'/login/?next={url}')
        for role, status in (
            (User.Role.NURSE, 200),
            (User.Role.ADMINISTRATOR, 403),
        ):
            with self.subTest(role=role):
                self.client.force_login(self.staff(f'user-{role}', role))
                self.assertEqual(self.client.get(url).status_code, status)
                self.assertEqual(self.client.get(give(self.patient)).status_code, status)
                self.assertEqual(
                    self.post().status_code, 302 if status == 200 else 403
                )

    def test_doctors_can_print_a_ticket_but_not_open_the_patient(self):
        url = self.post().url
        self.client.force_login(self.staff('doctor', User.Role.DOCTOR))
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(give(self.patient)).status_code, 403)
        self.assertEqual(self.post().status_code, 403)

    def test_no_open_service_shows_an_explanation(self):
        Service.objects.update(is_active=False)
        self.assertContains(self.client.get(give(self.patient)), 'No service is open')
