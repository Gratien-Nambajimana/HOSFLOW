from accounts.permissions import RECEPTION_ROLES, RoleRequiredMixin


class PatientAccessMixin(RoleRequiredMixin):
    """For pages about patients. Closed when the hospital uses "queue only"."""

    roles = RECEPTION_ROLES

    def test_func(self):
        return super().test_func() and self.request.user.hospital.registers_patients
