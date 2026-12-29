from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views import View

from audit.models import AuditLog
from audit.services import record

from . import services
from .forms import PatientForm, PatientSearchForm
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


class PatientFormView(PatientAccessMixin, View):
    """Shared steps for registering and editing: validate, warn, then save."""

    def save(self, form, reviewed):
        raise NotImplementedError

    def show(self, form, **context):
        return render(self.request, 'patients/form.html', {'form': form} | context)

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
        messages.success(self.request, _('Patient saved.'))
        return redirect('patients:detail', pk=patient.pk)


class PatientCreateView(PatientFormView):
    def get(self, request):
        return self.show(PatientForm())

    def post(self, request):
        return self.submit(PatientForm(request.POST))

    def save(self, form, reviewed):
        return services.register_patient(form.instance, self.request.user, reviewed)


class PatientUpdateView(PatientFormView):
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
            form.instance, self.request.user, form.changed_data, reviewed
        )
