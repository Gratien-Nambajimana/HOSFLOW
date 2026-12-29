import datetime

from django.db import IntegrityError, transaction

from audit.models import AuditLog
from patients.models import Patient
from patients.services import (
    PossibleDuplicates,
    normalise_phone,
    patients_for,
    search_patients,
    update_patient,
)

from .base import PatientTestCase


class NumberTests(PatientTestCase):
    def test_numbers_count_up_and_look_like_references(self):
        first = self.register()
        second = self.register(family_name='Another', given_name='Person')
        self.assertEqual(first.reference, 'P-000001')
        self.assertEqual(second.reference, 'P-000002')

    def test_each_hospital_has_its_own_numbers(self):
        self.register()
        self.assertEqual(self.register(user=self.other_receptionist).number, 1)

    def test_hidden_patient_number_is_not_reused(self):
        patient = self.register()
        Patient.objects.filter(pk=patient.pk).update(is_active=False)
        self.assertEqual(self.register().number, 2)

    def test_database_refuses_a_repeated_number(self):
        patient = self.register()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Patient.objects.create(
                hospital=self.hospital, number=patient.number, family_name='A',
                given_name='B', created_by=self.receptionist,
            )

    def test_database_refuses_identified_patient_without_name(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Patient.objects.create(
                hospital=self.hospital, number=9, created_by=self.receptionist
            )


class DuplicateTests(PatientTestCase):
    def test_same_name_is_reported(self):
        first = self.register()
        with self.assertRaises(PossibleDuplicates) as caught:
            self.register(family_name='TESTFAMILY')
        self.assertEqual(caught.exception.patients, [first])
        self.assertEqual(Patient.objects.count(), 1)

    def test_swapped_names_are_reported(self):
        self.register()
        with self.assertRaises(PossibleDuplicates):
            self.register(family_name='Testgiven', given_name='Testfamily')

    def test_one_shared_name_needs_the_same_birth_date(self):
        born = datetime.date(1990, 5, 17)
        self.register(date_of_birth=born)
        with self.assertRaises(PossibleDuplicates):
            self.register(given_name='Changed', date_of_birth=born)
        self.register(given_name='Changed', date_of_birth=datetime.date(1991, 1, 1))

    def test_staff_can_confirm_a_different_person(self):
        first = self.register()
        self.register(reviewed=[str(first.pk)])
        self.assertEqual(Patient.objects.count(), 2)

    def test_other_hospital_is_not_revealed(self):
        self.register(user=self.other_receptionist)
        self.register()

    def test_unidentified_patients_are_not_compared(self):
        for _ in range(2):
            self.register(family_name='', given_name='', is_unidentified=True)
        self.assertEqual(Patient.objects.count(), 2)

    def test_naming_an_unidentified_patient_checks_for_duplicates(self):
        self.register()
        unknown = self.register(family_name='', given_name='', is_unidentified=True)
        unknown.family_name, unknown.given_name = 'Testfamily', 'Testgiven'
        with self.assertRaises(PossibleDuplicates):
            update_patient(
                unknown, self.receptionist, ['family_name', 'given_name'], version=1
            )

    def test_known_namesakes_do_not_warn_again_on_a_phone_change(self):
        first = self.register()
        second = self.register(reviewed=[str(first.pk)])
        second.phone = '+250788123456'
        update_patient(second, self.receptionist, ['phone'], version=1)
        second.refresh_from_db()
        self.assertEqual(second.phone, '+250788123456')

    def test_accents_and_capitals_are_ignored(self):
        self.register(family_name='Émilien', given_name='Zoé')
        for family, given in (('Emilien', 'Zoe'), ('ÉMILIEN', 'ZOÉ')):
            with self.subTest(family=family), self.assertRaises(PossibleDuplicates):
                self.register(family_name=family, given_name=given)

    def test_misspelt_name_with_same_phone_and_birth_date(self):
        same = {'phone': '+250788123456', 'date_of_birth': datetime.date(1990, 5, 17)}
        self.register(**same)
        with self.assertRaises(PossibleDuplicates):
            self.register(family_name='Tesfamily', given_name='Tesgiven', **same)

    def test_family_members_can_share_a_phone(self):
        self.register(phone='+250788123456', date_of_birth=datetime.date(1990, 5, 17))
        self.register(family_name='Child', given_name='Invented',
                      phone='+250788123456', date_of_birth=datetime.date(2020, 1, 2))
        self.assertEqual(Patient.objects.count(), 2)


class SearchTests(PatientTestCase):
    def setUp(self):
        self.patient = self.register(phone='+250788123456')

    def test_finds_by_reference_phone_and_name_parts(self):
        for query in ('P-000001', 'p1', '0788 123 456', '+250788123456', 'testg',
                      'testgiven testfamily'):
            with self.subTest(query=query):
                self.assertEqual(
                    list(search_patients(self.receptionist, query)), [self.patient]
                )

    def test_search_ignores_accents(self):
        patient = self.register(family_name='Émilien', given_name='Zoé')
        self.assertEqual(list(search_patients(self.receptionist, 'emil zoe')), [patient])

    def test_search_without_letters_finds_nobody(self):
        self.assertFalse(search_patients(self.receptionist, '--').exists())

    def test_never_finds_other_hospital_or_hidden_patients(self):
        self.assertFalse(search_patients(self.other_receptionist, 'Test').exists())
        Patient.objects.update(is_active=False)
        self.assertFalse(patients_for(self.receptionist).exists())

    def test_search_is_logged_without_the_words(self):
        search_patients(self.receptionist, 'Testfamily')
        entry = AuditLog.objects.first()
        self.assertEqual((entry.action, entry.record_id), ('searched', None))
        self.assertEqual(entry.changed_fields, [])


class PhoneTests(PatientTestCase):
    def test_ways_of_writing_one_number(self):
        for text in ('0788123456', '0788 123-456', '250788123456',
                     '00250788123456', '+250 788 123 456'):
            with self.subTest(text=text):
                self.assertEqual(normalise_phone(text), '+250788123456')
