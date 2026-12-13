"""Root URL configuration for LORE Team Control Plane."""

from __future__ import annotations

from django.contrib import admin
from django.urls import include, path
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response


@api_view(["GET"])
def health_check(request: Request) -> Response:
    """Liveness probe for the LORE Team Control Plane backend."""
    _ = request
    return Response({"status": "healthy", "service": "lore-team-control-plane"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", health_check, name="health-check"),
    path("api/v1/", include("orchestrator.urls")),
    path("api/", include("orchestrator.urls")),
]
