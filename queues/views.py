import uuid

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View

from accounts.permissions import (
    CARE_ROLES,
    RECEPTION_ROLES,
    ROOM_ROLES,
    RoleRequiredMixin,
)
from audit.models import AuditLog
from audit.services import record
from hospitals.models import Room
from navigation.models import Directions
from patients.models import Patient
from patients.permissions import PatientAccessMixin
from patients.services import patients_for

from . import services
from .forms import FinishForm, QuickTicketForm, TicketForm
from .models import Ticket
from .texts import TICKET_TEXTS

ROOM_KEY = 'room_id'


class TicketCreateView(PatientAccessMixin, View):
    def get(self, request, pk):
        return self.show(pk, TicketForm(user=request.user))

    def post(self, request, pk):
        form = TicketForm(request.POST, user=request.user)
        if not form.is_valid():
            return self.show(pk, form)
        try:
            ticket, created = services.issue_ticket(
                request.user, pk, form.cleaned_data['service']
            )
        except Patient.DoesNotExist:
            raise Http404
        if not created:
            messages.info(
                request, _('This patient already has a ticket for this service.')
            )
        return redirect('queues:ticket', pk=ticket.pk)

    def show(self, pk, form):
        patient = get_object_or_404(patients_for(self.request.user), pk=pk)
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


class QuickTicketView(RoleRequiredMixin, View):
    """Reception's page when the hospital uses "queue only"."""

    roles = RECEPTION_ROLES
    max_tickets = 10

    def test_func(self):
        return (
            super().test_func() and not self.request.user.hospital.registers_patients
        )

    def get(self, request):
        return self.show(QuickTicketForm(user=request.user))

    def post(self, request):
        form = QuickTicketForm(request.POST, user=request.user)
        if not form.is_valid():
            return self.show(form)
        try:
            token = uuid.UUID(request.POST.get('form_token', ''))
        except ValueError:
            token = None
        ticket, _created = services.issue_quick_ticket(
            request.user, form_token=token, **form.cleaned_data
        )
        return redirect('queues:ticket', pk=ticket.pk)

    def show(self, form):
        waiting = services.tickets_for(self.request.user).filter(
            date=timezone.localdate(), status=Ticket.Status.WAITING
        )
        return render(
            self.request,
            'queues/quick_ticket.html',
            {
                'form': form,
                'form_token': uuid.uuid4(),
                'services': services.services_for(self.request.user),
                'tickets': waiting.select_related('service').order_by('-pk')[
                    : self.max_tickets
                ],
            },
        )


class TicketView(RoleRequiredMixin, View):
    """The page that is printed. It must never show who the patient is."""

    roles = RECEPTION_ROLES | ROOM_ROLES

    def get(self, request, pk):
        ticket = get_object_or_404(
            services.tickets_for(request.user).select_related(
                'hospital', 'service', 'visit__patient'
            ),
            pk=pk,
        )
        language = ticket.visit.language
        directions = Directions.objects.filter(service=ticket.service).first()
        return render(
            request,
            'queues/ticket.html',
            {
                'ticket': ticket,
                'language': language,
                'service_name': ticket.service.name_in(language),
                'texts': TICKET_TEXTS[language],
                'place': directions and directions.place,
                'steps': directions and directions.steps_in(language),
            },
        )


class TicketCancelView(RoleRequiredMixin, View):
    roles = RECEPTION_ROLES

    def post(self, request, pk):
        try:
            ticket = services.cancel(request.user, pk)
        except Ticket.DoesNotExist:
            raise Http404
        except services.QueueError as error:
            messages.error(request, error)
            return redirect('home')
        messages.success(request, _('The ticket is cancelled.'))
        if not request.user.hospital.registers_patients:
            return redirect('queues:quick_ticket')
        return redirect('queues:ticket_create', pk=ticket.visit.patient_id)


class RoomChooseView(RoleRequiredMixin, View):
    roles = ROOM_ROLES

    def get(self, request):
        rooms = services.rooms_for(request.user)
        return render(request, 'queues/room_choose.html', {'rooms': rooms})

    def post(self, request):
        pk = request.POST.get('room', '')
        if not pk.isdecimal():
            raise Http404
        room = get_object_or_404(services.rooms_for(request.user), pk=pk)
        request.session[ROOM_KEY] = room.pk
        return redirect('queues:room')


class RoomMixin(RoleRequiredMixin):
    """Finds the room chosen earlier, or sends the user to choose one."""

    roles = ROOM_ROLES

    def get_room(self):
        # Checked every time: the assignment may have changed since.
        return (
            services.rooms_for(self.request.user)
            .filter(pk=self.request.session.get(ROOM_KEY))
            .first()
        )


class RoomView(RoomMixin, View):
    """The working page of everyone who calls patients."""

    def get(self, request):
        room = self.get_room()
        if room is None:
            return redirect('queues:room_choose')
        record(request.user, AuditLog.Action.VIEWED, Room, room.pk)
        missed = services.todays_tickets(room.service).filter(
            status=Ticket.Status.MISSED
        )
        return render(
            request,
            'queues/room.html',
            {
                'room': room,
                'current': services.current_ticket(room),
                'waiting': services.waiting_for(room.service).select_related(
                    'visit__patient'
                ),
                'missed': missed.select_related('visit__patient'),
                'show_names': request.user.hospital.registers_patients,
                'can_decide_urgency': request.user.role in CARE_ROLES,
                'finish_form': FinishForm(user=request.user, room=room),
            },
        )


class RoomActionView(RoomMixin, View):
    """One button press on the room page."""

    def test_func(self):
        if self.kwargs['action'] in {'urgent', 'not-urgent'}:
            self.roles = CARE_ROLES
        return super().test_func()

    ticket_actions = {
        'call-missed': services.call_missed,
        'announce': services.announce_again,
        'start': services.start,
        'missed': services.mark_missed,
        'urgent': lambda user, room, pk: services.set_urgent(user, room, pk, True),
        'not-urgent': lambda user, room, pk: services.set_urgent(user, room, pk, False),
    }

    def post(self, request, action):
        room = self.get_room()
        if room is None:
            return redirect('queues:room_choose')
        try:
            new_ticket = self.run(room, action)
        except (Ticket.DoesNotExist, Patient.DoesNotExist):
            raise Http404
        except services.QueueError as error:
            messages.error(request, error)
            new_ticket = None
        if new_ticket:
            return redirect('queues:ticket', pk=new_ticket.pk)
        return redirect('queues:room')

    def run(self, room, action):
        user = self.request.user
        if action == 'call-next':
            services.call_next(user, room)
            return None
        pk = self.request.POST.get('ticket', '')
        if not pk.isdecimal():
            raise Http404
        if action == 'finish':
            form = FinishForm(self.request.POST, user=user, room=room)
            if not form.is_valid():
                raise services.QueueError(_('Choose a service from the list.'))
            return services.finish(user, room, pk, form.cleaned_data['next_service'])
        if action not in self.ticket_actions:
            raise Http404
        self.ticket_actions[action](user, room, pk)
        return None
