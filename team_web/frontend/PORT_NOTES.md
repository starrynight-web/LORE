# LORE Team Playground Port Notes

Reconnaissance notes for bringing `team_web/frontend` (`/demo/team/playground`) to 1:1 visual and mechanical parity with `../LORE-solo/web` (`/demo/solo/playground`), while preserving Team governance gates (`allowed_paths` boundaries, `lore_check_boundary`, `lore_request_amendment`, and the approve -> boundary-widening closed loop).

---

## 1. Routing & Deployment Context

- `main:web/next.config.ts` proxies `/demo/team/:path*` to `TEAM_DEMO_ORIGIN` (`team_web/frontend` built with `NEXT_PUBLIC_BASE_PATH=/demo/team` and `NEXT_PUBLIC_DEMO_MODE=true`).
- Creating `team_web/frontend/src/app/playground/page.tsx` exposes `/demo/team/playground` live with zero routing changes on `main`.
- Existing `/admin/*` routes (including `/admin/playground`, `/admin/members`, `/admin/tasks`, `/admin/amendments`, `/admin/projects`, `/admin/connect`) and non-demo local mode (`NEXT_PUBLIC_DEMO_MODE !== "true"`) must continue working untouched.

---

## 2. Reference (`../LORE-solo/web`) vs Working (`team_web/frontend`) Inventory

### Reference files (`LORE-solo/web`)
- `app/playground/page.tsx`: Two-column grid; left card (scenario chips, task textarea, target file input, CLI command panel with `schema: lore.agent/1`, `Run context` + `Log receipt` + `View in Decisions ->` buttons) + `Recent playground runs` history card (max 5); right card (`Execution & envelope`, 4-step live pipeline staggered at 210ms with `runIdRef` cancellation, persona/budget gradient bar, Included skills / Withheld drafts 2-column grid, Conventions + Map hints row, raw JSON `<pre>` max-h 340px, idle dashed card).
- `lib/demo/context-engine.ts`: Deterministic `routeContext(state, task, file)` scoring & packing engine.
- `lib/demo/config.ts`: `SOLO_SCENARIOS`, `SOLO_FOCUSES`, `SOLO_BUDGETS`, `soloPlaygroundPresets`, `applySoloDemoConfig`.
- `lib/demo/seed.ts`: 9 skills (7 stable, 2 drafts including `raw-shell-exec` with SkillSpector `critical`, score `12`, `finding_count: 2`), 4 personas, 2 waiting skills, 4 conventions (3 attached stable + `draft-logging`), 2 codebases (`acme-saas-web` ready, `payments-gateway` idle), 10 historical `DemoDecision` receipts, `settings: { token_budget: 800, max_items: 8 }`.
- `lib/demo/store.ts`: `localStorage` key `lore-solo-demo:v4`.
- `lib/demo/router.ts`: `demoApi` handling `/api/demo/context`, `/api/demo/receipt`, `/api/decisions`, `/api/skills`, `/api/conventions`, `/api/codebases`, `/api/items/:id/approve`, etc.
- `components/{Shell,app-sidebar,page-hero,site-header}.tsx`: Antigravity dark-default demo shell, demo top bar with `Interactive Sandbox · Seeded Data · Local Stack on GitHub` badge, `Configure demo` + `Reset demo`, 260px sidebar (`Lore Solo`, `+ Add skill` CTA, primary nav with `Playground` in demo mode, `Library` group, `Project` group, `Workspaces` dynamic list, bottom `Settings` + theme toggle), mobile header + drawer, framed `--lore-canvas` scrollable container (`max-w-[1280px]`).
- `app/globals.css` & `app/ui-utilities.css`: Full Antigravity + shadcn token system (`--background`, `--card`, `--primary`, `--muted`, `--border`, `--ring`, `--radius`, etc.) with local `@fontsource-variable/plus-jakarta-sans` and `@fontsource/ibm-plex-mono`.

