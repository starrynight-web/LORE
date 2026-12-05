"""Shared decision log / check_applied operations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lore.core.check_applied import check_applied as run_check_applied
from lore.core.check_applied import has_receipt
from lore.core.decisions import append_outcome, read_decision
from lore.core.idempotency import recall, remember


def check_applied(
    project: Path,
    decision_id: str,
    rule_ids: list[str] | None = None,
) -> dict[str, Any]:
    return run_check_applied(project, decision_id, rule_ids)


def log_decision(
    project: Path,
    decision_id: str,
    outcome: str,
    *,
    rule_ids: list[str] | None = None,
    note: str = "",
    idempotency_key: str = "",
) -> dict[str, Any]:
    if idempotency_key:
        previous = recall(project, idempotency_key)
        if previous is not None:
            return {
                **previous,
                "decision_id": str(previous.get("decision_id", decision_id)),
                "status": "already_recorded",
            }
    doc = read_decision(project, decision_id)
    receipt: dict[str, Any] | None = None
    if not has_receipt(doc):
        receipt = run_check_applied(project, decision_id, rule_ids)
    detail = note
    if rule_ids:
        cited = "Cited: " + ", ".join(rule_ids)
        detail = f"{note}\n{cited}".strip()
    append_outcome(project, decision_id, outcome, detail)
    payload: dict[str, Any] = {
        "decision_id": decision_id,
        "status": "recorded",
    }
    if receipt is not None:
        payload.update(
            {
                "check_applied": receipt["status"],
                "served": receipt["served"],
                "cited": receipt["cited"],
                "unknown": receipt["unknown"],
            }
        )
    remember(project, idempotency_key, payload)
    return payload
