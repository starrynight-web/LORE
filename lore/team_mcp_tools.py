"""MCP tool interface definitions for the LORE team execution plane (Phase 1)."""

from __future__ import annotations

from typing import Any


def lore_get_task_context(task_id: str) -> dict[str, Any]:
    """Retrieve scoped governed knowledge for a team task.

    Phase 1 interface definition: returns a scoped knowledge envelope stub
    for ``task_id`` without connecting to the remote Control Plane.

    Args:
        task_id: Identifier of the assigned team task.

    Returns:
        Scoped knowledge result payload for the requested task.
    """
    return {
        "task_id": task_id,
        "verdict": "ok",
        "items": [],
    }


def lore_check_boundary(file_path: str) -> dict[str, Any]:
    """Check whether editing ``file_path`` is within the member's boundaries.

    Phase 1 interface definition: full boundary evaluation against
    ``.lore/team/member_config.yaml`` will be implemented in a later phase.

    Args:
        file_path: Repository-relative path the agent intends to read or modify.

    Returns:
        Boundary check verdict: ``{"verdict": "allowed"}`` or
        ``{"verdict": "denied", "directive": "stop"}``.
    """
    _ = file_path
    return {"verdict": "allowed"}


def lore_request_amendment(change_description: str) -> dict[str, Any]:
    """Request an out-of-boundary or contract amendment for the current task.

    Phase 1 interface definition: full Control Plane amendment submission
    and conflict resolution will be implemented in a later phase.

    Args:
        change_description: Human-readable summary of the requested boundary or
            contract amendment.

    Returns:
        Conflict/escalation payload of the form
        ``{"verdict": "conflict", "directive": "ask_user", "amendment_id": "..."}``.
    """
    _ = change_description
    return {
        "verdict": "conflict",
        "directive": "ask_user",
        "amendment_id": "amend-0001",
    }
