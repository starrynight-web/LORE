"use client"

import Link from "next/link"
import React, { useCallback, useEffect, useState } from "react"
import { ArrowUpRightIcon, PlayIcon, RefreshCwIcon, ShieldCheckIcon } from "lucide-react"

import { PageHero } from "@/components/page-hero"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import {
  PlanAmendment,
  TaskAssignment,
  TeamMember,
  TeamProject,
  teamApi,
} from "@/lib/api"
import type { DemoDecision } from "@/lib/demo/store"
import { cn } from "@/lib/utils"

export default function ControlPlaneHomePage() {
  const [projects, setProjects] = useState<TeamProject[]>([])
  const [members, setMembers] = useState<TeamMember[]>([])
  const [tasks, setTasks] = useState<TaskAssignment[]>([])
  const [amendments, setAmendments] = useState<PlanAmendment[]>([])
  const [decisions, setDecisions] = useState<DemoDecision[]>([])
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setRefreshing(true)
    try {
      const [projectRows, memberRows, taskRows, amendmentRows, decisionRes] =
        await Promise.all([
          teamApi.listProjects(),
          teamApi.listMembers(),
          teamApi.listTasks(),
          teamApi.listAmendments("pending"),
          teamApi.listDecisions().catch(() => ({ decisions: [] as DemoDecision[] })),
        ])
      setProjects(projectRows)
      setMembers(memberRows)
      setTasks(taskRows)
      setAmendments(amendmentRows)
      setDecisions(decisionRes.decisions || [])
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load the control plane.")
    } finally {
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    const id = window.setTimeout(() => {
      void load()
    }, 0)
    return () => window.clearTimeout(id)
  }, [load])

  const activeTasks = tasks.filter((task) => task.status !== "completed").length
  const cards = [
    { label: "Projects", value: projects.length, hint: "Shared contracts" },
    { label: "Members", value: members.length, hint: "Path boundaries" },
    { label: "Open tasks", value: activeTasks, hint: `${tasks.length} assigned` },
    { label: "Amendments", value: amendments.length, hint: "Awaiting review" },
  ]

  return (
    <div className="space-y-4">
      <PageHero
        title="Team overview"
        subtitle="Scoped tasks, path boundaries, and contract amendments for this control plane."
        action={
          <>
            <Button
              type="button"
              variant="outline"
              disabled={refreshing}
              onClick={() => void load()}
            >
              <RefreshCwIcon className={cn("size-3.5", refreshing && "animate-spin")} />
              {refreshing ? "Syncing…" : "Refresh"}
            </Button>
            <Link
              href="/admin/playground"
              prefetch={false}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] px-3 text-xs font-medium text-foreground hover:bg-[var(--ag-bg-control-subtle)]"
            >
              <ShieldCheckIcon className="size-3.5" />
              Test boundary
            </Link>
            <Link
              href="/playground"
              prefetch={false}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--lore-lavender)]/60 bg-[var(--ag-bg-control)] px-3 text-xs font-medium text-foreground hover:opacity-90"
            >
              <PlayIcon className="size-3.5" />
              Open playground →
            </Link>
            <Link
              href="/admin/tasks"
              prefetch={false}
              className="inline-flex h-8 items-center rounded-lg bg-[var(--ag-bg-cta-primary)] px-3 text-xs font-medium text-[var(--ag-text-on-cta)] hover:opacity-90"
            >
              New task
            </Link>
          </>
        }
      />

      {error ? (
        <Card className="border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] p-3.5 text-xs text-[var(--ag-status-error-fg)]">
          {error}
        </Card>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((card) => (
          <Card key={card.label} className="px-4 py-3.5">
            <div className="text-[12px] text-muted-foreground">{card.label}</div>
            <div className="mt-1 text-[28px] leading-none font-semibold tracking-tight">
              {card.value}
            </div>
            <div className="mt-2 text-[12px] text-[var(--ag-text-secondary)]">{card.hint}</div>
          </Card>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
        <Card className="p-4">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h2 className="text-[15px] font-semibold">Task and amendment activity</h2>
              <p className="text-[12px] text-muted-foreground">
                Live assignments and pending contract changes.
              </p>
            </div>
            <Link href="/admin/amendments" className="hover:underline">
              <Badge
                className={cn(
                  "text-[11px]",
                  amendments.length > 0
                    ? "bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)]"
                    : "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                )}
              >
                {amendments.length} pending
              </Badge>
            </Link>
          </div>
          <div className="space-y-2">
            {tasks.slice(0, 4).map((task) => (
              <div
                key={task.id}
                className="flex items-center justify-between gap-3 rounded-lg bg-[var(--ag-bg-control-subtle)] px-3 py-2.5"
              >
                <div className="min-w-0">
                  <div className="truncate text-[13px] font-medium">{task.title}</div>
                  <div className="truncate text-[12px] text-muted-foreground">
                    {task.project_name} · {task.member_email}
                  </div>
                </div>
                <Badge variant="outline" className="shrink-0 font-mono text-[11px]">
                  {task.status.replace("_", " ")}
                </Badge>
              </div>
            ))}
            {tasks.length === 0 ? (
              <p className="text-[13px] text-muted-foreground">No tasks yet.</p>
            ) : null}
          </div>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-[15px] font-semibold">Boundary ladder</h2>
              <p className="mt-0.5 text-[12px] text-muted-foreground">Who may write which paths.</p>
            </div>
            <Link
              href="/codebase"
              className="text-xs font-medium text-[var(--ag-text-link)] hover:underline"
            >
              Map →
            </Link>
          </div>
          <div className="mt-3 space-y-2">
            {members.slice(0, 5).map((member, index) => (
              <div key={member.id} className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="truncate text-[13px] font-medium">
                    {member.email} · <span className="text-muted-foreground">{member.role}</span>
                  </div>
                  <div className="truncate font-mono text-[11px] text-muted-foreground">
                    {member.allowed_paths.join(", ") || "no globs"}
                  </div>
                </div>
                <span className="font-mono text-[11px] text-[var(--ag-text-code)]">{index + 1}</span>
              </div>
            ))}
            {members.length === 0 ? (
              <p className="text-[13px] text-muted-foreground">No members registered.</p>
            ) : null}
          </div>
        </Card>
      </div>

      {decisions.length > 0 ? (
        <Card className="p-4">
          <div className="mb-2.5 flex items-center justify-between">
            <div>
              <h2 className="text-[14px] font-semibold">Recent receipts</h2>
              <p className="text-[12px] text-muted-foreground">
                Latest governed context calls and boundary outcomes.
              </p>
            </div>
            <Link
              href="/decisions"
              className="inline-flex items-center gap-1 text-xs font-medium text-[var(--ag-text-link)] hover:underline"
            >
              All decisions
              <ArrowUpRightIcon className="size-3.5" />
            </Link>
          </div>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {[...decisions]
              .reverse()
              .slice(0, 3)
              .map((dec) => (
                <Link
                  key={dec.id}
                  href="/decisions"
                  className="flex flex-col justify-between gap-1.5 rounded-lg border border-border/70 bg-[var(--ag-bg-control-subtle)] p-3 text-xs transition-colors hover:border-[var(--lore-lavender)]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-semibold">{dec.id}</span>
                    <Badge
                      className={cn(
                        "text-[10px]",
                        dec.verdict === "denied"
                          ? "bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]"
                          : "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                      )}
                    >
                      {dec.verdict}
                    </Badge>
                  </div>
                  <p className="line-clamp-1 text-muted-foreground">{dec.summary}</p>
                  <div className="flex items-center justify-between font-mono text-[10.5px] text-muted-foreground">
                    <span>{dec.persona}</span>
                    <span>
                      {dec.tokens_used}/{dec.token_budget} tok
                    </span>
                  </div>
                </Link>
              ))}
          </div>
        </Card>
      ) : null}

      <Card className="overflow-hidden p-0">
        <div className="flex items-center justify-between px-4 py-3">
          <h2 className="text-[15px] font-semibold">Active assignments</h2>
          <span className="text-[12px] text-muted-foreground">{tasks.length} total</span>
        </div>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Task</TableHead>
              <TableHead>Member</TableHead>
              <TableHead>Boundary</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {tasks.map((task) => (
              <TableRow key={task.id}>
                <TableCell className="font-medium">{task.title}</TableCell>
                <TableCell className="text-[var(--ag-text-secondary)]">{task.member_email}</TableCell>
                <TableCell className="font-mono text-[12px] text-[var(--ag-text-code)]">
                  {task.allowed_paths.slice(0, 2).join(", ") || "—"}
                </TableCell>
                <TableCell>
                  <Badge variant="outline" className="font-mono text-[10.5px]">
                    {task.status.replace("_", " ")}
                  </Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
    </div>
  )
}
