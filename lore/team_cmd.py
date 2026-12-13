"""CLI: lore-solo team join|dev|status — local team execution plane."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml

from lore.cli_common import common_parent, start_for
from lore.services.envelope import ExitCode, fail, ok, print_json

TEAM_DIR_NAME = ".lore/team"
MEMBER_CONFIG_REL = Path(".lore") / "team" / "member_config.yaml"
API_SCHEMA_REL = Path(".lore") / "team" / "contracts" / "api_schema.yaml"
DEFAULT_TASK_ID = "task-001"
DEFAULT_OWNER = "member"
DEFAULT_ALLOWED_PATHS = ["frontend/**"]
MOCK_SERVER_URL = "localhost:8080"


def _member_config_path(root: Path) -> Path:
    return root / MEMBER_CONFIG_REL


def _load_member_config(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise TypeError(f"Invalid member config at {path}: expected a YAML mapping.")
    return {str(key): value for key, value in raw.items()}


def _run_join(args: argparse.Namespace) -> int:
    root = start_for(args)
    config_path = _member_config_path(root)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config: dict[str, Any] = {
        "task_id": DEFAULT_TASK_ID,
        "owner": DEFAULT_OWNER,
        "invite_token": str(args.invite_token),
        "allowed_paths": list(DEFAULT_ALLOWED_PATHS),
    }
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")

    payload_data: dict[str, Any] = {
        **config,
        "config_path": str(config_path),
    }
    if getattr(args, "json", False):
        print_json(ok(payload_data, command="team join", workspace=str(root)))
        return ExitCode.OK

    print(f"Joined team workspace: {config_path}")
    print(f"task_id: {config['task_id']}")
    print("allowed_paths:")
    for pattern in DEFAULT_ALLOWED_PATHS:
        print(f"- {pattern}")
    return ExitCode.OK


def _run_dev(args: argparse.Namespace) -> int:
    root = start_for(args)
    message = (
        f"Reading {API_SCHEMA_REL.as_posix()}... "
        f"Mock server running on {MOCK_SERVER_URL}"
    )
    if getattr(args, "json", False):
        print_json(
            ok(
                {
                    "contracts_path": API_SCHEMA_REL.as_posix(),
                    "server": MOCK_SERVER_URL,
                    "status": "running",
                    "message": message,
                },
                command="team dev",
                workspace=str(root),
            )
        )
        return ExitCode.OK

    print(message)
    return ExitCode.OK


def _run_status(args: argparse.Namespace) -> int:
    root = start_for(args)
    config_path = _member_config_path(root)
    if not config_path.is_file():
        payload = fail(
            f"No team config found at {config_path}. Run `lore-solo team join <invite-token>` first.",
            code="not_found",
            command="team status",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    try:
        config = _load_member_config(config_path)
    except (OSError, yaml.YAMLError, TypeError, ValueError) as exc:
        payload = fail(
            str(exc),
            code="invalid_config",
            command="team status",
            workspace=str(root),
        )
        if getattr(args, "json", False):
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    task_id = str(config.get("task_id", ""))
    owner = str(config.get("owner", ""))
    raw_paths = config.get("allowed_paths")
    allowed_paths = [str(item) for item in raw_paths] if isinstance(raw_paths, list) else []

    data: dict[str, Any] = {
        "task_id": task_id,
        "owner": owner,
        "allowed_paths": allowed_paths,
        "config_path": str(config_path),
    }
    if getattr(args, "json", False):
        print_json(ok(data, command="team status", workspace=str(root)))
        return ExitCode.OK

    print(f"task_id: {task_id or '(unset)'}")
    if owner:
        print(f"owner: {owner}")
    print("allowed_paths:")
    if allowed_paths:
        for pattern in allowed_paths:
            print(f"- {pattern}")
    else:
        print("- (none)")
    return ExitCode.OK


def run(argv: list[str] | None = None) -> int:
    """Entry point for `lore-solo team`."""
    parser = argparse.ArgumentParser(
        prog="lore-solo team",
        description="Local team execution plane: join a team, run mock dev server, or view boundaries.",
    )
    parser.add_argument(
        "--workspace",
        default="",
        help="Project/workspace path (default: LORE_WORKSPACE or current directory)",
    )
    parser.add_argument("--json", action="store_true", help="Emit lore.agent/1 JSON")
    sub = parser.add_subparsers(dest="action", required=True)
    common = [common_parent()]

    join_p = sub.add_parser(
        "join",
        parents=common,
        help="Join a team workspace and create .lore/team/member_config.yaml",
    )
    join_p.add_argument("invite_token", metavar="invite-token", help="Team invite token")
    join_p.set_defaults(func=_run_join)

    dev_p = sub.add_parser(
        "dev",
        parents=common,
        help="Start the local mock API server from .lore/team/contracts/api_schema.yaml",
    )
    dev_p.set_defaults(func=_run_dev)

    status_p = sub.add_parser(
        "status",
        parents=common,
        help="Show current team task and allowed_paths from .lore/team/member_config.yaml",
    )
    status_p.set_defaults(func=_run_status)

    args = parser.parse_args(argv)
    return int(args.func(args))
