"""File-backed Control Plane walkthrough progress for LORE Team."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.conf import settings

from orchestrator.models import TeamMember, TeamProject

STEPS = ("welcome", "project", "members", "task", "connect", "done")


def onboarding_path() -> Path:
    """Return the JSON file that stores Control Plane walkthrough progress."""
    configured = getattr(settings, "LORE_TEAM_ONBOARDING_PATH", None)
    if configured is not None:
        return Path(configured)
    return Path(settings.BASE_DIR) / ".lore" / "team" / "onboarding.json"


def _read(path: Path) -> dict[str, bool | str]:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        loaded = {}
    if not isinstance(loaded, dict):
        loaded = {}
    step = str(loaded.get("step", "welcome"))
    if step not in STEPS:
        step = "welcome"
    completed = bool(loaded.get("completed"))
    if completed:
        step = "done"
    return {"completed": completed, "step": step}


def state() -> dict[str, bool | str]:
    """Empty installs start at welcome. Populated installs skip the first-run overlay."""
    path = onboarding_path()
    if path.is_file():
        return _read(path)
    if TeamProject.objects.exists() and TeamMember.objects.exists():
        return {"completed": True, "step": "done"}
    return {"completed": False, "step": "welcome"}


def save(*, completed: bool, step: str) -> dict[str, bool | str]:
    if step not in STEPS:
        raise ValueError("Unknown setup step.")
    chosen = "done" if completed else step
    payload: dict[str, bool | str] = {"completed": completed, "step": chosen}
    path = onboarding_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    return payload


def parse_payload(data: Any) -> tuple[bool, str]:
    if not isinstance(data, dict):
        raise ValueError("Onboarding payload must be a JSON object.")
    completed = bool(data.get("completed"))
    step = str(data.get("step") or ("done" if completed else "welcome"))
    if step not in STEPS:
        raise ValueError(f"Unknown setup step: {step}")
    return completed, step
