"""Shared convention operations."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from lore.core import conventions as store
from lore.services.multi import split_multi


def list_all(root: Path | None = None) -> dict[str, Any]:
    rows = []
    for doc in store.list_conventions(root):
        rows.append(
            {
                "id": doc.get("id"),
                "title": doc.get("title"),
                "status": doc.get("status"),
                "summary": doc.get("summary"),
                "tags": doc.header.get("tags") or [],
                "use_cases": doc.header.get("use_cases") or [],
                "technologies": doc.header.get("technologies") or [],
                "provenance": doc.header.get("provenance") or {},
            }
        )
    return {"conventions": rows, "count": len(rows)}


def get(name: str, root: Path | None = None) -> dict[str, Any]:
    doc = store.find_convention(name, root)
    if doc is None:
        raise FileNotFoundError(name)
    return {
        "id": doc.get("id"),
        "title": doc.get("title"),
        "status": doc.get("status"),
        "summary": doc.get("summary"),
        "body": doc.body,
        "tags": doc.header.get("tags") or [],
        "use_cases": doc.header.get("use_cases") or [],
        "technologies": doc.header.get("technologies") or [],
        "applies_to": doc.header.get("applies_to") or [],
        "provenance": doc.header.get("provenance") or {},
    }


def search(
    query: str = "",
    *,
    technology: str | Sequence[str] = "",
    use_case: str | Sequence[str] = "",
    root: Path | None = None,
) -> dict[str, Any]:
    """Search conventions; several technologies/use cases match if *any* is present."""
    q = query.lower()
    tech = {item.lower() for item in split_multi(technology)}
    use = {item.lower() for item in split_multi(use_case)}
    rows = []
    for doc in store.list_conventions(root):
        techs = [str(x).lower() for x in (doc.header.get("technologies") or [])]
        uses = [str(x).lower() for x in (doc.header.get("use_cases") or [])]
        hay = f"{doc.get('id')} {doc.get('title')} {doc.get('summary')}".lower()
        if tech and not tech & set(techs):
            continue
        if use and not use & set(uses):
            continue
        if q and q not in hay and not any(q in t for t in techs + uses):
            continue
        rows.append(
            {
                "id": doc.get("id"),
                "title": doc.get("title"),
                "status": doc.get("status"),
                "summary": doc.get("summary"),
                "technologies": doc.header.get("technologies") or [],
                "use_cases": doc.header.get("use_cases") or [],
            }
        )
    return {"conventions": rows, "count": len(rows)}


def create(**kwargs: Any) -> dict[str, Any]:
    doc = store.write_convention(**kwargs)
    return get(doc.get("id"))


def approve(name: str) -> dict[str, Any]:
    doc = store.approve_convention(name)
    return get(doc.get("id"))


def attach(project: Path, name: str, override: str = "") -> dict[str, Any]:
    return store.attach(project, name, override=override)


def detach(project: Path, name: str) -> dict[str, Any]:
    return store.detach(project, name)


def capture(**kwargs: Any) -> dict[str, Any]:
    doc = store.capture_draft(**kwargs)
    return get(doc.get("id"))


def match_for_context(
    project: Path,
    *,
    intent: str = "",
    file_path: str = "",
    technologies: list[str] | None = None,
) -> dict[str, Any]:
    return store.match_attached(
        project, intent=intent, file_path=file_path, technologies=technologies
    )
