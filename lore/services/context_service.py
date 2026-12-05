"""Shared get_context operation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from lore import container_paths
from lore.core.context import get_context as build_context


def get_context(
    start: Path,
    *,
    intent: str = "",
    persona: str = "",
    file_path: str = "",
    convert_paths: bool = True,
) -> dict[str, Any]:
    result = build_context(
        start,
        persona,
        intent,
        container_paths.to_runtime(file_path) if convert_paths else file_path,
    )
    if convert_paths:
        converted: dict[str, Any] = container_paths.convert_result(result)
        return converted
    return result
