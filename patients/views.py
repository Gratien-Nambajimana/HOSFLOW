import uuid

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views import View

from accounts.permissions import Role, RoleRequiredMixin
from audit.models import AuditLog
from audit.services import record

from . import services
from .forms import HidePatientForm, PatientForm, PatientSearchForm
from .models import Patient
from .permissions import PatientAccessMixin


class PatientSearchView(PatientAccessMixin, View):
    def get(self, request):
        return render(request, 'patients/search.html', {'form': PatientSearchForm()})

    def post(self, request):
        # POST, not GET: a name in the web address would be kept in browser
        # history and server logs.
        form = PatientSearchForm(request.POST)
        context = {'form': form}
        if form.is_valid():
            limit = services.MAX_RESULTS
            found = list(
                services.search_patients(request.user, form.cleaned_data['query'])[
                    : limit + 1
                ]
            )
            context |= {
                'searched': True,
                'patients': found[:limit],
                'has_more': len(found) > limit,
            }
        return render(request, 'patients/search.html', context)


class PatientDetailView(PatientAccessMixin, View):
    def get(self, request, pk):
        patient = get_object_or_404(services.patients_for(request.user), pk=pk)
        record(request.user, AuditLog.Action.VIEWED, Patient, patient.pk)
        return render(request, 'patients/detail.html', {'patient': patient})


class PatientHideView(PatientAccessMixin, View):
    def get(self, request, pk):
        return self.show(pk, HidePatientForm())

    def post(self, request, pk):
        form = HidePatientForm(request.POST)
        if not form.is_valid():
            return self.show(pk, form)
        try:
            services.hide_patient(pk, request.user, form.cleaned_data['reason'])
        except Patient.DoesNotExist:
            raise Http404
        except services.PatientIsWaiting:
            form.add_error(
                None, _('This patient is in a queue. Cancel or finish the ticket first.')
            )
            return self.show(pk, form)
        messages.success(request, _('The record is now hidden.'))
        return redirect('patients:search')

    def show(self, pk, form):
        patient = get_object_or_404(services.patients_for(self.request.user), pk=pk)
        return render(
            self.request, 'patients/hide.html', {'patient': patient, 'form': form}
        )


class HiddenPatientsView(RoleRequiredMixin, View):
    """Lets administrators undo a mistake without seeing who the patient is."""

    roles = {Role.ADMINISTRATOR}
    max_entries = 50

    def get(self, request):
        hidden = services.hidden_patients_for(request.user).in_bulk()
        entries = AuditLog.objects.filter(
            action=AuditLog.Action.HIDDEN,
            record_type=Patient._meta.label_lower,
            record_id__in=hidden,
        ).select_related('user')
        rows = {}  # newest first, and only the last time each was hidden
        for entry in entries:
            rows.setdefault(entry.record_id, {
                'patient': hidden[entry.record_id],
                'entry': entry,
                'reason': dict(Patient.HideReason.choices).get(entry.reason, ''),
            })
        return render(
            request,
            'patients/hidden.html',
            {'rows': list(rows.values())[: self.max_entries]},
        )

    def post(self, request):
        pk = request.POST.get('patient', '')
        try:
            services.restore_patient(int(pk) if pk.isdecimal() else None, request.user)
        except Patient.DoesNotExist:
            raise Http404
        messages.success(request, _('The record is visible again.'))
        return redirect('patients:hidden')


class PatientFormView(PatientAccessMixin, View):
    """Shared steps for registering and editing: validate, warn, then save."""

    next_page = None

    def save(self, form, reviewed):
        raise NotImplementedError

    def show(self, form, **context):
        # When a form is shown again, keep the values it was opened with.
        context['form'] = form
        context['version'] = self.request.POST.get('version', form.instance.version)
        context['form_token'] = self.request.POST.get('form_token', uuid.uuid4())
        return render(self.request, 'patients/form.html', context)

    def submit(self, form):
        if not form.is_valid():
            return self.show(form)
        reviewed = self.request.POST.getlist('reviewed')
        try:
            patient = self.save(form, reviewed)
        except services.PossibleDuplicates as warning:
            record(self.request.user, AuditLog.Action.SEARCHED, Patient)
            return self.show(
                form,
                duplicates=warning.patients,
                reviewed=reviewed + [str(p.pk) for p in warning.patients],
            )
        except services.EditConflict:
            return self.show(form, conflict=True)
        messages.success(self.request, _('Patient saved.'))
        return redirect(self.next_page, pk=patient.pk)


class PatientCreateView(PatientFormView):
    next_page = 'queues:ticket_create'  # a new patient came for a service

    def get(self, request):
        return self.show(PatientForm())

    def post(self, request):
        return self.submit(PatientForm(request.POST))

    def save(self, form, reviewed):
        try:
            token = uuid.UUID(self.request.POST.get('form_token', ''))
        except ValueError:
            token = None
        return services.register_patient(
            form.instance, self.request.user, reviewed, token
        )


class PatientUpdateView(PatientFormView):
    next_page = 'patients:detail'

    def get_patient(self, pk):
        return get_object_or_404(services.patients_for(self.request.user), pk=pk)

    def get(self, request, pk):
        patient = self.get_patient(pk)
        record(request.user, AuditLog.Action.VIEWED, Patient, patient.pk)
        return self.show(PatientForm(instance=patient))

    def post(self, request, pk):
        return self.submit(PatientForm(request.POST, instance=self.get_patient(pk)))

    def save(self, form, reviewed):
        return services.update_patient(
            form.instance,
            self.request.user,
            form.changed_data,
            self.request.POST.get('version'),
            reviewed,
        )
