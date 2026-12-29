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


def hide(pk):
    return reverse('patients:hide', args=[pk])


class AccessTests(PatientTestCase):
    def setUp(self):
        self.patient = self.register()
        pk = self.patient.pk
        self.urls = [SEARCH, CREATE, detail(pk), edit(pk), hide(pk)]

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
        self.assertEqual(self.client.get(hide(pk)).status_code, 404)
        self.assertEqual(self.client.post(hide(pk), {'reason': 'mistake'}).status_code, 404)
        self.patient.refresh_from_db()
        self.assertTrue(self.patient.is_active)

    def test_pages_are_not_kept_by_the_browser(self):
        self.client.force_login(self.receptionist)
        header = self.client.get(detail(self.patient.pk)).headers['Cache-Control']
        self.assertIn('no-store', header)

    def test_outdated_page_gets_a_clear_message(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.receptionist)
        response = client.post(CREATE, self.form_data())
        self.assertContains(response, 'This page is out of date', status_code=403)
        self.assertFalse(Patient.objects.filter(phone='+250788123456').exists())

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
        # Straight to the next step: a new patient needs a ticket.
        self.assertRedirects(
            response, reverse('queues:ticket_create', args=[patient.pk])
        )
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

    def test_double_click_on_unidentified_patient(self):
        token = self.client.get(CREATE).context['form_token']
        data = self.form_data(
            family_name='', given_name='', is_unidentified='on', form_token=token
        )
        first = self.client.post(CREATE, data)
        self.assertRedirects(self.client.post(CREATE, data), first.url)
        self.assertEqual(Patient.objects.count(), 1)

    def test_two_unidentified_patients_from_two_forms(self):
        for _ in range(2):
            token = self.client.get(CREATE).context['form_token']
            self.client.post(CREATE, self.form_data(
                family_name='', given_name='', phone='', is_unidentified='on',
                date_of_birth='', form_token=token,
            ))
        self.assertEqual(Patient.objects.count(), 2)

    def test_reused_form_with_another_person_is_registered(self):
        token = self.client.get(CREATE).context['form_token']
        self.client.post(CREATE, self.form_data(form_token=token))
        self.client.post(CREATE, self.form_data(
            family_name='Different', given_name='Person', phone='',
            date_of_birth='1970-01-01', form_token=token,
        ))
        self.assertEqual(Patient.objects.count(), 2)

    def test_token_survives_an_error_page(self):
        token = str(self.client.get(CREATE).context['form_token'])
        response = self.client.post(CREATE, self.form_data(family_name='1', form_token=token))
        self.assertContains(response, token)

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
            self.form_data(date_of_birth='', sex='', phone='0788 999 999', version=1),
        )
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.phone, '+250788999999')
        entry = AuditLog.objects.filter(action='updated').get()
        self.assertEqual(entry.changed_fields, ['phone'])

    def test_old_form_cannot_erase_a_newer_change(self):
        url = edit(self.patient.pk)
        old = self.client.get(url).context['version']
        desk_a = self.form_data(date_of_birth='', sex='', phone='0788999999', version=old)
        desk_b = self.form_data(date_of_birth='', sex='male', phone='0788123456', version=old)
        self.assertEqual(self.client.post(url, desk_a).status_code, 302)
        response = self.client.post(url, desk_b)
        self.assertContains(response, 'Not saved')
        self.patient.refresh_from_db()
        self.assertEqual((self.patient.phone, self.patient.sex), ('+250788999999', ''))
        # Sending the same old form again must still be refused.
        self.assertContains(
            self.client.post(url, desk_b | {'version': response.context['version']}),
            'Not saved',
        )

    def test_edit_without_a_version_is_refused(self):
        response = self.client.post(edit(self.patient.pk), self.form_data())
        self.assertContains(response, 'Not saved')

    def test_very_large_id_is_not_found(self):
        self.assertEqual(self.client.get(detail('9' * 30)).status_code, 404)


