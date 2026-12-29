"""Pages where administrators manage staff, and the start page."""

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from audit.models import AuditLog
from hospitals.models import Hospital, Service

User = get_user_model()
Role = User.Role
PASSWORD = 'invented-Test-pass-42'
LIST = reverse('accounts:list')
CREATE = reverse('accounts:create')


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class StaffPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hospital = Hospital.objects.create(name='Test Hospital A')
        cls.other = Hospital.objects.create(name='Test Hospital B')
        cls.service = Service.objects.create(
            hospital=cls.hospital, name='Consultation', ticket_letter='A'
        )
        make = lambda name, role, hospital: User.objects.create_user(
            name, password=PASSWORD, role=role, hospital=hospital
        )
        cls.admin = make('boss', Role.ADMINISTRATOR, cls.hospital)
        cls.nurse = make('nurse1', Role.NURSE, cls.hospital)
        cls.stranger = make('nurse2', Role.NURSE, cls.other)
        cls.superuser = User.objects.create_superuser('setup', hospital=cls.hospital)

    def setUp(self):
        self.client.force_login(self.admin)

    def data(self, **changes):
        return {'username': 'doctor1', 'role': 'doctor', 'services': [self.service.pk],
                'password1': PASSWORD, 'password2': PASSWORD} | changes

    def test_add_a_doctor(self):
        self.assertRedirects(self.client.post(CREATE, self.data()), LIST)
        doctor = User.objects.get(username='doctor1')
        self.assertEqual(doctor.hospital, self.hospital)
        self.assertEqual(list(doctor.services.all()), [self.service])
        self.assertTrue(doctor.check_password(PASSWORD))
        self.assertTrue(AuditLog.objects.filter(
            action='created', record_type='accounts.user', record_id=doctor.pk).exists())

    def test_powers_cannot_be_added_to_the_request(self):
        self.client.post(CREATE, self.data(
            is_superuser='on', is_staff='on', hospital=self.other.pk))
        doctor = User.objects.get(username='doctor1')
        self.assertFalse(doctor.is_superuser or doctor.is_staff)
        self.assertEqual(doctor.hospital, self.hospital)

    def test_bad_values_are_refused(self):
        for field, changes in (
            ('role', {'role': ''}),
            ('services', {'role': 'receptionist'}),
            ('password2', {'password1': '123', 'password2': '123'}),
            ('username', {'username': 'nurse1'}),
        ):
            with self.subTest(field=field):
                response = self.client.post(CREATE, self.data(**changes))
                self.assertIn(field, response.context['form'].errors)

    def test_deactivating_logs_the_person_out(self):
        nurse_browser = Client()
        nurse_browser.force_login(self.nurse)
        url = reverse('accounts:edit', args=[self.nurse.pk])
        self.client.post(url, {'username': 'nurse1', 'role': 'nurse'})
        self.nurse.refresh_from_db()
        self.assertFalse(self.nurse.is_active)
        self.assertEqual(nurse_browser.get(reverse('patients:search')).status_code, 302)
        self.assertEqual(
            AuditLog.objects.get(action='updated').changed_fields, ['is_active'])

    def test_new_password(self):
        url = reverse('accounts:password', args=[self.nurse.pk])
        new = 'another-Test-pass-77'
        self.client.post(url, {'new_password1': new, 'new_password2': new})
        self.nurse.refresh_from_db()
        self.assertTrue(self.nurse.check_password(new))

    def test_untouchable_accounts(self):
        for user in (self.admin, self.stranger, self.superuser):
            for page in ('edit', 'password'):
                url = reverse(f'accounts:{page}', args=[user.pk])
                with self.subTest(user=user.username, page=page):
                    self.assertEqual(self.client.get(url).status_code, 404)
                    self.assertEqual(self.client.post(url, {}).status_code, 404)
        self.assertNotContains(self.client.get(LIST), 'nurse2')

    def test_other_roles_are_refused_and_logged(self):
        self.client.force_login(self.nurse)
        for url in (LIST, CREATE, reverse('accounts:edit', args=[self.admin.pk])):
            self.assertEqual(self.client.get(url).status_code, 403)
        entry = AuditLog.objects.filter(action='refused').first()
        self.assertEqual(
            (entry.user, entry.record_type, entry.record_id),
            (self.nurse, 'accounts:edit', self.admin.pk))
        huge = self.client.get(f'/staff/{"9" * 30}/')
        self.assertEqual(huge.status_code, 403)

    def test_own_password(self):
        new = 'another-Test-pass-77'
        self.client.post(reverse('own_password'), {
            'old_password': PASSWORD, 'new_password1': new, 'new_password2': new})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password(new))

    def test_everyone_gets_a_useful_start_page(self):
        doctor = User.objects.create_user('d', role=Role.DOCTOR, hospital=self.hospital)
        reception = User.objects.create_user('r', role=Role.RECEPTIONIST, hospital=self.hospital)
        for user, page in (
            (self.admin, 'analytics:report'), (doctor, 'queues:room'),
            (reception, 'patients:search'), (self.nurse, 'patients:search'),
            (self.superuser, 'admin:index'),
        ):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.get(reverse('home'))
                self.assertRedirects(response, reverse(page), fetch_redirect_response=False)

    def test_logins_are_logged(self):
        self.client.post(reverse('logout'))
        self.client.post(reverse('login'), {'username': 'nurse1', 'password': PASSWORD})
        self.assertEqual(AuditLog.objects.get(user=self.nurse).action, 'logged_in')
        self.assertTrue(AuditLog.objects.filter(user=self.admin, action='logged_out').exists())
