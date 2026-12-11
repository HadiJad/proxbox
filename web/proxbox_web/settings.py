"""Django settings for the ProxBox dashboard.

The dashboard is a thin, read-mostly UI over the existing ProxBox modules:
it never stores data in a database, it reuses settings.yaml, runtime/providers
and mihomo's controller API.  The project root is added to sys.path so the
``proxbox`` package can be imported from the isolated venv.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent.parent          # <root>/web
PROJECT_ROOT = WEB_DIR.parent                              # <root>
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

SECRET_KEY = os.environ.get(
    "PROXBOX_WEB_SECRET", "proxbox-dashboard-local-key-change-me"
)
DEBUG = os.environ.get("PROXBOX_WEB_DEBUG", "0").strip() in ("1", "true", "yes", "on")
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "dashboard.apps.DashboardConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
]

ROOT_URLCONF = "proxbox_web.urls"
WSGI_APPLICATION = "proxbox_web.wsgi.application"
ASGI_APPLICATION = "proxbox_web.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [WEB_DIR / "dashboard" / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
            ],
        },
    },
]

# No database, sessions, auth or admin: the dashboard is stateless.
DATABASES: dict = {}

LANGUAGE_CODE = "en-us"
TIME_ZONE = os.environ.get("PROXBOX_WEB_TZ", "Asia/Tehran")
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Same-origin POSTs from the dashboard work from any host/IP.  Add explicit
# trusted origins only if you put the dashboard behind a TLS reverse proxy.
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("PROXBOX_WEB_CSRF_ORIGINS", "").split(",")
    if origin.strip()
]
