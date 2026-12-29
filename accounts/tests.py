from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse

from hospitals.models import Hospital

User = get_user_model()
PASSWORD = 'invented-Test-pass-42'


class UserModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hospital = Hospital.objects.create(name='Test Hospital')

    def test_staff_member_has_hospital_and_role(self):
        user = User.objects.create_user(
            'nurse1', password=PASSWORD, hospital=self.hospital, role=User.Role.NURSE
        )
        self.assertEqual(user.get_role_display(), 'Nurse')
        self.assertIn(user, self.hospital.staff.all())

    def test_password_is_not_stored_as_plain_text(self):
        user = User.objects.create_user(
            'nurse1', password=PASSWORD, hospital=self.hospital, role=User.Role.NURSE
        )
        self.assertNotIn(PASSWORD, user.password)
        self.assertTrue(user.check_password(PASSWORD))

    def test_staff_member_without_hospital_is_refused(self):
        with self.assertRaises(IntegrityError):
            User.objects.create_user('nurse1', role=User.Role.NURSE)

    def test_staff_member_without_role_is_refused(self):
        with self.assertRaises(IntegrityError):
            User.objects.create_user('nurse1', hospital=self.hospital)

    def test_superuser_needs_no_hospital_or_role(self):
        self.assertTrue(User.objects.create_superuser('setup').is_superuser)

    def test_hospital_with_staff_cannot_be_deleted(self):
        User.objects.create_user(
            'nurse1', hospital=self.hospital, role=User.Role.NURSE
        )
        with self.assertRaises(ProtectedError):
            self.hospital.delete()


class UserAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.hospital = Hospital.objects.create(name='Test Hospital')
        cls.superuser = User.objects.create_superuser('setup', password=PASSWORD)
        cls.administrator = User.objects.create_user(
            'administrator1',
            password=PASSWORD,
            hospital=cls.hospital,
            role=User.Role.ADMINISTRATOR,
        )

    def add_user(self, **changes):
        data = {
            'username': 'reception1',
            'usable_password': 'true',
            'password1': PASSWORD,
            'password2': PASSWORD,
            'hospital': self.hospital.pk,
            'role': User.Role.RECEPTIONIST,
        }
        return self.client.post(
            reverse('admin:accounts_user_add'), data | changes
        )

    def test_superuser_can_add_staff(self):
        self.client.force_login(self.superuser)
        self.assertEqual(self.add_user().status_code, 302)
        user = User.objects.get(username='reception1')
        self.assertEqual(user.role, User.Role.RECEPTIONIST)
        self.assertEqual(user.hospital, self.hospital)

    def test_add_form_requires_hospital_and_role(self):
        self.client.force_login(self.superuser)
        response = self.add_user(hospital='', role='')
        self.assertEqual(response.status_code, 200)
        errors = response.context['adminform'].form.errors
        self.assertIn('hospital', errors)
        self.assertIn('role', errors)

    def test_accounts_cannot_be_deleted(self):
        self.client.force_login(self.superuser)
        url = reverse('admin:accounts_user_delete', args=[self.administrator.pk])
        self.assertEqual(self.client.post(url).status_code, 403)

    def test_change_page_opens(self):
        self.client.force_login(self.superuser)
        url = reverse('admin:accounts_user_change', args=[self.administrator.pk])
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_removing_a_role_shows_an_error(self):
        self.client.force_login(self.superuser)
        url = reverse('admin:accounts_user_change', args=[self.administrator.pk])
        form = self.client.get(url).context['adminform'].form
        joined = form.initial['date_joined']
        response = self.client.post(url, {
            'username': 'administrator1',
            'is_active': 'on',
            'date_joined_0': joined.strftime('%Y-%m-%d'),
            'date_joined_1': joined.strftime('%H:%M:%S'),
            'hospital': self.hospital.pk,
            'role': '',
        })
        self.assertContains(response, 'Staff members must have a hospital and a role.')

    def test_hospital_administrator_cannot_open_technical_admin(self):
        self.client.force_login(self.administrator)
        response = self.client.get(reverse('admin:index'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('admin:login'), response.url)


# These tests count attempts, so a fast password method is enough.
@override_settings(
    PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher']
)
class LoginLimitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        hospital = Hospital.objects.create(name='Test Hospital')
        cls.user = User.objects.create_user(
            'reception1', password=PASSWORD, hospital=hospital,
            role=User.Role.RECEPTIONIST,
        )

    def login(self, password, url='login', **extra):
        data = {'username': 'reception1', 'password': password}
        return self.client.post(reverse(url), data, **extra)

    def test_login_is_paused_after_five_wrong_passwords(self):
        for page in ('login', 'admin:login'):
            with self.subTest(page=page):
                computer = {'REMOTE_ADDR': '10.0.0.1' if page == 'login' else '10.0.0.2'}
                for _ in range(5):
                    response = self.login('wrong', page, **computer)
                self.assertContains(response, 'Login paused', status_code=429)
                self.assertEqual(self.login(PASSWORD, page, **computer).status_code, 429)

    def test_another_computer_still_works(self):
        for _ in range(5):
            self.login('wrong', REMOTE_ADDR='10.0.0.1')
        self.assertEqual(
            self.login(PASSWORD, REMOTE_ADDR='10.0.0.2').status_code, 302
        )

    def test_correct_password_resets_the_count(self):
        for _ in range(2):
            for _ in range(4):
                self.login('wrong')
            self.assertEqual(self.login(PASSWORD).status_code, 302)
            self.client.post(reverse('logout'))
