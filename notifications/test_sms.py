import datetime
from io import StringIO

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from patients.models import Patient
from queues import services
from queues.models import Ticket
from queues.test_calling import CallingTestCase

from .models import SmsMessage
from .senders import SmsError
from .sms import plan_messages, send_messages
from .texts import SMS_TEXTS

GSM_LETTERS = set(
    'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
    ' .,:;!?\'"()-+/&%éèàùìò'
)


class FakeSender:
    def __init__(self, error=None):
        self.sent = []
        self.error = error

    def send(self, phone, text):
        if self.error:
            raise self.error
        self.sent.append((phone, text))


class TextTests(SimpleTestCase):
    def test_every_language_is_short_and_cheap(self):
        self.assertEqual(set(SMS_TEXTS), set(Patient.Language.values))
        for language, texts in SMS_TEXTS.items():
            self.assertEqual(set(texts), set(SmsMessage.Kind.values))
            for text in texts.values():
                with self.subTest(language=language, text=text):
                    message = text.format(number='A-1000')
                    self.assertLessEqual(len(message), 160)
                    self.assertLessEqual(set(message), GSM_LETTERS)


class SmsTests(CallingTestCase):
    def setUp(self):
        super().setUp()  # A-001 and A-002 wait, without consent
        self.sender = FakeSender()

    def add(self, letter, **fields):
        fields = {'phone': '+250788000111', 'sms_consent': True,
                  'preferred_language': 'en'} | fields
        patient = self.register(family_name='Sms' + letter, given_name=letter, **fields)
        return self.issue(patient)[0]

    def check(self, sender=None):
        plan_messages()
        return send_messages(sender or self.sender)

    def test_nobody_without_consent_gets_a_message(self):
        Patient.objects.update(phone='+250788000111')
        self.check()
        self.assertEqual(self.sender.sent, [])

    def test_message_is_sent_once_in_the_patients_language(self):
        self.add('x', preferred_language='fr')
        self.check()
        self.check()
        [(phone, text)] = self.sender.sent
        self.assertEqual(phone, '+250788000111')
        self.assertIn('votre numéro est A-003', text)

    def test_message_reveals_nothing_private(self):
        self.add('x')
        self.check()
        text = self.sender.sent[0][1]
        for private in ('Sms', 'P-0', 'Consultation', 'Room', self.hospital.name):
            self.assertNotIn(private, text)

    def test_second_message_when_the_turn_is_near(self):
        for letter in 'abc':
            self.add(letter, sms_consent=False)
        ticket = self.add('x')  # 5 people before
        self.check()
        self.assertEqual(len(self.sender.sent), 1)
        for room in (self.room, self.room2):
            services.call_next(self.doctor, room)
        self.check()
        self.assertEqual(len(self.sender.sent), 2)
        self.assertIn('called soon', self.sender.sent[1][1])
        self.assertEqual(ticket.sms_messages.filter(status='sent').count(), 2)

    def test_changes_before_sending_stop_the_message(self):
        for change in ('called', 'consent', 'hidden'):
            ticket = self.add(change)
            plan_messages()
            patient = Patient.objects.filter(pk=ticket.visit.patient_id)
            if change == 'called':
                Ticket.objects.filter(pk=ticket.pk).update(status='called')
            elif change == 'consent':
                patient.update(sms_consent=False)
            else:
                patient.update(is_active=False)
            with self.subTest(change=change):
                self.assertEqual(send_messages(self.sender), 0)
                self.assertFalse(ticket.sms_messages.exclude(status='dropped').exists())

    def test_old_ticket_message_is_not_sent_late(self):
        ticket = self.add('x')
        plan_messages()
        Ticket.objects.filter(pk=ticket.pk).update(
            created_at=timezone.now() - datetime.timedelta(hours=1))
        self.assertEqual(send_messages(self.sender), 0)

    def test_tries_again_later_then_gives_up(self):
        ticket = self.add('x')
        broken = FakeSender(SmsError('no network'))
        for attempt in (1, 2, 3):
            self.check(broken)
            message = ticket.sms_messages.get(kind='ticket')
            self.assertEqual(message.attempts, attempt)
            self.check(broken)  # too early: nothing happens
            message.refresh_from_db()
            self.assertEqual(message.attempts, attempt)
            SmsMessage.objects.update(next_attempt_at=timezone.now())
        self.assertEqual(message.status, 'failed')
        self.assertEqual(self.check(), 0)

    def test_unknown_error_is_never_repeated(self):
        self.add('x')
        with self.assertRaises(ValueError):
            self.check(FakeSender(ValueError('unclear')))
        self.assertEqual(self.check(), 0)

    @override_settings(DEBUG=True)
    def test_command_with_the_test_sender(self):
        self.add('x')
        call_command('send_sms', '--once', stdout=StringIO())
        self.assertEqual(SmsMessage.objects.filter(status='sent').count(), 1)

    def test_test_sender_is_refused_on_a_real_server(self):
        with self.assertRaises(CommandError):
            call_command('send_sms', '--once', stdout=StringIO())
