"""Shared codebase map operations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lore import container_paths
from lore.core.graph import explain as explain_graph
from lore.core.graph import locate as locate_files
from lore.core.graph import map_data, map_status
from lore.core.graph import path_between as path_graph
from lore.setup.graph_job import start_build, wait_for_build


def status(maps: Path) -> dict[str, Any]:
    payload = map_status(maps)
    payload.update(map_data(maps))
    return payload


def locate(
    maps: Path,
    intent: str,
    file_path: str = "",
    *,
    convert_paths: bool = True,
) -> dict[str, Any]:
    result = locate_files(
        maps,
        intent,
        container_paths.to_runtime(file_path) if convert_paths else file_path,
    )
    result["advisory"] = True
    result["stale"] = map_data(maps).get("stale", True)
    if convert_paths:
        converted: dict[str, Any] = container_paths.convert_result(result)
        return converted
    return result


def explain(maps: Path, target: str) -> dict[str, Any]:
    return explain_graph(maps, target)


def path(maps: Path, source: str, target: str) -> dict[str, Any]:
    return path_graph(maps, source, target)


def refresh(maps: Path, *, force: bool = True, wait: bool = True) -> dict[str, Any]:
    status_payload = start_build(maps, force=force)
    if wait:
        status_payload = wait_for_build(maps, status_payload)
    return status_payload
