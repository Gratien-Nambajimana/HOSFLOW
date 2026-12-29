from django.shortcuts import render
from django.utils import timezone
from django.views import View

from accounts.permissions import Role, RoleRequiredMixin

from .forms import PeriodForm
from .services import report


class ReportView(RoleRequiredMixin, View):
    roles = {Role.ADMINISTRATOR}

    def get(self, request):
        today = timezone.localdate()
        form = PeriodForm(request.GET or {'start': today, 'end': today})
        context = {'form': form}
        if form.is_valid():
            context['report'] = report(request.user.hospital_id, **form.cleaned_data)
        return render(request, 'analytics/report.html', context)
