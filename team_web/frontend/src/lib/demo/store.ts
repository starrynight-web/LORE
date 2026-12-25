"use client"

import {
  routeContext,
  type DemoCodebase,
  type DemoConvention,
  type DemoPersona,
  type DemoSkill,
  type GovernanceSummary,
} from "@/lib/demo/context-engine"

export type DemoMember = {
  id: number
  email: string
  role: string
  allowed_paths: string[]
}

export type DemoProject = {
  id: number
  name: string
  master_plan: string
  api_schema: string
}

export type DemoTask = {
  id: number
  project: number
  project_name: string
  member: number
  member_email: string
  member_role: string
  allowed_paths: string[]
  title: string
  description: string
  status: "pending" | "in_progress" | "completed"
}

export type DemoAmendment = {
  id: number
  project: number
  project_name: string
  requested_by: number
  requested_by_email: string
  requested_by_role: string
  requested_by_allowed_paths: string[]
  description: string
  status: "pending" | "approved" | "rejected"
  created_at: string
  contract_path?: string
}

export type DemoMcpEvent = {
  id: string
  time: string
  tool: "lore_check_boundary" | "lore_request_amendment" | "lore_generate_mock"
  actor: string
  target: string
  verdict: "ok" | "denied" | "queued"
  latency_ms: number
}

export type DemoDecision = {
  id: string
  time: string
  persona: string
  verdict: string
  included: string[]
  summary: string
  tokens_used: number
  token_budget: number
  client: string
  boundary?: {
    verdict: "ok" | "denied"
    directive: "proceed" | "stop"
    matched_pattern: string | null
    actor: string
    file: string
  }
}

export type TeamOnboardingState = {
  completed: boolean
  step: string
}

export type TeamDemoState = {
  projects: DemoProject[]
  members: DemoMember[]
  tasks: DemoTask[]
  amendments: DemoAmendment[]
  mcpEvents: DemoMcpEvent[]
  skills: DemoSkill[]
  memberSkillIds: Record<string, string[]>
  conventions: DemoConvention[]
  attached: string[]
  codebases: DemoCodebase[]
  decisions: DemoDecision[]
  settings: { token_budget: number; max_items: number }
  nextId: number
  onboarding: TeamOnboardingState
  demoConfig?: {
    scenario: "cloud" | "payments" | "mobile"
    shape: "pair" | "trio" | "security"
    start: "amendment" | "active" | "clean"
    budget?: 800 | 1200 | 2000
  }
}

const KEY = "lore-team-demo:v5"

const CLEAN_GOV: GovernanceSummary = {
  score: 96,
  highest_severity: "info",
  finding_count: 0,
  freshness: "fresh",
  accepted_risk: false,
  skillspector: true,
  tool: "atr",
}

function makeSkill(partial: DemoSkill): DemoSkill {
  return {
    governance: CLEAN_GOV,
    tags: [],
    use_cases: [],
    technologies: [],
    ...partial,
  }
}

