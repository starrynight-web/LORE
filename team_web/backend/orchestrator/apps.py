"""AppConfig for orchestrator."""

from __future__ import annotations

from django.apps import AppConfig


class OrchestratorConfig(AppConfig):
    """Django configuration for the team orchestrator app."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "orchestrator"
