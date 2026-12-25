<p align="center">
  <img src="assets/lore-logo.png" alt="LORE" width="128" height="128" />
</p>

<h1 align="center">LORE</h1>

<p align="center">
  <strong>Your lore, structured. Your AI, grounded.</strong><br />
  <em>Governed knowledge and MCP for coding agents — from a single developer to a regulated enterprise.</em>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/solo-CLI--first-5f52c4.svg" alt="Solo CLI-first" />
  <img src="https://img.shields.io/badge/MCP-enterprise-5f52c4.svg" alt="Enterprise MCP" />
  <img src="https://img.shields.io/badge/solo-built-2ea44f.svg" alt="Solo built" />
  <img src="https://img.shields.io/badge/team-built-2ea44f.svg" alt="Team built" />
  <img src="https://img.shields.io/badge/enterprise-built-2ea44f.svg" alt="Enterprise built" />
  <img src="https://img.shields.io/badge/Congress-2026-c8eb5e.svg" alt="AI Builders Congress 2026" />
</p>

<p align="center">
  Built for the <strong>International AI Builders Congress 2026</strong> by <strong>CloudCamp BD</strong><br />
  InfraSphere AI / Knowledge Grid track
</p>

<p align="center">
  <a href="https://lore.unleft.space/demo"><strong>Live interactive demo</strong></a> ·
  <a href="#platform-tiers">Tiers</a> ·
  <a href="#1-lore-solo-solo-branch">Solo</a> ·
  <a href="#2-lore-team-team-branch">Team</a> ·
  <a href="#3-lore-enterprise-enterprise-branch">Enterprise</a> ·
  <a href="#connecting-your-ide">IDE setup</a> ·
  <a href="#documentation">Docs</a>
</p>

---

**LORE** is a governed knowledge platform and **Model Context Protocol (MCP)** suite for AI coding agents and enterprise engineering teams. Instead of dumping raw, unverified, or conflicting markdown and policy PDFs into an LLM's context window, Lore routes task-fit skills, evaluates deterministic governance rules, refuses to guess on contradictions, and records traceable decision receipts.

### Repository Map (4 Branches)

