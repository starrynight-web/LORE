"""Normalize multi-value inputs shared by the CLI and web layers."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any


def split_multi(values: Iterable[str] | str | None) -> list[str]:
    """Flatten ``["a,b", "c"]`` into ``["a", "b", "c"]`` (order kept, no duplicates)."""
    if values is None:
        return []
    items = [values] if isinstance(values, str) else list(values)
    seen: set[str] = set()
    out: list[str] = []
    for raw in items:
        for part in str(raw).split(","):
            value = part.strip()
            if value and value not in seen:
                seen.add(value)
                out.append(value)
    return out


def run_batch(
    names: Sequence[str],
    fn: Callable[[str], Any],
    *,
    catch: tuple[type[Exception], ...] = (FileNotFoundError, ValueError),
) -> dict[str, Any]:
    """Run ``fn`` for every name; never abort on a per-item failure.

    Returns ``{"items": [{"name", "ok", "result"|"error"}], "count", "failed"}``.
    """
    items: list[dict[str, Any]] = []
    for name in names:
        try:
            items.append({"name": name, "ok": True, "result": fn(name)})
        except catch as exc:
            items.append({"name": name, "ok": False, "error": str(exc) or name})
    return {
        "items": items,
        "count": len(items),
        "failed": sum(1 for item in items if not item["ok"]),
    }
