"""Ways to send an SMS. Choose one with SMS_SENDER in the .env file.

To connect a real SMS company or a GSM modem, add a class with the same `send`
method and put its path in SMS_SENDER. Keep its password in .env.
"""

from django.conf import settings
from django.utils.module_loading import import_string


class SmsError(Exception):
    """The message was certainly not sent, so it is safe to try again."""


class TestSender:
    """Shows messages in the terminal. Nothing reaches a real phone."""

    is_test = True

    def send(self, phone, text):
        print(f'[TEST SMS, not sent] to ...{phone[-3:]}: {text}', flush=True)


def get_sender():
    return import_string(settings.SMS_SENDER)()
