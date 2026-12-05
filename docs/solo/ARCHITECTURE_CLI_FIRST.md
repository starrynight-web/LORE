# Lore Solo — CLI-first architecture (Phase 0)

Version target: post-0.2.9. Status: implementation foundation.

## Current assessment

| Layer | Today | Target |
| --- | --- | --- |
| Storage | OKF markdown under `.lore/` + user library | Unchanged |
| Core | `lore/core/*` business logic | Unchanged; called only via services |
| Agent I/O | FastMCP in `mcp_server.py` (orchestrates core) | Thin MCP adapter over `lore/services` |
| Human/admin CLI | `skill` / `persona` / `govern` / … | Keep; add agent-facing coding verbs |
| Provocation | `STANDING_INSTRUCTIONS` names MCP tools | CLI verbs + Agent Skill + connect modes |

Core already separates storage from MCP. The gap is a **shared service boundary** so CLI and MCP never fork validation, envelopes, or decision lifecycle.

## Module map

```
lore/core/           # OKF, personas, context, graph, decisions, governance
lore/services/       # Shared operations + agent JSON envelope + exit codes
  envelope.py        # ok/data/meta/error, SCHEMA_VERSION, ExitCode
  workspace.py       # resolve project / map root / ensure library
  context_service.py # get_context
  skill_service.py   # get / search local / page body
  persona_service.py # show
  decision_service.py# log_decision (+ check_applied)
  map_service.py     # status / locate / explain / path / refresh
  convention_service.py  # Phase 3
lore/mcp_server.py   # Thin FastMCP tools → services
lore/*_cmd.py        # Thin argparse → services
```

## Agent JSON envelope

Schema id: `lore.agent/1`

```json
{
  "ok": true,
  "schema": "lore.agent/1",
  "data": {},
  "meta": {"command": "context", "workspace": "/path"},
  "error": null
}
```

On failure: `ok=false`, `data` may be partial, `error={ "code", "message" }`.

Legacy MCP coding tools continue returning their existing payloads (not necessarily wrapped) for parity; CLI `--json` uses the envelope. Internal service functions return plain dicts; adapters wrap.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Domain failure (missing project, blocked approve, map not ready, not found) |
| 2 | Usage / unknown command / invalid args |

Agent mode: never prompt interactively; resolve workspace from `--workspace` / `LORE_WORKSPACE` / cwd.

## Service contracts (minimum Phase 0–1)

- `context.get(start, intent, persona="", file_path="")` → existing `lore.result/1` payload from `get_context`
- `skill.get_page(project, name, persona=None, offset, limit, names=None)` → MCP-compatible skill page(s)
- `skill.search_local(project, query, …)` → local library rows (tags/use_cases/technologies)
- `decision.log(project, decision_id, outcome, rule_ids=None, note="", idempotency_key="")`
- `map.status|locate|explain|path|refresh`

## Migration

- `connect --mode cli|mcp|both` (default **cli** for new connects)
- Existing MCP configs preserved unless user explicitly migrates
- Decision allocate → cite → log lifecycle unchanged

## Test strategy

- Service unit tests (envelope, workspace, skill page, decision log)
- MCP regression (`test_mcp.py`) must stay green after thin-adapter switch
- CLI/core parity tests for context / skill get / decision log / map status
