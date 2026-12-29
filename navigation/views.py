from django.shortcuts import render
from django.utils.translation import get_language

from .models import Directions


def directions(request):
    """Public page for a reception screen or for printing on a wall."""
    language = get_language()
    found = Directions.objects.filter(service__is_active=True).select_related('service')
    return render(
        request,
        'navigation/directions.html',
        {
            'places': [
                {
                    'name': d.service.name_in(language),
                    'place': d.place,
                    'steps': d.steps_in(language),
                }
                for d in found
            ]
        },
    )
