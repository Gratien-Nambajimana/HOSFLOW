from django.urls import path

from . import views

app_name = 'queues'

urlpatterns = [
    path(
        'patients/<int:patient_id>/ticket/',
        views.TicketCreateView.as_view(),
        name='ticket_create',
    ),
    path('tickets/<int:pk>/', views.TicketView.as_view(), name='ticket'),
]
