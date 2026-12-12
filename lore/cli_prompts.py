"""Minimal interactive prompts for lore-solo (stdlib only)."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import TextIO


def stdin_is_tty(*, stream: TextIO | None = None) -> bool:
    """True when the prompt input stream is an interactive terminal."""
    inn = stream if stream is not None else sys.stdin
    return bool(getattr(inn, "isatty", lambda: False)())


def require_tty(*, stream: TextIO | None = None) -> None:
    """Refuse interactive prompts when stdin is not a TTY."""
    if stdin_is_tty(stream=stream):
        return
    raise SystemExit(
        "lore-solo walkthrough needs an interactive terminal. "
        "Use `lore-solo walkthrough --status --json` or the setup dashboard, "
        "or drive setup with non-interactive verbs plus "
        "`lore-solo walkthrough advance`."
    )


def ask_line(
    prompt: str,
    *,
    default: str = "",
    inn: TextIO | None = None,
    out: TextIO | None = None,
) -> str:
    """Read one line of text. Empty input returns default."""
    require_tty(stream=inn)
    hint = f" [{default}]" if default else ""
    print(f"{prompt}{hint}: ", end="", file=out or sys.stdout, flush=True)
    raw = (inn or sys.stdin).readline()
    if raw == "":
        raise SystemExit("Ended before the walkthrough finished.")
    text = raw.strip()
    return text if text else default


def choose_one(
    prompt: str,
    options: Sequence[tuple[str, str]],
    *,
    inn: TextIO | None = None,
    out: TextIO | None = None,
) -> str:
    """Ask the user to pick one option. Returns the option token."""
    require_tty(stream=inn)
    if not options:
        raise ValueError("choose_one needs at least one option")
    stream = out or sys.stdout
    print(prompt, file=stream)
    for index, (token, label) in enumerate(options, start=1):
        print(f"  {index}) {label}  [{token}]", file=stream)
    tokens = {token: token for token, _label in options}
    for index, (token, _label) in enumerate(options, start=1):
        tokens[str(index)] = token
    while True:
        raw = ask_line("Choice", inn=inn, out=stream).lower()
        if raw in tokens:
            return tokens[raw]
        print("Pick a listed number or token.", file=stream)


def ask_yes_no(
    prompt: str,
    *,
    default: bool = False,
    inn: TextIO | None = None,
    out: TextIO | None = None,
) -> bool:
    """Yes/no prompt. Empty input returns default."""
    suffix = "Y/n" if default else "y/N"
    raw = ask_line(f"{prompt} ({suffix})", inn=inn, out=out).lower()
    if not raw:
        return default
    return raw in {"y", "yes"}
