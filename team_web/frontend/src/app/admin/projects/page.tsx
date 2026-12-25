"use client"

import React, { useCallback, useEffect, useState } from "react"
import { PlusIcon, RefreshCwIcon, XIcon } from "lucide-react"
import { toast } from "sonner"

import { PageHero } from "@/components/page-hero"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { TeamProject, teamApi } from "@/lib/api"

export default function AdminProjectsPage() {
  const [projects, setProjects] = useState<TeamProject[]>([])
  const [loading, setLoading] = useState<boolean>(true)
  const [syncMessage, setSyncMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const [isModalOpen, setIsModalOpen] = useState<boolean>(false)
  const [creating, setCreating] = useState<boolean>(false)
  const [name, setName] = useState<string>("")
  const [masterPlan, setMasterPlan] = useState<string>("")
  const [apiSchema, setApiSchema] = useState<string>(
    "openapi: '3.1.0'\npaths:\n  /api/v1/health/:\n    get: {}\n"
  )

  const loadProjects = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setProjects(await teamApi.listProjects())
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load team projects.")
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const id = window.setTimeout(() => {
      void loadProjects()
    }, 0)
    return () => window.clearTimeout(id)
  }, [loadProjects])

  const handleSync = async () => {
    setError(null)
    setSyncMessage(null)
    try {
      const result = await teamApi.syncTeamState()
      const msg = `Synced ${result.projects_synced.length} project(s) to ${result.contract_path}.`
      setSyncMessage(msg)
      toast.success(msg)
      await loadProjects()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run sync_team_state.")
    }
  }

  const handleCreateSample = async () => {
    setError(null)
    setSyncMessage(null)
    try {
      const existingProjects = await teamApi.listProjects()
      const project =
        existingProjects.find((p) => p.name === "LORE Sample Project") ??
        (await teamApi.createProject({
          name: "LORE Sample Project",
          master_plan: "Build governed frontend + backend with shared API contract.",
          api_schema: "openapi: '3.1.0'\npaths:\n  /api/v1/health/:\n    get: {}\n",
        }))

      const existingMembers = await teamApi.listMembers()
      const byEmail = new Map(existingMembers.map((m) => [m.email, m]))
      const fe =
        byEmail.get("frontend@lore.dev") ??
        (await teamApi.createMember({
          email: "frontend@lore.dev",
          role: "frontend",
          allowed_paths: ["frontend/**"],
        }))
      const be =
        byEmail.get("backend@lore.dev") ??
        (await teamApi.createMember({
          email: "backend@lore.dev",
          role: "backend",
          allowed_paths: ["backend/**"],
        }))

      const existingTasks = await teamApi.listTasks()
      const projectTaskTitles = new Set(
        existingTasks.filter((t) => t.project === project.id).map((t) => t.title)
      )

      let createdTasks = 0
      if (!projectTaskTitles.has("Build dashboard UI")) {
        await teamApi.createTask({
          project: project.id,
          member: fe.id,
          title: "Build dashboard UI",
          description: "Implement frontend views within frontend/** boundaries.",
          status: "pending",
        })
        createdTasks += 1
      }
      if (!projectTaskTitles.has("Implement API endpoints")) {
        await teamApi.createTask({
          project: project.id,
          member: be.id,
          title: "Implement API endpoints",
          description: "Implement backend handlers within backend/** boundaries.",
          status: "pending",
        })
        createdTasks += 1
      }

      const msg = `Sample project "${project.name}" ready with frontend/backend members (${createdTasks} new task(s) created).`
      setSyncMessage(msg)
      toast.success(msg)
      await loadProjects()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create sample project.")
    }
  }

  const handleCreateProject = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (!name.trim()) {
      setError("Project name is required.")
      return
    }
    setCreating(true)
    setError(null)
    setSyncMessage(null)
    try {
      const created = await teamApi.createProject({
        name: name.trim(),
        master_plan: masterPlan.trim(),
        api_schema: apiSchema,
      })
      setName("")
      setMasterPlan("")
      setIsModalOpen(false)
      const msg = `Created project "${created.name}".`
      setSyncMessage(msg)
      toast.success(msg)
      await loadProjects()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project.")
    } finally {
      setCreating(false)
    }
  }

  return (
    <div className="space-y-4">
      <PageHero
        title="Projects"
        subtitle="Master architectural plans and live shared API contracts."
        action={
          <>
            <Button type="button" variant="outline" onClick={() => setIsModalOpen(true)}>
              <PlusIcon className="size-3.5" />
              New Project
            </Button>
            <Button type="button" variant="outline" onClick={() => void handleCreateSample()}>
              <PlusIcon className="size-3.5" />
              Create sample project
            </Button>
            <Button type="button" onClick={() => void handleSync()}>
              <RefreshCwIcon className="size-3.5" />
              Sync Team State
            </Button>
          </>
        }
      />

      {syncMessage ? (
        <Card className="border-[var(--ag-status-success-fg)]/30 bg-[var(--ag-status-success-bg)] p-3.5 text-xs font-medium text-[var(--ag-status-success-fg)]">
          {syncMessage}
        </Card>
      ) : null}

      {error ? (
        <Card className="border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] p-3.5 text-xs font-medium text-[var(--ag-status-error-fg)]">
          {error}
        </Card>
      ) : null}

      {loading ? (
        <Card className="p-6 text-xs text-muted-foreground">Loading projects…</Card>
      ) : projects.length === 0 ? (
        <Card className="p-6 text-xs text-muted-foreground">
          No projects created yet. Add one above or <code className="font-mono">POST /api/v1/projects/</code>.
        </Card>
      ) : (
        <div className="grid gap-4">
          {projects.map((project) => (
            <Card key={project.id} className="space-y-3 p-5">
              <h2 className="text-[16px] font-semibold text-foreground">{project.name}</h2>
              {project.master_plan ? (
                <p className="whitespace-pre-wrap text-[13px] text-[var(--ag-text-secondary)]">
                  {project.master_plan}
                </p>
              ) : null}
              <div>
                <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  Shared API Schema
                </div>
                <pre className="overflow-auto whitespace-pre-wrap rounded-xl bg-[var(--ag-bg-code)] p-3.5 font-mono text-xs text-[var(--ag-text-code)]">
                  {project.api_schema || "(empty contract)"}
                </pre>
              </div>
            </Card>
          ))}
        </div>
      )}

      {isModalOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <Card
            role="dialog"
            aria-modal="true"
            aria-labelledby="new-project-title"
            className="w-full max-w-lg space-y-4 bg-[var(--ag-bg-surface-elevated)] p-6"
          >
            <div className="flex items-center justify-between">
              <h2 id="new-project-title" className="text-[16px] font-semibold text-foreground">
                Create Team Project
              </h2>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setIsModalOpen(false)}
                className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted"
              >
                <XIcon className="size-4" />
              </button>
            </div>

            <form onSubmit={(e) => void handleCreateProject(e)} className="space-y-4">
              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Project Name</span>
                <Input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="LORE Checkout Service"
                  required
                />
              </label>

              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Master Plan</span>
                <Textarea
                  rows={3}
                  value={masterPlan}
                  onChange={(e) => setMasterPlan(e.target.value)}
                  placeholder="Architectural goals, module ownership, and milestones..."
                />
              </label>

              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>API Schema (YAML / JSON)</span>
                <Textarea
                  rows={5}
                  value={apiSchema}
                  onChange={(e) => setApiSchema(e.target.value)}
                  className="font-mono text-xs"
                />
              </label>

              <div className="flex items-center justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setIsModalOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={creating}>
                  {creating ? "Creating…" : "Create Project"}
                </Button>
              </div>
            </form>
          </Card>
        </div>
      ) : null}
    </div>
  )
}
