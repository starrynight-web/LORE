"""CLI: lore-solo skill featured|search|install|add|inbox|adopt|list|create|approve|remove."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from lore.cli_common import add_multi_option, common_parent, project_for, split_multi
from lore.core.governance import GovernanceBlock, approve_item, governance_summary
from lore.core.inbox import (
    add_from_folder,
    add_from_registry,
    add_text,
    adopt_inbox,
    featured_registry,
    list_inbox,
    remove_inbox,
    search_registry,
)
from lore.core.personas import (
    delete_skill,
    file_slug,
    find_persona,
    persona_id,
    persona_slug,
    visible_skills,
    write_skill,
)


def _project(args: argparse.Namespace, *, ensure: bool = False) -> Path:
    return project_for(args, ensure=ensure)


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2))


def _cmd_featured(args: argparse.Namespace) -> int:
    rows = featured_registry()
    if args.json:
        _print_json({"skills": rows})
        return 0
    for row in rows:
        print(f"{row['skill_id']} ({row['source']}) — {row['installs']} installs")
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    tags = split_multi(args.tag)
    use_cases = split_multi(args.use_case)
    technologies = split_multi(args.technology)
    if getattr(args, "local", False) or tags or use_cases or technologies:
        from lore.services.skill_service import search_local

        project = _project(args)
        payload = search_local(
            project,
            args.query,
            tag=tags,
            use_case=use_cases,
            technology=technologies,
            include_drafts=args.include_drafts,
            limit=args.limit,
        )
        if args.json:
            _print_json(payload)
            return 0
        rows = payload["skills"]
        if not rows:
            print("No local skills matched.")
            return 0
        for row in rows:
            print(f"{row['id']} — {row.get('summary') or row.get('title')}")
        return 0
    rows = search_registry(args.query, limit=args.limit)
    if args.json:
        _print_json({"skills": rows})
        return 0
    if not rows:
        print("No skills matched.")
        return 0
    for row in rows:
        print(f"{row['skill_id']} ({row['source']}) — {row['installs']} installs")
    return 0


def _print_skill_page(payload: dict[str, Any], fallback: str) -> None:
    print(payload.get("id") or fallback)
    if payload.get("summary"):
        print(payload["summary"])
    print(payload.get("body") or "")
    if payload.get("has_more"):
        print(f"(more at offset {payload.get('next_offset')})", file=sys.stderr)


def _cmd_get(args: argparse.Namespace) -> int:
    from lore.services.skill_service import get_skill

    project = _project(args)
    names = split_multi(args.names)
    if not names:
        print("Provide at least one skill name.", file=sys.stderr)
        return 2
    try:
        if len(names) == 1:
            payload = get_skill(
                project,
                name=names[0],
                persona=args.persona or None,
                offset=args.offset,
                limit=args.limit,
            )
        else:
            payload = get_skill(
                project,
                persona=args.persona or None,
                offset=args.offset,
                limit=args.limit,
                names=names,
            )
    except ValueError as exc:
        if args.json:
            _print_json({"error": str(exc)})
        else:
            print(str(exc), file=sys.stderr)
        return 1
    if args.json:
        _print_json(payload)
        return 0
    if len(names) == 1:
        _print_skill_page(payload, names[0])
        return 0
    for index, page in enumerate(payload.get("skills") or []):
        if index:
            print("\n" + "=" * 72 + "\n")
        _print_skill_page(page, names[index] if index < len(names) else "")
    return 0


def _cmd_install(args: argparse.Namespace) -> int:
    project = _project(args, ensure=True)
    saved = add_from_registry(project, args.source, args.skill_id)
    adopted: list[str] = []
    if args.persona:
        if find_persona(project, args.persona) is None:
            raise SystemExit(f"No persona {args.persona!r}.")
        adopted = adopt_inbox(project, persona_id(args.persona), [saved["id"]])
    if args.json:
        _print_json({"installed": saved, "adopted": adopted})
        return 0
    if adopted:
        print(f"Installed and filed under {persona_id(args.persona)}: {adopted[0]}")
    else:
        print(f"Installed to inbox: {saved['id']} ({saved['title']})")
    return 0


def _cmd_add(args: argparse.Namespace) -> int:
    project = _project(args, ensure=True)
    if args.folder:
        folder = Path(args.folder).expanduser().resolve()
        if not folder.is_dir():
            raise SystemExit(f"Not a directory: {folder}")
        saved = add_from_folder(project, folder)
        if args.json:
            _print_json({"skills": saved, "count": len(saved)})
        else:
            print(f"Imported {len(saved)} skill(s) into inbox.")
        return 0
    if args.file:
        path = Path(args.file).expanduser().resolve()
        if not path.is_file():
            raise SystemExit(f"Not a file: {path}")
        content = path.read_text(encoding="utf-8")
        name = args.name or path.stem
        item = add_text(project, name, content)
    elif args.text is not None:
        item = add_text(project, args.name or "skill", args.text)
    else:
        raise SystemExit("Provide --folder, --file, or --text.")
    if args.json:
        _print_json(item)
    else:
        print(f"Added to inbox: {item['id']} ({item['title']})")
    return 0


def _cmd_inbox(args: argparse.Namespace) -> int:
    project = _project(args)
    rows = list_inbox(project)
    if args.json:
        _print_json({"skills": rows})
        return 0
    if not rows:
        print("Inbox is empty.")
        return 0
    for row in rows:
        print(f"{row['id']}: {row['title']} — {row['summary']}")
    return 0


def _cmd_adopt(args: argparse.Namespace) -> int:
    project = _project(args)
    if find_persona(project, args.persona) is None:
        raise SystemExit(f"No persona {args.persona!r}.")
    wanted = split_multi(args.skill_ids)
    owner = persona_id(args.persona)
    waiting = {row["id"] for row in list_inbox(project)}
    missing = [w for w in wanted if file_slug(w) not in waiting]
    adopted = adopt_inbox(project, owner, wanted)
    if len(wanted) == 1:
        if not adopted:
            raise SystemExit(f"No waiting skill {wanted[0]!r} in inbox.")
        if args.json:
            _print_json({"id": adopted[0], "status": "draft", "persona": owner})
        else:
            print(f"Filed {adopted[0]} as draft under {owner}.")
        return 0
    if args.json:
        _print_json(
            {
                "adopted": adopted,
                "missing": missing,
                "count": len(adopted),
                "status": "draft",
                "persona": owner,
            }
        )
    else:
        for item in adopted:
            print(f"Filed {item} as draft under {owner}.")
        for item in missing:
            print(f"No waiting skill {item!r} in inbox.", file=sys.stderr)
    return 1 if missing or not adopted else 0


def _cmd_list(args: argparse.Namespace) -> int:
    project = _project(args)
    wanted_slug = persona_slug(args.persona) if args.persona else ""
    rows = []
    for path, doc in visible_skills(project):
        if wanted_slug and path.parent.name != wanted_slug:
            continue
        gov = governance_summary(doc)
        rows.append(
            {
                "id": doc.get("id"),
                "title": doc.get("title"),
                "status": doc.get("status"),
                "persona": doc.get("persona"),
                "summary": doc.get("summary"),
                "governance": gov,
            }
        )
    if args.json:
        _print_json({"skills": rows})
        return 0
    if not rows:
        print("No skills found.")
        return 0
    for row in rows:
        gov_row = row["governance"]
        sev = gov_row["highest_severity"] if isinstance(gov_row, dict) else "clean"
        fresh = gov_row["freshness"] if isinstance(gov_row, dict) else "fresh"
        print(f"{row['id']} [{row['status']}] scan:{sev} fresh:{fresh} — {row['summary']}")
    return 0


def _cmd_create(args: argparse.Namespace) -> int:
    from lore.core.okf import write_doc

    project = _project(args, ensure=True)
    if find_persona(project, args.persona) is None:
        raise SystemExit(f"No persona {args.persona!r}.")
    body = args.body
    if not body and args.file:
        body = Path(args.file).expanduser().read_text(encoding="utf-8")
    doc = write_skill(
        project,
        persona_id(args.persona),
        file_slug(args.name),
        title=args.title or args.name,
        summary=args.summary,
        body=body,
        status="draft",
    )
    tags = split_multi(args.tag)
    use_cases = split_multi(args.use_case)
    technologies = split_multi(args.technology)
    if tags or use_cases or technologies:
        assert doc.path is not None
        if tags:
            doc.header["tags"] = tags
        if use_cases:
            doc.header["use_cases"] = use_cases
        if technologies:
            doc.header["technologies"] = technologies
        write_doc(doc.path, doc)
    payload = {
        "id": doc.get("id"),
        "title": doc.get("title"),
        "status": doc.get("status"),
        "persona": doc.get("persona"),
        "tags": doc.header.get("tags") or [],
        "use_cases": doc.header.get("use_cases") or [],
        "technologies": doc.header.get("technologies") or [],
        "governance": governance_summary(doc),
    }
    if args.json:
        _print_json(payload)
    else:
        print(f"Created draft skill {payload['id']}.")
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    from lore.core.agentskills import export_skill
    from lore.core.personas import find_skill, locate_skill

    project = _project(args)
    wanted = split_multi(args.skill_ids)
    dest = Path(args.dest).expanduser().resolve()
    exported: list[str] = []
    missing: list[str] = []
    for skill_id in wanted:
        doc = find_skill(project, skill_id, args.persona or None)
        if doc is None:
            found = locate_skill(project, skill_id)
            doc = found[1] if found else None
        if doc is None:
            missing.append(skill_id)
            continue
        path = export_skill(doc, dest)
        exported.append(str(path))
        if len(wanted) == 1 and not args.json:
            print(f"Exported {doc.get('id')} -> {path}")
    if len(wanted) == 1:
        if missing:
            raise SystemExit(f"No skill {wanted[0]!r}.")
        if args.json:
            _print_json({"exported": exported[0]})
        return 0
    if args.json:
        _print_json({"exported": exported, "missing": missing, "count": len(exported)})
    else:
        for path_text in exported:
            print(f"Exported -> {path_text}")
        for item in missing:
            print(f"No skill {item!r}.", file=sys.stderr)
    return 1 if missing else 0


def _cmd_import(args: argparse.Namespace) -> int:
    from lore.core.agentskills import import_skill_folder

    project = _project(args, ensure=True)
    folder = Path(args.folder).expanduser().resolve()
    try:
        doc = import_skill_folder(project, folder, persona=args.persona)
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
    if args.json:
        _print_json({"id": doc.get("id"), "status": doc.get("status")})
    else:
        print(f"Imported draft skill {doc.get('id')}.")
    return 0


def _approve_one(project: Path, skill_id: str, args: argparse.Namespace) -> dict[str, Any]:
    """Approve one skill. Returns a result row; never raises for per-item failures."""
    try:
        doc = approve_item(
            project,
            skill_id,
            accept_risk=args.accept_risk,
            accept_note=args.note,
        )
    except FileNotFoundError:
        return {"id": skill_id, "ok": False, "error": f"No skill {skill_id!r}."}
    except GovernanceBlock as exc:
        return {
            "id": skill_id,
            "ok": False,
            "blocked": True,
            "error": exc.message,
            "governance": exc.governance,
        }
    return {
        "id": doc.get("id"),
        "ok": True,
        "status": doc.get("status"),
        "governance": governance_summary(doc),
    }


def _cmd_approve(args: argparse.Namespace) -> int:
    project = _project(args)
    wanted = split_multi(args.skill_ids)
    rows = [_approve_one(project, skill_id, args) for skill_id in wanted]
    if len(wanted) == 1:
        row = rows[0]
        if row.get("blocked"):
            if args.json:
                _print_json(
                    {"error": row["error"], "blocked": True, "governance": row["governance"]}
                )
            else:
                print(f"Blocked: {row['error']}", file=sys.stderr)
            return 1
        if not row["ok"]:
            raise SystemExit(str(row["error"]))
        payload = {k: row[k] for k in ("id", "status", "governance")}
        if args.json:
            _print_json(payload)
        else:
            print(f"Approved {payload['id']} -> {payload['status']}.")
        return 0
    failed = sum(1 for row in rows if not row["ok"])
    if args.json:
        _print_json({"items": rows, "count": len(rows), "failed": failed})
    else:
        for row in rows:
            if row["ok"]:
                print(f"Approved {row['id']} -> {row['status']}.")
            else:
                print(f"{row['id']}: {row['error']}", file=sys.stderr)
    return 1 if failed else 0


def _remove_one(project: Path, skill_id: str) -> dict[str, Any]:
    try:
        delete_skill(project, skill_id)
    except FileNotFoundError:
        try:
            remove_inbox(project, skill_id)
        except FileNotFoundError:
            return {"id": skill_id, "ok": False, "error": f"No skill or inbox item {skill_id!r}."}
    return {"id": skill_id, "ok": True}


def _cmd_remove(args: argparse.Namespace) -> int:
    project = _project(args)
    wanted = split_multi(args.skill_ids)
    if len(wanted) == 1:
        # Single-item behavior is unchanged: an unknown inbox item raises.
        try:
            delete_skill(project, wanted[0])
        except FileNotFoundError:
            remove_inbox(project, wanted[0])
        if args.json:
            _print_json({"removed": wanted[0]})
        else:
            print(f"Removed {wanted[0]}.")
        return 0
    rows = [_remove_one(project, skill_id) for skill_id in wanted]
    failed = sum(1 for row in rows if not row["ok"])
    if args.json:
        _print_json(
            {
                "removed": [row["id"] for row in rows if row["ok"]],
                "missing": [row["id"] for row in rows if not row["ok"]],
                "count": len(rows) - failed,
            }
        )
    else:
        for row in rows:
            if row["ok"]:
                print(f"Removed {row['id']}.")
            else:
                print(str(row["error"]), file=sys.stderr)
    return 1 if failed else 0


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lore-solo skill",
        description=(
            "Manage Lore skills. Commands that take ids accept several at once "
            "(`skill get a b c`, `skill approve a b`). Filter/tag options accept repeats, "
            "several values, or commas (`--tag a b` / `--tag a,b`)."
        ),
    )
    parser.add_argument("--workspace", default="", help="Project/workspace path")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    sub = parser.add_subparsers(dest="action", required=True)
    common = [common_parent()]

    p_feat = sub.add_parser(
        "featured", parents=common, help="List featured skills from skills.sh"
    )
    p_feat.set_defaults(func=_cmd_featured)

    p_search = sub.add_parser(
        "search", parents=common, help="Search skills.sh or the local library"
    )
    p_search.add_argument("query", nargs="?", default="")
    p_search.add_argument("--limit", type=int, default=50)
    p_search.add_argument("--local", action="store_true", help="Search the local skill library")
    add_multi_option(
        p_search, "--tag", help="Match any of these tags (local search; repeat or comma-separate)"
    )
    add_multi_option(
        p_search, "--use-case", dest="use_case", help="Match any of these use cases"
    )
    add_multi_option(p_search, "--technology", help="Match any of these technologies")
    p_search.add_argument("--include-drafts", action="store_true")
    p_search.set_defaults(func=_cmd_search)

    p_get = sub.add_parser(
        "get", parents=common, help="Fetch full instructions for one or more stable skills"
    )
    p_get.add_argument("names", nargs="+", metavar="name", help="Skill id or name (one or more)")
    p_get.add_argument("--persona", default="")
    p_get.add_argument("--offset", type=int, default=0)
    p_get.add_argument("--limit", type=int, default=12000)
    p_get.set_defaults(func=_cmd_get)

    p_install = sub.add_parser("install", parents=common, help="Install a skill from skills.sh")
    p_install.add_argument("source", help="GitHub owner/repo source")
    p_install.add_argument("skill_id", help="Skill ID in that source")
    p_install.add_argument("--persona", default="", help="Immediately adopt under this persona")
    p_install.set_defaults(func=_cmd_install)

    p_add = sub.add_parser(
        "add", parents=common, help="Add skill(s) from a folder, file, or text into inbox"
    )
    p_add.add_argument("--folder", default="")
    p_add.add_argument("--file", default="")
    p_add.add_argument("--text", default=None)
    p_add.add_argument("--name", default="")
    p_add.set_defaults(func=_cmd_add)

    p_inbox = sub.add_parser("inbox", parents=common, help="List waiting skills in inbox")
    p_inbox.set_defaults(func=_cmd_inbox)

    p_adopt = sub.add_parser(
        "adopt", parents=common, help="File one or more inbox skills under a persona"
    )
    p_adopt.add_argument("skill_ids", nargs="+", metavar="skill_id")
    p_adopt.add_argument("--persona", required=True)
    p_adopt.set_defaults(func=_cmd_adopt)

    p_list = sub.add_parser("list", parents=common, help="List skills in the store")
    p_list.add_argument("--persona", default="")
    p_list.set_defaults(func=_cmd_list)

    p_create = sub.add_parser("create", parents=common, help="Create a draft skill under a persona")
    p_create.add_argument("--persona", required=True)
    p_create.add_argument("--name", required=True)
    p_create.add_argument("--title", default="")
    p_create.add_argument("--summary", default="")
    p_create.add_argument("--body", default="")
    p_create.add_argument("--file", default="")
    add_multi_option(p_create, "--tag", help="Tags (repeat, several values, or commas)")
    add_multi_option(p_create, "--use-case", dest="use_case", help="Use cases")
    add_multi_option(p_create, "--technology", help="Technologies")
    p_create.set_defaults(func=_cmd_create)

    p_export = sub.add_parser(
        "export", parents=common, help="Export skill(s) as agentskills.io SKILL.md folders"
    )
    p_export.add_argument("skill_ids", nargs="+", metavar="skill_id")
    p_export.add_argument("--dest", required=True)
    p_export.add_argument("--persona", default="")
    p_export.set_defaults(func=_cmd_export)

    p_import = sub.add_parser(
        "import", parents=common, help="Import an agentskills.io SKILL.md folder"
    )
    p_import.add_argument("--folder", required=True)
    p_import.add_argument("--persona", required=True)
    p_import.set_defaults(func=_cmd_import)

    p_approve = sub.add_parser(
        "approve", parents=common, help="Run governance and approve one or more skills"
    )
    p_approve.add_argument("skill_ids", nargs="+", metavar="skill_id")
    p_approve.add_argument("--accept-risk", action="store_true")
    p_approve.add_argument("--note", default="")
    p_approve.set_defaults(func=_cmd_approve)

    p_rm = sub.add_parser("remove", parents=common, help="Remove one or more skills or inbox items")
    p_rm.add_argument("skill_ids", nargs="+", metavar="skill_id")
    p_rm.set_defaults(func=_cmd_remove)

    args = parser.parse_args(argv)
    return int(args.func(args))