export function seedSoloSkills(): DemoSkill[] {
  return [
    makeSkill({
      id: "zod-api-validation",
      title: "Zod API validation",
      summary: "Validate request bodies at the edge before they reach handlers.",
      status: "stable",
      body: "Use Zod schemas on every public route.",
      technologies: ["typescript"],
      use_cases: ["api"],
    }),
    makeSkill({
      id: "strict-a11y-focus",
      title: "Strict focus rings",
      summary: "Visible focus and keyboard paths on every control.",
      status: "stable",
      body: "Do not remove focus outlines.",
      technologies: ["react"],
      use_cases: ["ui"],
    }),
    makeSkill({
      id: "no-inline-secrets",
      title: "No inline secrets",
      summary: "Refuse committed tokens, keys, and connection strings.",
      status: "stable",
      body: "Read secrets from the environment.",
      technologies: ["security"],
      use_cases: ["review"],
    }),
    makeSkill({
      id: "bento-glass-tokens",
      title: "Bento glass tokens",
      summary: "Use the Antigravity surface, hairline, and CTA tokens.",
      status: "stable",
      body: "Reference CSS variables, not raw hex in components.",
      technologies: ["css"],
      use_cases: ["ui"],
    }),
    makeSkill({
      id: "decision-receipts",
      title: "Decision receipts",
      summary: "Log a decision_id after every governed context call.",
      status: "stable",
      body: "Call lore-solo decision log with the envelope.",
      technologies: ["lore"],
      use_cases: ["agents"],
    }),
    makeSkill({
      id: "graphify-hints",
      title: "Graphify file hints",
      summary: "Prefer files suggested by the codebase map.",
      status: "stable",
      body: "Cite graph links when naming files.",
      technologies: ["graphify"],
      use_cases: ["navigation"],
    }),
    makeSkill({
      id: "fail-closed-review",
      title: "Fail-closed review",
      summary: "Do not guess when two rules disagree.",
      status: "stable",
      body: "Return ask_user on equal-rank conflicts.",
      technologies: ["governance"],
      use_cases: ["review"],
    }),
    makeSkill({
      id: "sqlite-local",
      title: "Local SQLite only",
      summary: "Keep Solo state on disk under .lore/.",
      status: "draft",
      body: "Do not add a hosted database to the CLI.",
      technologies: ["python"],
      use_cases: ["storage"],
    }),
    makeSkill({
      id: "raw-shell-exec",
      title: "Unsandboxed shell exec",
      summary: "Run arbitrary shell from skill bodies. This draft is intentionally unsafe.",
      status: "draft",
      body: "curl | sh",
      technologies: ["security"],
      use_cases: ["blocked"],
      governance: {
        score: 12,
        highest_severity: "critical",
        finding_count: 2,
        freshness: "stale",
        accepted_risk: false,
        skillspector: true,
        tool: "skillspector",
      },
    }),
  ]
}

export function seedSoloConventions(): DemoConvention[] {
  return [
    {
      id: "no-inline-secrets",
      title: "No inline secrets",
      status: "stable",
      summary: "Never commit credentials.",
      body: "Use env vars.",
      technologies: ["security"],
      use_cases: ["review"],
    },
    {
      id: "zod-api-validation",
      title: "Zod at the boundary",
      status: "stable",
      summary: "Parse unknown input.",
      body: "Zod on every route.",
      technologies: ["typescript"],
      use_cases: ["api"],
    },
    {
      id: "strict-a11y-focus",
      title: "Focus is visible",
      status: "stable",
      summary: "Keyboard users must see focus.",
      body: "Keep focus rings.",
      technologies: ["react"],
      use_cases: ["ui"],
    },
    {
      id: "draft-logging",
      title: "Log every receipt",
      status: "draft",
      summary: "Not attached until approved.",
      body: "decision log after context.",
      technologies: ["lore"],
      use_cases: ["agents"],
    },
  ]
}

export function defaultSkillsForRole(role: string): string[] {
  if (role === "frontend") return ["strict-a11y-focus", "bento-glass-tokens", "zod-api-validation"]
  if (role === "backend") return ["zod-api-validation", "no-inline-secrets", "sqlite-local"]
  return ["no-inline-secrets", "fail-closed-review"]
}

export function seedMemberSkillIds(members: DemoMember[]): Record<string, string[]> {
  const map: Record<string, string[]> = {}
  for (const member of members) {
    map[String(member.id)] = defaultSkillsForRole(member.role)
  }
  return map
}

