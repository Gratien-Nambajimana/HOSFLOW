import datetime

from django.urls import reverse
from django.utils import timezone

from queues.models import Ticket
from queues.test_calling import CallingTestCase, User

from .services import report

URL = reverse('analytics:report')


class ReportTests(CallingTestCase):
    def setUp(self):
        super().setUp()
        start = timezone.now()
        minutes = lambda n: start + datetime.timedelta(minutes=n)
        Ticket.objects.filter(pk=self.first.pk).update(
            status='finished', created_at=start, called_at=minutes(10),
            started_at=minutes(12), finished_at=minutes(32),
        )
        Ticket.objects.filter(pk=self.next.pk).update(
            status='missed', created_at=start, called_at=minutes(20)
        )
        self.today = timezone.localdate()

    def test_totals_and_averages(self):
        result = report(self.hospital.pk, self.today, self.today)
        self.assertEqual(result['services'], [{
            'service__name': 'Consultation', 'total': 2, 'finished': 1,
            'missed': 1, 'cancelled': 0, 'wait': 15, 'care': 20,
        }])
        self.assertEqual(result['patients'], 2)
        self.assertEqual(sum(row['total'] for row in result['hours']), 2)

    def test_other_hospital_and_other_days_are_empty(self):
        yesterday = self.today - datetime.timedelta(days=1)
        self.assertEqual(report(self.other_hospital.pk, self.today, self.today)['services'], [])
        self.assertEqual(report(self.hospital.pk, yesterday, yesterday)['services'], [])

    def test_page_is_for_administrators_and_has_no_names(self):
        for user in (self.receptionist, self.doctor):
            self.client.force_login(user)
            self.assertEqual(self.client.get(URL).status_code, 403)
        self.client.force_login(self.staff('boss', User.Role.ADMINISTRATOR))
        response = self.client.get(URL)
        self.assertContains(response, 'Consultation')
        self.assertNotContains(response, 'Testfamily')

    def test_bad_periods_are_refused(self):
        self.client.force_login(self.staff('boss', User.Role.ADMINISTRATOR))
        for start, end in (('2026-02-01', '2026-01-01'), ('2020-01-01', '2026-01-01'), ('x', '')):
            response = self.client.get(URL, {'start': start, 'end': end})
            self.assertTrue(response.context['form'].errors)
            self.assertNotIn('report', response.context)
