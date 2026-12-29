from django.urls import path

from . import views

app_name = 'patients'

urlpatterns = [
    path('', views.PatientSearchView.as_view(), name='search'),
    path('hidden/', views.HiddenPatientsView.as_view(), name='hidden'),
    path('new/', views.PatientCreateView.as_view(), name='create'),
    path('<int:pk>/', views.PatientDetailView.as_view(), name='detail'),
    path('<int:pk>/edit/', views.PatientUpdateView.as_view(), name='update'),
    path('<int:pk>/hide/', views.PatientHideView.as_view(), name='hide'),
]
