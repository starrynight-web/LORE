"""Import/export adapters for agentskills.io SKILL.md folders."""

from __future__ import annotations

import re
from pathlib import Path

from lore.core.okf import Doc, read_doc, write_doc
from lore.core.personas import file_slug, find_persona, write_skill


def export_skill(doc: Doc, dest_dir: Path) -> Path:
    """Write an agentskills.io folder for one Lore skill Doc."""
    name = _skill_name(doc)
    folder = dest_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    description = (doc.get("summary") or doc.get("title") or name).strip()
    if len(description) > 1024:
        description = description[:1021] + "..."
    header_lines = [
        "---",
        f"name: {name}",
        f"description: {description}",
    ]
    meta: dict[str, str] = {}
    if doc.get("id"):
        meta["lore_id"] = doc.get("id")
    if doc.get("persona"):
        meta["lore_persona"] = doc.get("persona")
    for key in ("tags", "use_cases", "technologies"):
        values = doc.header.get(key) or []
        if isinstance(values, list) and values:
            meta[key] = ",".join(str(v) for v in values)
    if meta:
        header_lines.append("metadata:")
        for key, value in meta.items():
            header_lines.append(f"  {key}: {value}")
    header_lines.append("---")
    body = doc.body or ""
    if body and not body.endswith("\n"):
        body += "\n"
    path = folder / "SKILL.md"
    path.write_text("\n".join(header_lines) + "\n\n" + body, encoding="utf-8")
    return path


def import_skill_folder(
    project: Path,
    folder: Path,
    *,
    persona: str,
) -> Doc:
    """Import a SKILL.md folder into a persona as a draft Lore skill."""
    skill_md = folder / "SKILL.md"
    if not skill_md.is_file():
        raise FileNotFoundError(f"No SKILL.md in {folder}")
    if find_persona(project, persona) is None:
        raise ValueError(f"No persona {persona!r}")
    text = skill_md.read_text(encoding="utf-8")
    name, description, metadata, body = _parse_skill_md(text)
    tags = _split_meta(metadata.get("tags"))
    use_cases = _split_meta(metadata.get("use_cases"))
    technologies = _split_meta(metadata.get("technologies"))
    doc = write_skill(
        project,
        persona,
        file_slug(name),
        title=name.replace("-", " ").title(),
        summary=description,
        body=body,
        status="draft",
    )
    assert doc.path is not None
    doc.header["tags"] = tags
    doc.header["use_cases"] = use_cases
    doc.header["technologies"] = technologies
    doc.header["source"] = {"format": "agentskills.io", "folder": str(folder)}
    write_doc(doc.path, doc)
    return read_doc(doc.path)


def _skill_name(doc: Doc) -> str:
    raw = doc.get("id") or doc.get("title") or "skill"
    raw = raw.removeprefix("skill:")
    if "/" in raw:
        raw = raw.rsplit("/", 1)[-1]
    raw = raw.split("@", 1)[0]
    cleaned = re.sub(r"[^a-z0-9-]+", "-", raw.lower()).strip("-")
    return cleaned or "skill"


def _parse_skill_md(text: str) -> tuple[str, str, dict[str, str], str]:
    if not text.startswith("---"):
        raise ValueError("SKILL.md must start with YAML frontmatter")
    rest = text[3:].lstrip("\n")
    end = rest.find("\n---")
    if end < 0:
        raise ValueError("SKILL.md missing closing frontmatter")
    raw_header = rest[:end]
    body = rest[end + 4 :].lstrip("\n")
    # Minimal YAML subset for name/description/metadata
    name = ""
    description = ""
    metadata: dict[str, str] = {}
    in_meta = False
    for line in raw_header.splitlines():
        if line.strip() == "metadata:":
            in_meta = True
            continue
        if in_meta and line.startswith("  ") and ":" in line:
            key, value = line.strip().split(":", 1)
            metadata[key.strip()] = value.strip().strip("\"'")
            continue
        in_meta = False
        if line.startswith("name:"):
            name = line.split(":", 1)[1].strip().strip("\"'")
        elif line.startswith("description:"):
            description = line.split(":", 1)[1].strip().strip("\"'")
    if not name or not description:
        raise ValueError("SKILL.md requires name and description")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise ValueError(f"Invalid skill name {name!r}")
    return name, description, metadata, body


def _split_meta(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]
