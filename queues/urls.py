from django.urls import path

from . import views

app_name = 'queues'

urlpatterns = [
    path('patients/<int:pk>/ticket/', views.TicketCreateView.as_view(), name='ticket_create'),
    path('tickets/new/', views.QuickTicketView.as_view(), name='quick_ticket'),
    path('tickets/<int:pk>/', views.TicketView.as_view(), name='ticket'),
    path('tickets/<int:pk>/cancel/', views.TicketCancelView.as_view(), name='ticket_cancel'),
    path('room/', views.RoomView.as_view(), name='room'),
    path('room/choose/', views.RoomChooseView.as_view(), name='room_choose'),
    path('room/<slug:action>/', views.RoomActionView.as_view(), name='room_action'),
]
