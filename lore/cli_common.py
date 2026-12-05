"""Shared argparse helpers for the lore-solo CLI.

Three small things every command needs:

* ``common_parent`` adds ``--workspace`` / ``--json`` to a subparser without
  clobbering a value given before the subcommand, so both
  ``lore-solo map --json status`` and ``lore-solo map status --json`` work.
* ``split_multi`` flattens repeated flags, ``nargs="+"`` lists, and
  comma-separated values into one ordered, de-duplicated list.
* ``project_for`` resolves the knowledge store the same way for every command
  (``--workspace`` > ``LORE_WORKSPACE`` > current directory).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from lore.core.paths import LoreNotFound
from lore.services.multi import split_multi
from lore.services.workspace import resolve_project, resolve_start

__all__ = [
    "NO_PROJECT_MESSAGE",
    "add_multi_option",
    "common_parent",
    "project_for",
    "split_multi",
    "start_for",
]

NO_PROJECT_MESSAGE = "No .lore folder found. Run lore-solo setup first."


def common_parent(*, workspace: bool = True, json_flag: bool = True) -> argparse.ArgumentParser:
    """Parent parser for subcommands. Defaults are suppressed so the top-level wins."""
    parent = argparse.ArgumentParser(add_help=False)
    if workspace:
        parent.add_argument(
            "--workspace",
            default=argparse.SUPPRESS,
            help="Project/workspace path (default: LORE_WORKSPACE or current directory)",
        )
    if json_flag:
        parent.add_argument(
            "--json",
            action="store_true",
            default=argparse.SUPPRESS,
            help="Emit JSON",
        )
    return parent


def add_multi_option(
    parser: argparse.ArgumentParser,
    *flags: str,
    dest: str | None = None,
    help: str = "",
) -> None:
    """Option accepting repeats, several values, or commas: ``--tag a b`` / ``--tag a,b``."""
    kwargs: dict[str, object] = {
        "action": "extend",
        "nargs": "+",
        "default": [],
        "help": help,
    }
    if dest is not None:
        kwargs["dest"] = dest
    parser.add_argument(*flags, **kwargs)  # type: ignore[arg-type]


def start_for(args: argparse.Namespace) -> Path:
    """Directory to resolve the project from."""
    return resolve_start(getattr(args, "workspace", "") or None)


def project_for(args: argparse.Namespace, *, ensure: bool = False) -> Path:
    """Knowledge store for this invocation. Exits with a plain message when missing."""
    try:
        return resolve_project(start_for(args), ensure=ensure)
    except LoreNotFound as exc:
        raise SystemExit(NO_PROJECT_MESSAGE) from exc
