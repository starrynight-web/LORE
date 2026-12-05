"""CLI: lore-solo stats [--json] | stats export --period daily|weekly --format json|csv."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from lore.cli_common import common_parent, project_for
from lore.core.usage import DEFAULT_DAYS, MAX_DAYS, PERIODS, telemetry_csv, telemetry_report
from lore.core.usage import summary as usage_summary


def _cmd_summary(args: argparse.Namespace) -> int:
    data = usage_summary(project_for(args))
    if args.json:
        print(json.dumps(data, indent=2))
        return 0

    tokens = data["tokens"]
    print(f"Calls: {data['calls']} (tracked: {tokens['tracked_calls']})")
    print(
        f"Tokens: total={tokens['total']} avg={tokens['avg']} "
        f"max={tokens['max']} budget={tokens['budget']}"
    )
    if data["agents"]:
        top_agents = ", ".join(f"{r['name']} ({r['count']})" for r in data["agents"][:5])
        print(f"Agents: {top_agents}")
    if data["personas"]:
        top_personas = ", ".join(f"{r['name']} ({r['count']})" for r in data["personas"][:5])
        print(f"Personas: {top_personas}")
    if data["skills"]:
        top_skills = ", ".join(f"{r['name']} ({r['count']})" for r in data["skills"][:5])
        print(f"Skills: {top_skills}")
    return 0


def _resolve_output(target: str, period: str, to_day: str, fmt: str) -> Path:
    path = Path(target).expanduser()
    if path.is_dir() or target.endswith(("/", "\\")):
        path.mkdir(parents=True, exist_ok=True)
        return path / f"lore-telemetry-{period}-{to_day}.{fmt}"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _cmd_export(args: argparse.Namespace) -> int:
    # `--json` is accepted as shorthand for `--format json`.
    fmt = "json" if args.json and args.format is None else (args.format or "json")
    try:
        report = telemetry_report(project_for(args), args.period, days=args.days)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    text = telemetry_csv(report) if fmt == "csv" else json.dumps(report, indent=2) + "\n"
    if not args.output or args.output == "-":
        sys.stdout.write(text)
        return 0
    path = _resolve_output(args.output, args.period, report["to"], fmt)
    path.write_text(text, encoding="utf-8")
    print(f"Wrote {len(report['rows'])} {args.period} rows ({fmt}) -> {path}", file=sys.stderr)
    return 0


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lore-solo stats",
        description="Show call and token telemetry, or export daily/weekly rollups.",
    )
    parser.add_argument("--workspace", default="", help="Project/workspace path")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    sub = parser.add_subparsers(dest="action")
    common = [common_parent()]

    p_export = sub.add_parser(
        "export",
        parents=common,
        help="Export daily or weekly telemetry as JSON or CSV",
        description=(
            "Roll Lore tool calls up into UTC days or ISO weeks (Monday start). "
            "Writes to stdout unless --output is given."
        ),
    )
    p_export.add_argument("--period", choices=PERIODS, default="daily")
    p_export.add_argument("--format", choices=("json", "csv"), default=None)
    p_export.add_argument(
        "--days",
        type=int,
        default=None,
        help=(
            f"Look-back window in days, 1-{MAX_DAYS} "
            f"(default: {DEFAULT_DAYS['daily']} daily, {DEFAULT_DAYS['weekly']} weekly)"
        ),
    )
    p_export.add_argument(
        "--output", "-o", default="", help="File or directory to write (default: stdout)"
    )
    p_export.set_defaults(func=_cmd_export)

    parser.set_defaults(func=_cmd_summary)
    args = parser.parse_args(argv)
    return int(args.func(args))
