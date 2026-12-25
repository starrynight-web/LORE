"use client"

import type { Codebase } from "@/lib/api"
import { routeContext } from "@/lib/demo/context-engine"
import { loadDemoState, saveDemoState, updateDemoState } from "@/lib/demo/store"

function fail(message: string, status: number, body: Record<string, unknown> = {}): never {
  throw Object.assign(new Error(message), { demoStatus: status, demoBody: body })
}

function wait(ms: number) {
  return new Promise<void>((resolve) => {
    window.setTimeout(resolve, ms)
  })
}

function readBody(init?: RequestInit): Record<string, unknown> {
  if (!init?.body || typeof init.body !== "string") return {}
  try {
    return JSON.parse(init.body) as Record<string, unknown>
  } catch {
    return {}
  }
}

function splitList(value: unknown): string[] {
  if (Array.isArray(value)) return value.map((item) => String(item).trim()).filter(Boolean)
  if (typeof value === "string") return value.split(",").map((item) => item.trim()).filter(Boolean)
  return []
}

function isApproved(status: string) {
  return status === "stable" || status === "approved"
}

const SAMPLE_LINKS: NonNullable<Codebase["map"]["links"]> = [
  { node: "app/signup/page.tsx", to: "lib/validators.ts", relation: "imports", confidence: "EXTRACTED" },
  { node: "lib/validators.ts", to: "zod", relation: "depends", confidence: "EXTRACTED" },
  { node: "app/checkout/page.tsx", to: "lib/payments.ts", relation: "imports", confidence: "INFERRED" },
  { node: "lib/payments.ts", to: "lib/stripeClient.ts", relation: "imports", confidence: "EXTRACTED" },
  { node: "app/api/webhooks/stripe/route.ts", to: "lib/invoices.ts", relation: "updates", confidence: "EXTRACTED" },
  { node: "middleware.ts", to: "lib/auth/session.ts", relation: "verifies", confidence: "EXTRACTED" },
  { node: "src/ui/Button.tsx", to: "src/ui/useFocusRing.ts", relation: "calls", confidence: "EXTRACTED" },
  { node: "lib/lore/contextRouter.ts", to: "lib/lore/skillSpector.ts", relation: "gates", confidence: "EXTRACTED" },
]

type DemoCodebase = Codebase & { map: Codebase["map"] & { started?: number } }

function slugify(value: string) {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "codebase"
}

function uniqueId(base: string, taken: Set<string>) {
  let id = base
  let n = 2
  while (taken.has(id)) {
    id = `${base}-${n}`
    n += 1
  }
  return id
}

function settleMap(row: DemoCodebase) {
  if (row.map?.state !== "running") return false
  const started = row.map.started || 0
  if (started && Date.now() - started < 2400) return false
  row.map = {
    state: "ready",
    time: new Date().toISOString(),
    links: SAMPLE_LINKS,
  }
  return true
}

function loadSettledState() {
  const state = loadDemoState()
  let changed = false
  for (const row of state.codebases as DemoCodebase[]) {
    if (settleMap(row)) changed = true
  }
  if (changed) saveDemoState(state)
  return state
}

