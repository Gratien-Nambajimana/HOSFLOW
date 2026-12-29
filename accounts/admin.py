from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.utils.translation import gettext_lazy as _

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ['username', 'last_name', 'first_name', 'role', 'hospital', 'is_active']
    list_filter = ['role', 'is_active', 'hospital']
    filter_horizontal = [*DjangoUserAdmin.filter_horizontal, 'services']
    fieldsets = DjangoUserAdmin.fieldsets + (
        (_('Hospital role'), {'fields': ['hospital', 'role', 'services']}),
    )
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        (_('Hospital role'), {'fields': ['hospital', 'role', 'services']}),
    )

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if obj is None:
            # New accounts are never superusers, so both are needed.
            form.base_fields['hospital'].required = True
            form.base_fields['role'].required = True
        return form

    def has_delete_permission(self, request, obj=None):
        # Deactivate staff who leave, so records of their actions stay valid.
        return False
