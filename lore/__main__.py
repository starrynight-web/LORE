"""`lore-solo` command router."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help", "help"}:
        from lore.help_cmd import run as run_help

        return run_help([] if not args or args[0] in {"-h", "--help"} else args[1:])
    command, rest = args[0], args[1:]
    if command == "install":
        from lore.install_cmd import run as run_install

        run_install(rest)
        return 0
    if command == "update":
        from lore.update_cmd import run as run_update

        run_update(rest)
        return 0
    if command == "setup":
        from lore.setup_cmd import run as run_setup

        run_setup(rest)
        return 0
    if command == "uninstall":
        from lore.uninstall_cmd import run as run_uninstall

        run_uninstall(rest)
        return 0
    if command == "connect":
        from lore.connect import run_connect

        result = run_connect(rest)
        for path in result["written"]:
            print(path)
        for skipped in result["skipped"]:
            print(f"skipped {skipped}", file=sys.stderr)
        return 0 if result["written"] else 1
    if command == "container":
        from lore.container_cmd import run as run_container

        return run_container(rest)
    if command == "map":
        from lore.map_cmd import run as run_map

        return run_map(rest)
    if command == "context":
        from lore.context_cmd import run as run_context

        return run_context(rest)
    if command == "decision":
        from lore.decision_cmd import run as run_decision

        return run_decision(rest)
    if command == "convention":
        from lore.convention_cmd import run as run_convention

        return run_convention(rest)
    if command == "doctor":
        from lore.doctor_cmd import run as run_doctor

        return run_doctor(rest)
    if command == "govern":
        from lore.govern_cmd import run as run_govern

        return run_govern(rest)
    if command == "skill":
        from lore.skill_cmd import run as run_skill

        return run_skill(rest)
    if command == "persona":
        from lore.persona_cmd import run as run_persona

        return run_persona(rest)
    if command == "stats":
        from lore.stats_cmd import run as run_stats

        return run_stats(rest)
    if command == "walkthrough":
        from lore.walkthrough_cmd import run as run_walkthrough

        return run_walkthrough(rest)
    if command == "team":
        from lore.team_cmd import run as run_team

        return run_team(rest)
    from lore.help_cmd import print_catalog

    print_catalog()
    print(f"\nunknown command {command!r}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
