"""Shared persona show / list helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lore.core.governance import governance_summary
from lore.core.personas import find_persona, list_personas, served_skills


def show(project: Path, name: str) -> dict[str, Any]:
    doc = find_persona(project, name)
    if doc is None:
        raise ValueError(f"No persona named {name!r}")
    skills = [
        {
            "id": skill.get("id"),
            "title": skill.get("title"),
            "summary": skill.get("summary"),
            "status": skill.get("status"),
            "tags": skill.header.get("tags") or [],
            "use_cases": skill.header.get("use_cases") or [],
            "technologies": skill.header.get("technologies") or [],
        }
        for skill in served_skills(project, doc.get("id"))
    ]
    return {
        "id": doc.get("id"),
        "title": doc.get("title"),
        "status": doc.get("status"),
        "summary": doc.get("summary"),
        "role_prompt": doc.body,
        "skill_ids": doc.header.get("skill_ids") or [],
        "skills": skills,
        "governance": governance_summary(doc),
    }


def list_rows(project: Path, *, include_drafts: bool = False) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for doc in list_personas(project):
        status = doc.get("status")
        if not include_drafts and status != "stable":
            continue
        rows.append(
            {
                "id": doc.get("id"),
                "title": doc.get("title"),
                "status": status,
                "summary": doc.get("summary"),
                "skill_ids": doc.header.get("skill_ids") or [],
                "governance": governance_summary(doc),
            }
        )
    return rows
