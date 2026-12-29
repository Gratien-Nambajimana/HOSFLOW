"""Decides which SMS messages are needed, and sends them.

This runs in its own program (manage.py send_sms), apart from the web pages, so
a slow or broken connection never delays reception. SMS is only an extra: paper
tickets and the screen must always be enough.
"""

from datetime import timedelta

from django.utils import timezone

from hospitals.models import Service
from queues.models import Ticket
from queues.services import waiting_for

from .models import SmsMessage
from .senders import SmsError
from .texts import SMS_TEXTS

PEOPLE_BEFORE = 3  # send "soon" when at most this many people are ahead
TICKET_MAX_AGE = timedelta(minutes=30)  # later than this it is no longer useful
MAX_ATTEMPTS = 3

Kind = SmsMessage.Kind
Status = SmsMessage.Status


def may_receive_sms(patient):
    # There is no patient when the hospital uses "queue only".
    return bool(patient and patient.sms_consent and patient.phone and patient.is_active)


def _is_new(ticket):
    return ticket.created_at > timezone.now() - TICKET_MAX_AGE


def plan_messages():
    """Add the messages that are needed now. Safe to run again and again."""
    planned = []
    today = timezone.localdate()
    services = Service.objects.filter(
        tickets__date=today, tickets__status=Ticket.Status.WAITING
    ).distinct()
    for service in services:
        waiting = waiting_for(service).select_related('visit__patient')
        for people_before, ticket in enumerate(waiting.prefetch_related('sms_messages')):
            if not may_receive_sms(ticket.visit.patient):
                continue
            existing = {message.kind for message in ticket.sms_messages.all()}
            is_near = people_before <= PEOPLE_BEFORE
            if not existing and _is_new(ticket):
                planned.append(SmsMessage(ticket=ticket, kind=Kind.TICKET))
                if is_near:
                    # Two messages at the same moment would only cost money.
                    planned.append(SmsMessage(
                        ticket=ticket, kind=Kind.SOON, status=Status.DROPPED
                    ))
            elif is_near and Kind.SOON not in existing:
                planned.append(SmsMessage(ticket=ticket, kind=Kind.SOON))
    SmsMessage.objects.bulk_create(planned, ignore_conflicts=True)


def _is_still_useful(message):
    # Checked just before sending: the patient may have been called, or may no
    # longer agree to receive messages.
    ticket = message.ticket
    return (
        ticket.status == Ticket.Status.WAITING
        and ticket.date == timezone.localdate()
        and may_receive_sms(ticket.visit.patient)
        and (message.kind != Kind.TICKET or _is_new(ticket))
    )


def send_messages(sender):
    """Send everything that is due. Returns how many messages were sent."""
    due = SmsMessage.objects.filter(
        status=Status.PENDING, next_attempt_at__lte=timezone.now()
    ).values_list('pk', flat=True)
    return sum(_send_one(sender, pk) for pk in list(due))


def _send_one(sender, pk):
    # Claim it first. If the program stops halfway, the patient misses one
    # message instead of receiving it again and again.
    claimed = SmsMessage.objects.filter(pk=pk, status=Status.PENDING).update(
        status=Status.SENDING
    )
    if not claimed:
        return False
    message = SmsMessage.objects.select_related('ticket__visit__patient').get(pk=pk)
    if not _is_still_useful(message):
        message.status = Status.DROPPED
        message.save()
        return False

    patient = message.ticket.visit.patient
    text = SMS_TEXTS[patient.preferred_language][message.kind].format(
        number=message.ticket.reference
    )
    message.attempts += 1
    try:
        sender.send(patient.phone, text)
    except SmsError:
        if message.attempts >= MAX_ATTEMPTS:
            message.status = Status.FAILED
        else:
            message.status = Status.PENDING
            message.next_attempt_at = timezone.now() + timedelta(
                minutes=message.attempts
            )
        message.save()
        return False
    except Exception:
        # Unknown problem: it may have been sent, so do not try again.
        message.status = Status.FAILED
        message.save()
        raise
    message.status = Status.SENT
    message.sent_at = timezone.now()
    message.save()
    return True
