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

export type TeamDemoState = {
  projects: DemoProject[]
  members: DemoMember[]
  tasks: DemoTask[]
  amendments: DemoAmendment[]
  nextId: number
}

const KEY = "lore-team-demo:v1"

export function seedTeamDemo(): TeamDemoState {
  return {
    nextId: 20,
    projects: [
      {
        id: 1,
        name: "LORE Cloud Platform",
        master_plan: "Ship the team control plane with scoped tasks and contract sync.",
        api_schema: "openapi: '3.1.0'\npaths:\n  /api/v1/health/:\n    get: {}\n  /api/v1/tasks/:\n    get: {}\n",
      },
      {
        id: 2,
        name: "Payments Gateway",
        master_plan: "Keep payment handlers inside backend/**.",
        api_schema: "openapi: '3.1.0'\npaths:\n  /api/v1/charges/:\n    post: {}\n",
      },
    ],
    members: [
      { id: 1, email: "maya@lore.dev", role: "frontend", allowed_paths: ["frontend/**", "team_web/frontend/**"] },
      { id: 2, email: "sam@lore.dev", role: "backend", allowed_paths: ["backend/**", "team_mcp/**"] },
      { id: 3, email: "alex@lore.dev", role: "fullstack", allowed_paths: ["docs/**"] },
    ],
    tasks: [
      { id: 1, project: 1, project_name: "LORE Cloud Platform", member: 1, member_email: "maya@lore.dev", member_role: "frontend", allowed_paths: ["frontend/**"], title: "Admin sidebar", description: "Build the control-plane navigation.", status: "in_progress" },
      { id: 2, project: 1, project_name: "LORE Cloud Platform", member: 2, member_email: "sam@lore.dev", member_role: "backend", allowed_paths: ["backend/**"], title: "Sync contracts", description: "Write approved amendments to api_schema.yaml.", status: "pending" },
    ],
    amendments: [
      {
        id: 1,
        project: 1,
        project_name: "LORE Cloud Platform",
        requested_by: 1,
        requested_by_email: "maya@lore.dev",
        requested_by_role: "frontend",
        requested_by_allowed_paths: ["frontend/**"],
        description: "Allow frontend agents to read team_web/frontend/src/lib/api.ts.",
        status: "pending",
        created_at: "2026-12-14T10:00:00Z",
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
    return JSON.parse(raw) as TeamDemoState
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

export function checkBoundary(email: string, filePath: string) {
  const member = loadTeamDemo().members.find((row) => row.email === email)
  const allowed = member?.allowed_paths.some((pattern) => {
    const body = pattern.replace(/\*\*/g, ".*").replace(/\*/g, "[^/]*")
    return new RegExp(`^${body}$`).test(filePath)
  })
  return {
    schema: "lore.result/1",
    tool: "lore_check_boundary",
    verdict: allowed ? "ok" : "denied",
    directive: allowed ? "proceed" : "stop",
    summary: allowed ? `${filePath} is inside ${email}'s boundary.` : `${filePath} is outside ${email}'s allowed_paths.`,
    team_context: { owner: email, allowed_paths: member?.allowed_paths || [] },
  }
}