function findCodebase(id: string) {
  const state = loadSettledState()
  const row = (state.codebases as DemoCodebase[]).find((item) => item.id === id)
  if (!row) fail("That codebase is not in Lore.", 404)
  return { state, row }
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
      { id: "claude", name: "Claude Code", count: Math.max(3, state.decisions.length - 7) },
    ],
    personas: state.personas.map((persona) => ({
      id: persona.id,
      name: persona.title,
      count: state.decisions.filter((row) => row.persona === persona.id).length,
    })),
    skills: state.skills
      .filter((skill) => isApproved(skill.status))
      .map((skill) => ({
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
  const state = loadDemoState()

  if (url.pathname === "/api/onboarding") {
    if (method === "POST") {
      await wait(220)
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
      command: 'lore-solo context "<task>" --json',
      prompt: "Call lore-solo context before editing. Log a receipt with lore-solo decision log.",
      mode: "cli",
      modes: ["cli", "mcp", "both"],
      agent_skill: true,
    } as T
  }
  if (url.pathname === "/api/connect" || url.pathname === "/api/connect/agents") {
    await wait(550)
    return { written: ["AGENTS.md", ".cursor/rules/lore.mdc", "CLAUDE.md", ".agents/skills/lore-solo/SKILL.md"], mode: body.mode || "cli" } as T
  }
  if (url.pathname === "/api/pick-folder") {
    await wait(180)
    const used = new Set(state.codebases.map((row) => row.path))
    let name = "demo-project"
    let n = 2
    while (used.has(`/demo/workspaces/${name}`)) {
      name = `demo-project-${n}`
      n += 1
    }
    return { path: `/demo/workspaces/${name}`, name } as T
  }
  if (url.pathname === "/api/settings") {
    if (method !== "GET") {
      await wait(280)
      const next = updateDemoState((draft) => {
        if (typeof body.token_budget === "number") draft.settings.token_budget = body.token_budget
        if (typeof body.max_items === "number") draft.settings.max_items = body.max_items
      })
      return next.settings as T
    }
    return state.settings as T
  }
  if (url.pathname === "/api/provider") {
    if (method !== "GET") await wait(300)
    return state.provider as T
  }
  if (url.pathname === "/api/provider/models") {
    return { provider: "demo", configured: false, last4: "", model: "lore-demo-template", models: ["lore-demo-template"] } as T
  }
  if (url.pathname === "/api/provider/draft") {
    await wait(480)
    const title = String(body.prompt || body.task || "Draft persona").slice(0, 48)
    return { title, summary: "Template draft. No provider key is used in the browser demo.", rules: "Stay inside approved skills." } as T
  }
  if (url.pathname === "/api/skillspector") {
    return { available: true, path: "demo", install: "uvx lore-solo govern scan" } as T
  }
  if (url.pathname === "/api/skills/featured" || url.pathname === "/api/skills/search") {
    await wait(220)
    const q = (url.searchParams.get("q") || String(body.query || "")).toLowerCase()
    const skills = state.waiting
      .filter((row) => !q || row.title.toLowerCase().includes(q) || row.summary.toLowerCase().includes(q))
      .map((row) => ({ name: row.title, skill_id: row.id, source: row.source, installs: 120 }))
    return { skills } as T
  }
  if (url.pathname === "/api/skills/agentskills/export" && method === "POST") {
    await wait(350)
    return { folder: String(body.path || "/demo/exports/agentskills") } as T
  }
  if (url.pathname === "/api/skills/agentskills/import" && method === "POST") {
    await wait(450)
    const id = uniqueId("imported-skill", new Set(state.skills.map((row) => row.id)))
    updateDemoState((draft) => {
      draft.skills.push({
        id,
        title: "Imported AgentSkill",
        summary: `Imported from ${String(body.path || "/demo/workspaces/demo-project")}. Held as draft until approved.`,
        status: "draft",
        body: "Review before approving into context routing.",
        tags: ["imported"],
        technologies: ["agentskills"],
        use_cases: ["review"],
      })
    })
    return { ok: true, id } as T
  }
  if (url.pathname === "/api/skills/add" && method === "POST") {
    await wait(320)
    const title = String(body.title || body.name || "Local skill").trim()
    const id = uniqueId(slugify(title), new Set([...state.skills.map((r) => r.id), ...state.waiting.map((r) => r.id)]))
    const added = { id, title, summary: String(body.summary || "Added from local file."), source: "local" }
    updateDemoState((draft) => {
      draft.waiting.push(added)
    })
    return added as T
  }
  if (url.pathname === "/api/skills") {
    return { skills: state.skills, waiting: state.waiting } as T
  }
  if (url.pathname === "/api/inbox") {
    if (method === "POST") {
      await wait(320)
      const title = String(body.name || body.title || body.skill_id || "Queued skill")
      const id = uniqueId(slugify(String(body.skill_id || title)), new Set(state.waiting.map((row) => row.id)))
      const saved = { id, title, summary: String(body.summary || "Queued from skills registry."), source: String(body.source || "skills.sh") }
      updateDemoState((draft) => {
        draft.waiting.push(saved)
      })
      return saved as T
    }
    return { skills: state.waiting } as T
  }
  const inboxAdoptMatch = url.pathname.match(/^\/api\/inbox\/([^/]+)\/adopt$/)
  if (inboxAdoptMatch && method === "POST") {
    await wait(420)
    const id = decodeURIComponent(inboxAdoptMatch[1])
    const found = state.waiting.find((row) => row.id === id)
    if (!found) fail("Waiting skill not found.", 404)
    const personaId = String(body.persona || "")
    const risky = /exec|script|curl|shell/i.test(`${found.id} ${found.title} ${found.summary}`)
    updateDemoState((draft) => {
      draft.waiting = draft.waiting.filter((row) => row.id !== id)
      const nextId = uniqueId(slugify(found.id.replace(/^inbox-/, "")), new Set(draft.skills.map((row) => row.id)))
      draft.skills.push({
        id: nextId,
        title: found.title,
        summary: found.summary,
        status: "draft",
        body: `Adopted from ${found.source}. Review and approve to include in lore-solo context.`,
        persona: personaId || undefined,
        technologies: [],
        use_cases: [],
        governance: risky
          ? { score: 18, highest_severity: "critical", finding_count: 1, freshness: "fresh", accepted_risk: false, skillspector: true, tool: "skillspector" }
          : { score: 94, highest_severity: "info", finding_count: 0, freshness: "fresh", accepted_risk: false, skillspector: true, tool: "atr" },
      })
      const targetPersona = draft.personas.find((row) => row.id === personaId)
      if (targetPersona && !targetPersona.skill_ids.includes(nextId)) {
        targetPersona.skill_ids.push(nextId)
      }
    })
    return { ok: true, id } as T
  }
  const inboxDeleteMatch = url.pathname.match(/^\/api\/inbox\/([^/]+)$/)
  if (inboxDeleteMatch && method === "DELETE") {
    await wait(240)
    const id = decodeURIComponent(inboxDeleteMatch[1])
    updateDemoState((draft) => {
      draft.waiting = draft.waiting.filter((row) => row.id !== id)
    })
    return { removed: id } as T
  }

  if (url.pathname === "/api/personas") {
    if (method === "POST") {
      await wait(340)
      const base = slugify(String(body.id || body.title || "persona"))
      const id = uniqueId(base, new Set(state.personas.map((row) => row.id)))
      const created = {
        id,
        title: String(body.title || id),
        summary: String(body.summary || ""),
        status: "draft",
        body: String(body.body || ""),
        skill_ids: Array.isArray(body.skill_ids) ? body.skill_ids.map(String) : [],
      }
      updateDemoState((draft) => {
        draft.personas.push(created)
      })
      return created as T
    }
    return { personas: state.personas } as T
  }
  if (url.pathname === "/api/catalog") {
    return { personas: state.personas.map((row) => ({ id: row.id, title: row.title, summary: row.summary })) } as T
  }
  const catalogMatch = url.pathname.match(/^\/api\/catalog\/([^/]+)$/)
  if (catalogMatch && method === "POST") {
    await wait(350)
    const sourceId = decodeURIComponent(catalogMatch[1])
    const basePersona = state.personas.find((row) => row.id === sourceId)
    const nextId = uniqueId(`${sourceId}-copy`, new Set(state.personas.map((row) => row.id)))
    const created = {
      id: nextId,
      title: basePersona ? `${basePersona.title} (custom)` : sourceId,
      summary: basePersona?.summary || "Adopted from catalog.",
      status: "draft",
      body: basePersona?.body || "",
      skill_ids: [...(basePersona?.skill_ids || [])],
    }
    updateDemoState((draft) => {
      draft.personas.push(created)
    })
    return created as T
  }

  if (url.pathname === "/api/decisions") return { decisions: state.decisions } as T

  if (url.pathname === "/api/conventions") {
    if (method === "POST") {
      await wait(320)
      const action = String(body.action || "")
      const name = String(body.name || body.id || "").trim()
      if (action === "approve" && name) {
        updateDemoState((draft) => {
          const item = draft.conventions.find((row) => row.id === name)
          if (item) item.status = "stable"
        })
        return { id: name, status: "stable" } as T
      }
      if (action === "attach" && name) {
        updateDemoState((draft) => {
          if (!draft.attached.includes(name)) draft.attached.push(name)
        })
        return { id: name, attached: true } as T
      }
      if (action === "detach" && name) {
        updateDemoState((draft) => {
          draft.attached = draft.attached.filter((item) => item !== name)
        })
        return { id: name, attached: false } as T
      }
      const title = String(body.title || name || "New convention").trim()
      const id = uniqueId(slugify(String(body.slug || title)), new Set(state.conventions.map((row) => row.id)))
      const created = {
        id,
        title,
        status: "draft",
        summary: String(body.summary || ""),
        body: String(body.body || ""),
        technologies: splitList(body.technologies),
        use_cases: splitList(body.use_cases),
      }
      updateDemoState((draft) => {
        draft.conventions.push(created)
      })
      return created as T
    }
    return { conventions: state.conventions, attached: state.attached } as T
  }
  const conventionMatch = url.pathname.match(/^\/api\/conventions\/([^/]+)$/)
  if (conventionMatch && method === "GET") {
    const id = decodeURIComponent(conventionMatch[1])
    const found = state.conventions.find((row) => row.id === id)
    if (!found) fail("Convention not found.", 404)
    return found as T
  }

  if (url.pathname === "/api/codebases" && method === "GET") {
    return { codebases: loadSettledState().codebases } as T
  }
  if (url.pathname === "/api/codebases" && method === "POST") {
    await wait(320)
    const name = String(body.name || "Codebase").trim() || "Codebase"
    const taken = new Set(state.codebases.map((row) => row.id))
    const id = uniqueId(slugify(name), taken)
    const created: DemoCodebase = {
      id,
      name,
      path: String(body.path || `/demo/workspaces/${id}`),
      map: { state: "idle", links: [] },
    }
    updateDemoState((draft) => {
      draft.codebases.push(created)
    })
    return created as T
  }

  const codebaseMatch = url.pathname.match(/^\/api\/codebases\/([^/]+)(?:\/(graph))?$/)
  if (codebaseMatch) {
    const id = decodeURIComponent(codebaseMatch[1])
    const wantsGraph = Boolean(codebaseMatch[2])
    if (wantsGraph) {
      findCodebase(id)
      return { ok: true } as T
    }
    if (method === "DELETE") {
      await wait(260)
      findCodebase(id)
      updateDemoState((draft) => {
        draft.codebases = draft.codebases.filter((row) => row.id !== id)
      })
      return { removed: id } as T
    }
    if (method === "POST") {
      await wait(300)
      const { row } = findCodebase(id)
      if (body.build) {
        updateDemoState((draft) => {
          const current = draft.codebases.find((item) => item.id === id) as DemoCodebase | undefined
          if (current) {
            current.map = { state: "running", links: [], started: Date.now() }
          }
        })
        return { ...row, map: { state: "running", links: [] } } as T
      }
      if (body.install_hook || body.uninstall_hook) {
        return { ...row, hooks: { installed: Boolean(body.install_hook) } } as T
      }
      const nextName = String(body.name || "").trim()
      if (!nextName) fail("A codebase needs a name.", 400)
      const next = updateDemoState((draft) => {
        const current = draft.codebases.find((item) => item.id === id)
        if (current) current.name = nextName
      })
      const renamed = next.codebases.find((item) => item.id === id)
      if (!renamed) fail("That codebase is not in Lore.", 404)
      return renamed as T
    }
    if (method !== "GET") fail("Use GET to read a codebase.", 405)
    return findCodebase(id).row as T
  }

  const skillMatch = url.pathname.match(/^\/api\/skills\/(.+)$/)
  if (skillMatch) {
    const id = decodeURIComponent(skillMatch[1])
    if (method === "DELETE") {
      await wait(260)
      updateDemoState((draft) => {
        draft.skills = draft.skills.filter((row) => row.id !== id)
        draft.personas.forEach((persona) => {
          persona.skill_ids = persona.skill_ids.filter((item) => item !== id)
        })
      })
      return { removed: id } as T
    }
    if (method === "POST") {
      await wait(300)
      const next = updateDemoState((draft) => {
        const row = draft.skills.find((item) => item.id === id)
        if (!row) fail("Skill not found.", 404)
        if (body.title !== undefined) row.title = String(body.title)
        if (body.summary !== undefined) row.summary = String(body.summary)
        if (body.body !== undefined) row.body = String(body.body)
        if (body.tags !== undefined) row.tags = splitList(body.tags)
        if (body.technologies !== undefined) row.technologies = splitList(body.technologies)
        if (body.use_cases !== undefined) row.use_cases = splitList(body.use_cases)
      })
      const updated = next.skills.find((row) => row.id === id)
      if (!updated) fail("Skill not found.", 404)
      return updated as T
    }
    const found = state.skills.find((row) => row.id === id) || state.waiting.find((row) => row.id === id)
    if (!found) fail("Skill not found.", 404)
    return found as T
  }

  const personaSkillsMatch = url.pathname.match(/^\/api\/personas\/([^/]+)\/skills$/)
  if (personaSkillsMatch && method === "POST") {
    await wait(340)
    const personaId = decodeURIComponent(personaSkillsMatch[1])
    const title = String(body.title || body.name || "New skill").trim()
    const id = uniqueId(slugify(title), new Set(state.skills.map((row) => row.id)))
    const created = {
      id,
      title,
      summary: String(body.summary || ""),
      status: "draft",
      body: String(body.body || body.steps || ""),
      persona: personaId,
      tags: [],
      technologies: [],
      use_cases: [],
    }
    updateDemoState((draft) => {
      draft.skills.push(created)
      const persona = draft.personas.find((row) => row.id === personaId)
      if (persona && !persona.skill_ids.includes(id)) persona.skill_ids.push(id)
    })
    return created as T
  }

  const personaMatch = url.pathname.match(/^\/api\/personas\/([^/]+)$/)
  if (personaMatch) {
    const id = decodeURIComponent(personaMatch[1])
    if (method === "DELETE") {
      await wait(260)
      updateDemoState((draft) => {
        draft.personas = draft.personas.filter((row) => row.id !== id)
      })
      return { ok: true } as T
    }
    if (method === "POST") {
      await wait(300)
      const next = updateDemoState((draft) => {
        const row = draft.personas.find((item) => item.id === id)
        if (!row) fail("Persona not found.", 404)
        if (body.title !== undefined) row.title = String(body.title)
        if (body.summary !== undefined) row.summary = String(body.summary)
        if (body.body !== undefined) row.body = String(body.body)
      })
      const updated = next.personas.find((row) => row.id === id)
      if (!updated) fail("Persona not found.", 404)
      return { ...updated, skills: next.skills.filter((skill) => updated.skill_ids.includes(skill.id)) } as T
    }
    const found = state.personas.find((row) => row.id === id)
    if (!found) fail("Persona not found.", 404)
    return { ...found, skills: state.skills.filter((skill) => found.skill_ids.includes(skill.id)) } as T
  }

  const approveMatch = url.pathname.match(/^\/api\/items\/(.+)\/approve$/)
  if (approveMatch && method === "POST") {
    await wait(480)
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
        row.status = "stable"
        if (row.governance && body.accept_risk === true) row.governance.accepted_risk = true
      }
      const persona = draft.personas.find((item) => item.id === id)
      if (persona) persona.status = "stable"
      const convention = draft.conventions.find((item) => item.id === id)
      if (convention) convention.status = "stable"
    })
    return { id, status: "stable" } as T
  }

  if (url.pathname === "/api/demo/context" && method === "POST") {
    await wait(240)
    return routeContext(state, String(body.task || ""), String(body.file || "")) as T
  }
  if (url.pathname === "/api/demo/receipt" && method === "POST") {
    await wait(340)
    const envelope = body.envelope as { decision_id?: string; persona?: string; skills?: string[]; summary?: string; budget?: { used?: number; limit?: number }; verdict?: string }
    const id = envelope?.decision_id || `dec-${state.decisions.length + 200}`
    updateDemoState((draft) => {
      if (draft.decisions.some((row) => row.id === id)) return
      draft.decisions.push({
        id,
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
    return { ok: true, id } as T
  }

  if (method === "GET") {
    return { personas: [], skills: [], waiting: [], conventions: [], attached: [], codebases: [], decisions: [] } as T
  }
  return { ok: true } as T
}
