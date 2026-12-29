from django.urls import reverse

from navigation.models import Directions
from queues import services
from queues.test_calling import CallingTestCase

from .models import Announcement


class ScreenTests(CallingTestCase):
    def data(self, hospital=None):
        url = reverse('notifications:screen_data', args=[(hospital or self.hospital).pk])
        return self.client.get(url)

    def test_shows_calls_and_waiting_without_login(self):
        services.call_next(self.doctor, self.room)
        data = self.data().json()
        self.assertEqual(
            (data['called'][0]['ticket'], data['called'][0]['room']), ('A-001', 'Room 1')
        )
        self.assertEqual(data['waiting'], [['A-002']])

    def test_never_shows_private_information(self):
        services.set_urgent(self.doctor, self.room, self.next.pk, True)
        services.call_next(self.doctor, self.room)
        text = self.data().content.decode()
        for private in ('Test', 'Another', 'Person', 'P-0', 'urgent', 'Consultation'):
            self.assertNotIn(private, text)

    def test_calling_again_changes_the_time(self):
        pk = services.call_next(self.doctor, self.room).pk
        before = self.data().json()['called'][0]['time']
        services.announce_again(self.doctor, self.room, pk)
        self.assertNotEqual(before, self.data().json()['called'][0]['time'])

    def test_finished_patients_leave_the_screen(self):
        pk = services.call_next(self.doctor, self.room).pk
        services.start(self.doctor, self.room, pk)
        services.finish(self.doctor, self.room, pk)
        self.assertEqual(self.data().json()['called'], [])

    def test_announcements(self):
        Announcement.objects.create(hospital=self.hospital, text='Hello', text_fr='Salut')
        Announcement.objects.create(hospital=self.hospital, text='Old', is_active=False)
        self.assertEqual(self.data().json()['announcements'], ['Hello', 'Salut'])

    def test_other_hospital_is_separate(self):
        self.assertEqual(self.data(self.other_hospital).json()['waiting'], [])

    def test_page_opens_without_starting_a_session(self):
        for url in (reverse('notifications:screen'),
                    reverse('notifications:hospital_screen', args=[self.hospital.pk])):
            response = self.client.get(url)
            self.assertContains(response, self.hospital.name)
            self.assertNotIn('sessionid', response.cookies)


class DirectionsTests(CallingTestCase):
    def setUp(self):
        super().setUp()
        Directions.objects.create(
            service=self.consultation, place='Building B',
            steps='Go straight\n\nTurn left', steps_fr='Tout droit',
        )

    def test_public_page_uses_the_chosen_language(self):
        url = reverse('directions')
        self.assertContains(self.client.get(url), '<li>Turn left</li>')
        self.client.post(reverse('set_language'), {'language': 'fr', 'next': url})
        self.assertContains(self.client.get(url), 'Tout droit')

    def test_only_open_services_with_directions_are_listed(self):
        self.assertNotContains(self.client.get(reverse('directions')), 'Laboratory')
        self.consultation.is_active = False
        self.consultation.save()
        self.assertNotContains(self.client.get(reverse('directions')), 'Building B')

    def test_directions_are_printed_on_the_ticket(self):
        self.client.force_login(self.receptionist)
        response = self.client.get(reverse('queues:ticket', args=[self.first.pk]))
        self.assertContains(response, 'Building B')
