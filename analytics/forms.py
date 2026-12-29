from django import forms
from django.utils.translation import gettext_lazy as _

MAX_DAYS = 366


class PeriodForm(forms.Form):
    start = forms.DateField(label=_('From'), widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}))
    end = forms.DateField(label=_('To'), widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}))

    def clean(self):
        data = super().clean()
        if data.get('start') and data.get('end'):
            if data['end'] < data['start']:
                self.add_error('end', _('The end cannot be before the start.'))
            elif (data['end'] - data['start']).days >= MAX_DAYS:
                self.add_error('end', _('Choose at most one year.'))
        return data
