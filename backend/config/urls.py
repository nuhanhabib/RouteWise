from django.conf import settings
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path

from apps.core import views as core_views

urlpatterns: list[URLPattern | URLResolver] = [
    path("api/health/", core_views.LivenessView.as_view(), name="health-live"),
    path("api/health/ready/", core_views.ReadinessView.as_view(), name="health-ready"),
    path("api/auth/", include("apps.accounts.urls.auth")),
    path("api/", include("apps.accounts.urls.api")),
    path("api/", include("apps.audit.urls")),
    path("api/", include("apps.delivery.urls")),
    path("api/", include("apps.analytics.urls")),
]

if settings.ADMIN_URL:
    urlpatterns.append(path(settings.ADMIN_URL, admin.site.urls))

handler404 = "apps.core.views.json_not_found"
handler500 = "apps.core.views.json_server_error"
