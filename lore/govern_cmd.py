"""CLI: lore-solo govern scan|check."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from lore.cli_common import common_parent, project_for, split_multi
from lore.core.governance import (
    GovernanceBlock,
    approve_item,
    check_freshness,
    governance_summary,
    scan_skill,
    skillspector,
)
from lore.core.okf import Doc, read_doc
from lore.core.personas import find_any, list_personas, list_skill_files, locate_skill


def _project(args: argparse.Namespace) -> Path:
    return project_for(args)


def _iter_docs(project: Path, path: Path | None) -> list[Doc]:
    if path is not None:
        target = path if path.is_absolute() else project / path
        if target.is_file():
            return [read_doc(target)]
        found = locate_skill(project, path.name) or locate_skill(project, str(path))
        if found is not None:
            return [found[1]]
        doc = find_any(project, str(path))
        if doc is not None:
            return [doc]
        raise SystemExit(f"No skill or persona at {path}")
    docs = list(list_personas(project))
    docs.extend(doc for _p, doc in list_skill_files(project))
    return docs


def _docs_for(project: Path, paths: list[str]) -> list[Doc]:
    """All docs when no target is given, else the union of every target (deduped)."""
    if not paths:
        return _iter_docs(project, None)
    docs: list[Doc] = []
    seen: set[str] = set()
    for raw in paths:
        for doc in _iter_docs(project, Path(raw)):
            key = str(doc.path or doc.get("id"))
            if key not in seen:
                seen.add(key)
                docs.append(doc)
    return docs


def run_scan(args: argparse.Namespace) -> int:
    project = _project(args)
    docs = _docs_for(project, args.paths)
    rows = []
    worst = 0
    order = {"critical": 4, "high": 3, "medium": 2, "low": 1, "clean": 0}
    for doc in docs:
        report = scan_skill(doc, use_skillspector=skillspector.available())
        findings = report.get("findings") or []
        highest = "clean"
        for row in findings:
            sev = str(row.get("severity", "")).lower()
            if order.get(sev, 0) > order.get(highest, 0):
                highest = sev
        worst = max(worst, order.get(highest, 0))
        rows.append(
            {
                "id": doc.get("id"),
                "score": report.get("score"),
                "highest": highest,
                "findings": findings,
                "tool": report.get("tool"),
            }
        )
    if args.json:
        print(json.dumps({"skillspector": skillspector.available(), "items": rows}, indent=2))
    else:
        print(f"SkillSpector: {'yes' if skillspector.available() else 'not on PATH'}")
        for row in rows:
            print(f"{row['id']}: {row['highest']} (score {row['score']}, tool {row['tool']})")
            row_findings = row["findings"]
            if not isinstance(row_findings, list):
                continue
            for finding in row_findings:
                if not isinstance(finding, dict):
                    continue
                evidence = finding.get("evidence")
                joined = ", ".join(evidence) if evidence else ""
                print(
                    f"  - [{finding.get('severity')}] {finding.get('id')} "
                    f"{finding.get('title')} @ {joined}"
                )
    return 1 if worst >= 3 else 0


def run_check(args: argparse.Namespace) -> int:
    project = _project(args)
    docs = _docs_for(project, args.paths)
    rows = []
    aging = 0
    for doc in docs:
        report = check_freshness(doc, project=project, stamp=False)
        if report.get("status") == "aging":
            aging += 1
        rows.append({"id": doc.get("id"), **report})
    if args.json:
        print(json.dumps({"items": rows}, indent=2))
    else:
        for row in rows:
            stale = ", ".join(row.get("claims_stale") or []) or "-"
            print(
                f"{row['id']}: {row['status']} "
                f"(ok={row['claims_ok']} stale={stale} unverifiable={row['claims_unverifiable']})"
            )
    return 0 if aging == 0 else 2


def _approve_one(project: Path, item_id: str, args: argparse.Namespace) -> dict[str, Any]:
    try:
        doc = approve_item(project, item_id, accept_risk=args.accept_risk, accept_note=args.note)
    except FileNotFoundError:
        return {"id": item_id, "ok": False, "error": f"No skill or persona {item_id!r}"}
    except GovernanceBlock as exc:
        return {
            "id": item_id,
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


def run_approve(args: argparse.Namespace) -> int:
    project = _project(args)
    wanted = split_multi(args.item_ids)
    rows = [_approve_one(project, item, args) for item in wanted]
    if len(wanted) == 1:
        row = rows[0]
        if row.get("blocked"):
            if args.json:
                print(
                    json.dumps(
                        {"error": row["error"], "blocked": True, "governance": row["governance"]},
                        indent=2,
                    )
                )
            else:
                print(f"Blocked: {row['error']}", file=sys.stderr)
            return 1
        if not row["ok"]:
            print(row["error"], file=sys.stderr)
            return 1
        payload = {k: row[k] for k in ("id", "status", "governance")}
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(f"Approved {payload['id']} -> {payload['status']}")
        return 0
    failed = sum(1 for row in rows if not row["ok"])
    if args.json:
        print(json.dumps({"items": rows, "count": len(rows), "failed": failed}, indent=2))
    else:
        for row in rows:
            if row["ok"]:
                print(f"Approved {row['id']} -> {row['status']}")
            else:
                print(f"{row['id']}: {row['error']}", file=sys.stderr)
    return 1 if failed else 0


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lore-solo govern",
        description="Governance: scan, freshness check, and approve. Targets accept several values.",
    )
    parser.add_argument("--workspace", default="", help="Project/workspace path")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    sub = parser.add_subparsers(dest="command", required=True)
    common = [common_parent()]

    p_scan = sub.add_parser("scan", parents=common, help="Scan skills/personas for risk")
    p_scan.add_argument("paths", nargs="*", metavar="path", help="Ids/paths (default: everything)")
    p_scan.set_defaults(func=run_scan)

    p_check = sub.add_parser("check", parents=common, help="Check claim freshness")
    p_check.add_argument("paths", nargs="*", metavar="path", help="Ids/paths (default: everything)")
    p_check.set_defaults(func=run_check)

    p_app = sub.add_parser("approve", parents=common, help="Approve one or more items")
    p_app.add_argument("item_ids", nargs="+", metavar="item_id")
    p_app.add_argument("--accept-risk", action="store_true")
    p_app.add_argument("--note", default="")
    p_app.set_defaults(func=run_approve)

    args = parser.parse_args(argv)
    return int(args.func(args))