### Working files (`team_web/frontend/src`)
- `lib/demo/store.ts`: `TeamDemoState` (`projects`, `members`, `tasks`, `amendments`, `mcpEvents`, `nextId`, `onboarding`, `demoConfig`), `KEY = "lore-team-demo:v4"`. Includes `globMatches`, `checkBoundary(email, filePath)`, and `generateContractMock(projectId, endpoint, actor)`.
- `lib/demo/config.ts`: `DEFAULT_TEAM_CONFIG` (`cloud`, `trio`, `amendment`), `TEAM_SCENARIOS`, `TEAM_SHAPES`, `TEAM_STARTS`, `applyTeamDemoConfig` (no budget step yet).
- `lib/demo/router.ts`: `demoTeamApi` handling `/onboarding`, `/health`, `/projects`, `/members`, `/tasks`, `/amendments` (including `/amendments/:id/approve/` which parses `extractRequestedPath(row.description)` and pushes the granted glob into `requester.allowed_paths` and matching `task.allowed_paths`, plus appends to `project.api_schema`), and `sync`.
- `components/TeamShell.tsx`, `components/AdminSidebar.tsx`, `components/DemoSetup.tsx`: Custom inline-styled sidebar (`#5f52c4` L badge, manual `lore_theme` localStorage toggle, `Control plane` & `Orchestration` groups), top demo bar in `TeamShell.tsx`, `DemoSetup` wizard (welcome -> scenario -> shape -> start).
- `app/admin/playground/page.tsx`: Existing Boundary & Auto-Mock playground (`checkBoundary` + `generateContractMock` + `Live MCP enforcement log`). Must stay intact as the advanced boundary/auto-mock tool.

---

## 3. Exact Reference Mechanics & Contracts

### (a) Solo `PIPELINE_STEPS` & `routeContext` Scoring / Packing Math

Exact 4 Solo `PIPELINE_STEPS` strings:
1. `"Scanning .lore/ personas for task fit"`
2. `"Running SkillSpector governance gate (blocking drafts & critical findings)"`
3. `"Packing approved skills within token budget"`
4. `"Querying Graphify codebase map for file hints"`

`routeContext(state, task, file)` algorithm:
- **Tokenization**: `words = "${task} ${file}".toLowerCase().split(/[^a-z0-9]+/).filter(w => w && w.length > 1 && !STOP.has(w))`
- **Stopwords (`STOP`)**: `{"the", "a", "an", "to", "for", "and", "or", "of", "in", "on", "with", "add", "fix", "run", "from"}`
- **Approval check**: `status === "stable" || status === "approved"`
- **Persona scoring** (approved personas only):
  - `+2` per word in `words` matched in `${id} ${title} ${summary} ${body}`.toLowerCase()
  - `+4` if `/security|audit|secret|shell|firebase|rule|auth/i.test(task)` and `item.id === "security-engineer"`
  - `+3` if `/api|route|signup|validation|backend|sql|database|payment/i.test(task)` and `item.id === "backend-engineer"`
  - `+4` if `/button|focus|ui|css|layout|bento|token|a11y|component/i.test(task)` and `item.id === "frontend-engineer"`
  - `+2` if `state.demoConfig?.focus === "security" | "backend" | "frontend"` matches the corresponding persona id
  - Pick highest-scoring persona (fallback `approvedPersonas[0]`).
- **Skill scoring** (approved skills only):
  - `wordHits = +2` per word matched in `${id} ${title} ${summary} ${body} ${technologies.join(" ")} ${use_cases.join(" ")}`.toLowerCase()
  - `linked = 1` if `persona.skill_ids.includes(skill.id)` else `0`
  - Keep rows with `score > 0`, sort descending; fallback to all `approvedSkills` if none matched; slice to `state.settings.max_items` (default `8`).
- **Token packing**:
  - Default budget: `800` tokens (`state.settings.token_budget`, configurable to `800 | 1200 | 2000`).
  - Cost per skill: `Math.min(180, 48 + skill.summary.length)`.
  - Greedy pack in score order while `used + cost <= budget` (`break` on overflow).
- **Withheld & Verdict**:
  - `withheld = state.skills.filter(s => !isApproved(s.status))`
  - `hasCriticalBlocked = withheld.some(s => s.governance?.highest_severity === "critical")`
  - Solo `verdict`: `hasCriticalBlocked ? "ok_with_notes" : "ok"`, `directive: "proceed_and_cite"` (in Team, boundary denial overrides top-level `verdict: "denied"`, `directive: "stop"`).
