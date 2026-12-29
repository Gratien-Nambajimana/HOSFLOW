"""The rules for queues: giving tickets, calling patients and urgency.

Every change locks the hospital row first and then reads the ticket again, so
two staff members can never act on the same ticket at the same moment.
"""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.permissions import CARE_ROLES
from audit.models import AuditLog
from audit.services import record
from hospitals.models import Room, Service
from hospitals.services import lock_hospital
from patients.services import patients_for

from .models import Ticket, Visit

Status = Ticket.Status
Action = AuditLog.Action


class QueueError(Exception):
    """The action is not possible now. The message is shown to staff."""


def services_for(user):
    """The services this staff member can send patients to."""
    return Service.objects.filter(hospital_id=user.hospital_id, is_active=True)


def tickets_for(user):
    """The only tickets this staff member may reach."""
    return Ticket.objects.filter(hospital_id=user.hospital_id)


def rooms_for(user):
    """Open rooms of the services this staff member is assigned to."""
    return Room.objects.filter(
        hospital_id=user.hospital_id,
        is_active=True,
        service__is_active=True,
        service__in=user.services.all(),
    ).select_related('service')


def todays_tickets(service):
    return Ticket.objects.filter(service=service, date=timezone.localdate())


def waiting_for(service):
    """Who is next: urgent tickets first, then whoever arrived first."""
    return todays_tickets(service).filter(status=Status.WAITING).order_by(
        '-is_urgent', 'created_at', 'pk'
    )


def current_ticket(room):
    return Ticket.objects.filter(
        room=room, date=timezone.localdate(), status__in=[Status.CALLED, Status.SERVING]
    ).first()


@transaction.atomic
def issue_ticket(user, patient_id, service):
    """Give the patient a ticket for today. Returns (ticket, created).

    A patient who already waits for this service keeps their place: the
    existing ticket is returned, so a double click changes nothing.

    Raises Patient.DoesNotExist if the patient is hidden or not reachable.
    """
    lock_hospital(user.hospital_id)
    patient = patients_for(user).get(pk=patient_id)
    today = timezone.localdate()
    visit, _created = Visit.objects.get_or_create(patient=patient, date=today)
    return _issue(user, visit, service)


@transaction.atomic
def issue_quick_ticket(user, service, language, form_token=None):
    """Give a ticket without knowing who the patient is ("queue only").

    If the same form was already used for the same ticket, return that one.
    Returns (ticket, created).
    """
    if user.hospital.registers_patients:
        raise PermissionDenied
    lock_hospital(user.hospital_id)
    if form_token and Visit.objects.filter(form_token=form_token).exists():
        used = tickets_for(user).filter(
            visit__form_token=form_token,
            visit__ticket_language=language,
            service=service,
            created_by=user,
        ).first()
        if used:
            return used, False
        form_token = None  # reused for someone else: give a normal new ticket
    visit = Visit.objects.create(
        date=timezone.localdate(), ticket_language=language, form_token=form_token
    )
    return _issue(user, visit, service)


def _issue(user, visit, service):
    """Add a ticket to today's visit. The hospital must already be locked."""
    existing = visit.tickets.filter(
        service=service, status__in=Ticket.OPEN_STATUSES
    ).first()
    if existing:
        return existing, False

    last = Ticket.objects.filter(
        hospital_id=user.hospital_id, date=visit.date, letter=service.ticket_letter
    ).aggregate(last=Max('number'))['last']
    ticket = Ticket.objects.create(
        hospital_id=user.hospital_id,
        visit=visit,
        service=service,
        date=visit.date,
        letter=service.ticket_letter,
        number=(last or 0) + 1,
        created_by=user,
    )
    record(user, Action.CREATED, Ticket, ticket.pk)
    return ticket, True


def _get_ticket(user, pk, status, **filters):
    """Lock, read today's ticket again, and check that it is still in `status`."""
    lock_hospital(user.hospital_id)
    ticket = tickets_for(user).get(pk=pk, date=timezone.localdate(), **filters)
    if ticket.status != status:
        raise QueueError(_('Someone else has just changed this ticket.'))
    return ticket


def _save(user, ticket, action, **values):
    for name, value in values.items():
        setattr(ticket, name, value)
    ticket.save(update_fields=list(values))
    record(user, action, Ticket, ticket.pk)
    return ticket


def _call(user, room, ticket):
    if current_ticket(room):
        raise QueueError(_('Finish with the current patient first.'))
    now = timezone.now()
    return _save(
        user,
        ticket,
        Action.CALLED,
        status=Status.CALLED,
        room=room,
        called_at=ticket.called_at or now,
        announced_at=now,
    )


@transaction.atomic
def call_next(user, room):
    lock_hospital(user.hospital_id)
    ticket = waiting_for(room.service).first()
    if ticket is None:
        raise QueueError(_('Nobody is waiting.'))
    return _call(user, room, ticket)


@transaction.atomic
def call_missed(user, room, pk):
    """Call a patient who did not come the first time."""
    ticket = _get_ticket(user, pk, Status.MISSED, service=room.service)
    if ticket.visit.tickets.filter(
        service=room.service, status__in=Ticket.OPEN_STATUSES
    ).exists():
        raise QueueError(_('This patient already has a newer ticket.'))
    return _call(user, room, ticket)


@transaction.atomic
def announce_again(user, room, pk):
    ticket = _get_ticket(user, pk, Status.CALLED, room=room)
    return _save(user, ticket, Action.CALLED, announced_at=timezone.now())


@transaction.atomic
def start(user, room, pk):
    ticket = _get_ticket(user, pk, Status.CALLED, room=room)
    return _save(
        user, ticket, Action.STARTED, status=Status.SERVING, started_at=timezone.now()
    )


@transaction.atomic
def mark_missed(user, room, pk):
    ticket = _get_ticket(user, pk, Status.CALLED, room=room)
    return _save(user, ticket, Action.MISSED, status=Status.MISSED)


@transaction.atomic
def finish(user, room, pk, next_service=None):
    """Finish, and give a ticket for `next_service` if there is one.

    Returns the new ticket, or None.
    """
    ticket = _get_ticket(user, pk, Status.SERVING, room=room)
    _save(
        user, ticket, Action.FINISHED,
        status=Status.FINISHED, finished_at=timezone.now(),
    )
    if next_service is None:
        return None
    return _issue(user, ticket.visit, next_service)[0]


@transaction.atomic
def set_urgent(user, room, pk, urgent):
    """Record a decision made by a nurse or doctor.

    Clinical urgency is a professional judgement. Never call this from code
    that decides, scores or suggests urgency by itself.
    """
    if user.role not in CARE_ROLES:
        raise PermissionDenied
    ticket = _get_ticket(user, pk, Status.WAITING, service=room.service)
    action = Action.MARKED_URGENT if urgent else Action.UNMARKED_URGENT
    return _save(user, ticket, action, is_urgent=urgent)


@transaction.atomic
def cancel(user, pk):
    """Cancel a ticket given by mistake, before the patient is called."""
    ticket = _get_ticket(user, pk, Status.WAITING)
    return _save(user, ticket, Action.CANCELLED, status=Status.CANCELLED)
