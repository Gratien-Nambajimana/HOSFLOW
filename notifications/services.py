from django.utils import timezone

from queues.models import Ticket

MAX_CALLED = 6
MAX_WAITING = 6


def screen_data(hospital):
    """What the waiting-room screen shows.

    Anyone can see this, so it holds only ticket numbers, rooms and general
    announcements. Never add names, services or urgency.
    """
    today = Ticket.objects.filter(hospital=hospital, date=timezone.localdate())
    called = (
        today.filter(status__in=[Ticket.Status.CALLED, Ticket.Status.SERVING])
        .select_related('room')
        .order_by('-announced_at')[:MAX_CALLED]
    )
    waiting = {}
    for ticket in today.filter(status=Ticket.Status.WAITING).order_by(
        'letter', '-is_urgent', 'created_at', 'pk'
    ):
        line = waiting.setdefault(ticket.letter, [])
        if len(line) < MAX_WAITING:
            line.append(ticket.reference)
    return {
        'called': [
            {
                'ticket': ticket.reference,
                'room': ticket.room.name,
                'is_new': ticket.status == Ticket.Status.CALLED,
                'time': ticket.announced_at.isoformat(),
            }
            for ticket in called
        ],
        'waiting': list(waiting.values()),
        'announcements': [
            text
            for item in hospital.announcements.filter(is_active=True)
            for text in item.all_texts
        ],
    }
