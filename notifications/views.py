from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache

from hospitals.models import Hospital

from .services import screen_data

# These pages need no login: a television cannot log in again every 30 minutes,
# and they show nothing private.


def screen(request, hospital_id=None):
    hospitals = Hospital.objects.order_by('pk')
    if hospital_id is None:
        hospital = hospitals.first()
    else:
        hospital = get_object_or_404(hospitals, pk=hospital_id)
    return render(request, 'notifications/screen.html', {'hospital': hospital})


@never_cache
def screen_json(request, hospital_id):
    return JsonResponse(screen_data(get_object_or_404(Hospital, pk=hospital_id)))
