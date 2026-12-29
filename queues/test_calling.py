"""Calling patients, urgency, and the pages nurses and doctors use."""

import threading

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, connection, transaction
from django.test import TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse

from audit.models import AuditLog
from hospitals.models import Hospital, Room, Service
from patients.models import Patient
from patients.services import register_patient

from . import services
from .models import Ticket
from .tests import QueueTestCase, User

ROOM = reverse('queues:room')


def action(name):
    return reverse('queues:room_action', args=[name])


class CallingTestCase(QueueTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.room = cls.add_room('Room 1', cls.consultation)
        cls.room2 = cls.add_room('Room 2', cls.consultation)
        cls.lab_room = cls.add_room('Room 3', cls.laboratory)
        cls.doctor = cls.staff('doctor-a', User.Role.DOCTOR)
        cls.doctor.services.add(cls.consultation)

    @classmethod
    def add_room(cls, name, service):
        return Room.objects.create(
            hospital=service.hospital, service=service, name=name
        )

    def setUp(self):
        super().setUp()
        self.first = self.issue()[0]
        self.next = self.issue(self.second)[0]


class CallingTests(CallingTestCase):
    def test_first_come_first_served(self):
        self.assertEqual(services.call_next(self.doctor, self.room), self.first)
        self.assertEqual(services.call_next(self.doctor, self.room2), self.next)

    def test_urgent_is_called_first(self):
        services.set_urgent(self.doctor, self.room, self.next.pk, True)
        self.assertEqual(services.call_next(self.doctor, self.room), self.next)

    def test_only_nurses_and_doctors_decide_urgency(self):
        for role in set(User.Role) - {User.Role.NURSE, User.Role.DOCTOR}:
            user = self.staff(f'x-{role}', role)
            with self.subTest(role=role), self.assertRaises(PermissionDenied):
                services.set_urgent(user, self.room, self.next.pk, True)
        self.assertFalse(Ticket.objects.filter(is_urgent=True).exists())

    def test_urgency_decisions_are_logged_with_the_person(self):
        services.set_urgent(self.doctor, self.room, self.next.pk, True)
        services.set_urgent(self.doctor, self.room, self.next.pk, False)
        for name in ('marked_urgent', 'unmarked_urgent'):
            entry = AuditLog.objects.get(action=name)
            self.assertEqual((entry.user, entry.record_id), (self.doctor, self.next.pk))

    def test_one_patient_at_a_time_in_a_room(self):
        services.call_next(self.doctor, self.room)
        with self.assertRaises(services.QueueError):
            services.call_next(self.doctor, self.room)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Ticket.objects.filter(pk=self.next.pk).update(
                status='called', room=self.room
            )

    def test_nobody_waiting(self):
        with self.assertRaises(services.QueueError):
            services.call_next(self.doctor, self.lab_room)

    def test_full_visit_and_sending_to_the_laboratory(self):
        pk = services.call_next(self.doctor, self.room).pk
        services.start(self.doctor, self.room, pk)
        new = services.finish(self.doctor, self.room, pk, self.laboratory)
        self.first.refresh_from_db()
        self.assertEqual(self.first.status, 'finished')
        self.assertIsNotNone(self.first.finished_at)
        self.assertEqual((new.reference, new.visit), ('B-001', self.first.visit))

    def test_missed_patient_can_be_called_again(self):
        pk = services.call_next(self.doctor, self.room).pk
        services.mark_missed(self.doctor, self.room, pk)
        self.assertEqual(services.call_missed(self.doctor, self.room, pk).status, 'called')

    def test_missed_patient_with_a_newer_ticket_is_refused(self):
        pk = services.call_next(self.doctor, self.room).pk
        services.mark_missed(self.doctor, self.room, pk)
        self.issue()
        with self.assertRaises(services.QueueError):
            services.call_missed(self.doctor, self.room, pk)

    def test_old_buttons_do_nothing(self):
        pk = services.call_next(self.doctor, self.room).pk
        for step in (services.finish, services.set_urgent, services.call_missed):
            args = [True] if step is services.set_urgent else []
            with self.subTest(step=step.__name__), self.assertRaises(services.QueueError):
                step(self.doctor, self.room, pk, *args)
        with self.assertRaises(Ticket.DoesNotExist):  # it is in another room
            services.start(self.doctor, self.room2, pk)

    def test_cancel_only_while_waiting(self):
        services.cancel(self.receptionist, self.next.pk)
        services.call_next(self.doctor, self.room)
        for pk in (self.next.pk, self.first.pk):
            with self.assertRaises(services.QueueError):
                services.cancel(self.receptionist, pk)


class RoomPageTests(CallingTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.doctor)

    def choose(self, room=None):
        return self.client.post(
            reverse('queues:room_choose'), {'room': (room or self.room).pk}
        )

    def press(self, name, ticket=None, **data):
        if ticket:
            data['ticket'] = ticket.pk
        return self.client.post(action(name), data, follow=True)

    def test_working_day(self):
        self.assertRedirects(self.client.get(ROOM), reverse('queues:room_choose'))
        self.assertRedirects(self.choose(), ROOM)
        self.assertContains(self.client.get(ROOM), 'Testfamily')
        self.press('call-next')
        self.press('announce', self.first)
        self.assertContains(self.press('start', self.first), 'Finished')
        page = self.press('finish', self.first, next_service=self.laboratory.pk)
        self.assertContains(page, 'B-001')
        self.assertNotContains(page, 'Testfamily')

    def test_only_assigned_services(self):
        self.assertNotContains(self.client.get(reverse('queues:room_choose')), 'Room 3')
        self.assertEqual(self.choose(self.lab_room).status_code, 404)
        for value in ('', 'x', '9' * 30):
            response = self.client.post(reverse('queues:room_choose'), {'room': value})
            self.assertEqual(response.status_code, 404)

    def test_losing_the_service_closes_the_room_page(self):
        self.choose()
        self.doctor.services.clear()
        self.assertRedirects(self.client.get(ROOM), reverse('queues:room_choose'))
        self.press('call-next')
        self.assertFalse(Ticket.objects.filter(status='called').exists())

    def test_ticket_of_another_service_is_not_found(self):
        self.choose()
        lab = self.issue(service=self.laboratory)[0]
        self.assertEqual(self.press('urgent', lab).status_code, 404)

    def test_bad_requests(self):
        self.choose()
        self.assertEqual(self.press('explode', self.first).status_code, 404)
        self.assertEqual(self.press('start').status_code, 404)
        self.assertEqual(self.client.get(action('call-next')).status_code, 405)

    def test_message_when_someone_else_was_faster(self):
        self.choose()
        self.press('call-next')
        self.assertContains(self.press('urgent', self.first), 'Someone else has just')

    def test_receptionists_cannot_open_rooms(self):
        self.client.force_login(self.receptionist)
        self.assertEqual(self.client.get(ROOM).status_code, 403)
        self.assertEqual(self.client.post(action('urgent'), {'ticket': 1}).status_code, 403)

    def test_service_staff_call_patients_but_do_not_decide_urgency(self):
        pharmacist = self.staff('pharmacist', User.Role.SERVICE_STAFF)
        pharmacist.services.add(self.consultation)
        self.client.force_login(pharmacist)
        self.assertRedirects(
            self.client.get('/'), ROOM, fetch_redirect_response=False)
        self.choose()
        self.assertNotContains(self.client.get(ROOM), 'Mark urgent')
        for name in ('urgent', 'not-urgent'):
            self.assertEqual(self.press(name, self.next).status_code, 403)
        self.next.refresh_from_db()
        self.assertFalse(self.next.is_urgent)
        self.press('call-next')
        self.assertContains(self.press('start', self.first), 'Finished')
        for url in (reverse('patients:search'), reverse('patients:create')):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_opening_the_list_is_logged(self):
        self.choose()
        self.client.get(ROOM)
        entry = AuditLog.objects.get(record_type='hospitals.room')
        self.assertEqual((entry.action, entry.record_id), ('viewed', self.room.pk))

    def test_reception_cancels_a_wrong_ticket(self):
        url = reverse('queues:ticket_cancel', args=[self.first.pk])
        self.assertEqual(self.client.post(url).status_code, 403)
        self.client.force_login(self.receptionist)
        self.assertContains(self.client.post(url, follow=True), 'cancelled')
        self.assertContains(self.client.post(url, follow=True), 'Someone else has just')

    def test_waiting_patient_cannot_be_hidden(self):
        self.client.force_login(self.receptionist)
        url = reverse('patients:hide', args=[self.patient.pk])
        self.assertContains(self.client.post(url, {'reason': 'mistake'}), 'in a queue')
        services.cancel(self.receptionist, self.first.pk)
        self.assertEqual(self.client.post(url, {'reason': 'mistake'}).status_code, 302)


@skipUnlessDBFeature('has_select_for_update')
class ManyDesksAtOnceTests(TransactionTestCase):
    """Needs PostgreSQL; skipped on SQLite."""

    def test_numbers_and_calls_never_clash(self):
        hospital = Hospital.objects.create(name='Test Hospital')
        service = Service.objects.create(
            hospital=hospital, name='Consultation', ticket_letter='A'
        )
        rooms = [
            Room.objects.create(hospital=hospital, service=service, name=f'Room {i}')
            for i in range(10)
        ]
        user = User.objects.create_user(
            'nurse', hospital=hospital, role=User.Role.NURSE
        )
        results, errors = [], []

        def work(i):
            try:
                patient = register_patient(
                    Patient(family_name='Test' + chr(97 + i), given_name=chr(97 + i)), user
                )
                services.issue_ticket(user, patient.pk, service)
                results.append(services.call_next(user, rooms[i]).pk)
            except Exception as error:  # reported by the assertion below
                errors.append(repr(error))
            finally:
                connection.close()

        threads = [threading.Thread(target=work, args=(i,)) for i in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(set(results)), 10)