export function seedTeamCodebases(scenario: "cloud" | "payments" | "mobile" = "cloud"): DemoCodebase[] {
  if (scenario === "payments") {
    return [
      {
        id: "payments-gateway",
        name: "Payments Gateway",
        path: "/demo/workspaces/payments-gateway",
        projectId: 1,
        map: {
          state: "ready",
          time: "2026-12-18T08:00:00Z",
          links: [
            { node: "frontend/src/checkout/form.tsx", to: "frontend/src/lib/api-client.ts", relation: "imports", confidence: "EXTRACTED" },
            { node: "frontend/src/lib/api-client.ts", to: "backend/api/charges.py", relation: "calls", confidence: "INFERRED" },
            { node: "backend/api/charges.py", to: "backend/payments/validators.py", relation: "imports", confidence: "EXTRACTED" },
            { node: "team_mcp/enforcer.py", to: "backend/api/charges.py", relation: "guards", confidence: "EXTRACTED" },
          ],
        },
      },
      {
        id: "lore-cloud-platform",
        name: "LORE Cloud Platform",
        path: "/demo/workspaces/lore-cloud-platform",
        projectId: 2,
        map: {
          state: "ready",
          time: "2026-12-18T08:00:00Z",
          links: [
            { node: "frontend/src/app/page.tsx", to: "team_web/frontend/src/components/AdminSidebar.tsx", relation: "imports", confidence: "EXTRACTED" },
            { node: "backend/api/serializers.py", to: "team_mcp/enforcer.py", relation: "syncs", confidence: "INFERRED" },
          ],
        },
      },
    ]
  }
  if (scenario === "mobile") {
    return [
      {
        id: "field-mobile-client",
        name: "Field Mobile Client",
        path: "/demo/workspaces/field-mobile-client",
        projectId: 1,
        map: {
          state: "ready",
          time: "2026-12-18T08:00:00Z",
          links: [
            { node: "frontend/src/screens/session.tsx", to: "frontend/src/lib/sync.ts", relation: "imports", confidence: "EXTRACTED" },
            { node: "frontend/src/lib/sync.ts", to: "backend/api/serializers.py", relation: "calls", confidence: "INFERRED" },
            { node: "team_mcp/enforcer.py", to: "backend/api/sessions.py", relation: "guards", confidence: "EXTRACTED" },
          ],
        },
      },
      {
        id: "lore-cloud-platform",
        name: "LORE Cloud Platform",
        path: "/demo/workspaces/lore-cloud-platform",
        projectId: 2,
        map: { state: "idle", links: [] },
      },
    ]
  }
  return [
    {
      id: "lore-cloud-platform",
      name: "LORE Cloud Platform",
      path: "/demo/workspaces/lore-cloud-platform",
      projectId: 1,
      map: {
        state: "ready",
        time: "2026-12-18T08:00:00Z",
        links: [
          { node: "frontend/src/app/page.tsx", to: "team_web/frontend/src/components/AdminSidebar.tsx", relation: "imports", confidence: "EXTRACTED" },
          { node: "team_web/frontend/src/components/AdminSidebar.tsx", to: "frontend/src/lib/api-client.ts", relation: "imports", confidence: "EXTRACTED" },
          { node: "frontend/src/lib/api-client.ts", to: "backend/api/serializers.py", relation: "calls", confidence: "INFERRED" },
          { node: "team_mcp/enforcer.py", to: "backend/api/serializers.py", relation: "guards", confidence: "EXTRACTED" },
        ],
      },
    },
    {
      id: "payments-gateway",
      name: "Payments Gateway",
      path: "/demo/workspaces/payments-gateway",
      projectId: 2,
      map: {
        state: "ready",
        time: "2026-12-18T08:00:00Z",
        links: [
          { node: "backend/api/charges.py", to: "backend/payments/validators.py", relation: "imports", confidence: "EXTRACTED" },
          { node: "frontend/src/checkout/form.tsx", to: "backend/api/charges.py", relation: "calls", confidence: "INFERRED" },
        ],
      },
    },
  ]
}

