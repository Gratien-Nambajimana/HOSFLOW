from accounts.permissions import RECEPTION_ROLES, RoleRequiredMixin


class PatientAccessMixin(RoleRequiredMixin):
    roles = RECEPTION_ROLES