- **Map hints**:
  - Find first codebase with `map.state === "ready"`.
  - If `file` is provided, take connected neighbor nodes (`link.node === file ? link.to : link.node`); else take first 3 `link.node`. Deduplicate `[...(file ? [file] : []), ...relatedFromGraph]`, slice to 4.
- **Savings & Decision ID**:
  - `raw_tokens = 4600`
  - `savings_pct = Math.max(0, Math.round(((4600 - used) / 4600) * 100))`
  - `decision_id = "dec-" + String(state.decisions.length + 100).padStart(4, "0")`

### (b) `lore.agent/1` Envelope Fields

```ts
{
  ok: true,
  schema: "lore.agent/1",
  decision_id: string,         // "dec-0110"
  tool: "context",
  verdict: "ok" | "ok_with_notes" | "denied", // "denied" when Team boundary blocks
  directive: "proceed_and_cite" | "stop",     // "stop" when Team boundary blocks
  summary: string,
  persona: string,
  persona_title: string,
  skills: string[],
  withheld: Array<{
    id: string,
    title: string,
    reason: string,            // "SkillSpector critical finding" | "draft"
    severity: string,
  }>,
  conventions: string[],
  files: string[],
  budget: { limit: number, used: number },
  raw_tokens: number,          // 4600
  savings_pct: number,
  data: {
    decision_id: string,
    persona: string,
    skills: string[],
    conventions: string[],
  },
  // Team extension (added by routeTeamContext):
  team_context?: { task_id: number | null, allowed_paths: string[], owner: string },
  boundary?: {
    verdict: "ok" | "denied",
    directive: "proceed" | "stop",
    matched_pattern: string | null,
    allowed_paths: string[],
    file: string,
  }
}
```

And `lore_request_amendment` returns a `lore.result/1` envelope with `verdict: "conflict"`, `directive: "ask_user"`.

### (c) Missing Dependencies in `team_web/frontend/package.json`

Currently `team_web/frontend` only has `lucide-react`, `next`, `react`, `react-dom`.
Missing from Solo `package.json`:
- `@base-ui/react` (`^1.9.0`)
- `class-variance-authority` (`^0.7.1`)
- `cn` (`^0.5.0`)
- `sonner` (`^2.0.8`)
- `next-themes` (`^0.4.6`)
- `tw-animate-css` (`^1.4.0`)
- `@fontsource-variable/plus-jakarta-sans` (`^5.3.1`)
- `@fontsource/ibm-plex-mono` (`^5.3.2`)

### (d) Team Sidebar Groups vs Solo Sidebar Groups

- **Solo (`app-sidebar.tsx`)**:
  - Brand: `Lore Solo` + Search icon
  - CTA: `+ Add skill` -> `/skills`
  - Primary: `Playground` (demo only -> `/playground`), `Overview` (`/`), `Connect` (`/connect`)
  - `Library`: `Skills Library` (`/skills`), `Personas` (`/personas`), `Conventions` (`/conventions`)
  - `Project`: `Codebase` (`/codebase`), `Decisions` (`/replay`)
  - `Workspaces`: dynamic list of codebases (`/codebase/<id>`)
  - Bottom: `Settings` (`/settings`) + `[Moon | Sun]` segmented theme toggle
- **Team target (`AdminSidebar.tsx`)**:
  - Brand: `Lore Team` + Search icon
  - CTA: `+ New task` -> `/admin/tasks`
  - Primary: `Playground` (demo only -> `/playground`), `Overview` (`/`), `Connect` (`/admin/connect`)
  - `Library`: `Skills Library` (`/skills`), `Members` (`/admin/members`), `Conventions` (`/conventions`)
  - `Project`: `Codebase` (`/codebase`), `Decisions` (`/decisions`)
  - `Orchestration`: `Task assignments` (`/admin/tasks`), `Amendments` (`/admin/amendments` + `Review` badge when pending > 0), plus keeping existing `/admin/projects` and `/admin/playground` reachable (e.g. from Overview / Projects or under Orchestration / Project) so nothing breaks!
  - `Workspaces`: dynamic list of Team projects (`/codebase?project=<id>`)
  - Bottom: `Settings` (`/admin/connect`) + `[Moon | Sun]` segmented theme toggle

