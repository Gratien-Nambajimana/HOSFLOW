from django.urls import path

from .views import ReportView

app_name = 'analytics'

urlpatterns = [
    path('', ReportView.as_view(), name='report'),
]
