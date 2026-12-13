"""FastMCP server enforcing LORE Team boundaries and routing amendments."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import httpx
import yaml
from mcp.server.fastmcp import FastMCP

from team_mcp.enforcer import (
    API_SCHEMA_REL,
    NOT_JOINED_SUMMARY,
    build_result_envelope,
    check_boundary,
    extract_team_context,
    load_member_config,
)

mcp = FastMCP("lore-team")


def _git_user_email(cwd: Path | None = None) -> str:
    """Resolve the current developer's email via ``git config user.email``."""
    try:
        proc = subprocess.run(
            ["git", "config", "user.email"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except OSError:
        return ""
    if proc.returncode != 0:
        return ""
    return proc.stdout.strip()


def _load_api_schema(base_dir: Path) -> Any:
    candidates = (
        base_dir / API_SCHEMA_REL,
        base_dir / "team_web" / "backend" / API_SCHEMA_REL,
    )
    schema_path = next((path for path in candidates if path.is_file()), None)
    if schema_path is None:
        return None
    raw_text = schema_path.read_text(encoding="utf-8")
    try:
        parsed = yaml.safe_load(raw_text)
        return parsed if parsed is not None else raw_text
    except yaml.YAMLError:
        return raw_text


def _missing_config_envelope(tool: str, base_dir: Path) -> dict[str, Any]:
    return build_result_envelope(
        tool=tool,
        verdict="violation",
        directive="stop",
        summary=NOT_JOINED_SUMMARY,
        violations=[
            {
                "rule_id": "team-config-missing",
                "severity": "high",
                "evidence": [str(base_dir / ".lore/team/member_config.yaml")],
                "p": 1.0,
            }
        ],
    )


def _resolve_user_email(base_dir: Path, config: dict[str, Any]) -> str:
    git_email = _git_user_email(base_dir)
    if git_email and "@" in git_email and "." in git_email.split("@", 1)[1]:
        return git_email

    for key in ("email", "owner"):
        candidate = str(config.get(key) or "").strip()
        if "@" in candidate and "." in candidate.split("@", 1)[1]:
            return candidate

    owner = str(config.get("owner") or "member").strip()
    slug = "".join(ch if ch.isalnum() or ch in "._-" else "-" for ch in owner).strip("-")
    return f"{slug or 'member'}@lore.local"


def _resolve_project_id(raw_project_id: Any) -> int:
    if isinstance(raw_project_id, bool):
        return 1
    if isinstance(raw_project_id, int) and raw_project_id > 0:
        return raw_project_id
    if isinstance(raw_project_id, str) and raw_project_id.strip().isdigit():
        parsed = int(raw_project_id.strip())
        return parsed if parsed > 0 else 1
    return 1


@mcp.tool()
def lore_get_task_context(task_id: str = "") -> dict[str, Any]:
    """Return scoped task config and shared API contract for the current team member."""
    base_dir = Path.cwd()
    config = load_member_config(base_dir)
    if config is None:
        return _missing_config_envelope("lore_get_task_context", base_dir)

    team_context = extract_team_context(config)
    effective_task_id = task_id or team_context["task_id"]
    api_schema = _load_api_schema(base_dir)

    return build_result_envelope(
        tool="lore_get_task_context",
        verdict="ok",
        directive="proceed",
        summary=f"Loaded scoped team context for task {effective_task_id or 'default'}.",
        task={"intent": f"task:{effective_task_id}"} if effective_task_id else None,
        team_context=team_context,
        data={
            "member_config": config,
            "api_schema": api_schema,
        },
    )


@mcp.tool()
def lore_check_boundary(file_path: str) -> dict[str, Any]:
    """Verify whether ``file_path`` is permitted by `.lore/team/member_config.yaml`."""
    return check_boundary(file_path)


@mcp.tool()
def lore_request_amendment(change_description: str) -> dict[str, Any]:
    """Submit a boundary or contract amendment request to the Phase 2 Control Plane."""
    base_dir = Path.cwd()
    config = load_member_config(base_dir)
    if config is None:
        return _missing_config_envelope("lore_request_amendment", base_dir)

    team_context = extract_team_context(config)
    raw_brain_url = str(config.get("brain_url") or "").strip().rstrip("/")
    if not raw_brain_url:
        return build_result_envelope(
            tool="lore_request_amendment",
            verdict="violation",
            directive="stop",
            summary="No brain_url configured. Ask your admin to run 'lore-solo team serve'.",
            team_context=team_context,
            violations=[
                {
                    "rule_id": "team-brain-url-missing",
                    "severity": "high",
                    "evidence": [str(base_dir / ".lore/team/member_config.yaml")],
                    "p": 1.0,
                }
            ],
        )

    user_email = _resolve_user_email(base_dir, config)
    project_id = _resolve_project_id(config.get("project_id", 1))

    payload: dict[str, Any] = {
        "project": project_id,
        "requested_by_email": user_email,
        "description": change_description,
        "status": "pending",
    }
    endpoint = f"{raw_brain_url}/api/amendments/"

    try:
        response = httpx.post(endpoint, json=payload, timeout=10.0)
        response.raise_for_status()
        backend_data: Any = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return build_result_envelope(
            tool="lore_request_amendment",
            verdict="abstain",
            directive="ask_user",
            summary=(
                f"Could not reach Local Brain at {endpoint}. "
                "Ensure the admin has run 'lore-solo team serve' and the network is connected. "
                f"Error: {exc}"
            ),
            team_context=team_context,
            data={"endpoint": endpoint, "payload": payload, "error": str(exc)},
        )

    return build_result_envelope(
        tool="lore_request_amendment",
        verdict="conflict",
        directive="ask_user",
        summary="Amendment requested. Awaiting admin approval in the LORE Team Web App.",
        team_context=team_context,
        data={
            "endpoint": endpoint,
            "amendment": backend_data if isinstance(backend_data, dict) else {"raw": backend_data},
        },
    )


if __name__ == "__main__":
    mcp.run()
