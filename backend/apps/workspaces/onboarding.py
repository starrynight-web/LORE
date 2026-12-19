"""File-backed Enterprise console walkthrough progress."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser

from apps.identity.models import OrganizationMembership
from apps.sources.models import SourceDocument

STEPS = ("welcome", "grid", "ingest", "governance", "connect", "done")


def onboarding_path() -> Path:
    configured = getattr(settings, "LORE_ENTERPRISE_ONBOARDING_PATH", None)
    if configured is not None:
        return Path(configured)
    return Path(settings.BASE_DIR) / ".lore" / "enterprise_onboarding.json"


def user_key(user: AbstractBaseUser) -> str:
    membership = OrganizationMembership.objects.filter(user=user).select_related("organization").first()
    org_id = str(membership.organization_id) if membership else "none"
    return f"{org_id}:{user.pk}"


def _read_store(path: Path) -> dict[str, Any]:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        loaded = {}
    if not isinstance(loaded, dict):
        return {}
    users = loaded.get("users")
    if isinstance(users, dict):
        return users
    # Legacy single-record files still resume cleanly.
    if "step" in loaded or "completed" in loaded:
        return {"legacy": loaded}
    return {}


def _normalize(raw: Any) -> dict[str, bool | str]:
    if not isinstance(raw, dict):
        raw = {}
    step = str(raw.get("step", "welcome"))
    if step not in STEPS:
        step = "welcome"
    completed = bool(raw.get("completed"))
    if completed:
        step = "done"
    return {"completed": completed, "step": step}


def state(user: AbstractBaseUser) -> dict[str, bool | str]:
    path = onboarding_path()
    if path.is_file():
        store = _read_store(path)
        key = user_key(user)
        if key in store:
            return _normalize(store[key])
        if "legacy" in store:
            return _normalize(store["legacy"])
    if SourceDocument.objects.exists():
        return {"completed": True, "step": "done"}
    return {"completed": False, "step": "welcome"}


def save(user: AbstractBaseUser, *, completed: bool, step: str) -> dict[str, bool | str]:
    if step not in STEPS:
        raise ValueError("Unknown setup step.")
    chosen = "done" if completed else step
    payload: dict[str, bool | str] = {"completed": completed, "step": chosen}
    path = onboarding_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    store = _read_store(path) if path.is_file() else {}
    store.pop("legacy", None)
    store[user_key(user)] = payload
    path.write_text(json.dumps({"users": store}, indent=2) + "\n", encoding="utf-8")
    return payload


def parse_payload(data: Any) -> tuple[bool, str]:
    if not isinstance(data, dict):
        raise ValueError("Onboarding payload must be a JSON object.")
    completed = bool(data.get("completed"))
    step = str(data.get("step") or ("done" if completed else "welcome"))
    if step not in STEPS:
        raise ValueError(f"Unknown setup step: {step}")
    return completed, step