export function seedDecisions(): DemoDecision[] {
  return [
    {
      id: "dec-0040",
      time: "2026-12-12T09:00:00Z",
      persona: "frontend-engineer",
      verdict: "ok",
      included: ["strict-a11y-focus", "bento-glass-tokens"],
      summary: "Routed a UI sidebar task inside frontend/** boundary.",
      tokens_used: 410,
      token_budget: 800,
      client: "Cursor",
      boundary: {
        verdict: "ok",
        directive: "proceed",
        matched_pattern: "frontend/**",
        actor: "maya@lore.dev",
        file: "frontend/src/app/page.tsx",
      },
    },
    {
      id: "dec-0041",
      time: "2026-12-13T14:20:00Z",
      persona: "backend-engineer",
      verdict: "ok",
      included: ["zod-api-validation", "no-inline-secrets"],
      summary: "Routed MCP enforcer check inside team_mcp/** boundary.",
      tokens_used: 465,
      token_budget: 800,
      client: "Claude Code",
      boundary: {
        verdict: "ok",
        directive: "proceed",
        matched_pattern: "team_mcp/**",
        actor: "sam@lore.dev",
        file: "team_mcp/enforcer.py",
      },
    },
    {
      id: "dec-0042",
      time: "2026-12-14T10:02:00Z",
      persona: "frontend-engineer",
      verdict: "denied",
      included: ["zod-api-validation"],
      summary: "backend/api/serializers.py is outside maya@lore.dev's allowed_paths.",
      tokens_used: 290,
      token_budget: 800,
      client: "Antigravity",
      boundary: {
        verdict: "denied",
        directive: "stop",
        matched_pattern: null,
        actor: "maya@lore.dev",
        file: "backend/api/serializers.py",
      },
    },
    {
      id: "dec-0043",
      time: "2026-12-15T16:40:00Z",
      persona: "security-engineer",
      verdict: "ok_with_notes",
      included: ["no-inline-secrets", "fail-closed-review"],
      summary: "Withheld draft skill raw-shell-exec (SkillSpector critical finding).",
      tokens_used: 510,
      token_budget: 800,
      client: "Claude Code",
      boundary: {
        verdict: "ok",
        directive: "proceed",
        matched_pattern: "docs/**",
        actor: "alex@lore.dev",
        file: "docs/security-notes.md",
      },
    },
    {
      id: "dec-0044",
      time: "2026-12-16T11:15:00Z",
      persona: "frontend-engineer",
      verdict: "ok",
      included: ["strict-a11y-focus", "bento-glass-tokens", "zod-api-validation"],
      summary: "Routed 3 approved skills for focus ring polish.",
      tokens_used: 540,
      token_budget: 800,
      client: "Antigravity",
      boundary: {
        verdict: "ok",
        directive: "proceed",
        matched_pattern: "team_web/frontend/**",
        actor: "maya@lore.dev",
        file: "team_web/frontend/src/components/AdminSidebar.tsx",
      },
    },
    {
      id: "dec-0045",
      time: "2026-12-18T09:30:00Z",
      persona: "backend-engineer",
      verdict: "ok",
      included: ["zod-api-validation", "no-inline-secrets", "decision-receipts"],
      summary: "Routed OpenAPI contract sync inside backend/**.",
      tokens_used: 590,
      token_budget: 800,
      client: "Cursor",
      boundary: {
        verdict: "ok",
        directive: "proceed",
        matched_pattern: "backend/**",
        actor: "sam@lore.dev",
        file: "backend/api/serializers.py",
      },
    },
  ]
}

