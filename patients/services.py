"""The rules for finding, registering and updating patients.

Views call these functions, and an API could reuse them later.
"""

import re

from django.db import transaction
from django.db.models import Max, Q

from audit.models import AuditLog
from audit.services import record
from hospitals.models import Hospital

from .models import Patient

MAX_RESULTS = 20
IDENTITY_FIELDS = {'family_name', 'given_name', 'date_of_birth'}


class PossibleDuplicates(Exception):
    """Similar patients exist that the staff member has not yet looked at."""

    def __init__(self, patients):
        super().__init__('Possible duplicate patients')
        self.patients = patients


def normalise_phone(value):
    """Turn "0788 123 456" into "+250788123456" so that numbers can be compared."""
    phone = re.sub(r'[\s().-]', '', value)
    if phone.startswith('00'):
        return '+' + phone[2:]
    if re.fullmatch(r'0[0-9]{9}', phone):
        return '+250' + phone[1:]
    if re.fullmatch(r'250[0-9]{9}', phone):
        return '+' + phone
    return phone


def patients_for(user):
    """The only patients this staff member may reach. Start every query here."""
    return Patient.objects.filter(hospital_id=user.hospital_id, is_active=True)


def search_patients(user, query):
    """Find patients by reference, exact phone number, or parts of their names."""
    patients = patients_for(user)
    if match := re.fullmatch(r'[Pp]-?([0-9]{1,9})', query):
        found = patients.filter(number=int(match[1]))
    elif re.fullmatch(r'[+0-9][0-9\s().-]*', query):
        found = patients.filter(phone=normalise_phone(query))
    else:
        found = patients
        for word in query.split():
            found = found.filter(
                Q(family_name__icontains=word) | Q(given_name__icontains=word)
            )
    record(user, AuditLog.Action.SEARCHED, Patient)
    return found


def find_possible_duplicates(patient):
    """Same names in either order, or one same name with the same birth date."""
    family, given = patient.family_name, patient.given_name
    if not (family and given):
        return Patient.objects.none()
    similar = Q(family_name__iexact=family, given_name__iexact=given) | Q(
        family_name__iexact=given, given_name__iexact=family
    )
    if patient.date_of_birth:
        one_name = Q()
        for name in (family, given):
            one_name |= Q(family_name__iexact=name) | Q(given_name__iexact=name)
        similar |= one_name & Q(date_of_birth=patient.date_of_birth)
    return Patient.objects.filter(
        similar, hospital_id=patient.hospital_id, is_active=True
    ).exclude(pk=patient.pk)


def _check_duplicates(patient, reviewed):
    unreviewed = [
        p for p in find_possible_duplicates(patient) if str(p.pk) not in reviewed
    ]
    if unreviewed:
        raise PossibleDuplicates(unreviewed)


def _lock_hospital(hospital_id):
    """Make other registrations wait, so two desks cannot clash.

    PostgreSQL locks the row. SQLite ignores this, which is one reason it is
    used only for early development.
    """
    Hospital.objects.select_for_update().get(pk=hospital_id)


@transaction.atomic
def register_patient(patient, user, reviewed=()):
    """Save a new patient. `reviewed` holds the IDs of similar patients that
    staff have already seen and judged to be different people."""
    _lock_hospital(user.hospital_id)
    patient.hospital_id = user.hospital_id
    patient.created_by = user
    _check_duplicates(patient, reviewed)
    last = Patient.objects.filter(hospital_id=user.hospital_id).aggregate(
        last=Max('number')
    )['last']
    patient.number = (last or 0) + 1
    patient.save()
    record(user, AuditLog.Action.CREATED, Patient, patient.pk)
    return patient


@transaction.atomic
def update_patient(patient, user, changed_fields, reviewed=()):
    """Save only the fields that changed, and log which ones they were."""
    if not changed_fields:
        return patient
    _lock_hospital(user.hospital_id)
    if IDENTITY_FIELDS & set(changed_fields):
        _check_duplicates(patient, reviewed)
    patient.save(update_fields=changed_fields)
    record(user, AuditLog.Action.UPDATED, Patient, patient.pk, changed_fields)
    return patient
