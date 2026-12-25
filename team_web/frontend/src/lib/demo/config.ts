import {
  seedDecisions,
  seedMemberSkillIds,
  seedSoloConventions,
  seedSoloSkills,
  seedTeamCodebases,
  seedTeamDemo,
  type TeamDemoState,
} from "@/lib/demo/store"

export type TeamScenario = "cloud" | "payments" | "mobile"
export type TeamShape = "pair" | "trio" | "security"
export type TeamStart = "amendment" | "active" | "clean"
export type TeamBudget = 800 | 1200 | 2000

export type TeamDemoConfig = {
  scenario: TeamScenario
  shape: TeamShape
  start: TeamStart
  budget?: TeamBudget
}

export const DEFAULT_TEAM_CONFIG: TeamDemoConfig = {
  scenario: "cloud",
  shape: "trio",
  start: "amendment",
  budget: 800,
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

export const TEAM_BUDGETS: Array<{ id: TeamBudget; title: string; text: string }> = [
  { id: 800, title: "800 tokens", text: "Tight pack. Fewer skills fit in the envelope." },
  { id: 1200, title: "1,200 tokens", text: "Room for a second related skill." },
  { id: 2000, title: "2,000 tokens", text: "Wider pack for multi-skill tasks." },
]

export type TeamPlaygroundPreset = {
  tag: string
  task: string
  file: string
  memberEmail: string
}

export function teamPlaygroundPresets(config: TeamDemoConfig = DEFAULT_TEAM_CONFIG): TeamPlaygroundPreset[] {
  const deniedActor = config.shape === "security" ? "rin@lore.dev" : "maya@lore.dev"
  const widePack = (config.budget || 800) >= 1200
  const cleanNote = config.start === "clean" ? " (unassigned board)" : ""

  if (config.scenario === "payments") {
    return [
      {
        tag: "API · allowed",
        task: widePack
          ? `Style the checkout card validation states, focus ring, and receipts${cleanNote}`
          : `Style the checkout card validation states and focus ring${cleanNote}`,
        file: "frontend/src/checkout/form.tsx",
        memberEmail: "maya@lore.dev",
      },
      {
        tag: "BOUNDARY · denied",
        task: "Inspect the backend charge DTO serializer for checkout",
        file: "backend/api/charges.py",
        memberEmail: deniedActor,
      },
      {
        tag: "MCP · allowed",
        task: widePack
          ? "Add idempotent validation and no-inline-secrets checks to the charge route"
          : "Add idempotent validation to the charge route",
        file: "backend/api/charges.py",
        memberEmail: "sam@lore.dev",
      },
      {
        tag: "SKILLSPECTOR",
        task: "Run with the unapproved shell exec skill",
        file: config.shape === "security" ? "policies/deploy.sh" : "frontend/src/scripts/deploy.sh",
        memberEmail: config.shape === "security" ? "rin@lore.dev" : "maya@lore.dev",
      },
    ]
  }
  if (config.scenario === "mobile") {
    return [
      {
        tag: "API · allowed",
        task: widePack
          ? `Build accessible focus states and token styling on the session screen${cleanNote}`
          : `Build accessible focus states on the session screen${cleanNote}`,
        file: "frontend/src/screens/session.tsx",
        memberEmail: "maya@lore.dev",
      },
      {
        tag: "BOUNDARY · denied",
        task: "Read backend session serializers to align mobile DTOs",
        file: "backend/api/serializers.py",
        memberEmail: deniedActor,
      },
      {
        tag: "MCP · allowed",
        task: widePack
          ? "Validate device session tokens and audit secrets in the MCP enforcer"
          : "Validate device session tokens in the MCP enforcer",
        file: "team_mcp/enforcer.py",
        memberEmail: "sam@lore.dev",
      },
      {
        tag: "SKILLSPECTOR",
        task: "Run with the unapproved shell exec skill",
        file: config.shape === "security" ? "policies/deploy.sh" : "frontend/src/scripts/deploy.sh",
        memberEmail: config.shape === "security" ? "rin@lore.dev" : "maya@lore.dev",
      },
    ]
  }
  return [
    {
      tag: "API · allowed",
      task: widePack
        ? `Fix the sidebar focus ring, Antigravity glass tokens, and Zod validation${cleanNote}`
        : `Fix the sidebar focus ring and Antigravity glass tokens${cleanNote}`,
      file: "frontend/src/app/page.tsx",
      memberEmail: "maya@lore.dev",
    },
    {
      tag: "BOUNDARY · denied",
      task: "Inspect shared DTO serializers in the backend API",
      file: "backend/api/serializers.py",
      memberEmail: deniedActor,
    },
    {
      tag: "MCP · allowed",
      task: widePack
        ? "Enforce Zod, secret hygiene, and boundary validation in the MCP server"
        : "Enforce Zod and boundary validation in the MCP server",
      file: "team_mcp/enforcer.py",
      memberEmail: "sam@lore.dev",
    },
    {
      tag: "SKILLSPECTOR",
      task: "Run with the unapproved shell exec skill",
      file: config.shape === "security" ? "policies/deploy.sh" : "frontend/src/scripts/deploy.sh",
      memberEmail: config.shape === "security" ? "rin@lore.dev" : "maya@lore.dev",
    },
  ]
}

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
  const budget: TeamBudget = config.budget || 800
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
  const requester = config.shape === "security" ? members[2] : frontend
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
            requested_by: requester.id,
            requested_by_email: requester.email,
            requested_by_role: requester.role,
            requested_by_allowed_paths: requester.allowed_paths,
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
    demoConfig: { ...config, budget },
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
              actor: requester.email,
              target: config.scenario === "payments" ? "backend/api/charges.py" : "backend/api/serializers.py",
              verdict: "denied",
              latency_ms: 11,
            },
          ],
    skills: seedSoloSkills(),
    memberSkillIds: seedMemberSkillIds(members),
    conventions: seedSoloConventions(),
    attached: ["no-inline-secrets", "zod-api-validation", "strict-a11y-focus"],
    codebases: seedTeamCodebases(config.scenario),
    decisions: seedDecisions().map((d) => ({ ...d, token_budget: budget })),
    settings: { token_budget: budget, max_items: 8 },
  }
}

export function defaultTeamDemoState(): TeamDemoState {
  const seed = seedTeamDemo()
  seed.demoConfig = DEFAULT_TEAM_CONFIG
  return seed
}