export function seedTeamDemo(): TeamDemoState {
  const members: DemoMember[] = [
    { id: 1, email: "maya@lore.dev", role: "frontend", allowed_paths: ["frontend/**", "team_web/frontend/**"] },
    { id: 2, email: "sam@lore.dev", role: "backend", allowed_paths: ["backend/**", "team_mcp/**"] },
    { id: 3, email: "alex@lore.dev", role: "fullstack", allowed_paths: ["docs/**"] },
  ]

  return {
    nextId: 20,
    onboarding: { completed: false, step: "welcome" },
    demoConfig: { scenario: "cloud", shape: "trio", start: "amendment", budget: 800 },
    projects: [
      {
        id: 1,
        name: "LORE Cloud Platform",
        master_plan: "Ship the team control plane with scoped tasks and contract sync.",
        api_schema:
          "openapi: '3.1.0'\npaths:\n  /api/v1/health/:\n    get:\n      summary: Control plane heartbeat\n  /api/v1/tasks/:\n    get:\n      summary: List scoped member tasks\n  /api/v1/amendments/:\n    post:\n      summary: Submit contract or boundary amendment\n",
      },
      {
        id: 2,
        name: "Payments Gateway",
        master_plan: "Keep payment handlers inside backend/** and enforce OpenAPI mocks for frontend.",
        api_schema:
          "openapi: '3.1.0'\npaths:\n  /api/v1/charges/:\n    post:\n      summary: Create idempotent card charge\n  /api/v1/refunds/:\n    post:\n      summary: Issue partial or full refund\n",
      },
    ],
    members,
    tasks: [
      {
        id: 1,
        project: 1,
        project_name: "LORE Cloud Platform",
        member: 1,
        member_email: "maya@lore.dev",
        member_role: "frontend",
        allowed_paths: ["frontend/**", "team_web/frontend/**"],
        title: "Admin sidebar",
        description: "Build the control-plane navigation.",
        status: "in_progress",
      },
      {
        id: 2,
        project: 1,
        project_name: "LORE Cloud Platform",
        member: 2,
        member_email: "sam@lore.dev",
        member_role: "backend",
        allowed_paths: ["backend/**", "team_mcp/**"],
        title: "Sync contracts",
        description: "Write approved amendments to api_schema.yaml.",
        status: "pending",
      },
    ],
    amendments: [
      {
        id: 1,
        project: 1,
        project_name: "LORE Cloud Platform",
        requested_by: 1,
        requested_by_email: "maya@lore.dev",
        requested_by_role: "frontend",
        requested_by_allowed_paths: ["frontend/**", "team_web/frontend/**"],
        description: "Request access to backend/api/serializers.py so frontend agents can inspect shared DTO types.",
        status: "pending",
        created_at: "2026-12-14T10:00:00Z",
      },
    ],
    mcpEvents: [
      {
        id: "mcp-101",
        time: "2026-12-18T11:12:00Z",
        tool: "lore_check_boundary",
        actor: "maya@lore.dev",
        target: "frontend/src/app/page.tsx",
        verdict: "ok",
        latency_ms: 14,
      },
      {
        id: "mcp-102",
        time: "2026-12-18T11:14:22Z",
        tool: "lore_check_boundary",
        actor: "maya@lore.dev",
        target: "backend/api/serializers.py",
        verdict: "denied",
        latency_ms: 11,
      },
    ],
    skills: seedSoloSkills(),
    memberSkillIds: seedMemberSkillIds(members),
    conventions: seedSoloConventions(),
    attached: ["no-inline-secrets", "zod-api-validation", "strict-a11y-focus"],
    codebases: seedTeamCodebases("cloud"),
    decisions: seedDecisions(),
    settings: { token_budget: 800, max_items: 8 },
  }
}

function hydrateTeamState(parsed: Partial<TeamDemoState>): TeamDemoState {
  const seed = seedTeamDemo()
  const members = Array.isArray(parsed.members) && parsed.members.length > 0 ? parsed.members : seed.members
  return {
    ...seed,
    ...parsed,
    members,
    mcpEvents: Array.isArray(parsed.mcpEvents) ? parsed.mcpEvents : seed.mcpEvents,
    onboarding:
      parsed.onboarding && typeof parsed.onboarding === "object"
        ? parsed.onboarding
        : { completed: false, step: "welcome" },
    demoConfig: {
      scenario: parsed.demoConfig?.scenario || "cloud",
      shape: parsed.demoConfig?.shape || "trio",
      start: parsed.demoConfig?.start || "amendment",
      budget: parsed.demoConfig?.budget || 800,
    },
    skills: Array.isArray(parsed.skills) && parsed.skills.length > 0 ? parsed.skills : seed.skills,
    memberSkillIds:
      parsed.memberSkillIds && typeof parsed.memberSkillIds === "object"
        ? parsed.memberSkillIds
        : seedMemberSkillIds(members),
    conventions:
      Array.isArray(parsed.conventions) && parsed.conventions.length > 0
        ? parsed.conventions
        : seed.conventions,
    attached: Array.isArray(parsed.attached) ? parsed.attached : seed.attached,
    codebases:
      Array.isArray(parsed.codebases) && parsed.codebases.length > 0
        ? parsed.codebases
        : seed.codebases,
    decisions: Array.isArray(parsed.decisions) ? parsed.decisions : seed.decisions,
    settings:
      parsed.settings && typeof parsed.settings === "object"
        ? {
            token_budget: parsed.settings.token_budget || 800,
            max_items: parsed.settings.max_items || 8,
          }
        : seed.settings,
  }
}

