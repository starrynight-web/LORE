"""Multi-value CLI arguments, workspace flags, help routing, and telemetry export."""

from __future__ import annotations

import csv
import io
import json
import shutil
from datetime import date
from pathlib import Path

import pytest
from lore.core.okf import Doc, write_doc
from lore.core.tests.pack import PACK
from lore.core.usage import CSV_COLUMNS, telemetry_csv, telemetry_report
from lore.services.multi import run_batch, split_multi


def _project(tmp_path: Path) -> Path:
    dest = tmp_path / "app"
    shutil.copytree(PACK, dest)
    return dest


def _decision(
    project: Path,
    number: int,
    time: str,
    *,
    verdict: str = "ok",
    client: str = "Cursor",
    persona: str = "frontend-engineer",
    tokens: int | None = 100,
    included: list[str] | None = None,
) -> None:
    folder = project / ".lore" / "decisions"
    folder.mkdir(parents=True, exist_ok=True)
    header: dict[str, object] = {
        "id": f"dec-{number:04d}",
        "tool": "get_context",
        "verdict": verdict,
        "persona": persona,
        "included": included or [],
        "client": client,
        "token_budget": 800,
        "time": time,
    }
    if tokens is not None:
        header["tokens_used"] = tokens
    write_doc(folder / f"dec-{number:04d}.md", Doc(header=header, body="summary"))


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    project = _project(tmp_path)
    monkeypatch.setenv("LORE_WORKSPACE", str(project))
    monkeypatch.setenv("LORE_LIBRARY", str(tmp_path / "lib"))
    (tmp_path / "lib" / ".lore").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)  # not inside the project: --workspace must do the work
    return project


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def test_split_multi_flattens_commas_and_dedupes() -> None:
    assert split_multi(["a,b", "c", "a", " d ,, "]) == ["a", "b", "c", "d"]
    assert split_multi("x,y") == ["x", "y"]
    assert split_multi(None) == []


def test_run_batch_collects_failures() -> None:
    def fn(name: str) -> str:
        if name == "bad":
            raise FileNotFoundError("bad")
        return name.upper()

    result = run_batch(["a", "bad"], fn)
    assert result["count"] == 2
    assert result["failed"] == 1
    assert result["items"][0] == {"name": "a", "ok": True, "result": "A"}
    assert result["items"][1]["ok"] is False


# --------------------------------------------------------------------------- #
# skill / persona / govern multi-value
# --------------------------------------------------------------------------- #