class HideTests(PatientTestCase):
    def setUp(self):
        self.patient = self.register()
        self.client.force_login(self.receptionist)
        self.url = hide(self.patient.pk)

    def test_hidden_record_is_kept_but_not_reachable(self):
        response = self.client.post(self.url, {'reason': 'duplicate'})
        self.assertRedirects(response, SEARCH)
        self.patient.refresh_from_db()
        self.assertFalse(self.patient.is_active)
        self.assertEqual(self.client.get(detail(self.patient.pk)).status_code, 404)
        self.assertNotContains(self.client.post(SEARCH, {'query': 'Test'}), 'P-000001')

    def test_who_and_why_are_logged(self):
        self.client.post(self.url, {'reason': 'duplicate'})
        entry = AuditLog.objects.get(action='hidden')
        self.assertEqual(
            (entry.user, entry.record_id, entry.reason),
            (self.receptionist, self.patient.pk, 'duplicate'),
        )

    def test_a_listed_reason_is_required(self):
        for reason in ('', 'private details'):
            response = self.client.post(self.url, {'reason': reason})
            self.assertEqual(response.status_code, 200)
            self.assertIn('reason', response.context['form'].errors)
        self.patient.refresh_from_db()
        self.assertTrue(self.patient.is_active)

    def test_opening_the_page_hides_nothing(self):
        self.client.get(self.url)
        self.patient.refresh_from_db()
        self.assertTrue(self.patient.is_active)

    def test_hiding_twice_is_logged_once(self):
        self.client.post(self.url, {'reason': 'mistake'})
        response = self.client.post(self.url, {'reason': 'mistake'})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(AuditLog.objects.filter(action='hidden').count(), 1)

    def test_person_can_be_registered_again_without_a_warning(self):
        self.client.post(self.url, {'reason': 'mistake'})
        self.client.post(CREATE, self.form_data())
        self.assertEqual(Patient.objects.get(is_active=True).number, 2)


class LanguageTests(PatientTestCase):
    def test_pages_work_in_three_languages(self):
        self.client.force_login(self.receptionist)
        for language, words in (
            ('rw', 'Shaka umurwayi'), ('en', 'Find a patient'), ('fr', 'Trouver un patient'),
        ):
            with self.subTest(language=language):
                self.client.post(reverse('set_language'), {'language': language, 'next': SEARCH})
                self.assertContains(self.client.get(SEARCH), words)
                self.assertContains(self.client.get(SEARCH), f'<html lang="{language}">')
                self.assertEqual(self.client.post(CREATE, {}).status_code, 200)

    def test_missing_field_message_in_kinyarwanda(self):
        self.client.force_login(self.receptionist)
        response = self.client.post(SEARCH, {}, HTTP_ACCEPT_LANGUAGE='rw')
        self.assertContains(response, 'ugomba kuzuzwa')


class RestoreTests(PatientTestCase):
    def setUp(self):
        self.patient = self.register()
        self.client.force_login(self.receptionist)
        self.client.post(hide(self.patient.pk), {'reason': 'duplicate'})
        self.url = reverse('patients:hidden')

    def restore(self, value):
        return self.client.post(self.url, {'patient': value})

    def test_administrator_restores_without_seeing_names(self):
        self.client.force_login(self.staff('boss', User.Role.ADMINISTRATOR))
        page = self.client.get(self.url)
        self.assertContains(page, 'P-000001')
        self.assertContains(page, 'Duplicate')
        self.assertNotContains(page, 'Testfamily')
        self.assertRedirects(self.restore(self.patient.pk), self.url)
        self.patient.refresh_from_db()
        self.assertTrue(self.patient.is_active)
        self.assertTrue(AuditLog.objects.filter(action='restored').exists())
        for value in (self.patient.pk, '', 'x', '9' * 30):
            self.assertEqual(self.restore(value).status_code, 404)

    def test_other_people_cannot(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(
            self.staff('boss-b', User.Role.ADMINISTRATOR, self.other_hospital))
        self.assertNotContains(self.client.get(self.url), 'P-000001')
        self.assertEqual(self.restore(self.patient.pk).status_code, 404)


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
