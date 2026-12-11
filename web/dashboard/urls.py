from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("healthz", views.healthz, name="healthz"),
    path("api/servers", views.api_servers, name="api-servers"),
    path("api/servers/", views.api_servers),
    path("api/refresh", views.api_refresh, name="api-refresh"),
    path("api/refresh/", views.api_refresh),
    path("api/refresh/status", views.api_refresh_status, name="api-refresh-status"),
    path("api/refresh/status/", views.api_refresh_status),
]