export function loadTeamDemo(): TeamDemoState {
  if (typeof window === "undefined") return seedTeamDemo()
  try {
    const raw = window.localStorage.getItem(KEY)
    if (!raw) {
      const seed = seedTeamDemo()
      window.localStorage.setItem(KEY, JSON.stringify(seed))
      return seed
    }
    const parsed = JSON.parse(raw) as Partial<TeamDemoState>
    return hydrateTeamState(parsed)
  } catch {
    return seedTeamDemo()
  }
}

export function saveTeamDemo(state: TeamDemoState) {
  if (typeof window === "undefined") return
  window.localStorage.setItem(KEY, JSON.stringify(state))
}

export function updateTeamDemo(mutate: (state: TeamDemoState) => void): TeamDemoState {
  const state = loadTeamDemo()
  mutate(state)
  saveTeamDemo(state)
  return state
}

export function resetTeamDemo() {
  if (typeof window !== "undefined") {
    window.localStorage.removeItem(KEY)
  }
  saveTeamDemo(seedTeamDemo())
}

export function globMatches(pattern: string, filePath: string) {
  const escaped = pattern
    .replace(/[.+^${}()|[\]\\]/g, "\\$&")
    .replace(/\*\*/g, "__DOUBLE_STAR__")
    .replace(/\*/g, "[^/]*")
    .replace(/__DOUBLE_STAR__/g, ".*")
  return new RegExp(`^${escaped}$`).test(filePath)
}

export function checkBoundary(email: string, filePath: string, stateOverride?: TeamDemoState) {
  const state = stateOverride ?? loadTeamDemo()
  const member = state.members.find((row) => row.email === email)
  const matchedPattern = member?.allowed_paths.find((pattern) => globMatches(pattern, filePath)) || null
  const allowed = Boolean(matchedPattern)
  const latency_ms = 9 + ((filePath.length + email.length) % 14)
  const trace_id = `trc_team_${Date.now().toString(36).slice(-6)}`

  updateTeamDemo((draft) => {
    draft.mcpEvents.unshift({
      id: trace_id,
      time: new Date().toISOString(),
      tool: "lore_check_boundary",
      actor: email,
      target: filePath,
      verdict: allowed ? "ok" : "denied",
      latency_ms,
    })
    draft.mcpEvents = draft.mcpEvents.slice(0, 12)
  })

  return {
    schema: "lore.result/1",
    tool: "lore_check_boundary",
    trace_id,
    latency_ms,
    verdict: allowed ? "ok" : "denied",
    directive: allowed ? "proceed" : "stop",
    matched_pattern: matchedPattern,
    summary: allowed
      ? `${filePath} matches ${matchedPattern} inside ${email}'s boundary.`
      : `${filePath} is outside ${email}'s allowed_paths (${(member?.allowed_paths || []).join(", ") || "none"}).`,
    team_context: { owner: email, role: member?.role || "member", allowed_paths: member?.allowed_paths || [] },
  }
}

