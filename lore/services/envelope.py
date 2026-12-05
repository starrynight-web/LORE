"""Agent-facing JSON envelope and exit codes."""

from __future__ import annotations

import json
import sys
from enum import IntEnum
from typing import Any, TextIO

SCHEMA = "lore.agent/1"


class ExitCode(IntEnum):
    OK = 0
    FAILURE = 1
    USAGE = 2


def wrap(
    data: Any,
    *,
    ok: bool = True,
    command: str = "",
    workspace: str = "",
    error: dict[str, Any] | None = None,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload_meta: dict[str, Any] = {}
    if command:
        payload_meta["command"] = command
    if workspace:
        payload_meta["workspace"] = workspace
    if meta:
        payload_meta.update(meta)
    return {
        "ok": ok,
        "schema": SCHEMA,
        "data": data,
        "meta": payload_meta,
        "error": error,
    }


def ok(
    data: Any,
    *,
    command: str = "",
    workspace: str = "",
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return wrap(data, ok=True, command=command, workspace=workspace, meta=meta)


def fail(
    message: str,
    *,
    code: str = "error",
    data: Any = None,
    command: str = "",
    workspace: str = "",
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return wrap(
        data if data is not None else {},
        ok=False,
        command=command,
        workspace=workspace,
        error={"code": code, "message": message},
        meta=meta,
    )


def print_json(payload: Any, *, stream: TextIO | None = None) -> None:
    out = stream if stream is not None else sys.stdout
    print(json.dumps(payload, indent=2), file=out)
