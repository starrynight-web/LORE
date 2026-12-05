"""CLI: lore-solo context — agent-facing task context."""

from __future__ import annotations

import argparse
import sys

from lore.core.paths import LoreNotFound
from lore.services import context_service
from lore.services.envelope import ExitCode, fail, ok, print_json
from lore.services.workspace import resolve_project, resolve_start


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lore-solo context",
        description="Retrieve matching personas, skill summaries, and suggested files.",
    )
    parser.add_argument("intent", nargs="?", default="", help="Task sentence")
    parser.add_argument("--persona", default="", help="Optional persona id or name")
    parser.add_argument("--file", default="", dest="file_path", help="Optional focus file")
    parser.add_argument("--workspace", default="", help="Project/workspace path")
    parser.add_argument("--json", action="store_true", help="Emit lore.agent/1 JSON")
    args = parser.parse_args(argv)

    start = resolve_start(args.workspace or None)
    try:
        resolve_project(start)
    except LoreNotFound as exc:
        payload = fail(
            str(exc),
            code="no_project",
            command="context",
            workspace=str(start),
        )
        if args.json:
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    result = context_service.get_context(
        start,
        intent=args.intent,
        persona=args.persona,
        file_path=args.file_path,
    )
    if args.json:
        print_json(ok(result, command="context", workspace=str(start)))
        return ExitCode.OK
    print(result.get("summary") or result.get("verdict") or "ok")
    decision = result.get("decision_id")
    if decision:
        print(f"decision_id: {decision}")
    for item in result.get("items") or []:
        if isinstance(item, dict):
            print(f"- {item.get('id')}: {item.get('summary') or item.get('title')}")
    files = (result.get("data") or {}).get("files") if isinstance(result.get("data"), dict) else None
    if not files:
        files = result.get("files")
    if isinstance(files, list):
        for row in files:
            if isinstance(row, dict):
                print(f"file: {row.get('path')} ({row.get('relation')})")
            else:
                print(f"file: {row}")
    return ExitCode.OK
