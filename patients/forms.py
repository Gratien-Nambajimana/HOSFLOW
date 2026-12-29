import unicodedata

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Patient
from .services import normalise_phone


class PatientForm(forms.ModelForm):
    # Declared here because staff may type spaces, which clean_phone removes.
    phone = forms.CharField(label=_('Phone number'), max_length=30, required=False)

    class Meta:
        model = Patient
        # List fields one by one: a new model field must never appear by accident.
        fields = [
            'is_unidentified',
            'family_name',
            'given_name',
            'date_of_birth',
            'is_birth_date_estimated',
            'sex',
            'phone',
            'sms_consent',
            'preferred_language',
        ]
        widgets = {
            'date_of_birth': forms.DateInput(
                format='%Y-%m-%d', attrs={'type': 'date'}
            ),
        }

    def _clean_name(self, field):
        # Join extra spaces and use one form for accented letters.
        return unicodedata.normalize('NFC', ' '.join(self.cleaned_data[field].split()))

    def clean_family_name(self):
        return self._clean_name('family_name')

    def clean_given_name(self):
        return self._clean_name('given_name')

    def clean_phone(self):
        phone = normalise_phone(self.cleaned_data['phone'])
        if phone:
            try:
                Patient._meta.get_field('phone').run_validators(phone)
            except forms.ValidationError:
                raise forms.ValidationError(
                    _('Enter a valid phone number, for example 0788 123 456.')
                )
        return phone


class HidePatientForm(forms.Form):
    reason = forms.ChoiceField(
        label=_('Reason'),
        choices=[('', _('Choose a reason'))] + Patient.HideReason.choices,
    )


class PatientSearchForm(forms.Form):
    query = forms.CharField(
        label=_('Name, phone number or patient number'),
        min_length=2,
        max_length=100,
    )
