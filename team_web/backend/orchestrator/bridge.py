"""Bridge between the Control Plane DB state and the local Execution Plane contracts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from django.conf import settings
from django.db import transaction

from orchestrator.models import PlanAmendment, TeamProject


def get_contract_path() -> Path:
    """Return the local YAML contract path read by the Execution Plane CLI."""
    configured = getattr(settings, "LORE_TEAM_CONTRACT_PATH", None)
    if configured is not None:
        return Path(configured)
    return Path(settings.BASE_DIR) / ".lore" / "team" / "contracts" / "api_schema.yaml"


def _deep_merge_dicts(target: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    merged = dict(target)
    for key, value in incoming.items():
        existing = merged.get(key)
        if isinstance(existing, dict) and isinstance(value, dict):
            merged[key] = _deep_merge_dicts(existing, value)
        else:
            merged[key] = value
    return merged


def _merge_amendment_into_schema(existing_schema: str, amendment: PlanAmendment) -> str:
    """Fold an approved PlanAmendment into the project's YAML/JSON contract text."""
    stripped = existing_schema.strip()
    parsed: Any = {}
    is_mapping = True

    if stripped:
        try:
            parsed = yaml.safe_load(stripped)
            if not isinstance(parsed, dict):
                is_mapping = False
        except yaml.YAMLError:
            is_mapping = False

    if not is_mapping:
        marker = f"# Approved Amendment #{amendment.pk}"
        if marker in existing_schema:
            return existing_schema
        addition = (
            f"\n{marker} ({amendment.requested_by.email}):\n"
            f"# {amendment.description.strip()}\n"
        )
        return existing_schema.rstrip() + addition

    doc: dict[str, Any] = dict(parsed) if isinstance(parsed, dict) else {}
    if not doc:
        doc = {
            "openapi": "3.1.0",
            "info": {
                "title": amendment.project.name,
                "version": "1.0.0",
            },
            "paths": {},
        }

    amendments_list = doc.get("approved_amendments")
    if not isinstance(amendments_list, list):
        amendments_list = []

    already_recorded = any(
        isinstance(item, dict) and item.get("id") == amendment.pk
        for item in amendments_list
    )
    if not already_recorded:
        amendments_list.append(
            {
                "id": amendment.pk,
                "requested_by": amendment.requested_by.email,
                "role": amendment.requested_by.role,
                "description": amendment.description.strip(),
            }
        )
    doc["approved_amendments"] = amendments_list

    try:
        desc_parsed = yaml.safe_load(amendment.description)
        if isinstance(desc_parsed, dict):
            doc = _deep_merge_dicts(doc, desc_parsed)
    except yaml.YAMLError:
        pass

    return str(yaml.safe_dump(doc, sort_keys=False))


def write_contract_file(schema_text: str, target_path: Path | None = None) -> Path:
    """Physically write the updated API schema YAML to disk."""
    path = target_path if target_path is not None else get_contract_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    content = schema_text if schema_text.endswith("\n") else f"{schema_text}\n"
    path.write_text(content, encoding="utf-8")
    return path


def apply_approved_amendment(amendment: PlanAmendment) -> Path:
    """Update TeamProject.api_schema and write the local api_schema.yaml contract."""
    with transaction.atomic():
        project = TeamProject.objects.select_for_update().get(pk=amendment.project_id)
        updated_schema = _merge_amendment_into_schema(project.api_schema, amendment)
        project.api_schema = updated_schema
        project.save(update_fields=["api_schema"])
        amendment.project = project
        return write_contract_file(updated_schema)


def sync_team_state(project_id: int | None = None) -> dict[str, Any]:
    """Synchronize approved amendments into TeamProject.api_schema and api_schema.yaml."""
    projects = TeamProject.objects.all().order_by("id")
    if project_id is not None:
        projects = projects.filter(pk=project_id)

    synced_projects: list[dict[str, Any]] = []
    latest_schema = ""

    with transaction.atomic():
        for project in projects.select_for_update():
            approved = (
                PlanAmendment.objects.filter(
                    project=project,
                    status=PlanAmendment.Status.APPROVED,
                )
                .select_related("requested_by")
                .order_by("created_at", "id")
            )
            schema_text = project.api_schema
            for amendment in approved:
                schema_text = _merge_amendment_into_schema(schema_text, amendment)
            if schema_text != project.api_schema:
                project.api_schema = schema_text
                project.save(update_fields=["api_schema"])
            latest_schema = schema_text or yaml.safe_dump(
                {
                    "openapi": "3.1.0",
                    "info": {"title": project.name, "version": "1.0.0"},
                    "paths": {},
                },
                sort_keys=False,
            )
            synced_projects.append(
                {
                    "id": project.pk,
                    "name": project.name,
                    "approved_amendments": approved.count(),
                }
            )

    if not synced_projects:
        latest_schema = yaml.safe_dump(
            {
                "openapi": "3.1.0",
                "info": {"title": "LORE Team Contract", "version": "1.0.0"},
                "paths": {},
            },
            sort_keys=False,
        )

    contract_path = write_contract_file(latest_schema)
    return {
        "contract_path": str(contract_path),
        "projects_synced": synced_projects,
        "schema_bytes": len(latest_schema.encode("utf-8")),
    }
