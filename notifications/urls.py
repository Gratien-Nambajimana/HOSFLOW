from django.urls import path

from . import views

app_name = 'notifications'

urlpatterns = [
    path('', views.screen, name='screen'),
    path('<int:hospital_id>/', views.screen, name='hospital_screen'),
    path('<int:hospital_id>/data/', views.screen_json, name='screen_data'),
]
