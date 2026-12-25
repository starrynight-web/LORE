"use client"

import React, { useCallback, useEffect, useState } from "react"
import { CheckSquareIcon, PlusIcon, RefreshCwIcon, ShieldIcon, XIcon } from "lucide-react"
import { toast } from "sonner"

import { PageHero } from "@/components/page-hero"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { Textarea } from "@/components/ui/textarea"
import {
  TaskAssignment,
  TaskStatus,
  TeamMember,
  TeamProject,
  teamApi,
} from "@/lib/api"

const STATUS_BADGE_CLASSES: Record<TaskStatus, string> = {
  pending: "bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)]",
  in_progress: "bg-[var(--ag-bg-selection)] text-[var(--ag-text-link)]",
  completed: "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]",
}

export default function AdminTasksPage() {
  const [tasks, setTasks] = useState<TaskAssignment[]>([])
  const [projects, setProjects] = useState<TeamProject[]>([])
  const [members, setMembers] = useState<TeamMember[]>([])
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [updatingId, setUpdatingId] = useState<number | null>(null)

  const [isModalOpen, setIsModalOpen] = useState<boolean>(false)
  const [creating, setCreating] = useState<boolean>(false)
  const [projectId, setProjectId] = useState<string>("")
  const [memberId, setMemberId] = useState<string>("")
  const [title, setTitle] = useState<string>("")
  const [description, setDescription] = useState<string>("")
  const [newStatus, setNewStatus] = useState<TaskStatus>("pending")
  const [allowedPathsOverride, setAllowedPathsOverride] = useState<string>("")

  const loadTasks = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [taskList, projectList, memberList] = await Promise.all([
        teamApi.listTasks(),
        teamApi.listProjects(),
        teamApi.listMembers(),
      ])
      setTasks(taskList)
      setProjects(projectList)
      setMembers(memberList)
      if (projectList.length > 0) {
        setProjectId((prev) => prev || String(projectList[0].id))
      }
      if (memberList.length > 0) {
        setMemberId((prev) => {
          const resolvedId = prev || String(memberList[0].id)
          const selected = memberList.find((m) => String(m.id) === resolvedId)
          if (selected) {
            setAllowedPathsOverride((cur) => cur || selected.allowed_paths.join(", "))
          }
          return resolvedId
        })
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load task assignments from Control Plane API."
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const id = window.setTimeout(() => {
      void loadTasks()
    }, 0)
    return () => window.clearTimeout(id)
  }, [loadTasks])

  const handleStatusChange = async (task: TaskAssignment, status: TaskStatus) => {
    setUpdatingId(task.id)
    setError(null)
    try {
      const updated = await teamApi.updateTaskStatus(task.id, status)
      setTasks((prev) => prev.map((item) => (item.id === task.id ? updated : item)))
      toast.success(`Updated "${task.title}" to ${status}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update task status.")
    } finally {
      setUpdatingId(null)
    }
  }

  const handleCreateTask = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (!projectId || !memberId || !title.trim()) {
      setError("Project, team member, and task title are required.")
      return
    }
    setCreating(true)
    setError(null)
    try {
      const selectedMember = members.find((m) => String(m.id) === memberId)
      const parsedOverride = allowedPathsOverride
        .split(/[\n,]+/)
        .map((p) => p.trim())
        .filter((p, idx, arr) => p.length > 0 && arr.indexOf(p) === idx)

      if (
        selectedMember &&
        allowedPathsOverride.trim().length > 0 &&
        JSON.stringify(parsedOverride) !== JSON.stringify(selectedMember.allowed_paths)
      ) {
        await teamApi.updateMemberPaths(selectedMember.id, parsedOverride)
      }

      await teamApi.createTask({
        project: Number(projectId),
        member: Number(memberId),
        title: title.trim(),
        description: description.trim(),
        status: newStatus,
      })
      setTitle("")
      setDescription("")
      setNewStatus("pending")
      setIsModalOpen(false)
      toast.success("Task assignment created.")
      await loadTasks()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create task assignment.")
    } finally {
      setCreating(false)
    }
  }

  return (
    <div className="space-y-4">
      <PageHero
        title="Task Assignments"
        subtitle="Distributed engineering tasks, assigned team members, and enforced allowed_paths boundaries."
        action={
          <>
            <Badge variant="outline" className="font-mono text-[11px]">
              {tasks.length} total
            </Badge>
            <Button
              type="button"
              variant="outline"
              onClick={() => void loadTasks()}
              disabled={loading}
            >
              <RefreshCwIcon className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Button type="button" onClick={() => setIsModalOpen(true)}>
              <PlusIcon className="size-3.5" />
              New Task
            </Button>
          </>
        }
      />

      {error ? (
        <Card className="border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] p-3.5 text-xs font-medium text-[var(--ag-status-error-fg)]">
          {error}
        </Card>
      ) : null}

      {loading ? (
        <Card className="p-6 text-xs text-muted-foreground">Loading task assignments…</Card>
      ) : tasks.length === 0 ? (
        <Card className="flex flex-col items-center gap-2 p-10 text-center">
          <CheckSquareIcon className="size-7 text-[var(--ag-text-link)]" />
          <h2 className="text-[15px] font-semibold">No task assignments yet</h2>
          <p className="text-xs text-muted-foreground">
            Click <strong>New Task</strong> above or post to <code className="font-mono">/api/v1/tasks/</code>.
          </p>
        </Card>
      ) : (
        <Card className="overflow-hidden p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Task</TableHead>
                <TableHead>Project</TableHead>
                <TableHead>Assigned Member</TableHead>
                <TableHead>Allowed Paths</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {tasks.map((task) => (
                <TableRow key={task.id} className="align-top">
                  <TableCell className="max-w-xs whitespace-normal">
                    <div className="font-medium text-foreground">{task.title}</div>
                    {task.description ? (
                      <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                        {task.description}
                      </p>
                    ) : null}
                  </TableCell>
                  <TableCell>
                    <Badge variant="secondary" className="text-[11px]">
                      {task.project_name}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <div className="font-medium text-foreground">{task.member_email}</div>
                    <div className="text-xs text-muted-foreground">{task.member_role}</div>
                  </TableCell>
                  <TableCell className="whitespace-normal">
                    <div className="flex flex-wrap gap-1.5">
                      {(task.allowed_paths ?? []).length > 0 ? (
                        task.allowed_paths.map((glob) => (
                          <span
                            key={glob}
                            className="inline-flex items-center gap-1 rounded-md bg-[var(--ag-status-success-bg)] px-2 py-0.5 font-mono text-[11px] text-[var(--ag-status-success-fg)]"
                          >
                            <ShieldIcon className="size-3" />
                            {glob}
                          </span>
                        ))
                      ) : (
                        <span className="text-xs text-muted-foreground">(none)</span>
                      )}
                    </div>
                  </TableCell>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      <Badge className={STATUS_BADGE_CLASSES[task.status]}>{task.status}</Badge>
                      <select
                        aria-label={`Change status for ${task.title}`}
                        value={task.status}
                        disabled={updatingId === task.id}
                        onChange={(e) => void handleStatusChange(task, e.target.value as TaskStatus)}
                        className="h-7 rounded-md border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-2 text-xs text-foreground"
                      >
                        <option value="pending">pending</option>
                        <option value="in_progress">in_progress</option>
                        <option value="completed">completed</option>
                      </select>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}

      {isModalOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <Card
            role="dialog"
            aria-modal="true"
            aria-labelledby="new-task-title"
            className="w-full max-w-lg space-y-4 bg-[var(--ag-bg-surface-elevated)] p-6"
          >
            <div className="flex items-center justify-between">
              <h2 id="new-task-title" className="text-[16px] font-semibold">
                Create Task Assignment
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

            <form onSubmit={(e) => void handleCreateTask(e)} className="space-y-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                  <span>Project</span>
                  <select
                    value={projectId}
                    onChange={(e) => setProjectId(e.target.value)}
                    required
                    className="h-9 w-full rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-3 text-sm text-foreground"
                  >
                    {projects.length === 0 ? (
                      <option value="">No projects found</option>
                    ) : (
                      projects.map((p) => (
                        <option key={p.id} value={String(p.id)}>
                          {p.name}
                        </option>
                      ))
                    )}
                  </select>
                </label>

                <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                  <span>Assign To</span>
                  <select
                    value={memberId}
                    onChange={(e) => {
                      const nextId = e.target.value
                      setMemberId(nextId)
                      const chosen = members.find((m) => String(m.id) === nextId)
                      setAllowedPathsOverride(chosen ? chosen.allowed_paths.join(", ") : "")
                    }}
                    required
                    className="h-9 w-full rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-3 text-sm text-foreground"
                  >
                    {members.length === 0 ? (
                      <option value="">No team members found</option>
                    ) : (
                      members.map((m) => (
                        <option key={m.id} value={String(m.id)}>
                          {m.email} ({m.role})
                        </option>
                      ))
                    )}
                  </select>
                </label>
              </div>

              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Task Title</span>
                <Input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Implement checkout UI"
                  required
                />
              </label>

              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Description</span>
                <Textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Scope, expected endpoints, and acceptance criteria..."
                />
              </label>

              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Allowed Paths Override (updates member boundaries)</span>
                <Input
                  type="text"
                  value={allowedPathsOverride}
                  onChange={(e) => setAllowedPathsOverride(e.target.value)}
                  placeholder="frontend/**, shared/types.ts"
                  className="font-mono text-xs"
                />
              </label>

              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Initial Status</span>
                <select
                  value={newStatus}
                  onChange={(e) => setNewStatus(e.target.value as TaskStatus)}
                  className="h-9 w-full rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-3 text-sm text-foreground"
                >
                  <option value="pending">pending</option>
                  <option value="in_progress">in_progress</option>
                  <option value="completed">completed</option>
                </select>
              </label>

              <div className="flex items-center justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setIsModalOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={creating || projects.length === 0 || members.length === 0}>
                  {creating ? "Creating…" : "Create Task"}
                </Button>
              </div>
            </form>
          </Card>
        </div>
      ) : null}
    </div>
  )
}