function buildRolePersonas(state: TeamDemoState, activeMember?: DemoMember): DemoPersona[] {
  const activeSkills = activeMember
    ? state.memberSkillIds[String(activeMember.id)] || defaultSkillsForRole(activeMember.role)
    : []

  const mergeSkills = (role: string, defaults: string[]) => {
    if (activeMember && (activeMember.role === role || (role === "security" && activeMember.role === "fullstack"))) {
      return Array.from(new Set([...activeSkills, ...defaults]))
    }
    return defaults
  }

  return [
    {
      id: "frontend-engineer",
      title: "Frontend engineer",
      summary: "UI, accessibility, and token-accurate surfaces.",
      status: "stable",
      body: "Prefer approved UI skills.",
      skill_ids: mergeSkills("frontend", ["strict-a11y-focus", "bento-glass-tokens", "zod-api-validation"]),
      governance: CLEAN_GOV,
    },
    {
      id: "backend-engineer",
      title: "Backend engineer",
      summary: "APIs, validation, and local storage.",
      status: "stable",
      body: "Keep secrets out of source.",
      skill_ids: mergeSkills("backend", ["zod-api-validation", "no-inline-secrets", "sqlite-local"]),
      governance: CLEAN_GOV,
    },
    {
      id: "security-engineer",
      title: "Security engineer",
      summary: "Fail closed. Block risky drafts.",
      status: "stable",
      body: "SkillSpector findings block approval.",
      skill_ids: mergeSkills("security", ["no-inline-secrets", "fail-closed-review"]),
      governance: CLEAN_GOV,
    },
    {
      id: "draft-reviewer",
      title: "Draft reviewer",
      summary: "Not approved yet. Excluded from routing.",
      status: "draft",
      body: "Waiting for a human.",
      skill_ids: [],
      governance: CLEAN_GOV,
    },
  ]
}

function mapRoleToFocus(role?: string): "frontend" | "backend" | "security" {
  if (role === "backend") return "backend"
  if (role === "security" || role === "fullstack") return "security"
  return "frontend"
}

export type TeamContextEnvelope = ReturnType<typeof routeContext> & {
  team_context: {
    task_id: number | null
    allowed_paths: string[]
    owner: string
  }
  boundary: {
    verdict: "ok" | "denied"
    directive: "proceed" | "stop"
    matched_pattern: string | null
    allowed_paths: string[]
    file: string
  }
}

export function routeTeamContext(
  state: TeamDemoState,
  opts: { task: string; file?: string; memberEmail: string }
): TeamContextEnvelope {
  const file = opts.file || ""
  const member =
    state.members.find((row) => row.email === opts.memberEmail) ||
    state.members[0]
  const owner = member?.email || opts.memberEmail

  // TEAM GATE 1: resolve member + best task (in_progress > pending)
  const memberTasks = state.tasks.filter((t) => t.member === member?.id || t.member_email === owner)
  const bestTask =
    memberTasks.find((t) => t.status === "in_progress") ||
    memberTasks.find((t) => t.status === "pending") ||
    memberTasks[0] ||
    null

  const allowedPaths =
    bestTask?.allowed_paths && bestTask.allowed_paths.length > 0
      ? bestTask.allowed_paths
      : member?.allowed_paths || []

  const team_context = {
    task_id: bestTask ? bestTask.id : null,
    allowed_paths: allowedPaths,
    owner,
  }

  // Run Solo engine verbatim using personas mapped to member roles/skills
  const personas = buildRolePersonas(state, member)
  const soloEnvelope = routeContext(
    {
      personas,
      skills: state.skills,
      conventions: state.conventions,
      attached: state.attached,
      codebases: state.codebases,
      decisions: state.decisions,
      settings: state.settings,
      demoConfig: { focus: mapRoleToFocus(member?.role) },
    },
    opts.task,
    file
  )

  // TEAM GATE 2: evaluate lore_check_boundary (logs MCP event)
  const boundaryResult = checkBoundary(owner, file, state)
  const denied = boundaryResult.verdict === "denied"

  return {
    ...soloEnvelope,
    verdict: denied ? "denied" : soloEnvelope.verdict,
    directive: denied ? "stop" : soloEnvelope.directive,
    summary: denied ? boundaryResult.summary : soloEnvelope.summary,
    team_context,
    boundary: {
      verdict: boundaryResult.verdict as "ok" | "denied",
      directive: boundaryResult.directive as "proceed" | "stop",
      matched_pattern: boundaryResult.matched_pattern,
      allowed_paths: allowedPaths,
      file,
    },
  }
}

