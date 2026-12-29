from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils.translation import gettext_lazy as _

from hospitals.models import Service

from .models import User
from .permissions import ROOM_ROLES

STAFF_FIELDS = ['username', 'first_name', 'last_name', 'role', 'services']


class StaffFormMixin:
    """Fields an administrator may set. Never add is_superuser or is_staff."""

    def __init__(self, *args, hospital_id, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.hospital_id = hospital_id
        self.fields['role'].required = True
        self.fields['services'].queryset = Service.objects.filter(
            hospital_id=hospital_id
        )

    def clean(self):
        data = super().clean()
        if data.get('services') and data.get('role') not in ROOM_ROLES:
            self.add_error('services', _('Receptionists and administrators do not work in a service.'))
        return data


class StaffCreateForm(StaffFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = STAFF_FIELDS
        widgets = {'services': forms.CheckboxSelectMultiple}


class StaffEditForm(StaffFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = [*STAFF_FIELDS, 'is_active']
        widgets = {'services': forms.CheckboxSelectMultiple}
