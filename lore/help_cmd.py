"""Top-level help catalog for lore-solo."""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import TextIO

COMMANDS: list[tuple[str, str]] = [
    ("install", "Install the lore-solo command on this computer"),
    ("update", "Upgrade lore-solo and refresh the cached setup site"),
    ("setup", "Start the local setup dashboard in your browser"),
    ("uninstall", "Remove the lore-solo command (keeps your library)"),
    ("connect", "Write editor standing rules and Agent Skills for CLI use"),
    ("container", "Run Lore inside the demo container"),
    ("context", "Agent: retrieve task context (personas, skills, conventions)"),
    ("decision", "Agent: log or check a decision receipt"),
    ("convention", "Personal rules library: create, attach, capture, approve"),
    ("map", "Build or query the codebase map; install git hooks"),
    ("doctor", "Check that Lore and optional tools are ready"),
    ("govern", "Scan skills, check freshness, and approve drafts"),
    ("skill", "Search, get, install, inbox, adopt, create, and approve skills"),
    ("persona", "List, show, create, update, approve, and delete personas"),
    ("stats", "Show call and token usage telemetry"),
    ("walkthrough", "CLI twin of the setup wizard (first-run walkthrough)"),
    ("team", "Join a team workspace, run mock dev server, or check boundaries"),
    ("help", "Show this help, or help for one command"),
]


def print_catalog(*, stream: TextIO | None = None) -> None:
    out: TextIO = stream if stream is not None else sys.stderr
    print("usage: lore-solo <command> [options]", file=out)
    print(file=out)
    print("Commands:", file=out)
    width = max(len(name) for name, _desc in COMMANDS)
    for name, desc in COMMANDS:
        print(f"  {name.ljust(width)}  {desc}", file=out)
    print(file=out)
    print("Run `lore-solo help <command>` or `lore-solo <command> -h` for details.", file=out)


def _command_help(name: str) -> int:
    runners: dict[str, Callable[[list[str]], object]] = {}

    def load() -> None:
        from lore import (
            context_cmd,
            convention_cmd,
            decision_cmd,
            doctor_cmd,
            govern_cmd,
            install_cmd,
            map_cmd,
            persona_cmd,
            setup_cmd,
            skill_cmd,
            stats_cmd,
            team_cmd,
            uninstall_cmd,
            update_cmd,
            walkthrough_cmd,
        )
        from lore.connect import run_connect
        from lore.container_cmd import run as run_container

        runners["install"] = install_cmd.run
        runners["update"] = update_cmd.run
        runners["setup"] = setup_cmd.run
        runners["uninstall"] = uninstall_cmd.run
        runners["doctor"] = doctor_cmd.run
        runners["govern"] = govern_cmd.run
        runners["skill"] = skill_cmd.run
        runners["persona"] = persona_cmd.run
        runners["stats"] = stats_cmd.run
        runners["container"] = run_container
        runners["context"] = context_cmd.run
        runners["decision"] = decision_cmd.run
        runners["convention"] = convention_cmd.run
        runners["map"] = map_cmd.run
        runners["connect"] = run_connect
        runners["walkthrough"] = walkthrough_cmd.run
        runners["team"] = team_cmd.run

    if name == "help":
        print_catalog()
        return 0
    load()
    runner = runners.get(name)
    if runner is None:
        print_catalog()
        print(f"\nunknown command {name!r}", file=sys.stderr)
        return 2
    try:
        result = runner(["-h"])
    except SystemExit as exc:
        code = exc.code
        return 0 if code in (None, 0) else int(code) if isinstance(code, int) else 1
    return int(result) if isinstance(result, int) else 0


def run(argv: list[str] | None = None) -> int:
    args = list(argv or [])
    if not args or args[0] in {"-h", "--help"}:
        print_catalog()
        return 0
    return _command_help(args[0])
