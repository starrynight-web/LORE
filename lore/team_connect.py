"""Write editor MCP configuration for the LORE Team MCP server."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

EDITOR_CONFIG_PATHS: dict[str, Path] = {
    "cursor": Path(".cursor") / "mcp.json",
    "vscode": Path(".vscode") / "mcp.json",
    "claude": Path(".claude") / "mcp.json",
    "codex": Path(".mcp.json"),
    "antigravity": Path(".mcp.json"),
}

_EDITOR_DIRS: tuple[tuple[str, str], ...] = (
    ("cursor", ".cursor"),
    ("vscode", ".vscode"),
    ("claude", ".claude"),
)


def detect_editors(root: Path) -> list[str]:
    """Return editors whose config directory exists under ``root``."""
    return [name for name, folder in _EDITOR_DIRS if (root / folder).is_dir()]


def _resolve_targets(root: Path, editors: list[str]) -> list[Path]:
    if not editors:
        chosen = detect_editors(root)
    elif "all" in [e.lower() for e in editors]:
        chosen = ["cursor", "vscode", "claude", "codex"]
    else:
        chosen = [e.lower() for e in editors]

    targets: list[Path] = []
    seen: set[Path] = set()
    for editor in chosen:
        rel = EDITOR_CONFIG_PATHS.get(editor)
        if rel is None:
            continue
        full = root / rel
        if full not in seen:
            seen.add(full)
            targets.append(full)
    return targets


def write_team_mcp_config(root: Path, editors: list[str]) -> dict[str, list[str]]:
    """Write or merge the ``lore-team`` MCP server entry into editor ``mcp.json`` files."""
    written: list[str] = []
    skipped: list[str] = []

    server_entry: dict[str, Any] = {
        "command": "python",
        "args": ["-m", "team_mcp.server"],
        "cwd": str(root),
        "env": {"PYTHONPATH": str(root)},
    }

    for config_path in _resolve_targets(root, editors):
        existing: dict[str, Any] = {}
        if config_path.is_file():
            try:
                loaded = json.loads(config_path.read_text(encoding="utf-8"))
                if not isinstance(loaded, dict):
                    skipped.append(str(config_path))
                    continue
                existing = loaded
            except (OSError, json.JSONDecodeError):
                skipped.append(str(config_path))
                continue

        servers = existing.get("mcpServers")
        if not isinstance(servers, dict):
            servers = {}
        servers["lore-team"] = server_entry
        existing["mcpServers"] = servers

        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
        written.append(str(config_path))

    return {"written": written, "skipped": skipped}
