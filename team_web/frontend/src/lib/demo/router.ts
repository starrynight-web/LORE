"use client"

import { loadTeamDemo, updateTeamDemo } from "@/lib/demo/store"

function bodyOf(init?: RequestInit): Record<string, unknown> {
  if (!init?.body || typeof init.body !== "string") return {}
  try {
    return JSON.parse(init.body) as Record<string, unknown>
  } catch {
    return {}
  }
}

export async function demoTeamApi<T>(path: string, init?: RequestInit): Promise<T> {
  const url = new URL(path, "http://team.local")
  const method = (init?.method || "GET").toUpperCase()
  const body = bodyOf(init)
  const state = loadTeamDemo()

  if (url.pathname.startsWith("/projects")) {
    if (method === "POST") {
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
      const next = updateTeamDemo((draft) => {
        const member = draft.members.find((row) => row.id === id)
        if (member && Array.isArray(body.allowed_paths)) member.allowed_paths = body.allowed_paths.map(String)
      })
      return next.members.find((row) => row.id === id) as T
    }
    return state.members as T
  }

  if (url.pathname.startsWith("/tasks")) {
    if (method === "POST") {
      const project = state.projects.find((row) => row.id === Number(body.project))
      const member = state.members.find((row) => row.id === Number(body.member))
      const created = updateTeamDemo((draft) => {
        draft.nextId += 1
        draft.tasks.push({
          id: draft.nextId,
          project: Number(body.project),
          project_name: project?.name || "Project",
          member: Number(body.member),
          member_email: member?.email || "",
          member_role: member?.role || "",
          allowed_paths: member?.allowed_paths || [],
          title: String(body.title || "Task"),
          description: String(body.description || ""),
          status: (body.status as "pending") || "pending",
        })
      }).tasks.at(-1)
      return created as T
    }
    const id = Number(url.pathname.split("/")[2])
    if (method === "PATCH" && id) {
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
    const id = Number(url.pathname.split("/")[2])
    const next = updateTeamDemo((draft) => {
      const row = draft.amendments.find((item) => item.id === id)
      if (row) {
        row.status = "approved"
        row.contract_path = ".lore/team/contracts/api_schema.yaml"
        const project = draft.projects.find((item) => item.id === row.project)
        if (project) project.api_schema += `\n# approved amendment ${id}\n`
      }
    })
    return next.amendments.find((row) => row.id === id) as T
  }
  if (url.pathname.includes("/amendments/") && url.pathname.endsWith("/reject/")) {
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
    return {
      contract_path: ".lore/team/contracts/api_schema.yaml",
      projects_synced: state.projects.map((row) => ({ id: row.id, name: row.name, approved_amendments: 1 })),
      schema_bytes: 240,
    } as T
  }
  return [] as T
}
