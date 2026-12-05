"""Stable project identity for convention provenance and attachment."""

from __future__ import annotations

import json
import subprocess
import uuid
from pathlib import Path
from typing import Any


def identity_path(project: Path) -> Path:
    return project / ".lore" / "project.json"


def ensure_project_identity(project: Path) -> dict[str, Any]:
    path = identity_path(project)
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            loaded = {}
        if isinstance(loaded, dict) and loaded.get("id"):
            return loaded
    payload = {
        "id": f"proj_{uuid.uuid4().hex[:12]}",
        "name": project.name,
        "repo": _repo_identity(project),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def _repo_identity(project: Path) -> dict[str, str]:
    try:
        remote = subprocess.run(
            ["git", "-C", str(project), "remote", "get-url", "origin"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
        root = subprocess.run(
            ["git", "-C", str(project), "rev-parse", "--show-toplevel"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    info: dict[str, str] = {}
    if remote.returncode == 0 and remote.stdout.strip():
        info["remote"] = remote.stdout.strip()
    if root.returncode == 0 and root.stdout.strip():
        info["root"] = root.stdout.strip()
    return info
