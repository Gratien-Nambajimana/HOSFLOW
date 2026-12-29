from django.contrib.auth.mixins import UserPassesTestMixin
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache

from audit.models import AuditLog
from audit.services import record

from .models import User

Role = User.Role
RECEPTION_ROLES = frozenset({Role.RECEPTIONIST, Role.NURSE})
# Only these roles may decide what is urgent.
CARE_ROLES = frozenset({Role.NURSE, Role.DOCTOR})
# These roles work in a room and call patients.
ROOM_ROLES = CARE_ROLES | {Role.SERVICE_STAFF}
MAX_ID = 2**63 - 1


@method_decorator(never_cache, name='dispatch')
class RoleRequiredMixin(UserPassesTestMixin):
    """Set `roles` to choose who may open a page.

    Visitors are sent to log in. Staff with another role get "No access", and
    the attempt is logged. never_cache stops the Back button from showing
    private pages after logout.
    """

    roles = frozenset()

    def test_func(self):
        user = self.request.user
        return (
            user.is_authenticated
            and user.hospital_id is not None
            and user.role in self.roles
        )

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            pk = self.kwargs.get('pk')
            record(
                self.request.user,
                AuditLog.Action.REFUSED,
                self.request.resolver_match.view_name,
                pk if pk is not None and pk <= MAX_ID else None,
            )
        return super().handle_no_permission()
