"use client"

import { loadTeamDemo, updateTeamDemo } from "@/lib/demo/store"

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
      return created as T
    }
    return state.projects as T
  }

  if (url.pathname.startsWith("/members")) {
    if (method === "POST") {
      await wait(380)
      const created = updateTeamDemo((draft) => {
        draft.nextId += 1
        draft.members.push({
          id: draft.nextId,
          email: String(body.email || "member@lore.dev"),
          role: String(body.role || "member"),
          allowed_paths: Array.isArray(body.allowed_paths) ? body.allowed_paths.map(String) : [],
        })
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
    return next.amendments.find((row) => row.id === id) as T
  }
  if (url.pathname.includes("/amendments/") && url.pathname.endsWith("/reject/")) {
    await wait(420)
    const id = Number(url.pathname.split("/")[2])
    const next = updateTeamDemo((draft) => {
      const row = draft.amendments.find((item) => item.id === id)
      if (row) row.status = "rejected"
    })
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
  return [] as T
}
