from django.contrib import admin

from .models import Hospital, Room, Service


@admin.register(Hospital)
class HospitalAdmin(admin.ModelAdmin):
    list_display = ['name', 'registers_patients', 'created_at']
    search_fields = ['name']


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ['ticket_letter', 'name', 'name_rw', 'name_fr', 'is_active']
    list_display_links = ['name']
    list_filter = ['is_active']


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ['name', 'service', 'is_active']
    list_filter = ['service', 'is_active']
    list_select_related = ['service']
