from django.contrib import messages
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import PasswordChangeView
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.translation import gettext as _
from django.views import View

from audit.models import AuditLog
from audit.services import record

from .forms import StaffCreateForm, StaffEditForm
from .models import User
from .permissions import Role, RoleRequiredMixin

Action = AuditLog.Action


class HomeView(LoginRequiredMixin, View):
    """Sends each person to the page they need for their work."""

    def get(self, request):
        user = request.user
        if user.role == Role.ADMINISTRATOR:
            return redirect('analytics:report')
        if user.role in {Role.DOCTOR, Role.SERVICE_STAFF}:
            return redirect('queues:room')
        if user.role == Role.NURSE and user.services.exists():
            return redirect('queues:room')
        if user.role in {Role.NURSE, Role.RECEPTIONIST}:
            if user.hospital.registers_patients:
                return redirect('patients:search')
            return redirect('queues:quick_ticket')
        return redirect('admin:index')


class OwnPasswordView(PasswordChangeView):
    template_name = 'accounts/form.html'
    success_url = reverse_lazy('home')

    def get_context_data(self, **kwargs):
        # Translated here, because the language differs for each request.
        return super().get_context_data(**kwargs) | {'heading': _('Change my password')}

    def form_valid(self, form):
        record(self.request.user, Action.UPDATED, User, self.request.user.pk, ['password'])
        messages.success(self.request, _('Your password is changed.'))
        return super().form_valid(form)


class StaffView(RoleRequiredMixin, View):
    """Administrators manage staff of their own hospital only."""

    roles = {Role.ADMINISTRATOR}

    def staff(self):
        return User.objects.filter(
            hospital_id=self.request.user.hospital_id, is_superuser=False
        )

    def get_member(self, pk):
        # Not themselves: nobody may give themselves another role.
        return get_object_or_404(self.staff().exclude(pk=self.request.user.pk), pk=pk)

    def show(self, form, heading):
        return render(
            self.request, 'accounts/form.html', {'form': form, 'heading': heading}
        )

    def saved(self):
        messages.success(self.request, _('Saved.'))
        return redirect('accounts:list')


class StaffListView(StaffView):
    def get(self, request):
        staff = self.staff().prefetch_related('services').order_by('-is_active', 'username')
        return render(request, 'accounts/list.html', {'staff': staff})


class StaffCreateView(StaffView):
    def get(self, request):
        form = StaffCreateForm(hospital_id=request.user.hospital_id)
        return self.show(form, _('Add a staff member'))

    @transaction.atomic
    def post(self, request):
        form = StaffCreateForm(request.POST, hospital_id=request.user.hospital_id)
        if not form.is_valid():
            return self.show(form, _('Add a staff member'))
        member = form.save()
        record(request.user, Action.CREATED, User, member.pk)
        return self.saved()


class StaffEditView(StaffView):
    def get(self, request, pk):
        member = self.get_member(pk)
        form = StaffEditForm(instance=member, hospital_id=member.hospital_id)
        return self.show(form, member.get_username())

    @transaction.atomic
    def post(self, request, pk):
        member = self.get_member(pk)
        username = member.get_username()
        form = StaffEditForm(
            request.POST, instance=member, hospital_id=member.hospital_id
        )
        if not form.is_valid():
            return self.show(form, username)
        form.save()
        if form.changed_data:
            record(request.user, Action.UPDATED, User, pk, form.changed_data)
        return self.saved()


class StaffPasswordView(StaffView):
    def get(self, request, pk):
        member = self.get_member(pk)
        return self.show(SetPasswordForm(member), self.heading(member))

    @transaction.atomic
    def post(self, request, pk):
        member = self.get_member(pk)
        form = SetPasswordForm(member, request.POST)
        if not form.is_valid():
            return self.show(form, self.heading(member))
        form.save()
        record(request.user, Action.UPDATED, User, pk, ['password'])
        return self.saved()

    def heading(self, member):
        return _('New password for %(name)s') % {'name': member.get_username()}
