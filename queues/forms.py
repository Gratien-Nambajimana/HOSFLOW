from django import forms
from django.utils.translation import gettext_lazy as _

from patients.models import Patient

from .services import services_for


class TicketForm(forms.Form):
    service = forms.ModelChoiceField(
        label=_('Service'), queryset=None, widget=forms.RadioSelect, empty_label=None
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['service'].queryset = services_for(user)


class QuickTicketForm(TicketForm):
    """For "queue only": the service, and the language to print."""

    language = forms.ChoiceField(
        label=_('Ticket language'),
        choices=Patient.Language.choices,
        initial=Patient.Language.KINYARWANDA,
        widget=forms.RadioSelect,
    )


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
