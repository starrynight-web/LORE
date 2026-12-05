"""CLI: lore-solo decision log|check — decision lifecycle for agents."""

from __future__ import annotations

import argparse
import sys

from lore.cli_common import add_multi_option, common_parent
from lore.core.paths import LoreNotFound
from lore.services import decision_service
from lore.services.envelope import ExitCode, fail, ok, print_json
from lore.services.multi import split_multi
from lore.services.workspace import resolve_project, resolve_start


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lore-solo decision",
        description=(
            "Decision lifecycle. --rule-id accepts repeats, several values, or commas "
            "(`--rule-id a b` / `--rule-id a,b`); put it after the decision id."
        ),
    )
    parser.add_argument("--workspace", default="", help="Project/workspace path")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    sub = parser.add_subparsers(dest="action", required=True)
    common = [common_parent()]

    log_p = sub.add_parser("log", parents=common, help="Append outcome and citation receipt")
    log_p.add_argument("decision_id")
    log_p.add_argument("outcome")
    add_multi_option(log_p, "--rule-id", dest="rule_ids", help="Rule/skill ids that were applied")
    log_p.add_argument("--note", default="")
    log_p.add_argument("--idempotency-key", default="")

    check_p = sub.add_parser(
        "check", parents=common, help="Verify cited skill ids against a decision"
    )
    check_p.add_argument("decision_id")
    add_multi_option(check_p, "--rule-id", dest="rule_ids", help="Rule/skill ids to verify")

    args = parser.parse_args(argv)
    start = resolve_start(args.workspace or None)
    try:
        project = resolve_project(start)
    except LoreNotFound as exc:
        payload = fail(str(exc), code="no_project", command="decision", workspace=str(start))
        if args.json:
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    try:
        if args.action == "log":
            data = decision_service.log_decision(
                project,
                args.decision_id,
                args.outcome,
                rule_ids=split_multi(args.rule_ids) or None,
                note=args.note,
                idempotency_key=args.idempotency_key,
            )
        else:
            data = decision_service.check_applied(
                project, args.decision_id, split_multi(args.rule_ids) or None
            )
    except FileNotFoundError:
        payload = fail(
            f"No decision {args.decision_id!r}",
            code="not_found",
            command="decision",
            workspace=str(start),
        )
        if args.json:
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE
    except Exception as exc:  # noqa: BLE001 — surface as agent JSON
        payload = fail(str(exc), code="error", command="decision", workspace=str(start))
        if args.json:
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    if args.json:
        print_json(ok(data, command="decision", workspace=str(start)))
    else:
        print(data.get("status") or data.get("decision_id") or "ok")
    return ExitCode.OK
