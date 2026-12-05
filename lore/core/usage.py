"""Counts of how agents have called Lore, from the decision files."""

from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, TypedDict

from lore.core.config import load_config
from lore.core.decisions import list_decisions
from lore.core.personas import list_personas, list_skill_files


class Rank(TypedDict):
    id: str
    name: str
    count: int


class RecentCall(TypedDict):
    id: str
    time: str
    client: str
    persona: str
    verdict: str
    summary: str
    tokens_used: int | None
    token_budget: int | None


class TokenPoint(TypedDict):
    id: str
    time: str
    tokens_used: int
    token_budget: int
    persona: str
    client: str


class TokenStats(TypedDict):
    total: int
    avg: int
    max: int
    budget: int
    tracked_calls: int
    series: list[TokenPoint]


class Usage(TypedDict):
    calls: int
    agents: list[Rank]
    personas: list[Rank]
    skills: list[Rank]
    recent: list[RecentCall]
    tokens: TokenStats
    tokens_by_persona: dict[str, int]


def _int_or_none(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def summary(project: Path) -> Usage:
    decisions = list_decisions(project)
    config_budget = int(load_config(project / ".lore")["token_budget"])
    agents: Counter[str] = Counter()
    personas: Counter[str] = Counter()
    skills: Counter[str] = Counter()
    tokens_by_persona: Counter[str] = Counter()
    persona_names = _persona_names(project)
    skill_names = _skill_names(project)
    recent: list[RecentCall] = []
    series: list[TokenPoint] = []
    total_tokens = 0
    max_tokens = 0
    tracked_calls = 0

    for doc in decisions:
        client = str(doc.header.get("client") or "Unknown")
        agents[client] += 1
        persona = doc.get("persona")
        if persona:
            personas[persona] += 1
        included = doc.header.get("included")
        if isinstance(included, list):
            for item in included:
                ident = str(item)
                if ident.startswith("skill:"):
                    skills[ident] += 1
        used = _int_or_none(doc.header.get("tokens_used"))
        budget = _int_or_none(doc.header.get("token_budget"))
        persona_label = persona_names.get(persona, persona)
        if used is not None:
            tracked_calls += 1
            total_tokens += used
            max_tokens = max(max_tokens, used)
            if persona:
                tokens_by_persona[persona_label or persona] += used
            series.append(
                {
                    "id": doc.get("id"),
                    "time": doc.get("time"),
                    "tokens_used": used,
                    "token_budget": budget if budget is not None else config_budget,
                    "persona": persona_label,
                    "client": client,
                }
            )
        recent.append(
            {
                "id": doc.get("id"),
                "time": doc.get("time"),
                "client": client,
                "persona": persona_label,
                "verdict": doc.get("verdict"),
                "summary": doc.body.strip(),
                "tokens_used": used,
                "token_budget": budget,
            }
        )

    avg_tokens = round(total_tokens / tracked_calls) if tracked_calls else 0
    return {
        "calls": len(decisions),
        "agents": _ranked(agents, {name: name for name in agents}),
        "personas": _ranked(personas, persona_names),
        "skills": _ranked(skills, skill_names),
        "recent": list(reversed(recent[-8:])),
        "tokens": {
            "total": total_tokens,
            "avg": avg_tokens,
            "max": max_tokens,
            "budget": config_budget,
            "tracked_calls": tracked_calls,
            "series": series[-16:],
        },
        "tokens_by_persona": dict(tokens_by_persona.most_common()),
    }


def _ranked(counter: Counter[str], names: dict[str, str]) -> list[Rank]:
    rows: list[Rank] = []
    for ident, count in counter.most_common():
        rows.append({"id": ident, "name": names.get(ident, ident), "count": count})
    return rows


def _persona_names(project: Path) -> dict[str, str]:
    names: dict[str, str] = {}
    for doc in list_personas(project):
        names[doc.get("id")] = doc.get("title") or doc.get("id")
    return names


def _skill_names(project: Path) -> dict[str, str]:
    names: dict[str, str] = {}
    for _path, doc in list_skill_files(project):
        names[doc.get("id")] = doc.get("title") or doc.get("id")
    return names


# --------------------------------------------------------------------------- #
# Telemetry export: per-day / per-week rollups of how agents used Lore.
# Buckets are UTC calendar days; weeks start on Monday (ISO).
# --------------------------------------------------------------------------- #

Period = Literal["daily", "weekly"]
PERIODS: tuple[str, ...] = ("daily", "weekly")
DEFAULT_DAYS: dict[str, int] = {"daily": 30, "weekly": 84}
MAX_DAYS = 3660
VERDICT_COLUMNS: tuple[str, ...] = ("ok", "ok_with_notes", "no_knowledge", "abstain")
CSV_COLUMNS: tuple[str, ...] = (
    "period",
    "period_start",
    "period_end",
    "calls",
    *VERDICT_COLUMNS,
    "other_verdict",
    "tracked_calls",
    "tokens_total",
    "tokens_avg",
    "tokens_max",
    "token_budget",
    "over_budget_calls",
    "top_agent",
    "top_persona",
    "top_skill",
    "agents",
    "personas",
    "skills",
)


def _parse_day(value: object) -> date | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    return stamp.astimezone(UTC).date()


def _bucket_start(day: date, period: str) -> date:
    return day - timedelta(days=day.weekday()) if period == "weekly" else day


def _bucket_end(start: date, period: str) -> date:
    return start + timedelta(days=6) if period == "weekly" else start


def _top(counter: Counter[str]) -> str:
    return counter.most_common(1)[0][0] if counter else ""


def _joined(counter: Counter[str]) -> str:
    return "; ".join(f"{name}={count}" for name, count in counter.most_common())


def telemetry_report(
    project: Path,
    period: str = "daily",
    *,
    days: int | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Roll decision files up into daily or weekly telemetry buckets.

    Empty buckets inside the window are kept (zeros) so charts/spreadsheets are
    continuous. ``days`` is the look-back window ending today (UTC).
    """
    if period not in PERIODS:
        raise ValueError(f"period must be one of {', '.join(PERIODS)}")
    window = DEFAULT_DAYS[period] if days is None else days
    if window < 1 or window > MAX_DAYS:
        raise ValueError(f"days must be between 1 and {MAX_DAYS}")
    end_day = today or datetime.now(UTC).date()
    first_day = end_day - timedelta(days=window - 1)
    first_bucket = _bucket_start(first_day, period)
    step = timedelta(days=7 if period == "weekly" else 1)

    config_budget = int(load_config(project / ".lore")["token_budget"])
    persona_names = _persona_names(project)
    skill_names = _skill_names(project)

    buckets: dict[date, dict[str, Any]] = {}
    cursor = first_bucket
    while cursor <= end_day:
        buckets[cursor] = {
            "period_start": cursor,
            "calls": 0,
            "verdicts": Counter(),
            "tracked": 0,
            "tokens": 0,
            "max": 0,
            "over": 0,
            "agents": Counter(),
            "personas": Counter(),
            "skills": Counter(),
        }
        cursor += step

    undated = 0
    outside = 0
    for doc in list_decisions(project):
        day = _parse_day(doc.header.get("time"))
        if day is None:
            undated += 1
            continue
        if day < first_day or day > end_day:
            outside += 1
            continue
        row = buckets[_bucket_start(day, period)]
        row["calls"] += 1
        row["verdicts"][str(doc.get("verdict") or "unknown")] += 1
        row["agents"][str(doc.header.get("client") or "Unknown")] += 1
        persona = doc.get("persona")
        if persona:
            row["personas"][persona_names.get(persona, persona)] += 1
        included = doc.header.get("included")
        if isinstance(included, list):
            for item in included:
                ident = str(item)
                if ident.startswith("skill:"):
                    row["skills"][skill_names.get(ident, ident)] += 1
        used = _int_or_none(doc.header.get("tokens_used"))
        if used is not None:
            budget = _int_or_none(doc.header.get("token_budget")) or config_budget
            row["tracked"] += 1
            row["tokens"] += used
            row["max"] = max(row["max"], used)
            if used > budget:
                row["over"] += 1

    rows: list[dict[str, Any]] = []
    for start in sorted(buckets):
        b = buckets[start]
        verdicts: Counter[str] = b["verdicts"]
        known = {name: verdicts.get(name, 0) for name in VERDICT_COLUMNS}
        rows.append(
            {
                "period": period,
                "period_start": start.isoformat(),
                "period_end": _bucket_end(start, period).isoformat(),
                "calls": b["calls"],
                **known,
                "other_verdict": b["calls"] - sum(known.values()),
                "tracked_calls": b["tracked"],
                "tokens_total": b["tokens"],
                "tokens_avg": round(b["tokens"] / b["tracked"]) if b["tracked"] else 0,
                "tokens_max": b["max"],
                "token_budget": config_budget,
                "over_budget_calls": b["over"],
                "top_agent": _top(b["agents"]),
                "top_persona": _top(b["personas"]),
                "top_skill": _top(b["skills"]),
                "agents": _joined(b["agents"]),
                "personas": _joined(b["personas"]),
                "skills": _joined(b["skills"]),
            }
        )

    return {
        "period": period,
        "days": window,
        "from": first_day.isoformat(),
        "to": end_day.isoformat(),
        "timezone": "UTC",
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "totals": {
            "calls": sum(r["calls"] for r in rows),
            "tracked_calls": sum(r["tracked_calls"] for r in rows),
            "tokens_total": sum(r["tokens_total"] for r in rows),
            "over_budget_calls": sum(r["over_budget_calls"] for r in rows),
            "undated_decisions": undated,
            "outside_window": outside,
        },
        "rows": rows,
    }


def telemetry_csv(report: dict[str, Any]) -> str:
    """Render a ``telemetry_report`` as CSV (header row always present)."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(CSV_COLUMNS), lineterminator="\n")
    writer.writeheader()
    for row in report["rows"]:
        writer.writerow({key: _csv_safe(row.get(key, "")) for key in CSV_COLUMNS})
    return buffer.getvalue()


def _csv_safe(value: object) -> object:
    """Neutralize spreadsheet formula injection from user-controlled text."""
    if isinstance(value, str) and value[:1] in {"=", "+", "-", "@"}:
        return "'" + value
    return value
