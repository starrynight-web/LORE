<p align="center">
  <img src="assets/lore-logo.png" alt="Lore" width="128" height="128" />
</p>

<h1 align="center">Lore Solo</h1>

<p align="center">
  <strong>Task-fit skills, personas, conventions, and codebase maps for your coding agent — 100% CLI-first, without flooding the context window.</strong>
</p>

<p align="center">
  <a href="https://github.com/starrynight-web/LORE/actions/workflows/ci.yml"><img src="https://github.com/starrynight-web/LORE/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License" /></a>
  <a href="https://pypi.org/project/lore-solo/"><img src="https://img.shields.io/pypi/v/lore-solo.svg" alt="PyPI" /></a>
  <img src="https://img.shields.io/badge/python-3.12-3776AB.svg" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/interface-CLI--first-5f52c4.svg" alt="CLI-first" />
</p>

<p align="center">
  <a href="https://lore.unleft.space/demo/solo/playground"><strong>Live Solo demo</strong></a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#what-the-agent-receives">Agent surface</a> ·
  <a href="#documentation">Docs</a> ·
  <a href="https://github.com/starrynight-web/LORE/tree/main">Platform overview</a>
</p>

---

**Lore Solo** helps one developer's coding agent stay guided. Collect skills, organize them under personas, add team conventions, and wire Lore into your editors with `lore-solo connect`. Standing rules and the `lore-solo` Agent Skill (`SKILL.md`) instruct your agent to call `lore-solo context` over the shell on every coding task — returning task-fit skill summaries, active conventions, and advisory file suggestions without bloating every prompt with tool schemas.

The product promise is **better-guided work**, not guaranteed token savings. See [docs/solo/QUALITY_PLAN.md](docs/solo/QUALITY_PLAN.md).

| Concept | Detail |
| --- | --- |
| Storage | The project folder is the database. Personas, skills, and conventions live as Markdown under `.lore/`. |
| Agent interface | 100% CLI-first (`lore-solo context`, `skill`, `convention`, `map`, `decision`) driven by always-on editor rules and `SKILL.md`. |
| Setup site | Local dashboard (`lore-solo setup`) for onboarding, drafting/approving personas, skills, conventions, and inspecting telemetry. |
| Enterprise | Governed org knowledge ships on a separate branch — [docs/solo/HOSTING.md](docs/solo/HOSTING.md). |

> Older architecture documents describe the previous Go design and are marked historical below.

## Prerequisites

