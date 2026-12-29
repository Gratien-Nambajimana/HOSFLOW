from .models import Hospital


def lock_hospital(hospital_id):
    """Make other registrations and tickets wait, so two desks cannot clash.

    Call it inside a transaction. PostgreSQL locks the row. SQLite ignores
    this, which is one reason it is used only for early development.
    """
    Hospital.objects.select_for_update().get(pk=hospital_id)
