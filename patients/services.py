"""The rules for finding, registering and updating patients.

Views call these functions, and an API could reuse them later.
"""

import re

from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone

from audit.models import AuditLog
from audit.services import record
from hospitals.services import lock_hospital

from .models import Patient, comparison_key

MAX_RESULTS = 20
IDENTITY_FIELDS = {'family_name', 'given_name', 'date_of_birth', 'phone'}
# If all of these match, a repeated form is a double click.
FORM_FIELDS = [
    'family_name', 'given_name', 'is_unidentified', 'date_of_birth',
    'is_birth_date_estimated', 'sex', 'phone', 'sms_consent', 'preferred_language',
]


class PossibleDuplicates(Exception):
    """Similar patients exist that the staff member has not yet looked at."""

    def __init__(self, patients):
        super().__init__('Possible duplicate patients')
        self.patients = patients


class PatientIsWaiting(Exception):
    """The patient still has an open ticket today."""


class EditConflict(Exception):
    """Someone else changed the patient after this form was opened."""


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
        keys = [key for word in query.split() if (key := comparison_key(word))]
        found = patients if keys else patients.none()
        for key in keys:
            found = found.filter(
                Q(family_name_key__contains=key) | Q(given_name_key__contains=key)
            )
    record(user, AuditLog.Action.SEARCHED, Patient)
    return found


def find_possible_duplicates(patient):
    """Find similar patients, ignoring accents and capitals in names.

    Similar means the same names in either order, or the same birth date
    together with one same name or the same phone number.
    """
    family = comparison_key(patient.family_name)
    given = comparison_key(patient.given_name)
    similar = Q(pk__in=[])  # matches nobody
    if family and given:
        similar |= Q(family_name_key=family, given_name_key=given)
        similar |= Q(family_name_key=given, given_name_key=family)
    if patient.date_of_birth:
        same_detail = Q(pk__in=[])
        for name in filter(None, (family, given)):
            same_detail |= Q(family_name_key=name) | Q(given_name_key=name)
        if patient.phone:
            same_detail |= Q(phone=patient.phone)
        similar |= same_detail & Q(date_of_birth=patient.date_of_birth)
    return Patient.objects.filter(
        similar, hospital_id=patient.hospital_id, is_active=True
    ).exclude(pk=patient.pk)


def _check_duplicates(patient, reviewed):
    unreviewed = [
        p for p in find_possible_duplicates(patient) if str(p.pk) not in reviewed
    ]
    if unreviewed:
        raise PossibleDuplicates(unreviewed)


@transaction.atomic
def register_patient(patient, user, reviewed=(), form_token=None):
    """Save a new patient. `reviewed` holds the IDs of similar patients that
    staff have already seen and judged to be different people.

    If the same form was already saved, return that patient instead.
    """
    lock_hospital(user.hospital_id)
    if form_token:
        saved = Patient.objects.filter(form_token=form_token).first()
        if saved is None:
            patient.form_token = form_token
        elif saved.is_active and saved.created_by_id == user.pk and all(
            getattr(saved, name) == getattr(patient, name) for name in FORM_FIELDS
        ):
            return saved
        # Otherwise the form was reused for someone else: register normally.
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
def update_patient(patient, user, changed_fields, version, reviewed=()):
    """Save only the fields that changed, and log which ones they were.

    `version` is the patient's version when the form was opened.
    """
    lock_hospital(user.hospital_id)
    before = Patient.objects.get(pk=patient.pk)
    if str(version) != str(before.version):
        raise EditConflict
    # Typing the same phone number in another way is not a change.
    changed_fields = [
        name for name in changed_fields if getattr(before, name) != getattr(patient, name)
    ]
    if not changed_fields:
        return patient
    if IDENTITY_FIELDS & set(changed_fields):
        # Warn only about people who were not already similar before this edit.
        known = [str(p.pk) for p in find_possible_duplicates(before)]
        _check_duplicates(patient, [*reviewed, *known])
    patient.version = before.version + 1
    patient.save(update_fields=[*changed_fields, 'version'])
    record(user, AuditLog.Action.UPDATED, Patient, patient.pk, changed_fields)
    return patient


@transaction.atomic
def hide_patient(pk, user, reason):
    """Remove a mistaken record from searches without deleting it.

    Raises Patient.DoesNotExist if it is already hidden.
    """
    lock_hospital(user.hospital_id)
    patient = patients_for(user).get(pk=pk)
    if patient.visits.filter(
        date=timezone.localdate(), tickets__status__in=['waiting', 'called', 'serving']
    ).exists():
        raise PatientIsWaiting
    patient.is_active = False
    patient.version += 1  # an edit form that is still open must not save
    patient.save(update_fields=['is_active', 'version'])
    record(user, AuditLog.Action.HIDDEN, Patient, patient.pk, reason=reason)


def hidden_patients_for(user):
    return Patient.objects.filter(hospital_id=user.hospital_id, is_active=False)


@transaction.atomic
def restore_patient(pk, user):
    """Undo hide_patient."""
    lock_hospital(user.hospital_id)
    patient = hidden_patients_for(user).get(pk=pk)
    patient.is_active = True
    patient.version += 1
    patient.save(update_fields=['is_active', 'version'])
    record(user, AuditLog.Action.RESTORED, Patient, patient.pk)
