"""Totals for hospital managers. Never return data about one patient."""

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q
from django.db.models.functions import ExtractHour

from queues.models import Ticket

Status = Ticket.Status


def _average(end, start):
    return Avg(ExpressionWrapper(F(end) - F(start), output_field=DurationField()))


def _minutes(duration):
    return None if duration is None else round(duration.total_seconds() / 60)


def report(hospital_id, start, end):
    tickets = Ticket.objects.filter(
        hospital_id=hospital_id, date__range=(start, end)
    ).order_by()
    services = tickets.values('service__name').annotate(
        total=Count('pk'),
        finished=Count('pk', filter=Q(status=Status.FINISHED)),
        missed=Count('pk', filter=Q(status=Status.MISSED)),
        cancelled=Count('pk', filter=Q(status=Status.CANCELLED)),
        wait=_average('called_at', 'created_at'),
        care=_average('finished_at', 'started_at'),
    ).order_by('service__name')
    hours = (
        tickets.annotate(hour=ExtractHour('created_at'))
        .values('hour').annotate(total=Count('pk')).order_by('hour')
    )
    return {
        'services': [
            row | {'wait': _minutes(row['wait']), 'care': _minutes(row['care'])}
            for row in services
        ],
        'hours': list(hours),
        'patients': tickets.values('visit').distinct().count(),
    }
