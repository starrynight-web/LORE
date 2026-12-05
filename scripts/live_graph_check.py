"""One live Graphify extract. Not part of CI.

Run from the repo root:

    .venv/bin/python scripts/live_graph_check.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "examples" / "persona-pack"
DEST = ROOT / ".tmp" / "live-graph-check"
GRAPHIFY = ROOT / ".venv" / "bin" / "graphify"


def fail(message: str) -> None:
    print(f"fail: {message}", file=sys.stderr)
    raise SystemExit(1)


def extract() -> None:
    if DEST.exists():
        shutil.rmtree(DEST)
    shutil.copytree(PACK, DEST)
    shutil.rmtree(DEST / "graphify-out", ignore_errors=True)
    exe = GRAPHIFY if GRAPHIFY.is_file() else Path(shutil.which("graphify") or "")
    if not exe.is_file():
        fail("graphify is not installed")
    result = subprocess.run(
        [str(exe), "extract", str(DEST), "--code-only", "--out", str(DEST)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        fail(detail[-1] if detail else "graphify extract failed")
    path = DEST / "graphify-out" / "graph.json"
    if not path.is_file():
        fail("graph.json was not written")
    data = json.loads(path.read_text(encoding="utf-8"))
    version = data.get("schema_version")
    graph = data.get("graph")
    if isinstance(graph, dict) and version is None:
        version = graph.get("schema_version")
    if version not in {1, "1"}:
        fail(f"schema version {version}")
    print("pass: schema version 1")


def tools() -> None:
    from lore.core.context import get_context
    from lore.core.graph import locate, map_status
    from lore.services import skill_service
    from lore.services.persona_service import list_rows as list_persona_rows

    context = get_context(
        DEST,
        "frontend-engineer",
        "UI change",
        file_path="src/ui/Button.tsx",
    )
    blob = json.dumps(context)
    if "Button.tsx" not in blob or "theme.ts" not in blob:
        fail("get_context missed Button.tsx or theme.ts")
    print("pass: get_context names Button.tsx and theme.ts")
    skill = skill_service.get_skill(DEST, name="react-practices", persona="frontend-engineer")
    if not skill:
        fail("get_skill returned nothing")
    print("pass: get_skill")
    if not list_persona_rows(DEST):
        fail("list_personas returned nothing")
    print("pass: list_personas")
    if not map_status(DEST):
        fail("map_status returned nothing")
    print("pass: map_status")
    located = locate(DEST, "UI change")
    paths = [item.get("path", "") for item in located.get("files", [])]
    if "src/ui/Button.tsx" not in paths or "src/ui/theme.ts" not in paths:
        fail(f"locate paths {paths}")
    if any("mcp.json" in path for path in paths):
        fail("locate returned an MCP config")
    print("pass: locate stays on the UI files")


def main() -> None:
    extract()
    tools()
    print("live graph check passed")


if __name__ == "__main__":
    main()
