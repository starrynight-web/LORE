"use client"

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
  nextId: number
  onboarding: TeamOnboardingState
  demoConfig?: {
    scenario: "cloud" | "payments" | "mobile"
    shape: "pair" | "trio" | "security"
    start: "amendment" | "active" | "clean"
  }
}

const KEY = "lore-team-demo:v4"

export function seedTeamDemo(): TeamDemoState {
  return {
    nextId: 20,
    onboarding: { completed: false, step: "welcome" },
    demoConfig: { scenario: "cloud", shape: "trio", start: "amendment" },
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
    members: [
      { id: 1, email: "maya@lore.dev", role: "frontend", allowed_paths: ["frontend/**", "team_web/frontend/**"] },
      { id: 2, email: "sam@lore.dev", role: "backend", allowed_paths: ["backend/**", "team_mcp/**"] },
      { id: 3, email: "alex@lore.dev", role: "fullstack", allowed_paths: ["docs/**"] },
    ],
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
    const parsed = JSON.parse(raw) as TeamDemoState
    if (!Array.isArray(parsed.mcpEvents)) parsed.mcpEvents = []
    if (!parsed.onboarding || typeof parsed.onboarding !== "object") {
      parsed.onboarding = { completed: false, step: "welcome" }
    }
    if (!parsed.demoConfig) {
      parsed.demoConfig = { scenario: "cloud", shape: "trio", start: "amendment" }
    }
    return parsed
  } catch {
    return seedTeamDemo()
  }
}

export function saveTeamDemo(state: TeamDemoState) {
  if (typeof window === "undefined") return
  window.localStorage.setItem(KEY, JSON.stringify(state))
}

export function updateTeamDemo(mutate: (state: TeamDemoState) => void) {
  const state = loadTeamDemo()
  mutate(state)
  saveTeamDemo(state)
  return state
}

export function resetTeamDemo() {
  saveTeamDemo(seedTeamDemo())
}

function globMatches(pattern: string, filePath: string) {
  const escaped = pattern
    .replace(/[.+^${}()|[\]\\]/g, "\\$&")
    .replace(/\*\*/g, "__DOUBLE_STAR__")
    .replace(/\*/g, "[^/]*")
    .replace(/__DOUBLE_STAR__/g, ".*")
  return new RegExp(`^${escaped}$`).test(filePath)
}

export function checkBoundary(email: string, filePath: string) {
  const state = loadTeamDemo()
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
