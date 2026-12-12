"""CLI: lore-solo map status|locate|explain|path|refresh|register|install-hook|uninstall-hook."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from lore.cli_common import common_parent
from lore.core.codebases import add_codebase
from lore.services import map_service
from lore.services.envelope import ExitCode, fail, ok, print_json
from lore.services.multi import run_batch, split_multi
from lore.services.workspace import resolve_maps, resolve_project, resolve_start

_HOOK_MARKER = "# lore-solo-map"
_HOOK_EVENTS = ("post-commit", "post-merge", "post-checkout")
_HOOK_SNIPPET = (
    f"{_HOOK_MARKER}\n"
    "command -v lore-solo >/dev/null 2>&1 || exit 0\n"
    "lore-solo map refresh --no-wait >/dev/null 2>&1 || true\n"
    f"{_HOOK_MARKER}\n"
)


_KNOWN = frozenset(
    {
        "status",
        "locate",
        "explain",
        "path",
        "refresh",
        "register",
        "install-hook",
        "uninstall-hook",
    }
)


def _first_positional(raw: list[str]) -> str | None:
    """First non-option token, skipping the value of ``--workspace``."""
    skip = False
    for token in raw:
        if skip:
            skip = False
            continue
        if token == "--workspace":
            skip = True
        elif not token.startswith("-"):
            return token
    return None


def run(argv: list[str] | None = None) -> int:
    raw = list(argv or [])
    wants_help = "-h" in raw or "--help" in raw
    first = _first_positional(raw)
    # Legacy: `lore-solo map` or `lore-solo map /path` with no subcommand → refresh.
    if not wants_help and (first is None or first not in _KNOWN):
        return _refresh_legacy(raw)

    parser = argparse.ArgumentParser(
        prog="lore-solo map",
        description=(
            "Codebase map. With no subcommand (or just a path) it refreshes the map. "
            "`map explain` accepts several targets at once."
        ),
    )
    parser.add_argument("--workspace", default="", help="Project/workspace path")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    sub = parser.add_subparsers(dest="action", required=True)
    common = [common_parent()]

    sub.add_parser("status", parents=common, help="Show map readiness and freshness")
    locate_p = sub.add_parser("locate", parents=common, help="Suggest files for a task")
    locate_p.add_argument("intent", nargs="?", default="")
    locate_p.add_argument("--file", default="", dest="file_path")
    explain_p = sub.add_parser(
        "explain", parents=common, help="Explain one or more files or symbols"
    )
    explain_p.add_argument("targets", nargs="+", metavar="target")
    path_p = sub.add_parser("path", parents=common, help="Path between two endpoints")
    path_p.add_argument("source")
    path_p.add_argument("target")
    refresh_p = sub.add_parser("refresh", parents=common, help="Rebuild the codebase map")
    refresh_p.add_argument("--no-wait", action="store_true")
    register_p = sub.add_parser(
        "register",
        parents=common,
        help="Register a folder in the codebase list (agent walkthrough map step)",
    )
    register_p.add_argument(
        "path",
        nargs="?",
        default="",
        help="Project folder to register (default: --workspace / cwd)",
    )
    register_p.add_argument(
        "--name",
        default="",
        help="Display name (default: folder name)",
    )
    register_p.add_argument(
        "--refresh",
        action="store_true",
        help="Also rebuild the map for that folder after registering",
    )
    register_p.add_argument(
        "--no-wait",
        action="store_true",
        help="With --refresh, return before the map build finishes",
    )
    sub.add_parser("install-hook", parents=common, help="Install git hooks that refresh the map")
    sub.add_parser("uninstall-hook", parents=common, help="Remove lore-solo map git hooks")

    args = parser.parse_args(raw)
    start = resolve_start(args.workspace or None)
    maps = resolve_maps(start)

    try:
        if args.action == "status":
            data = map_service.status(maps)
        elif args.action == "locate":
            data = map_service.locate(maps, args.intent, args.file_path)
        elif args.action == "explain":
            targets = split_multi(args.targets)

            def _explain(target: str) -> dict[str, Any]:
                return map_service.explain(maps, target)

            # One target keeps the original output shape; several return a batch.
            data = (
                _explain(targets[0])
                if len(targets) == 1
                else run_batch(targets, _explain, catch=(Exception,))
            )
        elif args.action == "path":
            data = map_service.path(maps, args.source, args.target)
        elif args.action == "refresh":
            data = map_service.refresh(maps, force=True, wait=not args.no_wait)
        elif args.action == "register":
            data = _register_codebase(args, start=start)
        elif args.action == "install-hook":
            data = _install_hooks(maps)
        else:
            data = _uninstall_hooks(maps)
    except Exception as exc:  # noqa: BLE001
        payload = fail(
            str(exc), code="error", command=f"map.{args.action}", workspace=str(start)
        )
        if args.json:
            print_json(payload)
        else:
            print(payload["error"]["message"], file=sys.stderr)
        return ExitCode.FAILURE

    if args.json:
        print_json(ok(data, command=f"map.{args.action}", workspace=str(start)))
        if args.action == "refresh" and str(data.get("state")) not in {"ready", "running"}:
            return ExitCode.FAILURE
        return ExitCode.OK

    return _print_human(args.action, data)


def _register_codebase(args: argparse.Namespace, *, start: Path) -> dict[str, Any]:
    """Record a folder in ``codebases.json`` (knowledge store), optionally refresh."""
    folder = Path(args.path).expanduser().resolve() if args.path else start
    if not folder.is_dir():
        raise ValueError(f"Not a folder: {folder}")
    store = resolve_project(start, ensure=True)
    name = (args.name or "").strip() or folder.name
    row = add_codebase(store, name, folder)
    payload: dict[str, Any] = {"codebase": row, "library": str(store)}
    if args.refresh:
        status = map_service.refresh(folder, force=True, wait=not args.no_wait)
        payload["map"] = status
    return payload


def _refresh_legacy(raw: list[str]) -> int:
    workspace = ""
    as_json = False
    path_arg: str | None = None
    i = 0
    while i < len(raw):
        tok = raw[i]
        if tok == "--json":
            as_json = True
        elif tok == "--workspace":
            i += 1
            workspace = raw[i] if i < len(raw) else ""
        elif tok.startswith("--workspace="):
            workspace = tok.split("=", 1)[1]
        elif tok == "--no-wait":
            pass
        elif not tok.startswith("-") and path_arg is None:
            path_arg = tok
        i += 1
    start = resolve_start(workspace or path_arg or None)
    maps = resolve_maps(start)
    data = map_service.refresh(maps, force=True, wait="--no-wait" not in raw)
    state = str(data.get("state", "running"))
    if as_json:
        print_json(ok(data, command="map.refresh", workspace=str(start)))
    else:
        detail = str(data.get("detail") or data.get("reason") or "")
        print(f"{state}: {detail}" if detail else state)
        error = str(data.get("error") or "")
        if error:
            print(error, file=sys.stderr)
    return ExitCode.OK if state == "ready" else ExitCode.FAILURE


def _print_human(action: str, data: dict[str, Any]) -> int:
    if action == "status":
        print(
            f"{data.get('state')} (stale={data.get('stale')}, "
            f"advisory={data.get('advisory', True)})"
        )
        return ExitCode.OK
    if action == "locate":
        for row in data.get("files") or []:
            print(f"{row.get('path')} [{row.get('relation')}]")
        for note in data.get("notes") or []:
            print(f"note: {note}", file=sys.stderr)
        return ExitCode.OK
    if action == "explain" and "items" in data:
        for item in data["items"]:
            print(f"== {item['name']}")
            if not item["ok"]:
                print(f"error: {item['error']}", file=sys.stderr)
                continue
            result = item["result"]
            for node in result.get("nodes") or []:
                print(f"node: {node.get('label')} ({node.get('path')})")
            for neighbor in result.get("neighbors") or []:
                print(f"neighbor: {neighbor.get('label')} via {neighbor.get('relation')}")
        return ExitCode.FAILURE if data.get("failed") else ExitCode.OK
    if action == "explain":
        for node in data.get("nodes") or []:
            print(f"node: {node.get('label')} ({node.get('path')})")
        for neighbor in data.get("neighbors") or []:
            print(f"neighbor: {neighbor.get('label')} via {neighbor.get('relation')}")
        return ExitCode.OK
    if action == "path":
        for step in data.get("path") or []:
            rel = step.get("relation")
            suffix = f" -[{rel}]->" if rel else ""
            print(f"{step.get('path') or step.get('label')}{suffix}")
        return ExitCode.OK
    if action == "refresh":
        state = str(data.get("state", "running"))
        print(state)
        return ExitCode.OK if state in {"ready", "running"} else ExitCode.FAILURE
    if action == "register":
        row = data.get("codebase") or {}
        print(f"Registered {row.get('id')} → {row.get('path')}")
        status = data.get("map")
        if isinstance(status, dict):
            state = str(status.get("state") or status.get("status") or "done")
            print(f"Map refresh: {state}")
            if state not in {"ready", "running", "done", "unavailable"}:
                return ExitCode.FAILURE
        return ExitCode.OK
    print(data.get("detail") or data.get("status") or "ok")
    return ExitCode.OK


def _git_dir(maps: Path) -> Path | None:
    current = maps.resolve()
    for candidate in (current, *current.parents):
        git = candidate / ".git"
        if git.is_dir():
            return git
        if candidate.parent == candidate:
            break
    return None


def _write_hook_script(path: Path, text: str) -> None:
    """Write a git hook with LF newlines so Git for Windows can spawn ``sh``."""
    # newline="\n" avoids CRLF shebangs that break hooks on Windows.
    path.write_text(text, encoding="utf-8", newline="\n")
    try:
        path.chmod(path.stat().st_mode | 0o111)
    except OSError:
        # Execute bits are ignored on NTFS; Git for Windows still runs #!/bin/sh hooks.
        pass


def _install_hooks(maps: Path) -> dict[str, object]:
    git_dir = _git_dir(maps)
    if git_dir is None:
        raise FileNotFoundError(f"No git repository above {maps}")
    hooks = git_dir / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for event in _HOOK_EVENTS:
        path = hooks / event
        existing = path.read_text(encoding="utf-8") if path.is_file() else ""
        if _HOOK_MARKER in existing:
            written.append(str(path))
            continue
        # Normalize prior CRLF so appended snippets stay LF-only.
        existing = existing.replace("\r\n", "\n").replace("\r", "\n")
        if not existing.strip():
            _write_hook_script(path, "#!/bin/sh\n" + _HOOK_SNIPPET)
        else:
            if not existing.endswith("\n"):
                existing += "\n"
            _write_hook_script(path, existing + "\n" + _HOOK_SNIPPET)
        written.append(str(path))
    return {"status": "installed", "hooks": written, "detail": f"Installed {_HOOK_EVENTS}"}


def _uninstall_hooks(maps: Path) -> dict[str, object]:
    git_dir = _git_dir(maps)
    if git_dir is None:
        raise FileNotFoundError(f"No git repository above {maps}")
    removed: list[str] = []
    for event in _HOOK_EVENTS:
        path = git_dir / "hooks" / event
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if _HOOK_MARKER not in text:
            continue
        lines = text.splitlines(keepends=True)
        cleaned: list[str] = []
        skipping = False
        for line in lines:
            if _HOOK_MARKER in line:
                skipping = not skipping
                continue
            if skipping:
                continue
            cleaned.append(line)
        new_text = "".join(cleaned).replace("\r\n", "\n").replace("\r", "\n").strip()
        if not new_text or new_text == "#!/bin/sh":
            path.unlink()
        else:
            _write_hook_script(path, new_text + "\n")
        removed.append(str(path))
    return {
        "status": "uninstalled",
        "hooks": removed,
        "detail": f"Removed markers from {len(removed)} hook(s)",
    }
