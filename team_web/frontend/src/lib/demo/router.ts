"use client"

import { loadTeamDemo, routeTeamContext, updateTeamDemo } from "@/lib/demo/store"

function wait(ms: number) {
  return new Promise<void>((resolve) => {
    window.setTimeout(resolve, ms)
  })
}

function bodyOf(init?: RequestInit): Record<string, unknown> {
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

function slugify(value: string) {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "item"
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

function extractRequestedPath(description: string): string | null {
  const match = description.match(/(?:access to|read|edit|modify)\s+([A-Za-z0-9_./*-]+\.[A-Za-z0-9*]+|[A-Za-z0-9_.-]+\/[A-Za-z0-9_./*-]+)/i)
  if (!match) return null
  return match[1].replace(/[.,;]+$/, "")
}

export async function demoTeamApi<T>(path: string, init?: RequestInit): Promise<T> {
  const url = new URL(path, "http://team.local")
  const method = (init?.method || "GET").toUpperCase()
  const body = bodyOf(init)
  const state = loadTeamDemo()

  if (url.pathname.startsWith("/onboarding")) {
    if (method === "POST") {
      await wait(180)
      const completed = Boolean(body.completed)
      const step = completed ? "done" : String(body.step || "welcome")
      const next = updateTeamDemo((draft) => {
        draft.onboarding = { completed, step }
      })
      return next.onboarding as T
    }
    return (state.onboarding || { completed: false, step: "welcome" }) as T
  }

  if (url.pathname.startsWith("/health")) {
    await wait(280)
    return { status: "healthy (4 MCP tools · 16ms)", service: "lore-team-demo" } as T
  }

  if (url.pathname.startsWith("/projects")) {
    if (method === "POST") {
      await wait(420)
      const created = updateTeamDemo((draft) => {
        draft.nextId += 1
        draft.projects.push({
          id: draft.nextId,
          name: String(body.name || "Project"),
          master_plan: String(body.master_plan || ""),
          api_schema: String(body.api_schema || ""),
        })
      }).projects.at(-1)
      if (typeof window !== "undefined") {
        window.dispatchEvent(new Event("lore-team-projects-changed"))
      }
      return created as T
    }
    return state.projects as T
  }

  if (url.pathname.startsWith("/members")) {
    if (method === "POST") {
      await wait(380)
      const created = updateTeamDemo((draft) => {
        draft.nextId += 1
        const newId = draft.nextId
        const role = String(body.role || "member")
        draft.members.push({
          id: newId,
          email: String(body.email || "member@lore.dev"),
          role,
          allowed_paths: Array.isArray(body.allowed_paths) ? body.allowed_paths.map(String) : [],
        })
        draft.memberSkillIds[String(newId)] =
          role === "frontend"
            ? ["strict-a11y-focus", "bento-glass-tokens", "zod-api-validation"]
            : role === "backend"
              ? ["zod-api-validation", "no-inline-secrets", "sqlite-local"]
              : ["no-inline-secrets", "fail-closed-review"]
      }).members.at(-1)
      return created as T
    }
    const id = Number(url.pathname.split("/")[2])
    if (method === "PATCH" && id) {
      await wait(320)
      const next = updateTeamDemo((draft) => {
        const member = draft.members.find((row) => row.id === id)
        if (member && Array.isArray(body.allowed_paths)) {
          member.allowed_paths = body.allowed_paths.map(String)
        }
      })
      return next.members.find((row) => row.id === id) as T
    }
    return state.members as T
  }

  if (url.pathname.startsWith("/tasks")) {
    if (method === "POST") {
      await wait(420)
      const project = state.projects.find((row) => row.id === Number(body.project))
      const member = state.members.find((row) => row.id === Number(body.member))
      const override = Array.isArray(body.allowed_paths) && body.allowed_paths.length > 0 ? body.allowed_paths.map(String) : null
      const created = updateTeamDemo((draft) => {
        draft.nextId += 1
        draft.tasks.push({
          id: draft.nextId,
          project: Number(body.project),
          project_name: project?.name || "Project",
          member: Number(body.member),
          member_email: member?.email || "",
          member_role: member?.role || "",
          allowed_paths: override || member?.allowed_paths || [],
          title: String(body.title || "Task"),
          description: String(body.description || ""),
          status: (body.status as "pending") || "pending",
        })
      }).tasks.at(-1)
      return created as T
    }
    const id = Number(url.pathname.split("/")[2])
    if (method === "PATCH" && id) {
      await wait(300)
      const next = updateTeamDemo((draft) => {
        const task = draft.tasks.find((row) => row.id === id)
        if (task && body.status) task.status = body.status as typeof task.status
      })
      return next.tasks.find((row) => row.id === id) as T
    }
    const status = url.searchParams.get("status")
    return state.tasks.filter((row) => !status || row.status === status) as T
  }

  if (url.pathname.includes("/amendments/") && url.pathname.endsWith("/approve/")) {
    await wait(520)
    const id = Number(url.pathname.split("/")[2])
    const next = updateTeamDemo((draft) => {
      const row = draft.amendments.find((item) => item.id === id)
      if (row) {
        row.status = "approved"
        row.contract_path = ".lore/team/contracts/api_schema.yaml"
        const project = draft.projects.find((item) => item.id === row.project)
        if (project) project.api_schema += `\n# approved amendment #${id}: ${row.description}\n`
        const grantedPath = extractRequestedPath(row.description)
        const requester = draft.members.find((m) => m.id === row.requested_by || m.email === row.requested_by_email)
        if (grantedPath && requester && !requester.allowed_paths.includes(grantedPath)) {
          requester.allowed_paths.push(grantedPath)
          draft.tasks.forEach((task) => {
            if (task.member === requester.id && !task.allowed_paths.includes(grantedPath)) {
              task.allowed_paths.push(grantedPath)
            }
          })
        }
      }
    })
    if (typeof window !== "undefined") {
      window.dispatchEvent(new Event("lore-team-amendments-changed"))
    }
    return next.amendments.find((row) => row.id === id) as T
  }

  if (url.pathname.includes("/amendments/") && url.pathname.endsWith("/reject/")) {
    await wait(420)
    const id = Number(url.pathname.split("/")[2])
    const next = updateTeamDemo((draft) => {
      const row = draft.amendments.find((item) => item.id === id)
      if (row) row.status = "rejected"
    })
    if (typeof window !== "undefined") {
      window.dispatchEvent(new Event("lore-team-amendments-changed"))
    }
    return next.amendments.find((row) => row.id === id) as T
  }

  if (url.pathname.startsWith("/amendments")) {
    const status = url.searchParams.get("status")
    return state.amendments.filter((row) => !status || row.status === status) as T
  }

  if (url.pathname.includes("sync")) {
    await wait(560)
    return {
      contract_path: ".lore/team/contracts/api_schema.yaml",
      projects_synced: state.projects.map((row) => ({
        id: row.id,
        name: row.name,
        approved_amendments: state.amendments.filter((a) => a.project === row.id && a.status === "approved").length,
      })),
      schema_bytes: state.projects.reduce((sum, row) => sum + row.api_schema.length, 0),
    } as T
  }

  // Solo-parity demo endpoints
  if (url.pathname === "/receipt" && method === "POST") {
    await wait(240)
    const envelope = body.envelope as {
      decision_id?: string
      persona?: string
      skills?: string[]
      summary?: string
      budget?: { used?: number; limit?: number }
      verdict?: string
      team_context?: { owner?: string }
      boundary?: {
        verdict?: "ok" | "denied"
        directive?: "proceed" | "stop"
        matched_pattern?: string | null
        file?: string
      }
    }
    const id = envelope?.decision_id || `dec-${String(state.decisions.length + 100).padStart(4, "0")}`
    updateTeamDemo((draft) => {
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
        boundary: envelope?.boundary
          ? {
              verdict: envelope.boundary.verdict || "ok",
              directive: envelope.boundary.directive || "proceed",
              matched_pattern: envelope.boundary.matched_pattern ?? null,
              actor: envelope.team_context?.owner || "maya@lore.dev",
              file: envelope.boundary.file || "",
            }
          : undefined,
      })
    })
    return { ok: true, id } as T
  }

  if (url.pathname === "/decisions") {
    return { decisions: state.decisions } as T
  }

  const approveItemMatch = url.pathname.match(/^\/items\/(.+)\/approve\/?$/)
  if (approveItemMatch && method === "POST") {
    await wait(320)
    const id = decodeURIComponent(approveItemMatch[1])
    const skill = state.skills.find((row) => row.id === id)
    const critical = skill?.governance?.highest_severity === "critical" && !skill.governance.accepted_risk
    if (critical && body.accept_risk !== true) {
      throw Object.assign(new Error("SkillSpector blocked this draft. Accept the risk to approve it."), {
        status: 409,
      })
    }
    updateTeamDemo((draft) => {
      const targetSkill = draft.skills.find((row) => row.id === id)
      if (targetSkill) {
        targetSkill.status = "stable"
        if (targetSkill.governance && body.accept_risk === true) {
          targetSkill.governance.accepted_risk = true
        }
      }
      const targetConv = draft.conventions.find((row) => row.id === id)
      if (targetConv) targetConv.status = "stable"
    })
    return { id, status: "stable" } as T
  }

  if (url.pathname === "/skills") {
    return { skills: state.skills, memberSkillIds: state.memberSkillIds } as T
  }

  if (url.pathname === "/conventions") {
    if (method === "POST") {
      await wait(240)
      const action = String(body.action || "")
      const name = String(body.name || body.id || "").trim()
      if (action === "approve" && name) {
        updateTeamDemo((draft) => {
          const item = draft.conventions.find((row) => row.id === name)
          if (item) item.status = "stable"
        })
        return { id: name, status: "stable" } as T
      }
      if (action === "attach" && name) {
        updateTeamDemo((draft) => {
          if (!draft.attached.includes(name)) draft.attached.push(name)
        })
        return { id: name, attached: true } as T
      }
      if (action === "detach" && name) {
        updateTeamDemo((draft) => {
          draft.attached = draft.attached.filter((item) => item !== name)
        })
        return { id: name, attached: false } as T
      }
      const title = String(body.title || name || "New convention").trim()
      const id = uniqueId(slugify(title), new Set(state.conventions.map((row) => row.id)))
      const created = {
        id,
        title,
        status: "draft",
        summary: String(body.summary || ""),
        body: String(body.body || ""),
        technologies: splitList(body.technologies),
        use_cases: splitList(body.use_cases),
      }
      updateTeamDemo((draft) => {
        draft.conventions.push(created)
      })
      return created as T
    }
    return { conventions: state.conventions, attached: state.attached } as T
  }

  if (url.pathname === "/codebases") {
    return { codebases: state.codebases } as T
  }

  if (url.pathname === "/context" && method === "POST") {
    await wait(180)
    return routeTeamContext(state, {
      task: String(body.task || ""),
      file: String(body.file || ""),
      memberEmail: String(body.memberEmail || state.members[0]?.email || "maya@lore.dev"),
    }) as T
  }

  return [] as T
}
