from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.StaffListView.as_view(), name='list'),
    path('new/', views.StaffCreateView.as_view(), name='create'),
    path('<int:pk>/', views.StaffEditView.as_view(), name='edit'),
    path('<int:pk>/password/', views.StaffPasswordView.as_view(), name='password'),
]
