"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path

from accounts.views import HomeView, OwnPasswordView
from navigation.views import directions

urlpatterns = [
    path('', HomeView.as_view(), name='home'),
    path('i18n/', include('django.conf.urls.i18n')),
    path('login/', LoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('patients/', include('patients.urls')),
    path('password/', OwnPasswordView.as_view(), name='own_password'),
    path('staff/', include('accounts.urls')),
    path('queues/', include('queues.urls')),
    path('reports/', include('analytics.urls')),
    # Public pages, without private information
    path('screen/', include('notifications.urls')),
    path('directions/', directions, name='directions'),
    path('admin/', admin.site.urls),
]
