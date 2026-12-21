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
    path("api/prune", views.api_prune, name="api-prune"),
    path("api/prune/", views.api_prune),
    path("api/discovery", views.api_discovery, name="api-discovery"),
    path("api/discovery/", views.api_discovery),
    path("api/discovery/status", views.api_discovery_status, name="api-discovery-status"),
    path("api/discovery/status/", views.api_discovery_status),
]
