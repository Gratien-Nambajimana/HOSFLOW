from django import forms
from django.utils.translation import gettext_lazy as _

from .services import services_for


class TicketForm(forms.Form):
    service = forms.ModelChoiceField(
        label=_('Service'), queryset=None, widget=forms.RadioSelect, empty_label=None
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['service'].queryset = services_for(user)


class FinishForm(forms.Form):
    next_service = forms.ModelChoiceField(
        label=_('Then send the patient to'),
        queryset=None,
        required=False,
        empty_label=_('Nowhere else'),
    )

    def __init__(self, *args, user, room, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['next_service'].queryset = services_for(user).exclude(
            pk=room.service_id
        )