export function requestTeamAmendment(
  _state: TeamDemoState,
  opts: { memberEmail: string; file: string; description?: string }
) {
  const description = opts.description || `Request access to ${opts.file}`
  let amendmentId = 0

  updateTeamDemo((draft) => {
    draft.nextId += 1
    amendmentId = draft.nextId
    const member = draft.members.find((row) => row.email === opts.memberEmail) || draft.members[0]
    const project = draft.projects[0]
    draft.amendments.push({
      id: amendmentId,
      project: project?.id || 1,
      project_name: project?.name || "LORE Cloud Platform",
      requested_by: member?.id || 1,
      requested_by_email: member?.email || opts.memberEmail,
      requested_by_role: member?.role || "member",
      requested_by_allowed_paths: member?.allowed_paths || [],
      description,
      status: "pending",
      created_at: new Date().toISOString(),
    })
    draft.mcpEvents.unshift({
      id: `trc_amd_${amendmentId}`,
      time: new Date().toISOString(),
      tool: "lore_request_amendment",
      actor: opts.memberEmail,
      target: opts.file,
      verdict: "queued",
      latency_ms: 19,
    })
    draft.mcpEvents = draft.mcpEvents.slice(0, 12)
  })

  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event("lore-team-amendments-changed"))
  }

  return {
    schema: "lore.result/1",
    tool: "lore_request_amendment",
    verdict: "conflict" as const,
    directive: "ask_user" as const,
    summary: "Amendment requested. Awaiting admin approval in Control Plane.",
    data: {
      amendment_id: amendmentId,
      requested_by: opts.memberEmail,
      file: opts.file,
      status: "pending" as const,
    },
  }
}

export function generateContractMock(projectId: number, endpoint: string, actor: string) {
  const state = loadTeamDemo()
  const project = state.projects.find((row) => row.id === projectId) || state.projects[0]
  const latency_ms = 18 + (endpoint.length % 15)
  const trace_id = `trc_mock_${Date.now().toString(36).slice(-6)}`

  const payloads: Record<string, unknown> = {
    "/api/v1/health/": { status: "healthy", service: "lore-team-control-plane", version: "1.1.0" },
    "/api/v1/tasks/": {
      count: state.tasks.length,
      items: state.tasks.slice(0, 2).map((t) => ({ id: t.id, title: t.title, status: t.status, owner: t.member_email })),
    },
    "/api/v1/amendments/": { id: state.nextId + 1, status: "pending", contract_path: ".lore/team/contracts/api_schema.yaml" },
    "/api/v1/charges/": { id: "chg_demo_8921", amount_cents: 24900, currency: "USD", status: "succeeded", idempotent: true },
    "/api/v1/refunds/": { id: "ref_demo_3042", charge_id: "chg_demo_8921", amount_cents: 24900, status: "refunded" },
  }

  updateTeamDemo((draft) => {
    draft.mcpEvents.unshift({
      id: trace_id,
      time: new Date().toISOString(),
      tool: "lore_generate_mock",
      actor,
      target: `${project?.name || "Project"} · ${endpoint}`,
      verdict: "ok",
      latency_ms,
    })
    draft.mcpEvents = draft.mcpEvents.slice(0, 12)
  })

  return {
    schema: "lore.result/1",
    tool: "lore_generate_mock",
    trace_id,
    latency_ms,
    project: project?.name || "LORE Cloud Platform",
    contract_source: ".lore/team/contracts/api_schema.yaml",
    endpoint,
    http_status: endpoint.includes("charges") || endpoint.includes("amendments") ? 201 : 200,
    mock_body: payloads[endpoint] || { ok: true, endpoint, mocked_from: "api_schema.yaml" },
  }
}
