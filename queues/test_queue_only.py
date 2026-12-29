"""The "queue only" mode: tickets without patients."""

import uuid

from django.core.exceptions import PermissionDenied
from django.urls import reverse

from audit.models import AuditLog
from notifications.models import SmsMessage
from notifications.sms import plan_messages
from patients.models import Patient

from . import services
from .models import Ticket, Visit
from .test_calling import ROOM, CallingTestCase, User, action

QUICK = reverse('queues:quick_ticket')


class QueueOnlyTests(CallingTestCase):
    def setUp(self):
        super().setUp()  # A-001 and A-002 belong to registered patients
        self.switch(False)
        self.client.force_login(self.receptionist)

    def switch(self, registers_patients):
        self.hospital.registers_patients = registers_patients
        self.hospital.save()
        for name in ('receptionist', 'doctor'):
            setattr(self, name, User.objects.get(pk=getattr(self, name).pk))

    def give(self, service=None, **data):
        data = {'service': (service or self.consultation).pk, 'language': 'rw'} | data
        return self.client.post(QUICK, data)

    def test_one_click_gives_a_ticket_without_a_patient(self):
        self.assertRedirects(self.client.get('/'), QUICK)
        patients = Patient.objects.count()
        page = self.client.get(self.give(language='fr').url)
        self.assertContains(page, 'A-003')
        self.assertContains(page, 'Nom-fr')
        self.assertIsNone(Ticket.objects.get(number=3).visit.patient)
        self.assertEqual(Patient.objects.count(), patients)

    def test_double_click_gives_one_ticket(self):
        token = self.client.get(QUICK).context['form_token']
        first = self.give(form_token=token)
        self.assertEqual(self.give(form_token=token).url, first.url)
        self.assertEqual(Ticket.objects.count(), 3)

    def test_reused_form_for_another_service_gives_a_new_ticket(self):
        token = uuid.uuid4()
        self.give(form_token=token)
        self.give(self.laboratory, form_token=token)
        self.give(form_token='nonsense')
        self.assertEqual(Ticket.objects.count(), 5)

    def test_bad_choices_are_refused(self):
        self.laboratory.is_active = False
        self.laboratory.save()
        for data in ({'service': self.laboratory.pk}, {'service': self.other_service.pk},
                     {'service': ''}, {'language': 'de'}):
            with self.subTest(data=data):
                full = {'service': self.consultation.pk, 'language': 'rw'} | data
                self.assertEqual(self.client.post(QUICK, full).status_code, 200)
        self.assertEqual(Ticket.objects.count(), 2)

    def test_patient_pages_are_closed(self):
        pk = self.patient.pk
        for url in (
            reverse('patients:search'), reverse('patients:create'),
            reverse('patients:detail', args=[pk]), reverse('patients:update', args=[pk]),
            reverse('patients:hide', args=[pk]), reverse('queues:ticket_create', args=[pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url, {}).status_code, 403)

    def test_whole_visit_without_names(self):
        self.give()
        self.client.force_login(self.doctor)
        self.client.post(reverse('queues:room_choose'), {'room': self.room.pk})
        page = self.client.get(ROOM)
        self.assertContains(page, 'A-003')
        for private in ('Testfamily', 'Another', 'Name'):
            self.assertNotContains(page, private)
        ticket = Ticket.objects.get(number=3)
        self.client.post(action('urgent'), {'ticket': ticket.pk})
        self.client.post(action('call-next'))
        self.assertContains(self.client.get(ROOM), 'Ikinyarwanda')
        self.client.post(action('start'), {'ticket': ticket.pk})
        page = self.client.post(
            action('finish'),
            {'ticket': ticket.pk, 'next_service': self.laboratory.pk}, follow=True)
        self.assertContains(page, 'B-001')
        new = Ticket.objects.get(letter='B')
        self.assertEqual(new.visit, ticket.visit)

    def test_missed_ticket_can_be_called_again(self):
        Ticket.objects.all().update(status='cancelled')
        self.give()
        pk = services.call_next(self.doctor, self.room).pk
        services.mark_missed(self.doctor, self.room, pk)
        self.give()  # someone else, also without a name
        self.assertEqual(services.call_missed(self.doctor, self.room, pk).status, 'called')

    def test_cancel_returns_to_the_ticket_page(self):
        self.give()
        ticket = Ticket.objects.get(number=3)
        self.assertContains(self.client.get(QUICK), 'A-003')
        url = reverse('queues:ticket_cancel', args=[ticket.pk])
        self.assertRedirects(self.client.post(url), QUICK)
        self.assertNotContains(self.client.get(QUICK), 'A-003')

    def test_no_sms_and_ticket_is_logged(self):
        self.give()
        plan_messages()
        self.assertFalse(SmsMessage.objects.exists())
        ticket = Ticket.objects.get(number=3)
        self.assertTrue(AuditLog.objects.filter(
            action='created', record_type='queues.ticket', record_id=ticket.pk).exists())

    def test_only_reception_roles(self):
        self.client.force_login(self.doctor)
        self.assertEqual(self.client.get(QUICK).status_code, 403)

    def test_switching_back_keeps_everything(self):
        self.give()
        self.switch(True)
        self.assertEqual(self.client.get(QUICK).status_code, 403)
        self.assertEqual(self.give().status_code, 403)
        with self.assertRaises(PermissionDenied):
            services.issue_quick_ticket(self.receptionist, self.consultation, 'rw')
        page = self.client.get(reverse('patients:detail', args=[self.patient.pk]))
        self.assertContains(page, 'Testfamily')
        self.client.force_login(self.doctor)
        self.client.post(reverse('queues:room_choose'), {'room': self.room.pk})
        page = self.client.get(ROOM)  # both kinds of ticket together
        self.assertContains(page, 'Testfamily')
        self.assertContains(page, 'A-003')
        self.assertEqual(Visit.objects.filter(patient=None).count(), 1)
