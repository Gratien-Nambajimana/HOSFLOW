import datetime

from django.utils import timezone

from patients.forms import PatientForm

from .base import PatientTestCase


class PatientFormTests(PatientTestCase):
    def errors(self, **changes):
        return PatientForm(self.form_data(**changes)).errors

    def test_valid_form_is_tidied(self):
        form = PatientForm(self.form_data(family_name='  Test   Family '))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['family_name'], 'Test Family')
        self.assertEqual(form.cleaned_data['phone'], '+250788123456')

    def test_only_names_are_needed(self):
        self.assertFalse(self.errors(date_of_birth='', sex='', phone=''))

    def test_accents_hyphens_and_apostrophes_are_accepted(self):
        self.assertFalse(self.errors(family_name="N'Test-Émile", given_name='Zoé'))

    def test_bad_values_are_rejected(self):
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        for field, value in [
            ('family_name', 'Test123'),
            ('family_name', '<script>'),
            ('given_name', '---'),
            ('date_of_birth', tomorrow.isoformat()),
            ('date_of_birth', '1700-01-01'),
            ('date_of_birth', 'yesterday'),
            ('phone', '12345'),
            ('phone', '0788 abc 456'),
            ('phone', '+25078812345'),
            ('phone', '+2507881234567'),
            ('sex', 'invalid'),
            ('preferred_language', 'de'),
        ]:
            with self.subTest(field=field, value=value):
                self.assertIn(field, self.errors(**{field: value}))

    def test_names_are_required_unless_identity_is_unknown(self):
        self.assertTrue(self.errors(family_name=''))
        self.assertFalse(
            self.errors(family_name='', given_name='', is_unidentified='on')
        )

    def test_foreign_phone_is_accepted(self):
        self.assertFalse(self.errors(phone='+32 470 12 34 56'))

    def test_named_patient_cannot_be_marked_unknown(self):
        self.assertIn('is_unidentified', self.errors(is_unidentified='on'))
        self.assertFalse(self.errors(is_unidentified='on', family_name=''))

    def test_sms_needs_a_phone_and_is_off_by_default(self):
        self.assertIn('sms_consent', self.errors(phone='', sms_consent='on'))
        self.assertFalse(self.errors(sms_consent='on'))
        form = PatientForm(self.form_data())
        self.assertTrue(form.is_valid())
        self.assertFalse(form.cleaned_data['sms_consent'])

    def test_estimated_needs_a_date(self):
        self.assertIn(
            'date_of_birth', self.errors(date_of_birth='', is_birth_date_estimated='on')
        )

    def test_only_necessary_fields_are_collected(self):
        self.assertEqual(
            set(PatientForm().fields),
            {'is_unidentified', 'family_name', 'given_name', 'date_of_birth',
             'is_birth_date_estimated', 'sex', 'phone', 'sms_consent',
             'preferred_language'},
        )
