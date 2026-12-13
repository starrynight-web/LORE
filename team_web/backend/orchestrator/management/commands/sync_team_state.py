"""Management command to synchronize approved amendments and write api_schema.yaml."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from orchestrator.bridge import sync_team_state


class Command(BaseCommand):
    """Synchronize approved PlanAmendments to TeamProject.api_schema and local YAML."""

    help = "Sync approved PlanAmendments to TeamProject.api_schema and .lore/team/contracts/api_schema.yaml."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--project-id",
            type=int,
            default=None,
            help="Optional TeamProject ID to sync.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        _ = args
        project_id = options.get("project_id")
        result = sync_team_state(project_id=project_id)
        self.stdout.write(
            self.style.SUCCESS(
                f"Synced {len(result['projects_synced'])} project(s) -> {result['contract_path']}"
            )
        )
