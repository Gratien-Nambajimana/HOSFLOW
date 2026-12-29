import logging
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from notifications.senders import get_sender
from notifications.sms import plan_messages, send_messages

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Send SMS messages to patients who agreed. Keep it running; stop with Ctrl+C.'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true', help='check once, then stop')
        parser.add_argument('--seconds', type=int, default=10, help='time between checks')

    def handle(self, *args, once, seconds, **options):
        sender = get_sender()
        if getattr(sender, 'is_test', False) and not settings.DEBUG:
            raise CommandError('The test sender sends nothing. Set SMS_SENDER in .env.')
        self.stdout.write(f'SMS sender: {type(sender).__name__}')
        try:
            while True:
                try:
                    close_old_connections()
                    plan_messages()
                    send_messages(sender)
                except Exception as error:
                    if once:
                        raise
                    # Only the type: details could contain a phone number.
                    logger.error('SMS check failed: %s', type(error).__name__)
                if once:
                    return
                time.sleep(seconds)
        except KeyboardInterrupt:
            self.stdout.write('Stopped.')
