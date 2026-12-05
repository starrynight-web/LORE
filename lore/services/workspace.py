"""Resolve knowledge store and map roots for agents and CLIs."""

from __future__ import annotations

from pathlib import Path

from lore.core.paths import LoreNotFound, find_project, library_root, map_root, workspace_root


def resolve_start(workspace: str | Path | None = None) -> Path:
    if workspace is None or workspace == "":
        return workspace_root()
    return Path(workspace).expanduser().resolve()


def resolve_project(start: Path | None = None, *, ensure: bool = False) -> Path:
    origin = start if start is not None else workspace_root()
    try:
        return find_project(origin)
    except LoreNotFound:
        if not ensure:
            raise
        lib = library_root()
        (lib / ".lore").mkdir(parents=True, exist_ok=True)
        return lib


def resolve_maps(start: Path | None = None) -> Path:
    origin = start if start is not None else workspace_root()
    return map_root(origin)
