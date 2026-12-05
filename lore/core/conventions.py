"""Personal Rules & Conventions library (OKF type: convention)."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lore.core.okf import Doc, OkfError, read_doc, write_doc
from lore.core.paths import library_root
from lore.core.project_identity import ensure_project_identity

ATTACH_FILE = "conventions.json"


def conventions_dir(root: Path | None = None) -> Path:
    base = root if root is not None else library_root()
    folder = base / ".lore" / "conventions"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def convention_id(slug: str) -> str:
    cleaned = re.sub(r"[^a-z0-9-]+", "-", slug.strip().lower()).strip("-")
    return f"convention:{cleaned or 'untitled'}"


def list_conventions(root: Path | None = None) -> list[Doc]:
    folder = conventions_dir(root)
    docs: list[Doc] = []
    for path in sorted(folder.glob("*.md")):
        try:
            doc = read_doc(path)
        except OkfError:
            continue
        if doc.get("type") != "convention":
            continue
        docs.append(doc)
    return docs


def find_convention(name: str, root: Path | None = None) -> Doc | None:
    wanted = name.strip()
    if not wanted.startswith("convention:"):
        wanted_id = convention_id(wanted)
    else:
        wanted_id = wanted
    for doc in list_conventions(root):
        if doc.get("id") == wanted_id or doc.get("id") == wanted:
            return doc
        if Path(doc.path).stem == wanted.removeprefix("convention:") if doc.path else False:
            return doc
    return None


def write_convention(
    *,
    slug: str,
    title: str,
    summary: str,
    body: str,
    tags: list[str] | None = None,
    use_cases: list[str] | None = None,
    technologies: list[str] | None = None,
    applies_to: list[str] | None = None,
    status: str = "draft",
    provenance: dict[str, Any] | None = None,
    root: Path | None = None,
) -> Doc:
    folder = conventions_dir(root)
    ident = convention_id(slug)
    path = folder / f"{ident.split(':', 1)[1]}.md"
    header: dict[str, Any] = {
        "type": "convention",
        "id": ident,
        "title": title or slug,
        "status": status,
        "summary": summary,
        "tags": tags or [],
        "use_cases": use_cases or [],
        "technologies": technologies or [],
        "applies_to": applies_to or [],
        "provenance": provenance
        or {
            "capture_method": "manual",
            "reviewed": False,
            "created_at": _now(),
            "updated_at": _now(),
        },
    }
    doc = Doc(header=header, body=body, path=path)
    write_doc(path, doc)
    return doc


def update_convention(
    name: str,
    *,
    title: str | None = None,
    summary: str | None = None,
    body: str | None = None,
    status: str | None = None,
    tags: list[str] | None = None,
    use_cases: list[str] | None = None,
    technologies: list[str] | None = None,
    applies_to: list[str] | None = None,
    provenance: dict[str, Any] | None = None,
    root: Path | None = None,
) -> Doc:
    doc = find_convention(name, root)
    if doc is None or doc.path is None:
        raise FileNotFoundError(name)
    if title is not None:
        doc.header["title"] = title
    if summary is not None:
        doc.header["summary"] = summary
    if body is not None:
        doc.body = body
    if status is not None:
        doc.header["status"] = status
    if tags is not None:
        doc.header["tags"] = tags
    if use_cases is not None:
        doc.header["use_cases"] = use_cases
    if technologies is not None:
        doc.header["technologies"] = technologies
    if applies_to is not None:
        doc.header["applies_to"] = applies_to
    prov = dict(doc.header.get("provenance") or {})
    if provenance:
        prov.update(provenance)
    prov["updated_at"] = _now()
    doc.header["provenance"] = prov
    write_doc(doc.path, doc)
    return doc


def approve_convention(name: str, root: Path | None = None) -> Doc:
    doc = update_convention(name, status="stable", root=root)
    prov = dict(doc.header.get("provenance") or {})
    prov["reviewed"] = True
    prov["updated_at"] = _now()
    return update_convention(name, provenance=prov, root=root)


def attach_file(project: Path) -> Path:
    return project / ".lore" / ATTACH_FILE


def load_attachments(project: Path) -> dict[str, Any]:
    path = attach_file(project)
    if not path.is_file():
        return {"attached": [], "overrides": {}}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"attached": [], "overrides": {}}
    if not isinstance(loaded, dict):
        return {"attached": [], "overrides": {}}
    attached = loaded.get("attached") or []
    overrides = loaded.get("overrides") or {}
    return {
        "attached": [str(x) for x in attached] if isinstance(attached, list) else [],
        "overrides": overrides if isinstance(overrides, dict) else {},
    }


def save_attachments(project: Path, payload: dict[str, Any]) -> None:
    path = attach_file(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    ensure_project_identity(project)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def attach(project: Path, convention_name: str, *, override: str = "") -> dict[str, Any]:
    doc = find_convention(convention_name)
    if doc is None:
        raise FileNotFoundError(convention_name)
    if doc.get("status") != "stable":
        raise ValueError(f"{doc.get('id')} is not stable; approve it first")
    payload = load_attachments(project)
    ident = doc.get("id")
    if ident not in payload["attached"]:
        payload["attached"].append(ident)
    if override:
        payload["overrides"][ident] = override
    save_attachments(project, payload)
    return payload


def detach(project: Path, convention_name: str) -> dict[str, Any]:
    doc = find_convention(convention_name)
    ident = doc.get("id") if doc is not None else convention_name
    payload = load_attachments(project)
    payload["attached"] = [x for x in payload["attached"] if x != ident]
    payload["overrides"].pop(ident, None)
    save_attachments(project, payload)
    return payload


def match_attached(
    project: Path,
    *,
    intent: str = "",
    file_path: str = "",
    technologies: list[str] | None = None,
) -> dict[str, Any]:
    """Return applicable convention summaries with conflict hints."""
    payload = load_attachments(project)
    intent_l = intent.lower()
    file_l = file_path.lower()
    tech_set = {t.lower() for t in (technologies or [])}
    selected: list[dict[str, Any]] = []
    conflicts: list[dict[str, str]] = []
    for ident in payload["attached"]:
        doc = find_convention(ident)
        if doc is None or doc.get("status") != "stable":
            continue
        applies = [str(x) for x in (doc.header.get("applies_to") or [])]
        techs = [str(x).lower() for x in (doc.header.get("technologies") or [])]
        uses = [str(x).lower() for x in (doc.header.get("use_cases") or [])]
        tags = [str(x).lower() for x in (doc.header.get("tags") or [])]
        confidence = 0.35
        if techs and tech_set and not (set(techs) & tech_set):
            conflicts.append(
                {
                    "id": ident,
                    "reason": "technology_mismatch",
                    "detail": f"Convention targets {techs}; project/task signals {sorted(tech_set)}",
                }
            )
            continue
        if applies and file_l:
            if not any(_globish(pattern, file_l) for pattern in applies):
                continue
            confidence += 0.25
        hay = " ".join([doc.get("title"), doc.get("summary"), " ".join(uses), " ".join(tags)]).lower()
        tokens = [t for t in re.findall(r"[a-z0-9]+", intent_l) if len(t) >= 3]
        hits = sum(1 for t in tokens if t in hay)
        if tokens:
            confidence += min(0.4, 0.1 * hits)
        if not tokens and not file_l and not tech_set:
            confidence = 0.2
        selected.append(
            {
                "id": ident,
                "title": doc.get("title"),
                "summary": doc.get("summary"),
                "confidence": round(min(confidence, 0.99), 2),
                "override": payload["overrides"].get(ident, ""),
                "precedence": "attached_personal_convention",
                "technologies": doc.header.get("technologies") or [],
                "use_cases": doc.header.get("use_cases") or [],
                "provenance": doc.header.get("provenance") or {},
            }
        )
    selected.sort(key=lambda row: (-float(row["confidence"]), str(row["id"])))
    return {
        "conventions": selected,
        "conflicts": conflicts,
        "precedence": [
            "explicit_user_instruction",
            "project_mandatory_rules",
            "established_codebase_patterns",
            "attached_personal_conventions",
            "general_skills_defaults",
        ],
    }


def capture_draft(
    *,
    slug: str,
    title: str,
    summary: str,
    body: str,
    source_project: Path,
    technologies: list[str] | None = None,
    use_cases: list[str] | None = None,
    tags: list[str] | None = None,
) -> Doc:
    """Create a draft convention distilled from a project (human must approve)."""
    identity = ensure_project_identity(source_project)
    # Strip likely project-specific absolute paths from the distilled body.
    cleaned = re.sub(re.escape(str(source_project)), "<project>", body)
    cleaned = re.sub(r"(?m)^```[\s\S]*?```\n?", "", cleaned)
    guidance = (
        "# Reusable method\n\n"
        "Distilled for reuse across projects. Review before approving.\n\n"
        f"{cleaned.strip()}\n"
    )
    return write_convention(
        slug=slug,
        title=title,
        summary=summary,
        body=guidance,
        tags=tags,
        use_cases=use_cases,
        technologies=technologies,
        status="draft",
        provenance={
            "capture_method": "distill",
            "reviewed": False,
            "source_project_id": identity.get("id"),
            "source_project_name": identity.get("name"),
            "created_at": _now(),
            "updated_at": _now(),
        },
    )


def _globish(pattern: str, path: str) -> bool:
    pat = pattern.lower().replace("\\", "/")
    target = path.replace("\\", "/")
    if "*" not in pat and "?" not in pat:
        return pat in target
    rx = re.escape(pat).replace(r"\*", ".*").replace(r"\?", ".")
    return re.search(rx, target) is not None


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()
