"""CLI: lore-solo convention list|search|get|create|capture|attach|detach|approve."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from lore.cli_common import add_multi_option, common_parent
from lore.core.paths import LoreNotFound
from lore.services import convention_service
from lore.services.envelope import ExitCode, fail, ok, print_json
from lore.services.multi import run_batch, split_multi
from lore.services.workspace import resolve_project, resolve_start


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lore-solo convention",
        description=(
            "Reusable conventions. get/attach/detach/approve accept several names at once; "
            "--tag/--technology/--use-case/--applies-to accept repeats, several values, or commas."
        ),
    )
    parser.add_argument("--workspace", default="", help="Project/workspace path")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    sub = parser.add_subparsers(dest="action", required=True)
    common = [common_parent()]

    sub.add_parser("list", parents=common, help="List conventions")

    search_p = sub.add_parser("search", parents=common, help="Search conventions")
    search_p.add_argument("query", nargs="?", default="")
    add_multi_option(search_p, "--technology", help="Match any of these technologies")
    add_multi_option(search_p, "--use-case", dest="use_case", help="Match any of these use cases")

    get_p = sub.add_parser("get", parents=common, help="Read one or more conventions")
    get_p.add_argument("names", nargs="+", metavar="name")

    create_p = sub.add_parser("create", parents=common, help="Create a convention")
    create_p.add_argument("--slug", required=True)
    create_p.add_argument("--title", default="")
    create_p.add_argument("--summary", default="")
    create_p.add_argument("--body", default="")
    add_multi_option(create_p, "--tag", dest="tag", help="Tags")
    add_multi_option(create_p, "--use-case", dest="use_cases", help="Use cases")
    add_multi_option(create_p, "--technology", dest="technologies", help="Technologies")
    add_multi_option(create_p, "--applies-to", dest="applies_to", help="Globs/paths it applies to")

    capture_p = sub.add_parser("capture", parents=common, help="Capture a draft convention")
    capture_p.add_argument("--slug", required=True)
    capture_p.add_argument("--title", required=True)
    capture_p.add_argument("--summary", required=True)
    capture_p.add_argument("--body", required=True)
    add_multi_option(capture_p, "--technology", dest="technologies", help="Technologies")
    add_multi_option(capture_p, "--use-case", dest="use_cases", help="Use cases")
    add_multi_option(capture_p, "--tag", dest="tag", help="Tags")

    attach_p = sub.add_parser("attach", parents=common, help="Attach conventions to this project")
    attach_p.add_argument("names", nargs="+", metavar="name")
    attach_p.add_argument(
        "--override", default="", help="Local override text (only with a single convention)"
    )

    detach_p = sub.add_parser("detach", parents=common, help="Detach conventions from this project")
    detach_p.add_argument("names", nargs="+", metavar="name")

    approve_p = sub.add_parser("approve", parents=common, help="Approve one or more conventions")
    approve_p.add_argument("names", nargs="+", metavar="name")

    args = parser.parse_args(argv)
    start = resolve_start(args.workspace or None)

    try:
        if args.action in {"attach", "detach", "capture"}:
            project = resolve_project(start, ensure=True)
        else:
            project = None
            if args.action not in {"list", "search", "get", "create", "approve"}:
                project = resolve_project(start)
    except LoreNotFound as exc:
        payload = fail(str(exc), code="no_project", command="convention", workspace=str(start))
        if args.json:
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    try:
        data = _dispatch(args, start, project)
    except FileNotFoundError as exc:
        payload = fail(str(exc), code="not_found", command="convention", workspace=str(start))
        if args.json:
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE
    except ValueError as exc:
        payload = fail(str(exc), code="invalid", command="convention", workspace=str(start))
        if args.json:
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    failed = int(data.get("failed") or 0) if "items" in data else 0
    if args.json:
        if failed:
            payload = fail(
                f"{failed} of {data['count']} failed",
                code="partial_failure",
                data=data,
                command=f"convention.{args.action}",
                workspace=str(start),
            )
        else:
            payload = ok(data, command=f"convention.{args.action}", workspace=str(start))
        print_json(payload)
    else:
        _print_human(args.action, data)
    return ExitCode.FAILURE if failed else ExitCode.OK


def _dispatch(args: argparse.Namespace, start: Path, project: Path | None) -> dict[str, Any]:
    action = args.action
    if action == "list":
        return convention_service.list_all()
    if action == "search":
        return convention_service.search(
            args.query,
            technology=split_multi(args.technology),
            use_case=split_multi(args.use_case),
        )
    if action == "create":
        return convention_service.create(
            slug=args.slug,
            title=args.title or args.slug,
            summary=args.summary,
            body=args.body,
            tags=split_multi(args.tag),
            use_cases=split_multi(args.use_cases),
            technologies=split_multi(args.technologies),
            applies_to=split_multi(args.applies_to),
        )
    if action == "capture":
        assert project is not None
        return convention_service.capture(
            slug=args.slug,
            title=args.title,
            summary=args.summary,
            body=args.body,
            source_project=project,
            technologies=split_multi(args.technologies),
            use_cases=split_multi(args.use_cases),
            tags=split_multi(args.tag),
        )

    names = split_multi(args.names)
    fn: Callable[[str], dict[str, Any]]
    if action == "get":
        fn = convention_service.get
    elif action == "approve":
        fn = convention_service.approve
    elif action in {"attach", "detach"}:
        assert project is not None
        target = project
        if action == "attach":
            if args.override and len(names) != 1:
                raise ValueError("--override needs exactly one convention")

            def fn(name: str) -> dict[str, Any]:
                return convention_service.attach(target, name, override=args.override)

        else:

            def fn(name: str) -> dict[str, Any]:
                return convention_service.detach(target, name)

    else:
        raise ValueError(action)
    if len(names) == 1:
        return fn(names[0])  # single target keeps the original output shape
    return run_batch(names, fn)


def _print_human(action: str, data: dict[str, Any]) -> None:
    if "items" in data:
        for item in data["items"]:
            if not item["ok"]:
                print(f"{item['name']}: {item['error']}", file=sys.stderr)
            elif action == "get":
                result = item["result"]
                print(f"{result.get('id')} [{result.get('status')}]")
                print(result.get("summary") or "")
            else:
                result = item["result"]
                print(f"{action} {result.get('id') or item['name']}: ok")
        return
    if action in {"list", "search"}:
        for row in data.get("conventions") or []:
            print(f"{row['id']} [{row.get('status')}] — {row.get('summary') or row.get('title')}")
        return
    if action == "get":
        print(f"{data.get('id')} [{data.get('status')}]")
        print(data.get("summary") or "")
        print(data.get("body") or "")
        return
    print(data.get("id") or data.get("status") or "ok")
