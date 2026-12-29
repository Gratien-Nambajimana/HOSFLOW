from django.test import Client
from django.urls import reverse

from audit.models import AuditLog
from patients.models import Patient

from .base import PatientTestCase, User

SEARCH = reverse('patients:search')
CREATE = reverse('patients:create')


def detail(pk):
    return reverse('patients:detail', args=[pk])


def edit(pk):
    return reverse('patients:update', args=[pk])


class AccessTests(PatientTestCase):
    def setUp(self):
        self.patient = self.register()
        self.urls = [SEARCH, CREATE, detail(self.patient.pk), edit(self.patient.pk)]

    def statuses(self, method):
        return {getattr(self.client, method)(url).status_code for url in self.urls}

    def test_visitors_must_log_in(self):
        for url in self.urls:
            self.assertRedirects(self.client.get(url), f'/login/?next={url}')

    def test_receptionists_and_nurses_are_allowed(self):
        for user in (self.receptionist, self.staff('nurse', User.Role.NURSE)):
            self.client.force_login(user)
            self.assertEqual(self.statuses('get'), {200})

    def test_other_roles_are_refused(self):
        for user in (
            self.staff('doctor', User.Role.DOCTOR),
            self.staff('administrator', User.Role.ADMINISTRATOR),
            User.objects.create_superuser('setup'),
        ):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertEqual(self.statuses('get'), {403})
                self.assertEqual(self.client.post(SEARCH, {'query': 'Test'}).status_code, 403)
                self.assertEqual(self.client.post(CREATE, self.form_data()).status_code, 403)

    def test_other_hospital_gets_not_found(self):
        self.client.force_login(self.other_receptionist)
        pk = self.patient.pk
        self.assertEqual(self.client.get(detail(pk)).status_code, 404)
        self.assertEqual(self.client.get(edit(pk)).status_code, 404)
        self.assertEqual(self.client.post(edit(pk), self.form_data()).status_code, 404)

    def test_pages_are_not_kept_by_the_browser(self):
        self.client.force_login(self.receptionist)
        header = self.client.get(detail(self.patient.pk)).headers['Cache-Control']
        self.assertIn('no-store', header)

    def test_forms_need_a_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.receptionist)
        self.assertEqual(client.post(CREATE, self.form_data()).status_code, 403)


class RegistrationTests(PatientTestCase):
    def setUp(self):
        self.client.force_login(self.receptionist)

    def test_register_and_log(self):
        response = self.client.post(CREATE, self.form_data())
        patient = Patient.objects.get()
        self.assertRedirects(response, detail(patient.pk))
        self.assertEqual(patient.hospital, self.hospital)
        self.assertEqual(patient.created_by, self.receptionist)
        self.assertTrue(
            AuditLog.objects.filter(
                user=self.receptionist, action='created', record_id=patient.pk
            ).exists()
        )

    def test_protected_fields_in_the_request_are_ignored(self):
        self.client.post(
            CREATE,
            self.form_data(hospital=self.other_hospital.pk, number=999,
                           created_by=self.other_receptionist.pk),
        )
        patient = Patient.objects.get()
        self.assertEqual((patient.hospital, patient.number), (self.hospital, 1))
        self.assertEqual(patient.created_by, self.receptionist)

    def test_double_click_does_not_register_twice(self):
        self.client.post(CREATE, self.form_data())
        self.client.post(CREATE, self.form_data())
        self.assertEqual(Patient.objects.count(), 1)

    def test_duplicate_warning_then_confirmation(self):
        self.register()
        response = self.client.post(CREATE, self.form_data())
        self.assertContains(response, 'Is this the same person?')
        self.assertContains(response, 'P-000001')
        self.client.post(
            CREATE, self.form_data(reviewed=response.context['reviewed'])
        )
        self.assertEqual(Patient.objects.count(), 2)

    def test_nonsense_reviewed_value_is_harmless(self):
        self.register()
        response = self.client.post(CREATE, self.form_data(reviewed=['x', '9' * 50]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Patient.objects.count(), 1)


class UpdateAndViewTests(PatientTestCase):
    def setUp(self):
        self.patient = self.register(phone='+250788123456')
        self.client.force_login(self.receptionist)

    def test_viewing_is_logged(self):
        self.client.get(detail(self.patient.pk))
        entry = AuditLog.objects.first()
        self.assertEqual((entry.action, entry.record_id), ('viewed', self.patient.pk))

    def test_update_logs_field_names_but_not_values(self):
        self.client.post(
            edit(self.patient.pk),
            self.form_data(date_of_birth='', sex='', phone='0788 999 999'),
        )
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.phone, '+250788999999')
        entry = AuditLog.objects.filter(action='updated').get()
        self.assertEqual(entry.changed_fields, ['phone'])

    def test_very_large_id_is_not_found(self):
        self.assertEqual(self.client.get(detail('9' * 30)).status_code, 404)


class SearchPageTests(PatientTestCase):
    def setUp(self):
        self.client.force_login(self.receptionist)

    def test_search_shows_a_match_but_not_the_phone(self):
        self.register(phone='+250788123456')
        response = self.client.post(SEARCH, {'query': 'Testf'})
        self.assertContains(response, 'P-000001')
        self.assertNotContains(response, '+250788123456')

    def test_empty_or_one_letter_search_lists_nobody(self):
        self.register()
        for query in ('', ' ', 'T'):
            response = self.client.post(SEARCH, {'query': query})
            self.assertNotContains(response, 'P-000001')

    def test_words_in_the_address_are_ignored(self):
        self.register()
        self.assertNotContains(self.client.get(SEARCH, {'query': 'Test'}), 'P-000001')

    def test_long_results_are_cut(self):
        names = 'abcdefghijklmnopqrstu'
        for letter in names:
            self.register(family_name='Many', given_name=f'Test{letter}')
        response = self.client.post(SEARCH, {'query': 'Many'})
        self.assertEqual(len(response.context['patients']), 20)
        self.assertContains(response, 'More patients match')