| Branch | Role | Core Backend & Code |
| --- | --- | --- |
| [`main`](https://github.com/starrynight-web/LORE/tree/main) | Platform documentation, IDE guides, and landing site | [`web/`](https://github.com/starrynight-web/LORE/tree/main/web) · [`docs/`](https://github.com/starrynight-web/LORE/tree/main/docs) |
| [`solo`](https://github.com/starrynight-web/LORE/tree/solo) | **Lore Solo** — local-first skill & persona gateway for individual developers | [`lore/`](https://github.com/starrynight-web/LORE/tree/solo/lore) · [`web/`](https://github.com/starrynight-web/LORE/tree/solo/web) |
| [`team`](https://github.com/starrynight-web/LORE/tree/team) | **Lore Team** — scoped tasks, `allowed_paths` boundary enforcement, and contract amendment routing | [`team_web/backend/`](https://github.com/starrynight-web/LORE/tree/team/team_web/backend) · [`team_mcp/`](https://github.com/starrynight-web/LORE/tree/team/team_mcp) · [`team_web/frontend/`](https://github.com/starrynight-web/LORE/tree/team/team_web/frontend) |
| [`enterprise`](https://github.com/starrynight-web/LORE/tree/enterprise) | **LORE Enterprise** — airgap-capable, customer-deployed 9-layer governed knowledge grid | [`backend/`](https://github.com/starrynight-web/LORE/tree/enterprise/backend) · [`frontend/`](https://github.com/starrynight-web/LORE/tree/enterprise/frontend) |
| [`dev`](https://github.com/starrynight-web/LORE/tree/dev) *(historical)* | Earlier Go prototype — superseded by `solo` and `enterprise` | — |

> **Live Demo Disclosure — Interactive Zero-Install Sandbox (Seeded Data):**
> Because LORE is local-first and air-gap-ready by design, the hosted browser demo at [lore.unleft.space/demo](https://lore.unleft.space/demo) runs as an **Interactive Zero-Install Sandbox on seeded in-browser data** for instant judging. To run the full local stacks and test suites, clone the runnable backend code on [`solo`](https://github.com/starrynight-web/LORE/tree/solo/lore), [`team`](https://github.com/starrynight-web/LORE/tree/team/team_web/backend), or [`enterprise`](https://github.com/starrynight-web/LORE/tree/enterprise/backend).

---

## Platform tiers

| Tier | Branch / status | Audience | Architecture & storage | Agent interface | Capabilities |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Lore Solo** | [`solo`](https://github.com/starrynight-web/LORE/tree/solo) · **Built (`v1.1.0`)** | Individual developers & coding agents | Python 3.12 (`uvx`), local `.lore/` Markdown/OKF, OS persona library, Next.js full-screen setup wizard, optional Graphify map | 100% CLI-first (`lore-solo` + `SKILL.md` + standing rules) | Persona-routed skills & conventions, draft-vs-approved governance, SkillSpector scan, decision receipts, auto-connect to IDEs |
| **Lore Team** | [`team`](https://github.com/starrynight-web/LORE/tree/team) · **Built** | Engineering teams | Django control plane, Next.js admin, MCP boundary enforcer | `lore-solo team` + `team_mcp` | Scoped tasks, `allowed_paths`, contract amendments, browser demo |
| **LORE Enterprise** | [`enterprise`](https://github.com/starrynight-web/LORE/tree/enterprise) · **Built** | Enterprises & regulated engineering orgs | Django 4.2 + DRF, Next.js 16 + React 19, Qdrant Hybrid RRF + Bounded GraphRAG, PostgreSQL 16, Redis + Celery, MinIO | `lore-enterprise-mcp` (stdio MCP) | 9-layer fail-closed governance, 7-rank authority ladder, `as_of` temporal queries, dual-stream OCR + Bengali font repair, 11 MCP tools, audit lineage & RBAC |

---

## 1. Lore Solo (`solo` branch)

**Lore Solo** (`v1.1.0`) fixes skill overload for one developer's coding agent — **100% CLI-first (MCP removed)**. Collect skills, file them under personas, add team conventions, and wire Lore into your editors with `lore-solo connect`. Always-on standing rules and `SKILL.md` tell the agent to call `lore-solo context` over the shell unprompted, returning task-fit skill summaries, active conventions, and a `decision_id` for receipt logging. The product promise is **better-guided work**, not guaranteed token savings.

### Capabilities

- **Project-as-database (`.lore/`)** — Personas, skills, and conventions as plain Markdown/YAML under `.lore/`, plus an OS-level shared persona library.
- **Full-screen setup wizard (`lore-solo setup`)** — Local Next.js UI with continuous 5-step onboarding (lavender + sage horizon gradient), responsive drawer UI, persona/skill/convention managers, codebase map viewer, decision replay, and token telemetry.
- **Graphify codebase map (`lore-solo map`)** — Optional `tree-sitter` binary-wheel map (`graphify-out/`) with no C/C++ toolchain required.
- **100% CLI-first agent surface (`lore-solo`)** — `context`, `skill get`, `convention`, `map`, `decision log`, `govern`, and `stats` driven by standing rules (`AGENTS.md`, `.cursor/rules/lore.mdc`, `.agents/rules/lore.md`, `CLAUDE.md`, `copilot-instructions.md`) and `SKILL.md`.
- **Containers** — Optional Docker `core` and `full` targets with strict `/workspace` and `/library` bind mounts.

### Quick start

```bash
uvx --managed-python --python 3.12 --no-build lore-solo==1.1.0 doctor
uvx --managed-python --python 3.12 --no-build lore-solo==1.1.0 install
lore-solo setup
lore-solo connect
```

Full CLI, Docker, and development instructions: [`solo` branch README](https://github.com/starrynight-web/LORE/blob/solo/README.md).

---

## 2. Lore Team (`team` branch)

**Lore Team** assigns scoped work across people and coding agents, building on `lore-solo` with a shared control plane and MCP boundary enforcer.

### Capabilities

- **Django control plane (`team_web/backend`)** — Stores projects, members, tasks, and contract amendments behind `/api/v1/me/` and `/api/amendments/`.
- **Next.js admin UI (`team_web/frontend`)** — Web console (`lore-team-admin`) for managing team projects, tasks, and pending amendments.
- **FastMCP boundary enforcer (`team_mcp`)** — Exposes `lore_get_task_context`, `lore_check_boundary`, and `lore_request_amendment` to refuse file access outside a member's `allowed_paths`.
- **Team CLI (`lore-solo team`)** — `join`, `serve`, `dev` (mock API server from `.lore/team/contracts/api_schema.yaml`), `status`, `connect`, and `sync`.

Live browser demo: [https://lore.unleft.space/demo/team](https://lore.unleft.space/demo/team). Full setup, MCP, and test instructions: [`team` branch README](https://github.com/starrynight-web/LORE/blob/team/README.md).

---

## 3. LORE Enterprise (`enterprise` branch)

**LORE Enterprise** is a model-minimal, airgap-capable, customer-deployed **Governed Knowledge Grid & MCP Server** for mission-critical engineering teams and autonomous coding agents. Instead of blindly passing raw RAG chunks into an LLM, LORE runs a deterministic **9-layer governance pipeline** and fails closed when mandatory evidence is missing or policies conflict.

### Capabilities

- **9-layer deterministic governance** — Permission gate → decision intelligence → temporal validity (`as_of`) → scoped exceptions → 7-rank authority & conflict ladder → evidence sufficiency → answer-state precedence → grounded synthesis → canonical contract gate (`lore.result/2`) → immutable observability & lineage.
- **Hybrid retrieval & Bounded GraphRAG** — Dense embeddings + lexical BM25/FTS merged via Reciprocal Rank Fusion, plus bounded 2-hop graph traversal.
- **Dual-stream ingestion & OCR** — Digital PDF extraction with Tesseract fallback and legacy Bengali font reconstruction (Bijoy / SutonnyMJ → Unicode).
- **11 enterprise MCP tools (`lore-enterprise-mcp`)** — Including `lore.get_context`, `lore.search`, `lore.check_compliance`, `lore.query_as_of`, `lore.escalate_to_human`, and more.
- **Next.js web console** — Governed RAG Studio, OCR Studio, ingestion pipeline, human review queue, audit explorer, multi-tenant RBAC, and tamper-evident backup drills.

### Quick start

```bash
git clone -b enterprise https://github.com/starrynight-web/LORE.git lore-enterprise
cd lore-enterprise
docker-compose up -d
```

Or run locally with Django `manage.py runserver` + Next.js `npm run dev` (SQLite & embedded Qdrant fallbacks). On Windows, use `Launch_LORE.bat` for turnkey setup.

Full API, MCP, testing, and disaster-recovery docs: [`enterprise` branch README](https://github.com/starrynight-web/LORE/blob/enterprise/README.md).

---

## Connecting your IDE

**Lore Solo (`v1.1.0`)** is 100% CLI-first: `lore-solo connect` installs standing rules and `SKILL.md` for **Cursor**, **VS Code**, **Google Antigravity**, **Claude Code**, **OpenAI Codex**, **Devin**, and more — no MCP server configuration required.

**LORE Enterprise** speaks standard MCP over stdio (`lore-enterprise-mcp`) across **Cursor**, **VS Code**, **Google Antigravity**, **Claude Desktop / Claude Code**, **OpenAI Codex**, **Devin**, **JetBrains**, and **Zed**.

See [docs/ide/README.md](docs/ide/README.md) for client setup guides and compatibility status.

---

## Documentation

| Document | Contents |
| :--- | :--- |
| [docs/LORE_OVERVIEW.md](docs/LORE_OVERVIEW.md) | Platform overview, Solo vs Team vs Enterprise, shared verdict vocabulary |
| [docs/LORE_ARCHITECTURE.md](docs/LORE_ARCHITECTURE.md) | Current architectures (`solo` & `enterprise`) + historical Congress spec |
| [docs/PROJECT_REQUIREMENTS.md](docs/PROJECT_REQUIREMENTS.md) | Functional & non-functional requirements with delivery status |
| [docs/PROJECT_CHARTER.md](docs/PROJECT_CHARTER.md) | Project scope, Congress milestones, and delivery status |
| [docs/ide/README.md](docs/ide/README.md) | IDE MCP setup, smoke test, and compatibility matrix |

## License

[MIT](LICENSE)
