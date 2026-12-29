from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View

from patients.models import Patient
from patients.permissions import PatientAccessMixin
from patients.services import patients_for

from . import services
from .forms import TicketForm
from .texts import TICKET_TEXTS


class TicketCreateView(PatientAccessMixin, View):
    def get(self, request, patient_id):
        return self.show(patient_id, TicketForm(user=request.user))

    def post(self, request, patient_id):
        form = TicketForm(request.POST, user=request.user)
        if not form.is_valid():
            return self.show(patient_id, form)
        try:
            ticket, created = services.issue_ticket(
                request.user, patient_id, form.cleaned_data['service']
            )
        except Patient.DoesNotExist:
            raise Http404
        if not created:
            messages.info(
                request, _('This patient already has a ticket for this service.')
            )
        return redirect('queues:ticket', pk=ticket.pk)

    def show(self, patient_id, form):
        patient = get_object_or_404(patients_for(self.request.user), pk=patient_id)
        tickets = services.tickets_for(self.request.user).filter(
            visit__patient=patient, date=timezone.localdate()
        )
        return render(
            self.request,
            'queues/ticket_form.html',
            {
                'patient': patient,
                'form': form,
                'tickets': tickets.select_related('service'),
            },
        )


class TicketView(PatientAccessMixin, View):
    """The page that is printed. It must never show who the patient is."""

    def get(self, request, pk):
        ticket = get_object_or_404(
            services.tickets_for(request.user).select_related(
                'hospital', 'service', 'visit__patient'
            ),
            pk=pk,
        )
        language = ticket.visit.patient.preferred_language
        return render(
            request,
            'queues/ticket.html',
            {
                'ticket': ticket,
                'language': language,
                'service_name': ticket.service.name_in(language),
                'texts': TICKET_TEXTS[language],
            },
        )
