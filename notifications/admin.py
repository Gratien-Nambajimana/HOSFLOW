from django.contrib import admin

from .models import Announcement, SmsMessage


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ['text', 'is_active']
    list_filter = ['is_active']


@admin.register(SmsMessage)
class SmsMessageAdmin(admin.ModelAdmin):
    """Read-only: shows whether messages leave, not to whom."""

    list_display = ['created_at', 'ticket', 'kind', 'status', 'attempts', 'sent_at']
    list_filter = ['status', 'kind', 'created_at']
    list_select_related = ['ticket']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