def test_skill_get_one_keeps_shape_many_returns_batch(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.skill_cmd import run

    assert run(["get", "react-practices", "--json", "--workspace", str(app)]) == 0
    single = json.loads(capsys.readouterr().out)
    assert single["id"].startswith("skill:")

    code = run(["get", "react-practices", "tailwind-rules", "--json", "--workspace", str(app)])
    many = json.loads(capsys.readouterr().out)
    assert code == 0
    assert many["count"] == 2
    assert len(many["skills"]) == 2


def test_skill_flags_work_before_or_after_subcommand(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.skill_cmd import run

    assert run(["--workspace", str(app), "list", "--json"]) == 0
    first = capsys.readouterr().out
    assert run(["list", "--json", "--workspace", str(app)]) == 0
    assert capsys.readouterr().out == first


def test_skill_search_local_any_of_values(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from lore.core.personas import list_skill_files
    from lore.skill_cmd import run

    target = next(
        (p, d) for p, d in list_skill_files(app) if d.get("id", "").endswith("react-practices@v1")
    )
    path, doc = target
    doc.header["technologies"] = ["react"]
    write_doc(path, doc)
    run(["search", "--local", "--technology", "vue", "react", "--json", "--workspace", str(app)])
    hits = json.loads(capsys.readouterr().out)
    ids = [row["id"] for row in hits["skills"]]
    assert any(i.endswith("react-practices@v1") for i in ids)
    run(["search", "--local", "--technology", "vue,svelte", "--json", "--workspace", str(app)])
    assert json.loads(capsys.readouterr().out)["skills"] == []


def test_skill_remove_and_approve_many_report_each(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.skill_cmd import run

    code = run(["approve", "nope-a", "nope-b", "--json", "--workspace", str(app)])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["count"] == 2
    assert payload["failed"] == 2
    code = run(["remove", "nope-a", "nope-b", "--json", "--workspace", str(app)])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["missing"] == ["nope-a", "nope-b"]


def test_skill_export_many(app: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from lore.skill_cmd import run

    out = tmp_path / "export"
    code = run(
        [
            "export",
            "react-practices",
            "tailwind-rules",
            "--dest",
            str(out),
            "--json",
            "--workspace",
            str(app),
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["count"] == 2
    assert all(Path(p).is_file() for p in payload["exported"])


def test_locate_skill_does_not_match_everything(app: Path) -> None:
    """Regression: locate_skill used to return the first skill for any name."""
    from lore.core.personas import locate_skill

    assert locate_skill(app, "definitely-not-a-skill") is None
    found = locate_skill(app, "react-practices")
    assert found is not None
    assert found[1].get("id", "").endswith("react-practices@v1")


def test_persona_show_and_delete_many(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from lore.persona_cmd import run

    assert run(["show", "frontend-engineer", "--json", "--workspace", str(app)]) == 0
    single = json.loads(capsys.readouterr().out)
    assert single["id"] == "persona:frontend-engineer"
    assert (
        run(["show", "frontend-engineer", "backend-engineer", "--json", "--workspace", str(app)])
        == 0
    )
    many = json.loads(capsys.readouterr().out)
    assert many["count"] == 2
    code = run(["delete", "ghost-1", "ghost-2", "--json", "--workspace", str(app)])
    assert code == 1
    assert json.loads(capsys.readouterr().out)["missing"] == ["ghost-1", "ghost-2"]


def test_govern_scan_targets_and_errors(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from lore.govern_cmd import run

    assert run(["scan", "react-practices", "sql-migrations", "--json", "--workspace", str(app)]) == 0
    ids = [row["id"] for row in json.loads(capsys.readouterr().out)["items"]]
    assert len(ids) == 2
    assert all(i.startswith("skill:") for i in ids)
    with pytest.raises(SystemExit):
        run(["scan", "not-a-thing", "--workspace", str(app)])
    capsys.readouterr()
    assert run(["approve", "ghost-1", "ghost-2", "--json", "--workspace", str(app)]) == 1
    assert json.loads(capsys.readouterr().out)["failed"] == 2
    with pytest.raises(SystemExit) as usage:
        run(["approve"])
    assert usage.value.code == 2


# --------------------------------------------------------------------------- #
# decision / convention / map
# --------------------------------------------------------------------------- #


def test_decision_rule_ids_accept_many_forms(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.decision_cmd import run

    _decision(app, 1, "2026-01-05T10:00:00+00:00")
    for extra in (["--rule-id", "a", "b"], ["--rule-id", "a,b"], ["--rule-id", "a", "--rule-id", "b"]):
        code = run(["log", "dec-0001", "done", *extra, "--json", "--workspace", str(app)])
        assert code == 0, extra
        capsys.readouterr()


def test_convention_get_many_reports_partial_failure(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.convention_cmd import run
    from lore.core.conventions import write_convention

    write_convention(slug="alpha", title="Alpha", summary="A", body="body", status="draft")
    code = run(["get", "alpha", "--json"])
    assert code == 0
    assert json.loads(capsys.readouterr().out)["data"]["id"] == "convention:alpha"

    code = run(["get", "alpha", "missing", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload["ok"] is False
    assert payload["error"]["code"] == "partial_failure"
    assert payload["data"]["count"] == 2
    assert payload["data"]["failed"] == 1


def test_convention_search_any_of_technologies(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.convention_cmd import run
    from lore.core.conventions import write_convention

    write_convention(
        slug="zod", title="Zod", summary="Validate", body="b", technologies=["typescript"]
    )
    run(["search", "--technology", "python", "typescript", "--json"])
    hits = json.loads(capsys.readouterr().out)["data"]["conventions"]
    assert [row["id"] for row in hits] == ["convention:zod"]
    run(["--json", "search", "--technology", "python,go"])
    assert json.loads(capsys.readouterr().out)["data"]["conventions"] == []


def test_convention_attach_override_needs_single_target(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.convention_cmd import run

    code = run(["attach", "a", "b", "--override", "x", "--json", "--workspace", str(app)])
    assert code == 1
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "invalid"


def test_map_help_and_flag_values_do_not_trigger_refresh(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.map_cmd import _first_positional, run

    with pytest.raises(SystemExit) as exc:
        run(["-h"])
    assert exc.value.code == 0
    assert "status" in capsys.readouterr().out
    # a workspace path equal to a subcommand name must not be read as the subcommand
    assert _first_positional(["--workspace", "status"]) is None
    assert _first_positional(["--workspace", "x", "status"]) == "status"
    assert run(["status", "--json", "--workspace", str(app)]) == 0
    assert json.loads(capsys.readouterr().out)["schema"] == "lore.agent/1"


def test_help_routes_every_command(capsys: pytest.CaptureFixture[str]) -> None:
    from lore.help_cmd import COMMANDS, run

    for name, _desc in COMMANDS:
        if name == "help":
            continue
        assert run([name]) == 0, name
        captured = capsys.readouterr()
        assert "usage" in (captured.out + captured.err).lower(), name


def test_launchers_forward_agent_commands() -> None:
    root = Path(__file__).resolve().parents[3] / "scripts"
    for name in ("lore-solo", "lore-solo.ps1"):
        text = (root / name).read_text(encoding="utf-8")
        for command in ("context", "decision", "convention"):
            assert command in text, f"{name} does not forward {command}"


# --------------------------------------------------------------------------- #
# telemetry export
# --------------------------------------------------------------------------- #


def test_daily_report_buckets_and_fills_gaps(app: Path) -> None:
    _decision(app, 1, "2026-03-10T09:00:00+00:00", tokens=100, included=["skill:x/a@v1"])
    _decision(app, 2, "2026-03-10T23:59:00+00:00", tokens=300, verdict="no_knowledge")
    _decision(app, 3, "2026-03-12T01:00:00+00:00", tokens=900, client="Codex")  # over budget
    _decision(app, 4, "2025-01-01T00:00:00+00:00")  # outside window
    report = telemetry_report(app, "daily", days=3, today=date(2026, 3, 12))
    rows = {r["period_start"]: r for r in report["rows"]}
    assert list(rows) == ["2026-03-10", "2026-03-11", "2026-03-12"]
    assert rows["2026-03-10"]["calls"] == 2
    assert rows["2026-03-10"]["ok"] == 1
    assert rows["2026-03-10"]["no_knowledge"] == 1
    assert rows["2026-03-10"]["tokens_total"] == 400
    assert rows["2026-03-10"]["tokens_avg"] == 200
    assert rows["2026-03-11"]["calls"] == 0
    assert rows["2026-03-12"]["over_budget_calls"] == 1
    assert rows["2026-03-12"]["top_agent"] == "Codex"
    assert report["totals"]["calls"] == 3
    assert report["totals"]["outside_window"] == 1


def test_weekly_report_uses_monday_weeks(app: Path) -> None:
    # 2026-03-09 is a Monday; 03-15 is the Sunday that closes that week.
    _decision(app, 1, "2026-03-09T00:00:00+00:00")
    _decision(app, 2, "2026-03-15T23:00:00+00:00")
    _decision(app, 3, "2026-03-16T00:00:00+00:00")
    report = telemetry_report(app, "weekly", days=14, today=date(2026, 3, 16))
    by_start = {r["period_start"]: r for r in report["rows"]}
    assert by_start["2026-03-09"]["calls"] == 2
    assert by_start["2026-03-09"]["period_end"] == "2026-03-15"
    assert by_start["2026-03-16"]["calls"] == 1


def test_report_timezone_offsets_normalize_to_utc(app: Path) -> None:
    _decision(app, 1, "2026-03-10T23:30:00-05:00")  # = 2026-03-11 04:30 UTC
    _decision(app, 2, "not-a-date")
    report = telemetry_report(app, "daily", days=2, today=date(2026, 3, 11))
    by_day = {r["period_start"]: r["calls"] for r in report["rows"]}
    assert by_day["2026-03-11"] == 1
    assert report["totals"]["undated_decisions"] == 1


def test_report_validates_arguments(app: Path) -> None:
    with pytest.raises(ValueError, match="period"):
        telemetry_report(app, "monthly")
    with pytest.raises(ValueError, match="days"):
        telemetry_report(app, "daily", days=0)
    with pytest.raises(ValueError, match="days"):
        telemetry_report(app, "daily", days=100000)


def test_csv_has_stable_columns_and_escapes_formulas(app: Path) -> None:
    _decision(app, 1, "2026-03-10T09:00:00+00:00", client="=HYPERLINK(1)")
    text = telemetry_csv(telemetry_report(app, "daily", days=1, today=date(2026, 3, 10)))
    rows = list(csv.DictReader(io.StringIO(text)))
    assert list(rows[0].keys()) == list(CSV_COLUMNS)
    assert rows[0]["top_agent"] == "'=HYPERLINK(1)"
    empty = telemetry_csv(telemetry_report(app, "daily", days=1, today=date(2030, 1, 1)))
    assert empty.splitlines()[0] == ",".join(CSV_COLUMNS)


def test_stats_export_cli_formats_and_output(
    app: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.stats_cmd import run

    today = date.today().isoformat()
    _decision(app, 1, f"{today}T08:00:00+00:00")
    assert run(["export", "--period", "daily", "--days", "2", "--workspace", str(app)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["period"] == "daily"
    assert report["totals"]["calls"] == 1

    assert run(["export", "--format", "csv", "--workspace", str(app)]) == 0
    assert capsys.readouterr().out.startswith("period,period_start")

    out_dir = tmp_path / "exports"
    code = run(
        ["export", "--period", "weekly", "--format", "csv", "-o", f"{out_dir}/", "--workspace", str(app)]
    )
    assert code == 0
    files = list(out_dir.glob("lore-telemetry-weekly-*.csv"))
    assert len(files) == 1
    assert "weekly" in files[0].read_text(encoding="utf-8")

    with pytest.raises(SystemExit):
        run(["export", "--period", "monthly", "--workspace", str(app)])
    capsys.readouterr()
    with pytest.raises(SystemExit):
        run(["export", "--days", "0", "--workspace", str(app)])


def test_stats_summary_still_works_with_workspace_flag(
    app: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from lore.stats_cmd import run

    _decision(app, 1, "2026-03-10T09:00:00+00:00")
    assert run(["--json", "--workspace", str(app)]) == 0
    assert json.loads(capsys.readouterr().out)["calls"] == 1
