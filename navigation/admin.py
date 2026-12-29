from django.contrib import admin

from .models import Directions


@admin.register(Directions)
class DirectionsAdmin(admin.ModelAdmin):
    list_display = ['service', 'place']
    list_select_related = ['service']
