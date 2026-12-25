<p align="center">
  <img src="assets/lore-logo.png" alt="Lore" width="128" height="128" />
</p>

<h1 align="center">Lore Team</h1>

<p align="center">
  <strong>Scoped tasks, file-boundary enforcement, and contract amendment routing for engineering teams and coding agents.</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/python-3.12-3776AB.svg" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/stack-Django%20%2B%20Next.js-092E20.svg" alt="Django + Next.js" />
  <img src="https://img.shields.io/badge/MCP-FastMCP-5f52c4.svg" alt="FastMCP" />
</p>

<p align="center">
  <a href="https://lore.unleft.space/demo/team"><strong>Live Team demo</strong></a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#development">Development</a> ·
  <a href="https://github.com/starrynight-web/LORE/tree/main">Platform overview</a>
</p>

---

**Lore Team** builds on `lore-solo` to coordinate scoped work across people and AI coding agents. A Django control plane (`team_web/backend`) stores projects, members, tasks, and contract amendments; a Next.js admin UI (`team_web/frontend`) manages them; and the FastMCP server (`team_mcp/`) enforces each member's `allowed_paths` boundary and routes amendment requests back to the control plane.

## Architecture

| Component | Path | Role |
| :--- | :--- | :--- |
| **Control plane API** | `team_web/backend/` | Django + DRF + SQLite backend serving `/api/v1/me/`, projects, tasks, and `/api/amendments/` |
| **Admin console** | `team_web/frontend/` | Next.js 16 + React 19 + Tailwind CSS v4 web app (`lore-team-admin`) |
| **Boundary MCP server** | `team_mcp/` | FastMCP server (`lore-team`) exposing `lore_get_task_context`, `lore_check_boundary`, and `lore_request_amendment` |
| **Team CLI** | `lore/team_cmd.py` | Extends `lore-solo` with `lore-solo team join`, `serve`, `dev`, `status`, `connect`, and `sync` |

Member configuration lives locally at `.lore/team/member_config.yaml`, and shared API contracts live at `.lore/team/contracts/api_schema.yaml`.

## Quick start

### 1. Start the Django control plane

```bash
cd team_web/backend
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Or launch it on `0.0.0.0:8000` via the CLI:

```bash
lore-solo team serve --port 8000
```

### 2. Start the Next.js admin frontend

```bash
cd team_web/frontend
npm install
npm run dev
```

### 3. Connect and use the Team CLI & FastMCP server

Join a workspace, write editor MCP configs, inspect your scoped task, and start the optional mock API server from `.lore/team/contracts/api_schema.yaml`:

```bash
lore-solo team join <brain-url-or-invite-token>
lore-solo team connect --editor all   # cursor | vscode | claude | codex | all
lore-solo team status
lore-solo team sync
lore-solo team dev
```

To run the FastMCP server directly over stdio:

```bash
python -m team_mcp.server
```

### MCP tools (`lore-team`)

| Tool | Purpose |
| :--- | :--- |
| `lore_get_task_context` | Returns the member's scoped task config and shared API schema (refreshing from `/api/v1/me/` when `brain_url` is configured). |
| `lore_check_boundary` | Verifies whether a `file_path` is permitted by `.lore/team/member_config.yaml` (`allowed_paths`). |
| `lore_request_amendment` | Submits a boundary or contract amendment request to the control plane (`POST /api/amendments/`). |

### Security & Boundary Enforcement Model

Lore Team enforces `allowed_paths` using defense-in-depth rather than trusting a single layer:

1. **Agent-Cooperative MCP Guardrail (`lore_check_boundary`):** Guides compliant coding agents before file edits and emits deterministic `ok` / `denied` (`stop`) envelopes.
2. **Deterministic Git Pre-Commit Hook & CI Enforcement:** `lore-solo team join` installs a local `pre-commit` hook (paired with branch-scoped CI checks) that blocks staged modifications outside `.lore/team/member_config.yaml` (`allowed_paths`), preventing agents from bypassing MCP via direct shell or editor edits.
3. **Header-Only Session Auth (`X-LORE-TOKEN`):** `git config user.email` is used only for local task attribution; authenticated Control Plane requests bind to the issued invite token passed strictly in the `X-LORE-TOKEN` HTTP header (never in URL query parameters).

## Development

```bash
# Team MCP tests
pytest team_mcp/tests

# Control plane tests
cd team_web/backend && pytest

# Inherited lore-solo checks
uv run --frozen ruff check lore
uv run --frozen pytest
```

## Documentation

- Live interactive browser demo: [https://lore.unleft.space/demo/team](https://lore.unleft.space/demo/team)
- Platform overview & other tiers (`main`, `solo`, `enterprise`): [LORE repository (`main`)](https://github.com/starrynight-web/LORE/tree/main)
- Inherited Solo CLI & governance docs live under [docs/solo/](docs/solo/).

## License

[MIT](LICENSE)
