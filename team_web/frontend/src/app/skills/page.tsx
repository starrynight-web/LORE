"use client"

import { useSearchParams } from "next/navigation"
import { Suspense, useCallback, useEffect, useMemo, useState } from "react"
import {
  CheckCircle2Icon,
  CheckIcon,
  SearchIcon,
  ShieldAlertIcon,
  ShieldCheckIcon,
  SparklesIcon,
  XIcon,
} from "lucide-react"
import { toast } from "sonner"

import { PageHero } from "@/components/page-hero"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { teamApi } from "@/lib/api"
import type { DemoSkill } from "@/lib/demo/context-engine"
import { cn } from "@/lib/utils"

function SkillsContent() {
  const searchParams = useSearchParams()
  const highlightedId = searchParams.get("skill")

  const [skills, setSkills] = useState<DemoSkill[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [filter, setFilter] = useState("")
  const [statusFilter, setStatusFilter] = useState<"all" | "stable" | "draft">("all")
  const [techFilter, setTechFilter] = useState("all")
  const [selected, setSelected] = useState<DemoSkill | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [riskPromptId, setRiskPromptId] = useState<string | null>(null)

  const reload = useCallback(() => {
    setLoading(true)
    teamApi
      .listSkills()
      .then((res) => {
        const list = res.skills || []
        setSkills(list)
        if (highlightedId) {
          const match = list.find((s) => s.id === highlightedId)
          if (match) setSelected(match)
        }
      })
      .catch((exc: unknown) => setError(exc instanceof Error ? exc.message : "Failed to load skills."))
      .finally(() => setLoading(false))
  }, [highlightedId])

  useEffect(() => {
    const id = window.setTimeout(() => {
      reload()
    }, 0)
    return () => window.clearTimeout(id)
  }, [reload])

  const technologies = useMemo(() => {
    const set = new Set<string>()
    for (const s of skills) {
      for (const t of s.technologies || []) set.add(t)
    }
    return Array.from(set).sort()
  }, [skills])

  const visible = useMemo(() => {
    const q = filter.trim().toLowerCase()
    return skills.filter((s) => {
      if (statusFilter === "stable" && s.status !== "stable" && s.status !== "approved") return false
      if (statusFilter === "draft" && (s.status === "stable" || s.status === "approved")) return false
      if (techFilter !== "all" && !(s.technologies || []).includes(techFilter)) return false
      if (!q) return true
      const hay = `${s.id} ${s.title} ${s.summary} ${(s.technologies || []).join(" ")} ${(s.use_cases || []).join(" ")}`.toLowerCase()
      return hay.includes(q)
    })
  }, [skills, filter, statusFilter, techFilter])

  async function approveSkill(skill: DemoSkill, acceptRisk = false) {
    setError("")
    setBusyId(skill.id)
    try {
      await teamApi.approveItem(skill.id, acceptRisk)
      setRiskPromptId(null)
      toast.success(`Skill "${skill.title}" approved into context routing.`)
      reload()
      if (selected?.id === skill.id) {
        setSelected({ ...skill, status: "stable" })
      }
    } catch (exc: unknown) {
      const msg = exc instanceof Error ? exc.message : "Approval failed."
      if (msg.toLowerCase().includes("skillspector")) {
        setRiskPromptId(skill.id)
      } else {
        setError(msg)
      }
    } finally {
      setBusyId(null)
    }
  }

  const draftCount = skills.filter((s) => s.status !== "stable" && s.status !== "approved").length
  const blockedCount = skills.filter((s) => s.governance?.highest_severity === "critical").length

  return (
    <>
      <PageHero
        title="Skills Library"
        subtitle="Governed instructions scanned by SkillSpector before entering context routing."
        action={
          <div className="flex flex-wrap items-center gap-2">
            <div
              role="group"
              aria-label="Filter skills by status"
              className="inline-flex items-center gap-0.5 rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] p-0.5"
            >
              {(
                [
                  { key: "all", label: "All", count: skills.length },
                  { key: "stable", label: "Approved", count: skills.length - draftCount },
                  { key: "draft", label: "Drafts", count: draftCount },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  aria-pressed={statusFilter === tab.key}
                  onClick={() => setStatusFilter(tab.key)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]",
                    statusFilter === tab.key
                      ? "bg-[var(--ag-bg-segmented-active)] text-[var(--ag-text-primary)] shadow-xs"
                      : "text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
                  )}
                >
                  {tab.label}
                  <span className="rounded bg-[var(--ag-bg-code)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--ag-text-code)] tabular-nums">
                    {tab.count}
                  </span>
                </button>
              ))}
            </div>
          </div>
        }
      />

      {error ? (
        <Card className="border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] p-3.5 text-xs text-[var(--ag-status-error-fg)]">
          {error}
        </Card>
      ) : null}

      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative w-full max-w-md flex-1">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Search skills by title, technology, or use case..."
            aria-label="Search skills"
            className="h-9 pl-8.5 text-[13px]"
          />
        </div>
        <select
          aria-label="Filter by technology"
          value={techFilter}
          onChange={(e) => setTechFilter(e.target.value)}
          className="h-9 rounded-lg border border-[var(--ag-border-default)] bg-[var(--ag-bg-input)] px-3 text-xs text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
        >
          <option value="all">All technologies</option>
          {technologies.map((tech) => (
            <option key={tech} value={tech}>
              {tech}
            </option>
          ))}
        </select>
        {blockedCount > 0 ? (
          <Badge variant="destructive" className="ml-auto gap-1 px-2.5 py-1">
            <ShieldAlertIcon className="size-3" />
            {blockedCount} critical SkillSpector finding
          </Badge>
        ) : null}
      </div>

      <div className={cn("grid gap-4", selected ? "lg:grid-cols-[1fr_360px]" : "")}>
        <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 lg:grid-cols-3">
          {loading ? (
            <Card className="p-6 text-xs text-muted-foreground">Loading skills…</Card>
          ) : visible.length === 0 ? (
            <Card className="p-6 text-xs text-muted-foreground">No skills match your filter.</Card>
          ) : (
            visible.map((skill) => {
              const isApproved = skill.status === "stable" || skill.status === "approved"
              const isCritical = skill.governance?.highest_severity === "critical" && !skill.governance?.accepted_risk
              const score = skill.governance?.score ?? 96
              const freshness = skill.governance?.freshness ?? "fresh"
              const isSelected = selected?.id === skill.id
              const busy = busyId === skill.id

              return (
                <Card
                  key={skill.id}
                  className={cn(
                    "flex flex-col justify-between gap-3.5 p-4 transition-colors",
                    isSelected && "border-[var(--lore-lavender)]",
                    isCritical && "border-[var(--ag-status-error-fg)]/40"
                  )}
                >
                  <div>
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span
                        className={cn(
                          "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium",
                          isCritical
                            ? "bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]"
                            : isApproved
                              ? "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                              : "bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)]"
                        )}
                      >
                        {isCritical ? (
                          <ShieldAlertIcon className="size-3" />
                        ) : isApproved ? (
                          <CheckIcon className="size-3" />
                        ) : null}
                        {isCritical ? "Blocked · critical" : isApproved ? "Stable" : "Draft"}
                      </span>

                      <span className="inline-flex items-center gap-1.5 font-mono text-[10.5px] text-muted-foreground">
                        <span
                          className={cn(
                            "rounded px-1.5 py-0.5",
                            score >= 80
                              ? "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                              : "bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]"
                          )}
                        >
                          {score}/100
                        </span>
                        <span>{freshness}</span>
                      </span>
                    </div>

                    <h2 className="mt-2.5 text-[14px] font-semibold text-foreground">
                      <button
                        type="button"
                        onClick={() => setSelected(skill)}
                        className="text-left hover:text-[var(--ag-text-link)] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
                      >
                        {skill.title}
                      </button>
                    </h2>
                    <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">{skill.summary}</p>

                    {(skill.technologies?.length || skill.use_cases?.length) ? (
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {(skill.technologies || []).map((t) => (
                          <span
                            key={t}
                            className="rounded-md bg-[var(--ag-bg-control-subtle)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--ag-text-secondary)]"
                          >
                            {t}
                          </span>
                        ))}
                        {(skill.use_cases || []).map((u) => (
                          <span
                            key={u}
                            className="rounded-md border border-[var(--ag-border-default)] px-1.5 py-0.5 text-[10px] text-muted-foreground"
                          >
                            {u}
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--ag-border-subtle)] pt-3">
                    <button
                      type="button"
                      onClick={() => setSelected(skill)}
                      className="text-xs font-medium text-[var(--ag-text-link)] hover:underline"
                    >
                      Inspect
                    </button>
                    {!isApproved ? (
                      riskPromptId === skill.id ? (
                        <div className="flex items-center gap-1.5">
                          <Button
                            type="button"
                            size="xs"
                            variant="destructive"
                            disabled={busy}
                            onClick={() => void approveSkill(skill, true)}
                          >
                            Accept risk
                          </Button>
                          <Button
                            type="button"
                            size="xs"
                            variant="ghost"
                            onClick={() => setRiskPromptId(null)}
                          >
                            Cancel
                          </Button>
                        </div>
                      ) : (
                        <Button
                          type="button"
                          size="xs"
                          variant={isCritical ? "outline" : "default"}
                          disabled={busy}
                          onClick={() => void approveSkill(skill, false)}
                        >
                          {busy ? "Approving…" : "Approve"}
                        </Button>
                      )
                    ) : (
                      <span className="inline-flex items-center gap-1 text-[11px] text-[var(--ag-status-success-fg)]">
                        <ShieldCheckIcon className="size-3.5" />
                        Routable
                      </span>
                    )}
                  </div>
                </Card>
              )
            })
          )}
        </div>

        {selected ? (
          <Card className="sticky top-4 flex h-fit flex-col gap-3.5 p-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="font-mono text-[11px] text-muted-foreground">{selected.id}</p>
                <h2 className="text-[15px] font-semibold text-foreground">{selected.title}</h2>
              </div>
              <button
                type="button"
                aria-label="Close skill details"
                onClick={() => setSelected(null)}
                className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
              >
                <XIcon className="size-4" />
              </button>
            </div>

            <p className="text-xs leading-relaxed text-muted-foreground">{selected.summary}</p>

            <div className="rounded-lg border border-border bg-muted/40 p-3 text-xs">
              <div className="mb-1 flex items-center justify-between font-medium">
                <span className="inline-flex items-center gap-1.5">
                  <SparklesIcon className="size-3.5 text-[var(--ag-text-link)]" />
                  SkillSpector governance
                </span>
                <span className="font-mono">{selected.governance?.score ?? 96}/100</span>
              </div>
              <div className="grid grid-cols-2 gap-1 text-[11px] text-muted-foreground">
                <span>Severity: {selected.governance?.highest_severity || "info"}</span>
                <span>Freshness: {selected.governance?.freshness || "fresh"}</span>
                <span>Findings: {selected.governance?.finding_count ?? 0}</span>
                <span>Scanner: {selected.governance?.tool || "atr"}</span>
              </div>
            </div>

            <div>
              <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                Skill body
              </p>
              <pre className="max-h-[220px] overflow-auto whitespace-pre-wrap rounded-lg bg-[var(--ag-bg-code)] p-3 font-mono text-[11.5px] text-[var(--ag-text-code)]">
                {selected.body}
              </pre>
            </div>

            {selected.status !== "stable" && selected.status !== "approved" ? (
              <div className="flex items-center justify-end gap-2 border-t border-border pt-3">
                <Button
                  type="button"
                  size="sm"
                  disabled={busyId === selected.id}
                  onClick={() =>
                    void approveSkill(
                      selected,
                      selected.governance?.highest_severity === "critical"
                    )
                  }
                >
                  <CheckCircle2Icon className="size-3.5" />
                  {selected.governance?.highest_severity === "critical"
                    ? "Accept critical risk & approve"
                    : "Approve skill"}
                </Button>
              </div>
            ) : null}
          </Card>
        ) : null}
      </div>
    </>
  )
}

export default function SkillsPage() {
  return (
    <Suspense fallback={<Card className="p-6 text-xs text-muted-foreground">Loading skills…</Card>}>
      <SkillsContent />
    </Suspense>
  )
}
