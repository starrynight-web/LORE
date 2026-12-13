"""Boundary enforcement and lore.result/1 envelope helpers for team_mcp."""

from __future__ import annotations

import fnmatch
import posixpath
from datetime import date
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

MEMBER_CONFIG_REL = Path(".lore") / "team" / "member_config.yaml"
API_SCHEMA_REL = Path(".lore") / "team" / "contracts" / "api_schema.yaml"
DEFAULT_TOKEN_BUDGET = 800
NOT_JOINED_SUMMARY = (
    "Team member config not found (.lore/team/member_config.yaml). "
    "Run `lore-solo team join <invite-token>` first."
)


def build_result_envelope(
    *,
    tool: str,
    verdict: str,
    directive: str,
    summary: str,
    task: dict[str, str] | None = None,
    team_context: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
    violations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a JSON-serializable envelope strictly matching schemas/lore.result.v1.json."""
    envelope: dict[str, Any] = {
        "schema": "lore.result/1",
        "tool": tool,
        "verdict": verdict,
        "directive": directive,
        "summary": summary,
        "items": [],
        "conflicts": [],
        "excluded": {
            "superseded": 0,
            "draft": 0,
            "quarantine": 0,
            "out_of_scope": 0,
            "stale": 0,
            "low_confidence": 0,
            "denied": 1 if verdict == "denied" else 0,
        },
        "budget": {"limit": DEFAULT_TOKEN_BUDGET, "used": 0},
        "links": [],
        "as_of": date.today().isoformat(),
        "constants": {
            "abstain_band": [0.45, 0.55],
            "conflict_min_conf": 0.70,
            "token_budget": DEFAULT_TOKEN_BUDGET,
            "confidence_mode": "deterministic",
        },
    }
    if violations is not None:
        envelope["violations"] = violations
    if task is not None:
        envelope["task"] = task
    if team_context is not None:
        envelope["team_context"] = team_context
    if data is not None:
        envelope["data"] = data
    return envelope


def load_member_config(base_dir: Path | None = None) -> dict[str, Any] | None:
    """Load `.lore/team/member_config.yaml` from ``base_dir`` (default: ``Path.cwd()``)."""
    root = base_dir if base_dir is not None else Path.cwd()
    config_path = root / MEMBER_CONFIG_REL
    if not config_path.is_file():
        return None
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return None
    return {str(key): value for key, value in raw.items()}


def extract_team_context(config: dict[str, Any]) -> dict[str, Any]:
    """Extract a schema-compliant ``team_context`` object from member config."""
    raw_paths = config.get("allowed_paths")
    allowed_paths = (
        [str(item) for item in raw_paths]
        if isinstance(raw_paths, list)
        else []
    )
    return {
        "task_id": str(config.get("task_id", "")),
        "allowed_paths": allowed_paths,
        "owner": str(config.get("owner", "member")),
    }


def _normalize_repo_path(file_path: str, base_dir: Path) -> str | None:
    """Normalize a requested file path relative to ``base_dir``, rejecting escapes."""
    raw = file_path.strip()
    if not raw:
        return None

    candidate = Path(raw)
    if candidate.is_absolute():
        try:
            rel = candidate.resolve().relative_to(base_dir.resolve())
        except ValueError:
            return None
        posix = rel.as_posix()
    else:
        slash_path = raw.replace("\\", "/")
        if len(slash_path) >= 2 and slash_path[1] == ":" and slash_path[0].isalpha():
            return None
        posix = posixpath.normpath(slash_path)

    if posix in ("", ".", "..") or posix.startswith(("../", "/")):
        return None
    return posix


def _normalize_pattern(pattern: str) -> str:
    cleaned = pattern.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _matches_glob(norm_path: str, pattern: str) -> bool:
    """Match an anchored POSIX path against an allowed glob using PurePosixPath and fnmatch."""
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


def check_boundary(file_path: str) -> dict[str, Any]:
    """Check if ``file_path`` matches any glob in `.lore/team/member_config.yaml`."""
    base_dir = Path.cwd()
    config = load_member_config(base_dir)
    if config is None:
        return build_result_envelope(
            tool="lore_check_boundary",
            verdict="violation",
            directive="stop",
            summary=NOT_JOINED_SUMMARY,
            task={"file": file_path},
            violations=[
                {
                    "rule_id": "team-config-missing",
                    "severity": "high",
                    "evidence": [file_path],
                    "p": 1.0,
                }
            ],
        )

    team_context = extract_team_context(config)
    allowed_paths: list[str] = team_context["allowed_paths"]
    normalized = _normalize_repo_path(file_path, base_dir)

    is_allowed = normalized is not None and any(
        _matches_glob(normalized, pattern) for pattern in allowed_paths
    )
    if is_allowed:
        return build_result_envelope(
            tool="lore_check_boundary",
            verdict="ok",
            directive="proceed",
            summary="Path is within assigned boundaries.",
            task={"file": normalized or file_path},
            team_context=team_context,
            data={"file_path": normalized, "allowed_paths": allowed_paths},
        )

    return build_result_envelope(
        tool="lore_check_boundary",
        verdict="denied",
        directive="stop",
        summary="Access denied. Path is outside assigned boundaries.",
        task={"file": file_path},
        team_context=team_context,
        violations=[
            {
                "rule_id": "team-boundary-denied",
                "severity": "high",
                "evidence": [file_path],
                "p": 1.0,
            }
        ],
        data={"file_path": file_path, "allowed_paths": allowed_paths},
    )
