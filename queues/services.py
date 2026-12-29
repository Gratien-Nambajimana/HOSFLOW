"""The rules for giving patients a place in a queue."""

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from audit.models import AuditLog
from audit.services import record
from hospitals.models import Service
from hospitals.services import lock_hospital
from patients.services import patients_for

from .models import Ticket, Visit


def services_for(user):
    """The services this staff member can send patients to."""
    return Service.objects.filter(hospital_id=user.hospital_id, is_active=True)


def tickets_for(user):
    """The only tickets this staff member may reach."""
    return Ticket.objects.filter(hospital_id=user.hospital_id)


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

    existing = visit.tickets.filter(
        service=service, status__in=Ticket.OPEN_STATUSES
    ).first()
    if existing:
        return existing, False

    last = Ticket.objects.filter(
        hospital_id=user.hospital_id, date=today, letter=service.ticket_letter
    ).aggregate(last=Max('number'))['last']
    ticket = Ticket.objects.create(
        hospital_id=user.hospital_id,
        visit=visit,
        service=service,
        date=today,
        letter=service.ticket_letter,
        number=(last or 0) + 1,
        created_by=user,
    )
    record(user, AuditLog.Action.CREATED, Ticket, ticket.pk)
    return ticket, True
