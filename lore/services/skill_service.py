"""Shared skill get / search for CLI and web."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from lore.core.okf import Doc
from lore.core.personas import find_skill, visible_skills
from lore.services.multi import split_multi

SKILL_PAGE_MAX = 24000


def skill_page(doc: Doc, offset: int, limit: int) -> dict[str, Any]:
    if offset < 0:
        raise ValueError("offset must be >= 0")
    if limit < 1 or limit > SKILL_PAGE_MAX:
        raise ValueError(f"limit must be between 1 and {SKILL_PAGE_MAX}")
    body = doc.body or ""
    page = body[offset : offset + limit]
    end = offset + len(page)
    next_offset: int | None = None if end >= len(body) else end
    return {
        "id": doc.get("id"),
        "title": doc.get("title"),
        "summary": doc.get("summary"),
        "body": page,
        "offset": offset,
        "next_offset": next_offset,
        "has_more": next_offset is not None,
        "body_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "tags": _as_list(doc.header.get("tags")),
        "use_cases": _as_list(doc.header.get("use_cases")),
        "technologies": _as_list(doc.header.get("technologies")),
    }


def get_skill(
    project: Path,
    *,
    name: str = "",
    persona: str | None = None,
    offset: int = 0,
    limit: int = 12000,
    names: list[str] | None = None,
) -> dict[str, Any]:
    owner = persona or None
    if names is not None:
        if not names:
            raise ValueError("names must not be empty")
        if limit < 1 or limit > SKILL_PAGE_MAX:
            raise ValueError(f"limit must be between 1 and {SKILL_PAGE_MAX}")
        total_budget = SKILL_PAGE_MAX if limit == 12000 else limit
        per_limit = max(1, total_budget // len(names))
        skills: list[dict[str, Any]] = []
        for item in names:
            doc = find_skill(project, item, owner)
            if doc is None:
                raise ValueError(f"{item} is not a stable skill for this persona")
            skills.append(skill_page(doc, offset, per_limit))
        return {"skills": skills, "count": len(skills)}
    if not name.strip():
        raise ValueError("Provide name or names")
    doc = find_skill(project, name, owner)
    if doc is None:
        raise ValueError(f"{name} is not a stable skill for this persona")
    return skill_page(doc, offset, limit)


def _wanted(value: str | Sequence[str]) -> set[str]:
    """Normalize a filter given as one string or several (comma-separated allowed)."""
    return {item.lower() for item in split_multi(value)}


def search_local(
    project: Path,
    query: str = "",
    *,
    tag: str | Sequence[str] = "",
    use_case: str | Sequence[str] = "",
    technology: str | Sequence[str] = "",
    include_drafts: bool = False,
    limit: int = 50,
) -> dict[str, Any]:
    """Search local skills.

    Each filter accepts one value or several. Several values for the same filter
    match if the skill has *any* of them; different filters must all match.
    """
    tokens = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 2}
    tag_l = _wanted(tag)
    use_l = _wanted(use_case)
    tech_l = _wanted(technology)
    rows: list[dict[str, Any]] = []
    for _path, doc in visible_skills(project):
        if not include_drafts and doc.get("status") != "stable":
            continue
        tags = [str(x).lower() for x in _as_list(doc.header.get("tags"))]
        uses = [str(x).lower() for x in _as_list(doc.header.get("use_cases"))]
        techs = [str(x).lower() for x in _as_list(doc.header.get("technologies"))]
        if tag_l and not tag_l & set(tags):
            continue
        if use_l and not use_l & set(uses):
            continue
        if tech_l and not tech_l & set(techs):
            continue
        hay = " ".join(
            [
                doc.get("id"),
                doc.get("title"),
                doc.get("summary"),
                " ".join(tags),
                " ".join(uses),
                " ".join(techs),
            ]
        ).lower()
        if tokens and not all(token in hay for token in tokens):
            continue
        rows.append(
            {
                "id": doc.get("id"),
                "title": doc.get("title"),
                "status": doc.get("status"),
                "persona": doc.get("persona"),
                "summary": doc.get("summary"),
                "tags": _as_list(doc.header.get("tags")),
                "use_cases": _as_list(doc.header.get("use_cases")),
                "technologies": _as_list(doc.header.get("technologies")),
            }
        )
        if len(rows) >= limit:
            break
    return {"skills": rows, "count": len(rows)}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]
