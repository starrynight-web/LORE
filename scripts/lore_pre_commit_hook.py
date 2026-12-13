#!/usr/bin/env python3
"""Git pre-commit hook enforcing `.lore/team/member_config.yaml` boundaries."""

from __future__ import annotations

import fnmatch
import posixpath
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any

MEMBER_CONFIG_REL = Path(".lore") / "team" / "member_config.yaml"
RED = "\033[91m"
RESET = "\033[0m"


def _load_allowed_paths_fallback(raw_text: str) -> list[str]:
    """Minimal YAML fallback parser for `allowed_paths` if PyYAML is unavailable."""
    paths: list[str] = []
    in_allowed = False
    for raw_line in raw_text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("allowed_paths:"):
            in_allowed = True
            inline = stripped.split(":", 1)[1].strip()
            if inline.startswith("[") and inline.endswith("]"):
                inner = inline[1:-1].strip()
                if inner:
                    for part in inner.split(","):
                        cleaned = part.strip().strip("\"'")
                        if cleaned:
                            paths.append(cleaned)
                in_allowed = False
            continue
        if in_allowed:
            if stripped.startswith("-"):
                item = stripped[1:].strip().strip("\"'")
                if item:
                    paths.append(item)
            elif not raw_line.startswith((" ", "\t")):
                in_allowed = False
    return paths


def _read_allowed_paths(config_path: Path) -> list[str]:
    raw_text = config_path.read_text(encoding="utf-8")
    try:
        import yaml

        loaded: Any = yaml.safe_load(raw_text)
        if isinstance(loaded, dict):
            raw_paths = loaded.get("allowed_paths")
            if isinstance(raw_paths, list):
                return [str(item) for item in raw_paths]
            return []
    except ImportError:
        return _load_allowed_paths_fallback(raw_text)
    except Exception:  # noqa: BLE001
        return []
    return []


def _normalize_repo_path(file_path: str) -> str | None:
    raw = file_path.strip().replace("\\", "/")
    if not raw:
        return None
    posix = posixpath.normpath(raw)
    if posix in ("", ".", "..") or posix.startswith(("../", "/")):
        return None
    return posix


def _normalize_pattern(pattern: str) -> str:
    cleaned = pattern.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _match_recursive_parts(path_parts: tuple[str, ...], pattern_parts: tuple[str, ...]) -> bool:
    if not pattern_parts:
        return not path_parts
    head = pattern_parts[0]
    if head == "**":
        if len(pattern_parts) == 1:
            return len(path_parts) >= 1
        if _match_recursive_parts(path_parts, pattern_parts[1:]):
            return True
        return bool(path_parts) and _match_recursive_parts(path_parts[1:], pattern_parts)
    if not path_parts:
        return False
    return fnmatch.fnmatchcase(path_parts[0], head) and _match_recursive_parts(
        path_parts[1:], pattern_parts[1:]
    )


def _matches_glob(norm_path: str, pattern: str) -> bool:
    """Match staged repo-relative path against an allowed glob (aligned with team_mcp/enforcer.py)."""
    norm_pattern = _normalize_pattern(pattern)
    if not norm_pattern:
        return False

    path_parts = PurePosixPath(norm_path).parts
    pattern_parts = PurePosixPath(norm_pattern).parts

    if "**" in pattern_parts:
        return _match_recursive_parts(path_parts, pattern_parts) or fnmatch.fnmatchcase(
            norm_path, norm_pattern
        )

    if len(path_parts) != len(pattern_parts):
        return False
    return all(
        fnmatch.fnmatchcase(path_seg, pat_seg)
        for path_seg, pat_seg in zip(path_parts, pattern_parts, strict=True)
    )


def _staged_files(repo_root: Path) -> list[str]:
    proc = subprocess.run(
        ["git", "diff", "--cached", "--name-only"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def check_staged_files(repo_root: Path | None = None) -> int:
    """Return 0 if all staged files are within allowed_paths (or solo mode), else 1."""
    root = repo_root if repo_root is not None else Path.cwd()
    config_path = root / MEMBER_CONFIG_REL
    if not config_path.is_file():
        return 0

    staged = _staged_files(root)
    if not staged:
        return 0

    allowed_paths = _read_allowed_paths(config_path)
    violations: list[str] = []
    for file_path in staged:
        normalized = _normalize_repo_path(file_path)
        if normalized is None or not any(
            _matches_glob(normalized, pattern) for pattern in allowed_paths
        ):
            violations.append(file_path)

    if violations:
        allowed_display = ", ".join(allowed_paths) if allowed_paths else "(none)"
        print(
            f"{RED}LORE Boundary Violation: commit blocked because staged file(s) "
            f"are outside allowed_paths [{allowed_display}]:{RESET}",
            file=sys.stderr,
        )
        for path in violations:
            print(f"{RED}  - {path}{RESET}", file=sys.stderr)
        print(
            f"{RED}Request an amendment via `lore_request_amendment` or unstage these files.{RESET}",
            file=sys.stderr,
        )
        return 1

    return 0


def main() -> int:
    return check_staged_files(Path.cwd())


if __name__ == "__main__":
    raise SystemExit(main())