### (e) `localStorage` Schema Migration Risks (`v4` -> `v5`)

- Current key: `"lore-team-demo:v4"` containing `projects`, `members`, `tasks`, `amendments`, `mcpEvents`, `nextId`, `onboarding`, `demoConfig`.
- Theme key: `"lore_theme"` (`"dark"` | `"light"`) was read manually in `AdminSidebar.tsx` and `DemoSetup.tsx`; switching to `next-themes` (`key="theme"` by default) requires a one-time migration of `"lore_theme"` so existing user preference isn't lost, while defaulting to `"dark"` in demo mode (`NEXT_PUBLIC_DEMO_MODE === "true"`) and `"system"` locally.
- Bumping demo store key to `"lore-team-demo:v5"` gives a clean fresh seed with `skills`, `memberSkillIds`, `conventions`, `attached`, `codebases`, `decisions`, `settings`, and `demoConfig.budget`. Old `v4` data is safely ignored/superseded; any helper reading `loadTeamDemo()` must guard against missing fields (`skills`, `conventions`, `codebases`, `decisions`, `settings`, `memberSkillIds`) in case partial state is ever stored.

---

## 4. Deliberate Team Additions Beyond Solo Parity

1. **Member impersonation selector** (`src/app/playground/page.tsx`): Dropdown above Task prompt (`maya@lore.dev`, `sam@lore.dev`, `alex@lore.dev` / `rin@lore.dev`) with live `allowed_paths` glob chips.
2. **Team governance pipeline steps** (6 steps): Prepends `"Fetching scoped task context from the Control Plane"` and appends `"Evaluating lore_check_boundary against allowed_paths"` around Solo's 4 verbatim steps, plus conditional 7th step `"Routing lore_request_amendment to the Control Plane"` on denial.
3. **`[CLI | MCP]` command panel tabs**: Default tab is `CLI` (`lore-solo context "..." --file ... --json`, matching Solo on first paint); `MCP` tab shows `lore_check_boundary` and `lore-solo team status`.
4. **Team boundary banner & Request Amendment flow**: Displays `ALLOWED · proceed` or `DENIED · stop` directly under the budget bar; on `DENIED`, offers `"Request amendment"` which emits a `lore.result/1` `conflict` / `ask_user` envelope and links to `/admin/amendments`.
5. **Orchestration sidebar group & Codebase boundary overlay**: Keeps `/admin/projects`, `/admin/tasks`, `/admin/amendments` (with live `Review` badge), and `/admin/playground`, and adds a per-member `ALLOWED` / `DENIED` color overlay on `/codebase`.

---

## 5. Final QA Checklist & Known Limitations

- [x] `npm run build` passes cleanly in demo mode (`NEXT_PUBLIC_DEMO_MODE=true`, `NEXT_PUBLIC_BASE_PATH=/demo/team`) and non-demo local mode.
- [x] `npm run lint` (`eslint-config-next/core-web-vitals` + `typescript`) passes with 0 errors and 0 warnings.
- [x] Deterministic 27-combo matrix (`cloud/payments/mobile` × `pair/trio/security` × `800/1200/2000`) verified: `ALLOWED`, `DENIED`, `SkillSpector` (`ok_with_notes`), `requestTeamAmendment` (`conflict`/`ask_user`), approve -> boundary-widening closed loop, `/receipt` -> `/decisions`, and draft skill approval.
- [x] Accessibility: keyboard focus rings (`--ag-border-focus`), `aria-live="polite"` on pipeline trace & verdict, labeled form controls, `prefers-reduced-motion` honored in CSS and pipeline timing (`0ms` stagger when reduced motion is preferred).
- [x] Known limitation (by design): Demo mode runs an in-browser seeded sandbox (`lore-team-demo:v5` in `localStorage`) with no live network/backend/API calls and retains the `"Interactive Sandbox · Seeded Data · Local Stack on GitHub"` disclosure badge. Local non-demo mode talks to `NEXT_PUBLIC_API_URL` (`http://localhost:8000/api/v1` by default).