| Need | Required? | Used for | Get it |
| --- | --- | --- | --- |
| [uv](https://docs.astral.sh/uv/) | Yes | `uvx` / install / Python 3.12 toolchain | macOS/Linux: `curl -LsSf https://astral.sh/uv/install.sh \| sh` · Windows: `irm https://astral.sh/uv/install.ps1 \| iex` |
| [Node.js](https://nodejs.org/) 22 (exact major) | Yes for the setup site | Serving the prebuilt setup website — it is built and checked against the Node 22 line (npm is only needed to build the site from source) | Node 22 LTS from nodejs.org — pick the 22.x release explicitly (`brew install node@22` on macOS) |
| Network to PyPI / GitHub | Yes for first install | Published package install and release downloads (npm is only needed when building the site from source) | Campus Wi‑Fi / VPN as usual |
| Writable home (`~/.lore`, persona library) | Yes | Install prefix and shared personas | A normal user account (lab admin locks may block this) |
| Graphify map | No | Codebase map only | `lore-solo install --map`; installed from binary wheels under pinned constraints — no C/C++ toolchain is ever required |
| A coding editor / agent | No for setup | Automatic CLI calls after connect | Cursor, VS Code, Claude Code, Codex, Antigravity, Devin, etc., then `lore-solo connect` |

Check the machine first (works before install, via PyPI):

```bash
uvx --managed-python --python 3.12 --no-build lore-solo==1.1.0 doctor
```

`--managed-python --python 3.12` selects a managed Python 3.12 interpreter before dependencies are resolved, and `--no-build` accepts prebuilt binary wheels only — nothing compiles on your machine.

From a clone: `./scripts/lore-solo doctor` or `.\scripts\lore-solo.ps1 doctor`. Doctor prints what is missing, OS-specific install links, and which features each gap blocks. Exit code `1` means a required tool is missing.

## Quick start

The setup site needs Node.js 22 (the prebuilt page is produced and verified on the Node 22 line; npm is only needed when building the page from source). The agent needs neither. With [uv](https://docs.astral.sh/uv/) installed, the same commands work on macOS, Linux, and Windows:

```bash
uvx --managed-python --python 3.12 --no-build lore-solo==1.1.0 doctor
uvx --managed-python --python 3.12 --no-build lore-solo==1.1.0 install
lore-solo setup
```

`install` puts the `lore-solo` command on this computer, in `~/.lore/bin` (the install prefix), so after installing you call `lore-solo` directly — via `~/.lore/bin/lore-solo` or wherever your PATH exposes it — instead of going through `uvx` each time. Personas live in the OS library (`~/.local/share/lore`, macOS Application Support, or `%APPDATA%\Lore`), not under that prefix. Install pins every dependency from the packaged constraints and accepts binary wheels only — nothing compiles on your machine. The optional map extra (Graphify and its tree-sitter grammars) is tried first; when its wheels do not cover the platform, core Lore still installs so personas and CLI commands work, and the output says exactly what was skipped. Use `lore-solo install --no-map` to skip map, or `lore-solo install --map` to require it. Lore never downloads a C toolchain.

`setup` prints status while the dashboard starts, then a labeled local URL, and keeps running until you press Ctrl+C. Open that link to walk through the full-screen setup wizard (connect editors, add skills, draft a persona, add conventions, map a project) or manage everything later from the dashboard. CLI twin: `lore-solo walkthrough`. Agent installs must AskUser per step (see Agent install below). Compare the three first-run paths in [docs/solo/WALKTHROUGH.md](docs/solo/WALKTHROUGH.md). `lore-solo help` lists commands; `lore-solo update` upgrades from PyPI and refreshes the cached setup site. Personas, skills, and conventions you write stay drafts until you approve them. `lore-solo uninstall` removes that command while keeping your library and editor registrations intact.

### Agent install (AskUser walkthrough)

Ask your coding agent to install Lore Solo, or paste the connect prompt from the setup site. After `lore-solo install` / `lore-solo connect`, the agent must finish first-run setup with conversational checkpoints:

1. `lore-solo walkthrough --status --json`
2. Ask you before each step (welcome → connect → skills → persona → convention → codebase), including Skip
3. Run non-interactive `lore-solo` verbs only after you answer
4. `lore-solo walkthrough advance --to …` to persist progress

**Editor auto-approve / YOLO does not authorize skipping AskUser for walkthrough choices.**

Humans who prefer the shell can run the interactive twin of the setup wizard:

```bash
lore-solo walkthrough
```

Or open the GUI wizard with `lore-solo setup`. All three paths share `.lore/onboarding.json`. Full comparison (GUI vs human CLI vs agent-mediated): [docs/solo/WALKTHROUGH.md](docs/solo/WALKTHROUGH.md).

Once installed, the same subcommands run through `lore-solo` (`uvx lore-solo ...` also works for one-shot calls):

```bash
lore-solo doctor
lore-solo update
lore-solo setup
lore-solo walkthrough
lore-solo connect
lore-solo context "Add input validation to the signup route" --json
lore-solo skill --help
lore-solo persona --help
lore-solo convention --help
lore-solo decision --help
lore-solo map --help
lore-solo govern --help
lore-solo stats
lore-solo help
lore-solo uninstall
```

Native installs are the supported path, with release targets of Windows x86_64, glibc Linux x86_64, and macOS arm64. A source checkout carries an intentionally **empty** `lore/site_bundles.json` — it is a placeholder, not a release manifest. The release workflow builds and smoke-tests the per-platform site archives, then generates the pinned manifest inside the release wheel — only that released package can auto-download the setup site (see [docs/solo/RELEASING.md](docs/solo/RELEASING.md)). Passing `setup --site-bundle <zip>` performs integrity and format validation, but without a pinned manifest entry it is **not** release-verified; combine it with `--offline` to avoid downloads. Checkouts can also run the site from their own `web/` build. See the repository's [Actions](https://github.com/starrynight-web/LORE/actions) and [Releases](https://github.com/starrynight-web/LORE/releases) pages for release artifacts.

### Containers (optional)

A container runtime exists for hosts where you would rather keep Lore's toolchain (Node, map dependencies) inside an image. No official image is published — build the local versioned tags yourself:

```bash
docker build --target core -t lore-solo:1.1.0-core .
docker build --target full -t lore-solo:1.1.0-full .
```

The `core` target holds the installed wheel plus map dependencies under the packaged constraints — no Node, npm, or compilers. The `full` target adds Node 22 and the prebuilt setup site. A default build always compiles the wheel and frontend from source and ignores whatever happens to be in `dist/`. Release builds opt in explicitly: place the verified artifacts under `dist/` (`dist/lore_solo-*.whl`, `dist/release_constraints.txt`, `dist/site/lore-site-<version>-linux-amd64.zip`) and pass `--build-arg LORE_RELEASE_ARTIFACTS=1`.

Run Lore inside the image with exactly two writable bind mounts — a workspace and a persona library, both of which must exist:

```bash
lore-solo container setup --image lore-solo:1.1.0-full --workspace ~/code/app --library ~/.local/share/lore --port 3000
lore-solo container map   --image lore-solo:1.1.0-core --workspace ~/code/app --library ~/.local/share/lore
```

Only those two directories cross the boundary — no home directory, socket, or other host paths — and the setup page is published on `127.0.0.1` only.

### Conference rehearsal

For a demo or talk, keep everything local and rehearsed:

- Prepare the approved fixture ahead of time: a project folder with `examples/persona-pack/.lore` copied in — stable personas and skills, no provider key and no model calls required for the core flow.
- Show `lore-solo context "<task>" --json` returning skill summaries and a `decision_id`, `lore-solo skill get <id> --json` returning the full body, then `lore-solo decision log <decision_id> "<outcome>" --rule-id <id> --json` for the receipt. Receipts prove which skills were served and cited — they are not a code-compliance verdict.
- With no map, `lore-solo map status` reports `unavailable` and retrieval keeps working — that is the fallback story. With map support, run `lore-solo map build` on a small fixture first; the map goes stale when sources change and the status says so honestly.
- Precache everything you can: install the wheel into an isolated env, prebuild the site bundle (`scripts/build_site_bundle.py`), and run `setup --site-bundle <zip> --offline` so nothing downloads.

`connect` writes always-on standing rules (`AGENTS.md`, `.agents/rules/lore.md`, `.cursor/rules/lore.mdc`, `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `.github/copilot-instructions.md`) and the `lore-solo` Agent Skill (`SKILL.md`) for your project and installed editors.

From a clone, the same commands are:

```bash
git clone https://github.com/starrynight-web/LORE.git lore-solo
cd lore-solo
./scripts/lore-solo doctor
./scripts/lore-solo install
./scripts/lore-solo setup
./scripts/lore-solo connect
./scripts/lore-solo uninstall
```

On Windows, from that clone:

```powershell
.\scripts\lore-solo.ps1 doctor
.\scripts\lore-solo.ps1 install
.\scripts\lore-solo.ps1 setup
.\scripts\lore-solo.ps1 connect
.\scripts\lore-solo.ps1 uninstall
```

The agent calls Lore from any project. A project with its own `.lore` directory uses that. Every other project uses the personas saved from setup.

`examples/persona-pack` is a small project with a frontend persona, a backend persona, and a codebase map.

## What the agent receives

1. Run `lore-solo context "<task description>" --json` once at the start of a coding task (with optional `--persona` or `--file-path`). It returns matching personas, skill summaries, active conventions, conflicts, `decision_id`, and advisory file suggestions.
2. Run `lore-solo skill get <id> [<id> ...] --json` (or `lore-solo convention get <id> ... --json`) when a summary is insufficient. Multiple IDs can be batched in a single call.
3. Run `lore-solo map status|locate|explain|path` when codebase relationships need clarification.
4. When finished, run `lore-solo decision log <decision_id> "<one-line outcome>" --rule-id <id> [<id> ...] --json` to record the citation receipt.

Lore Solo’s product promise is **better-guided work**, not guaranteed token savings. See [docs/solo/QUALITY_PLAN.md](docs/solo/QUALITY_PLAN.md).

## Development

```bash
uv sync --frozen --extra dev --extra map
uv run --frozen ruff check lore
uv run --frozen mypy
uv run --frozen pytest
```

`lore/core` reads and writes the `.lore/` Markdown files and Graphify maps. `lore/services/` provides shared operations for the CLI and the Django + Next.js setup dashboard (`lore/setup/` and `web/`). `schemas/lore.result.v1.json` is the answer envelope.

## Documentation

| Document | Contents |
| --- | --- |
| [docs/solo/FLOW.md](docs/solo/FLOW.md) | Visual flow: user, agent, CLI, and API wiring |
| [docs/solo/HOW_IT_WORKS.md](docs/solo/HOW_IT_WORKS.md) | How the solo slice runs |
| [docs/solo/QUALITY_PLAN.md](docs/solo/QUALITY_PLAN.md) | Plain-language quality promise and bake-off |
| [docs/solo/INTENSIVE_BENCHMARK_PLAN.md](docs/solo/INTENSIVE_BENCHMARK_PLAN.md) | Intensive 2×3 multi-sector benchmark design |
| [docs/solo/INTENSIVE_BENCHMARK_RESULTS.md](docs/solo/INTENSIVE_BENCHMARK_RESULTS.md) | Intensive 2×3 benchmark results (`agy` + Gemini 4 Hydrogen) |
| [docs/solo/UI.md](docs/solo/UI.md) | Setup site pages and how to change them |
| [docs/solo/TASKLIST.md](docs/solo/TASKLIST.md) | Build record and the current shape |
| [docs/solo/HOSTING.md](docs/solo/HOSTING.md) | Solo vs Enterprise tiers and what a later host would sync |
| [docs/solo/GOVERNANCE.md](docs/solo/GOVERNANCE.md) | Content-trust layer: scans, approval, freshness |
| [docs/solo/RELEASING.md](docs/solo/RELEASING.md) | How a release is produced and what ships |
| [docs/solo/DEPENDENCY_AUDIT.md](docs/solo/DEPENDENCY_AUDIT.md) | Dependency audit record and how to repeat it |
| [docs/ide/README.md](docs/ide/README.md) | Connecting Lore Solo to Cursor, VS Code, Antigravity, Claude, Codex, Devin |
| [CHANGELOG.md](CHANGELOG.md) | Release notes |
| [docs/LORE_OVERVIEW.md](docs/LORE_OVERVIEW.md) | Historical: original Congress / Go-era product overview |
| [docs/LORE_ARCHITECTURE.md](docs/LORE_ARCHITECTURE.md) | Historical: original Congress / Go-era architecture spec |
| [docs/PROJECT_REQUIREMENTS.md](docs/PROJECT_REQUIREMENTS.md) | Historical: original Congress / Go-era requirements |
| [docs/PROJECT_CHARTER.md](docs/PROJECT_CHARTER.md) | Historical: original Congress / Go-era charter and milestones |

## License

[MIT](LICENSE)
