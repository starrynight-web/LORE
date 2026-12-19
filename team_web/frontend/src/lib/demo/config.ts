import { seedTeamDemo, type TeamDemoState } from "@/lib/demo/store"

export type TeamScenario = "cloud" | "payments" | "mobile"
export type TeamShape = "pair" | "trio" | "security"
export type TeamStart = "amendment" | "active" | "clean"

export type TeamDemoConfig = {
  scenario: TeamScenario
  shape: TeamShape
  start: TeamStart
}

export const DEFAULT_TEAM_CONFIG: TeamDemoConfig = {
  scenario: "cloud",
  shape: "trio",
  start: "amendment",
}

export const TEAM_SCENARIOS: Array<{ id: TeamScenario; title: string; text: string }> = [
  { id: "cloud", title: "Cloud platform", text: "Control-plane tasks, contract sync, and a pending path amendment." },
  { id: "payments", title: "Payments gateway", text: "Charge and refund work stays inside backend boundaries." },
  { id: "mobile", title: "Mobile client", text: "App screens, API mocks, and a shared OpenAPI contract." },
]

export const TEAM_SHAPES: Array<{ id: TeamShape; title: string; text: string }> = [
  { id: "pair", title: "Frontend + backend pair", text: "Two members with tight allowed_paths." },
  { id: "trio", title: "Fullstack trio", text: "Frontend, backend, and a docs-scoped fullstack member." },
  { id: "security", title: "Security-heavy team", text: "Adds a reviewer whose boundary is policy and audit paths." },
]

export const TEAM_STARTS: Array<{ id: TeamStart; title: string; text: string }> = [
  { id: "amendment", title: "Pending amendment", text: "Start with a boundary request waiting for review." },
  { id: "active", title: "Work in progress", text: "Open tasks, no pending amendment." },
  { id: "clean", title: "Clean board", text: "Project and members only. Assign the first task yourself." },
]

const PROJECTS: Record<TeamScenario, { name: string; master_plan: string; api_schema: string }> = {
  cloud: {
    name: "LORE Cloud Platform",
    master_plan: "Ship the team control plane with scoped tasks and contract sync.",
    api_schema:
      "openapi: '3.1.0'\npaths:\n  /api/v1/health/:\n    get:\n      summary: Control plane heartbeat\n  /api/v1/tasks/:\n    get:\n      summary: List scoped member tasks\n",
  },
  payments: {
    name: "Payments Gateway",
    master_plan: "Keep payment handlers inside backend/** and enforce OpenAPI mocks for frontend.",
    api_schema:
      "openapi: '3.1.0'\npaths:\n  /api/v1/charges/:\n    post:\n      summary: Create idempotent card charge\n  /api/v1/refunds/:\n    post:\n      summary: Issue partial or full refund\n",
  },
  mobile: {
    name: "Field Mobile Client",
    master_plan: "Ship the mobile client against the shared contract without crossing backend paths.",
    api_schema:
      "openapi: '3.1.0'\npaths:\n  /api/v1/sessions/:\n    post:\n      summary: Create a device session\n  /api/v1/sync/:\n    get:\n      summary: Pull scoped workspace updates\n",
  },
}

export function applyTeamDemoConfig(config: TeamDemoConfig, completed = true): TeamDemoState {
  const project = PROJECTS[config.scenario]
  const members =
    config.shape === "pair"
      ? [
          { id: 1, email: "maya@lore.dev", role: "frontend", allowed_paths: ["frontend/**", "team_web/frontend/**"] },
          { id: 2, email: "sam@lore.dev", role: "backend", allowed_paths: ["backend/**", "team_mcp/**"] },
        ]
      : config.shape === "security"
        ? [
            { id: 1, email: "maya@lore.dev", role: "frontend", allowed_paths: ["frontend/**", "team_web/frontend/**"] },
            { id: 2, email: "sam@lore.dev", role: "backend", allowed_paths: ["backend/**", "team_mcp/**"] },
            { id: 3, email: "rin@lore.dev", role: "security", allowed_paths: ["docs/**", "policies/**", "audit/**"] },
          ]
        : [
            { id: 1, email: "maya@lore.dev", role: "frontend", allowed_paths: ["frontend/**", "team_web/frontend/**"] },
            { id: 2, email: "sam@lore.dev", role: "backend", allowed_paths: ["backend/**", "team_mcp/**"] },
            { id: 3, email: "alex@lore.dev", role: "fullstack", allowed_paths: ["docs/**"] },
          ]

  const frontend = members[0]
  const backend = members[1]
  const tasks =
    config.start === "clean"
      ? []
      : [
          {
            id: 1,
            project: 1,
            project_name: project.name,
            member: frontend.id,
            member_email: frontend.email,
            member_role: frontend.role,
            allowed_paths: frontend.allowed_paths,
            title: config.scenario === "mobile" ? "Session screen" : config.scenario === "payments" ? "Checkout form" : "Admin sidebar",
            description: "Scoped to the member path boundary.",
            status: "in_progress" as const,
          },
          {
            id: 2,
            project: 1,
            project_name: project.name,
            member: backend.id,
            member_email: backend.email,
            member_role: backend.role,
            allowed_paths: backend.allowed_paths,
            title: config.scenario === "payments" ? "Charge handler" : "Sync contracts",
            description: "Write approved amendments to api_schema.yaml.",
            status: "pending" as const,
          },
        ]

  const amendments =
    config.start === "amendment"
      ? [
          {
            id: 1,
            project: 1,
            project_name: project.name,
            requested_by: frontend.id,
            requested_by_email: frontend.email,
            requested_by_role: frontend.role,
            requested_by_allowed_paths: frontend.allowed_paths,
            description:
              config.scenario === "payments"
                ? "Request access to backend/api/charges.py so frontend agents can inspect the charge DTO."
                : "Request access to backend/api/serializers.py so frontend agents can inspect shared DTO types.",
            status: "pending" as const,
            created_at: "2026-12-14T10:00:00Z",
          },
        ]
      : []

  return {
    nextId: 20,
    demoConfig: config,
    onboarding: completed ? { completed: true, step: "done" } : { completed: false, step: "welcome" },
    projects: [{ id: 1, ...project }],
    members,
    tasks,
    amendments,
    mcpEvents:
      config.start === "clean"
        ? []
        : [
            {
              id: "mcp-101",
              time: "2026-12-18T11:12:00Z",
              tool: "lore_check_boundary",
              actor: frontend.email,
              target: frontend.allowed_paths[0].replace("/**", "/src/app/page.tsx"),
              verdict: "ok",
              latency_ms: 14,
            },
            {
              id: "mcp-102",
              time: "2026-12-18T11:14:22Z",
              tool: "lore_check_boundary",
              actor: frontend.email,
              target: "backend/api/serializers.py",
              verdict: "denied",
              latency_ms: 11,
            },
          ],
  }
}

export function defaultTeamDemoState(): TeamDemoState {
  const seed = seedTeamDemo()
  seed.demoConfig = DEFAULT_TEAM_CONFIG
  return seed
}
