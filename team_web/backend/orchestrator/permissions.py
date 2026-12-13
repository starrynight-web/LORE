"""DRF permission classes for the LORE Team Control Plane."""

from __future__ import annotations

import hmac
import os
from typing import TYPE_CHECKING

from rest_framework.permissions import SAFE_METHODS, BasePermission

if TYPE_CHECKING:
    from rest_framework.request import Request
    from rest_framework.views import APIView


class LoreTokenPermission(BasePermission):
    """Gate write requests with ``X-LORE-TOKEN`` (or ``?token=``) when ``LORE_TEAM_TOKEN`` is set.

    - Safe methods (GET/HEAD/OPTIONS) remain open for member bootstrap.
    - When ``LORE_TEAM_TOKEN`` is unset/empty (local dev), all requests are allowed.
    """

    message = "Valid X-LORE-TOKEN header or token query parameter is required."

    def has_permission(self, request: Request, view: APIView) -> bool:
        _ = view
        if request.method in SAFE_METHODS:
            return True
        expected = os.environ.get("LORE_TEAM_TOKEN", "").strip()
        if not expected:
            return True
        provided = (
            request.headers.get("X-LORE-TOKEN")
            or request.query_params.get("token")
            or ""
        ).strip()
        return hmac.compare_digest(provided, expected)
