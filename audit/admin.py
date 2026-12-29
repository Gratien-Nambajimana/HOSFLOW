from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Read-only: a logbook that can be edited proves nothing."""

    list_display = ['created_at', 'user', 'action', 'record_type', 'record_id', 'reason']
    list_filter = ['action', 'record_type', 'created_at']
    search_fields = ['user__username', '=record_id']
    list_select_related = ['user']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
