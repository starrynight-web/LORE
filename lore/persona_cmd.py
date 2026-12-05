"""CLI: lore-solo persona list|show|create|update|approve|delete."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from lore.cli_common import add_multi_option, common_parent, project_for, split_multi
from lore.core.governance import GovernanceBlock, approve_item, governance_summary
from lore.core.inbox import adopt_inbox
from lore.core.personas import (
    delete_persona,
    find_persona,
    list_personas,
    list_skill_files,
    skill_belongs,
    update_persona,
    write_persona,
)


def _project(args: argparse.Namespace, *, ensure: bool = False) -> Path:
    return project_for(args, ensure=ensure)


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2))


def _cmd_list(args: argparse.Namespace) -> int:
    project = _project(args)
    rows = []
    for doc in list_personas(project):
        gov = governance_summary(doc)
        rows.append(
            {
                "id": doc.get("id"),
                "title": doc.get("title"),
                "status": doc.get("status"),
                "summary": doc.get("summary"),
                "skill_ids": doc.header.get("skill_ids") or [],
                "governance": gov,
            }
        )
    if args.json:
        _print_json({"personas": rows})
        return 0
    if not rows:
        print("No personas found.")
        return 0
    for row in rows:
        skills = row["skill_ids"]
        count = len(skills) if isinstance(skills, list) else 0
        print(f"{row['id']} [{row['status']}] ({count} skills) — {row['summary']}")
    return 0


def _persona_payload(project: Path, name: str) -> dict[str, Any]:
    doc = find_persona(project, name)
    if doc is None:
        raise SystemExit(f"No persona {name!r}.")
    skills = []
    for path, skill in list_skill_files(project):
        if skill_belongs(path, skill, doc.get("id")):
            skills.append(
                {
                    "id": skill.get("id"),
                    "title": skill.get("title"),
                    "status": skill.get("status"),
                    "summary": skill.get("summary"),
                    "governance": governance_summary(skill),
                }
            )
    return {
        "id": doc.get("id"),
        "title": doc.get("title"),
        "status": doc.get("status"),
        "summary": doc.get("summary"),
        "body": doc.body,
        "governance": governance_summary(doc),
        "skills": skills,
    }


def _print_persona(payload: dict[str, Any]) -> None:
    print(f"{payload['id']} [{payload['status']}] — {payload['title']}")
    if payload["summary"]:
        print(f"Summary: {payload['summary']}")
    skills = payload["skills"]
    print(f"Skills ({len(skills)}):")
    for s in skills:
        print(f"  - {s['id']} [{s['status']}]")


def _cmd_show(args: argparse.Namespace) -> int:
    project = _project(args)
    wanted = split_multi(args.persona_ids)
    payloads = [_persona_payload(project, name) for name in wanted]
    if len(payloads) == 1:
        if args.json:
            _print_json(payloads[0])
        else:
            _print_persona(payloads[0])
        return 0
    if args.json:
        _print_json({"personas": payloads, "count": len(payloads)})
        return 0
    for index, payload in enumerate(payloads):
        if index:
            print()
        _print_persona(payload)
    return 0


def _cmd_create(args: argparse.Namespace) -> int:
    project = _project(args, ensure=True)
    doc = write_persona(
        project,
        args.name,
        summary=args.summary,
        body=args.body,
        title=args.title or args.name,
        status="draft",
    )
    skill_ids = split_multi(args.skill_ids)
    if skill_ids:
        adopt_inbox(project, doc.get("id"), skill_ids)
        saved = find_persona(project, doc.get("id"))
        if saved is not None:
            doc = saved
    payload = {
        "id": doc.get("id"),
        "title": doc.get("title"),
        "status": doc.get("status"),
        "summary": doc.get("summary"),
        "skill_ids": doc.header.get("skill_ids") or [],
        "governance": governance_summary(doc),
    }
    if args.json:
        _print_json(payload)
    else:
        print(f"Created draft persona {payload['id']}.")
    return 0


def _cmd_update(args: argparse.Namespace) -> int:
    project = _project(args)
    try:
        doc = update_persona(
            project,
            args.persona_id,
            title=args.title,
            summary=args.summary,
            body=args.body,
            status=args.status,
        )
    except FileNotFoundError as exc:
        raise SystemExit(f"No persona {args.persona_id!r}.") from exc
    payload = {
        "id": doc.get("id"),
        "title": doc.get("title"),
        "status": doc.get("status"),
        "summary": doc.get("summary"),
        "governance": governance_summary(doc),
    }
    if args.json:
        _print_json(payload)
    else:
        print(f"Updated {payload['id']} [{payload['status']}].")
    return 0


def _approve_one(project: Path, persona_ref: str, args: argparse.Namespace) -> dict[str, Any]:
    try:
        doc = approve_item(
            project,
            persona_ref,
            accept_risk=args.accept_risk,
            accept_note=args.note,
        )
    except FileNotFoundError:
        return {"id": persona_ref, "ok": False, "error": f"No persona {persona_ref!r}."}
    except GovernanceBlock as exc:
        return {
            "id": persona_ref,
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
    wanted = split_multi(args.persona_ids)
    rows = [_approve_one(project, item, args) for item in wanted]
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


def _cmd_delete(args: argparse.Namespace) -> int:
    project = _project(args)
    wanted = split_multi(args.persona_ids)
    removed: list[str] = []
    missing: list[str] = []
    for item in wanted:
        try:
            delete_persona(project, item)
        except FileNotFoundError:
            missing.append(item)
        else:
            removed.append(item)
    if len(wanted) == 1:
        if missing:
            raise SystemExit(f"No persona {wanted[0]!r}.")
        if args.json:
            _print_json({"removed": wanted[0]})
        else:
            print(f"Deleted {wanted[0]} (skills returned to inbox).")
        return 0
    if args.json:
        _print_json({"removed": removed, "missing": missing, "count": len(removed)})
    else:
        for item in removed:
            print(f"Deleted {item} (skills returned to inbox).")
        for item in missing:
            print(f"No persona {item!r}.", file=sys.stderr)
    return 1 if missing else 0


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lore-solo persona",
        description=(
            "Manage Lore personas. show/approve/delete accept several ids at once; "
            "`create --skill` accepts repeats, several values, or commas."
        ),
    )
    parser.add_argument("--workspace", default="", help="Project/workspace path")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    sub = parser.add_subparsers(dest="action", required=True)
    common = [common_parent()]

    p_list = sub.add_parser("list", parents=common, help="List personas")
    p_list.set_defaults(func=_cmd_list)

    p_show = sub.add_parser(
        "show", parents=common, help="Show one or more personas and their skills"
    )
    p_show.add_argument("persona_ids", nargs="+", metavar="persona_id")
    p_show.set_defaults(func=_cmd_show)

    p_create = sub.add_parser("create", parents=common, help="Create a draft persona")
    p_create.add_argument("name")
    p_create.add_argument("--title", default="")
    p_create.add_argument("--summary", default="")
    p_create.add_argument("--body", default="")
    add_multi_option(
        p_create, "--skill", dest="skill_ids", help="Inbox skill ids to file under the persona"
    )
    p_create.set_defaults(func=_cmd_create)

    p_upd = sub.add_parser("update", parents=common, help="Update a persona")
    p_upd.add_argument("persona_id")
    p_upd.add_argument("--title", default=None)
    p_upd.add_argument("--summary", default=None)
    p_upd.add_argument("--body", default=None)
    p_upd.add_argument("--status", default=None)
    p_upd.set_defaults(func=_cmd_update)

    p_app = sub.add_parser(
        "approve", parents=common, help="Run governance and approve one or more personas"
    )
    p_app.add_argument("persona_ids", nargs="+", metavar="persona_id")
    p_app.add_argument("--accept-risk", action="store_true")
    p_app.add_argument("--note", default="")
    p_app.set_defaults(func=_cmd_approve)

    p_del = sub.add_parser(
        "delete", parents=common, help="Delete personas (skills return to inbox)"
    )
    p_del.add_argument("persona_ids", nargs="+", metavar="persona_id")
    p_del.set_defaults(func=_cmd_delete)

    args = parser.parse_args(argv)
    return int(args.func(args))
