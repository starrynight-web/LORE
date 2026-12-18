"use client"

import { routeContext } from "@/lib/demo/context-engine"
import { loadDemoState, updateDemoState } from "@/lib/demo/store"

function fail(message: string, status: number, body: Record<string, unknown> = {}): never {
  throw Object.assign(new Error(message), { demoStatus: status, demoBody: body })
}

function readBody(init?: RequestInit): Record<string, unknown> {
  if (!init?.body || typeof init.body !== "string") return {}
  try {
    return JSON.parse(init.body) as Record<string, unknown>
  } catch {
    return {}
  }
}

function usageFrom(state: ReturnType<typeof loadDemoState>) {
  const series = state.decisions.map((row) => ({
    id: row.id,
    time: row.time,
    tokens_used: row.tokens_used,
    token_budget: row.token_budget,
    persona: row.persona,
    client: row.client,
  }))
  const total = series.reduce((sum, row) => sum + row.tokens_used, 0)
  return {
    calls: state.decisions.length,
    agents: [
      { id: "cursor", name: "Cursor", count: 4 },
      { id: "antigravity", name: "Antigravity", count: 3 },
      { id: "claude", name: "Claude Code", count: 3 },
    ],
    personas: state.personas.map((persona) => ({
      id: persona.id,
      name: persona.title,
      count: state.decisions.filter((row) => row.persona === persona.id).length,
    })),
    skills: state.skills.filter((skill) => skill.status === "approved").map((skill) => ({
      id: skill.id,
      name: skill.title,
      count: state.decisions.filter((row) => row.included.includes(skill.id)).length,
    })),
    recent: state.decisions.slice(-8).reverse(),
    tokens: {
      total,
      avg: series.length ? Math.round(total / series.length) : 0,
      max: Math.max(0, ...series.map((row) => row.tokens_used)),
      budget: state.settings.token_budget,
      tracked_calls: series.length,
      series,
    },
  }
}

