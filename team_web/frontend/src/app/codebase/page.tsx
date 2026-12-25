"use client"

import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { Suspense, useEffect, useMemo, useState } from "react"
import { ArrowRightIcon, FolderTreeIcon, ShieldAlertIcon, ShieldCheckIcon } from "lucide-react"

import { PageHero } from "@/components/page-hero"
import { Badge } from "@/components/ui/badge"
import { Card } from "@/components/ui/card"
import { teamApi, type TeamMember } from "@/lib/api"
import type { DemoCodebase } from "@/lib/demo/context-engine"
import { globMatches } from "@/lib/demo/store"
import { cn } from "@/lib/utils"

function CodebaseContent() {
  const searchParams = useSearchParams()
  const projectParam = searchParams.get("project")

  const [codebases, setCodebases] = useState<DemoCodebase[]>([])
  const [members, setMembers] = useState<TeamMember[]>([])
  const [selectedCodebaseId, setSelectedCodebaseId] = useState<string>("")
  const [selectedMemberEmail, setSelectedMemberEmail] = useState<string>("")
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      teamApi.listCodebases().catch(() => ({ codebases: [] as DemoCodebase[] })),
      teamApi.listMembers().catch(() => [] as TeamMember[]),
    ])
      .then(([cbRes, mList]) => {
        const list = cbRes.codebases || []
        setCodebases(list)
        setMembers(mList)
        if (projectParam) {
          const byProject = list.find(
            (c) => String(c.projectId) === projectParam || c.id === projectParam
          )
          if (byProject) setSelectedCodebaseId(byProject.id)
          else if (list[0]) setSelectedCodebaseId(list[0].id)
        } else if (list[0]) {
          setSelectedCodebaseId(list[0].id)
        }
        if (mList[0]) setSelectedMemberEmail(mList[0].email)
      })
      .finally(() => setLoading(false))
  }, [projectParam])

  const activeCodebase = useMemo(
    () => codebases.find((c) => c.id === selectedCodebaseId) || codebases[0] || null,
    [codebases, selectedCodebaseId]
  )

  const activeMember = useMemo(
    () => members.find((m) => m.email === selectedMemberEmail) || members[0] || null,
    [members, selectedMemberEmail]
  )

  function nodeAllowed(filePath: string) {
    if (!activeMember) return false
    return activeMember.allowed_paths.some((pattern) => globMatches(pattern, filePath))
  }

  const links = useMemo(() => activeCodebase?.map?.links || [], [activeCodebase])

  const uniqueNodes = useMemo(() => {
    const set = new Set<string>()
    for (const l of links) {
      set.add(l.node)
      set.add(l.to)
    }
    return Array.from(set)
  }, [links])

  const allowedCount = uniqueNodes.filter((n) => nodeAllowed(n)).length
  const deniedCount = uniqueNodes.length - allowedCount

  return (
    <>
      <PageHero
        title="Codebase boundary map"
        subtitle="Inspect Graphify dependency links colored live against each team member's allowed_paths globs."
        action={
          <Link
            href="/playground"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] px-3 text-xs font-medium text-foreground hover:bg-[var(--ag-bg-control-subtle)]"
          >
            Test in Playground
          </Link>
        }
      />

      <Card className="flex flex-wrap items-end gap-4 p-4">
        <label className="min-w-[220px] flex-1 space-y-1 text-xs font-medium text-muted-foreground">
          <span>Workspace / codebase</span>
          <select
            aria-label="Select workspace"
            value={activeCodebase?.id || ""}
            onChange={(e) => setSelectedCodebaseId(e.target.value)}
            className="h-9 w-full rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
          >
            {codebases.map((cb) => (
              <option key={cb.id} value={cb.id}>
                {cb.name} ({cb.map?.state || "idle"})
              </option>
            ))}
          </select>
        </label>

        <label className="min-w-[220px] flex-1 space-y-1 text-xs font-medium text-muted-foreground">
          <span>Evaluate boundaries as member</span>
          <select
            aria-label="Select member for boundary overlay"
            value={activeMember?.email || ""}
            onChange={(e) => setSelectedMemberEmail(e.target.value)}
            className="h-9 w-full rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-3 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
          >
            {members.map((m) => (
              <option key={m.email} value={m.email}>
                {m.email} · {m.role}
              </option>
            ))}
          </select>
        </label>

        {activeMember ? (
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <Badge className="gap-1 bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]">
              <ShieldCheckIcon className="size-3" />
              {allowedCount} ALLOWED
            </Badge>
            <Badge className="gap-1 bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]">
              <ShieldAlertIcon className="size-3" />
              {deniedCount} DENIED
            </Badge>
          </div>
        ) : null}
      </Card>

      {activeMember ? (
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
          <span>Active globs for {activeMember.email}:</span>
          {activeMember.allowed_paths.map((glob) => (
            <span
              key={glob}
              className="rounded-md bg-[var(--ag-bg-control-subtle)] px-2 py-0.5 font-mono text-[11px] text-foreground"
            >
              {glob}
            </span>
          ))}
        </div>
      ) : null}

      {loading ? (
        <Card className="p-6 text-xs text-muted-foreground">Loading codebase map…</Card>
      ) : !activeCodebase || links.length === 0 ? (
        <Card className="flex items-center gap-3 p-6 text-xs text-muted-foreground">
          <FolderTreeIcon className="size-4" />
          <span>No Graphify dependency links mapped for this workspace yet.</span>
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
          <Card className="p-5">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-[14px] font-semibold">Dependency &amp; boundary graph</h2>
              <span className="font-mono text-[11px] text-muted-foreground">
                {links.length} edge(s)
              </span>
            </div>
            <div className="space-y-2.5">
              {links.map((link, idx) => {
                const srcOk = nodeAllowed(link.node)
                const dstOk = nodeAllowed(link.to)
                return (
                  <div
                    key={`${link.node}-${link.to}-${idx}`}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-card/70 p-3 text-xs"
                  >
                    <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
                      <span
                        className={cn(
                          "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-mono text-[11.5px] font-medium",
                          srcOk
                            ? "border-[var(--ag-status-success-fg)]/30 bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                            : "border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]"
                        )}
                      >
                        {srcOk ? <ShieldCheckIcon className="size-3.5" /> : <ShieldAlertIcon className="size-3.5" />}
                        {link.node}
                      </span>

                      <span className="inline-flex items-center gap-1 font-mono text-[10.5px] text-muted-foreground">
                        <ArrowRightIcon className="size-3" />
                        {link.relation}
                        <ArrowRightIcon className="size-3" />
                      </span>

                      <span
                        className={cn(
                          "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-mono text-[11.5px] font-medium",
                          dstOk
                            ? "border-[var(--ag-status-success-fg)]/30 bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                            : "border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]"
                        )}
                      >
                        {dstOk ? <ShieldCheckIcon className="size-3.5" /> : <ShieldAlertIcon className="size-3.5" />}
                        {link.to}
                      </span>
                    </div>

                    <Badge variant="outline" className="font-mono text-[10px]">
                      {link.confidence}
                    </Badge>
                  </div>
                )
              })}
            </div>
          </Card>

          <Card className="h-fit space-y-3 p-5">
            <h2 className="text-[14px] font-semibold">Path boundary ladder</h2>
            <p className="text-xs text-muted-foreground">
              Cross-boundary edges (<span className="text-[var(--ag-status-error-fg)] font-medium">DENIED</span>) require an approved contract amendment or OpenAPI mock before editing.
            </p>
            <div className="space-y-1.5">
              {uniqueNodes.map((node) => {
                const ok = nodeAllowed(node)
                return (
                  <div
                    key={node}
                    className="flex items-center justify-between gap-2 rounded-lg border border-border/70 px-2.5 py-1.5 text-[11.5px]"
                  >
                    <span className="min-w-0 truncate font-mono">{node}</span>
                    <span
                      className={cn(
                        "shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold",
                        ok
                          ? "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                          : "bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]"
                      )}
                    >
                      {ok ? "ALLOWED" : "DENIED"}
                    </span>
                  </div>
                )
              })}
            </div>
          </Card>
        </div>
      )}
    </>
  )
}

export default function CodebasePage() {
  return (
    <Suspense fallback={<Card className="p-6 text-xs text-muted-foreground">Loading codebase map…</Card>}>
      <CodebaseContent />
    </Suspense>
  )
}