export async function demoApi<T>(path: string, init?: RequestInit): Promise<T> {
  const url = new URL(path, "http://demo.local")
  const method = (init?.method || "GET").toUpperCase()
  const body = readBody(init)
  const parts = url.pathname.split("/").filter(Boolean)
  const state = loadDemoState()

  if (url.pathname === "/api/onboarding") {
    if (method === "POST") {
      const next = updateDemoState((draft) => {
        draft.onboarding = {
          completed: body.completed !== false,
          step: String(body.step || "done"),
        }
      })
      return next.onboarding as T
    }
    return state.onboarding as T
  }

  if (url.pathname === "/api/stats") return usageFrom(state) as T
  if (url.pathname === "/api/health") return { ok: true } as T
  if (url.pathname === "/api/workspace") return { path: "/demo/workspaces/acme-saas-web", name: "acme-saas-web" } as T

  if (url.pathname === "/api/connect" && method === "GET") {
    return {
      command: "lore-solo context \"<task>\" --json",
      prompt: "Call lore-solo context before editing. Log a receipt with lore-solo decision log.",
      mode: "cli",
      modes: ["cli", "mcp", "both"],
    } as T
  }
  if (url.pathname === "/api/connect" || url.pathname === "/api/connect/agents") {
    return { written: ["AGENTS.md", ".cursor/rules/lore.mdc", "CLAUDE.md", "SKILL.md"], mode: body.mode || "cli" } as T
  }
  if (url.pathname === "/api/pick-folder") {
    return { path: "/demo/workspaces/acme-saas-web", name: "acme-saas-web" } as T
  }
  if (url.pathname === "/api/settings") {
    if (method !== "GET") {
      const next = updateDemoState((draft) => {
        if (typeof body.token_budget === "number") draft.settings.token_budget = body.token_budget
        if (typeof body.max_items === "number") draft.settings.max_items = body.max_items
      })
      return next.settings as T
    }
    return state.settings as T
  }
  if (url.pathname === "/api/provider") {
    return state.provider as T
  }
  if (url.pathname === "/api/provider/models") {
    return { provider: "demo", configured: false, last4: "", model: "lore-demo-template", models: ["lore-demo-template"] } as T
  }
  if (url.pathname === "/api/provider/draft") {
    const title = String(body.prompt || body.task || "Draft persona").slice(0, 48)
    return { title, summary: "Template draft. No provider key is used in the browser demo.", rules: "Stay inside approved skills." } as T
  }
  if (url.pathname === "/api/skillspector") {
    return { available: true, path: "demo", install: "uvx lore-solo govern scan" } as T
  }
  if (url.pathname === "/api/skills/featured" || url.pathname === "/api/skills/search") {
    const q = (url.searchParams.get("q") || "").toLowerCase()
    const skills = state.waiting
      .filter((row) => !q || row.title.toLowerCase().includes(q))
      .map((row) => ({ name: row.title, skill_id: row.id, source: row.source, installs: 120 }))
    return { skills } as T
  }
  if (url.pathname === "/api/skills") {
    return { skills: state.skills, waiting: state.waiting } as T
  }
  if (url.pathname === "/api/inbox") {
    return { skills: state.waiting } as T
  }
  if (url.pathname === "/api/personas") {
    if (method === "POST") {
      const id = String(body.id || body.title || "persona").toLowerCase().replace(/[^a-z0-9]+/g, "-")
      const created = {
        id,
        title: String(body.title || id),
        summary: String(body.summary || ""),
        status: "draft",
        body: String(body.body || ""),
        skill_ids: [],
      }
      updateDemoState((draft) => {
        draft.personas.push(created)
      })
      return created as T
    }
    return { personas: state.personas } as T
  }
  if (url.pathname === "/api/catalog") return { personas: state.personas.map((row) => ({ id: row.id, title: row.title, summary: row.summary })) } as T
  if (url.pathname === "/api/decisions") return { decisions: state.decisions } as T
  if (url.pathname === "/api/conventions") {
    return { conventions: state.conventions, attached: state.attached } as T
  }
  if (url.pathname === "/api/codebases" && method === "GET") return { codebases: state.codebases } as T
  if (url.pathname === "/api/codebases" && method === "POST") {
    const id = String(body.name || "codebase").toLowerCase().replace(/[^a-z0-9]+/g, "-")
    const created = { id, name: String(body.name || id), path: String(body.path || `/demo/workspaces/${id}`), map: { state: "running", links: [] } }
    updateDemoState((draft) => {
      draft.codebases.push(created)
    })
    return created as T
  }

  const skillMatch = url.pathname.match(/^\/api\/skills\/(.+)$/)
  if (skillMatch && method === "GET") {
    const id = decodeURIComponent(skillMatch[1])
    const found = state.skills.find((row) => row.id === id) || state.waiting.find((row) => row.id === id)
    if (!found) fail("Skill not found.", 404)
    return found as T
  }

  const personaMatch = url.pathname.match(/^\/api\/personas\/([^/]+)$/)
  if (personaMatch) {
    const id = decodeURIComponent(personaMatch[1])
    if (method === "DELETE") {
      updateDemoState((draft) => {
        draft.personas = draft.personas.filter((row) => row.id !== id)
      })
      return { ok: true } as T
    }
    const found = state.personas.find((row) => row.id === id)
    if (!found) fail("Persona not found.", 404)
    return { ...found, skills: state.skills.filter((skill) => found.skill_ids.includes(skill.id)) } as T
  }

  const approveMatch = url.pathname.match(/^\/api\/items\/(.+)\/approve$/)
  if (approveMatch && method === "POST") {
    const id = decodeURIComponent(approveMatch[1])
    const skill = state.skills.find((row) => row.id === id)
    const critical = skill?.governance?.highest_severity === "critical" && !skill.governance.accepted_risk
    if (critical && body.accept_risk !== true) {
      fail("SkillSpector blocked this draft. Accept the risk to approve it.", 409, {
        governance: {
          scan: {
            findings: [
              { id: "exec-pipe", severity: "critical", title: "Remote shell execution", description: "The draft asks to pipe a remote script into a shell." },
            ],
          },
        },
      })
    }
    updateDemoState((draft) => {
      const row = draft.skills.find((item) => item.id === id)
      if (row) {
        row.status = "approved"
        if (row.governance && body.accept_risk === true) row.governance.accepted_risk = true
      }
      const convention = draft.conventions.find((item) => item.id === id)
      if (convention) convention.status = "approved"
    })
    return { id, status: "approved" } as T
  }

  if (url.pathname === "/api/demo/context" && method === "POST") {
    return routeContext(state, String(body.task || ""), String(body.file || "")) as T
  }
  if (url.pathname === "/api/demo/receipt" && method === "POST") {
    const envelope = body.envelope as { decision_id?: string; persona?: string; skills?: string[]; summary?: string; budget?: { used?: number; limit?: number }; verdict?: string }
    updateDemoState((draft) => {
      draft.decisions.push({
        id: envelope?.decision_id || `dec-${draft.decisions.length + 200}`,
        time: new Date().toISOString(),
        persona: envelope?.persona || "frontend-engineer",
        verdict: envelope?.verdict || "ok",
        included: envelope?.skills || [],
        summary: envelope?.summary || "Logged from the browser playground.",
        tokens_used: envelope?.budget?.used || 0,
        token_budget: envelope?.budget?.limit || draft.settings.token_budget,
        client: "Browser demo",
      })
    })
    return { ok: true } as T
  }

  if (method === "GET") {
    return { personas: [], skills: [], waiting: [], conventions: [], attached: [], codebases: [], decisions: [] } as T
  }
  return { ok: true } as T
}
