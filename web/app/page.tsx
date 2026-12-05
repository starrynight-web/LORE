"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import Link from "next/link"
import {
  ArrowRightIcon,
  CheckIcon,
  ChevronDownIcon,
  CopyIcon,
  LibraryIcon,
  PlusIcon,
  ScrollTextIcon,
  SearchIcon,
  UsersIcon,
} from "lucide-react"
import { toast } from "sonner"

import { ErrorAlert } from "@/components/error-alert"
import { Onboarding } from "@/components/onboarding"
import { PageHero } from "@/components/page-hero"
import { TelemetryExport } from "@/components/telemetry-export"
import { TokenSplineChart } from "@/components/token-spline-chart"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import { api, type Codebase, type Persona, type Skill, type Usage } from "@/lib/api"
import { personaHref, skillHref } from "@/lib/routes"
import { statusLabel } from "@/lib/sort"
import { cn } from "@/lib/utils"

export default function DashboardPage() {
  const [usage, setUsage] = useState<Usage | null>(null)
  const [command, setCommand] = useState("")
  const [prompt, setPrompt] = useState("")
  const [personas, setPersonas] = useState<Persona[]>([])
  const [skills, setSkills] = useState<Skill[]>([])
  const [codebases, setCodebases] = useState<Codebase[]>([])
  const [waitingCount, setWaitingCount] = useState(0)
  const [budget, setBudget] = useState<number>(800)
  const [notchTab, setNotchTab] = useState<"connect" | "store">("connect")
  const [tableFilter, setTableFilter] = useState("")
  const [modal, setModal] = useState<"skills" | "persona" | "convention" | null>(null)
  const [error, setError] = useState("")

  const reload = useCallback(() => {
    api<Usage>("/api/stats")
      .then(setUsage)
      .catch((exc: Error) => setError(exc.message))
    api<{ command?: string; prompt: string }>("/api/connect")
      .then((row) => {
        setCommand(row.command || "uvx lore-solo connect")
        setPrompt(row.prompt)
      })
      .catch((exc: Error) => setError(exc.message))
    api<{ personas: Persona[] }>("/api/personas")
      .then((res) => setPersonas(res.personas ?? []))
      .catch(() => {})
    api<{ skills: Skill[]; waiting?: unknown[] }>("/api/skills")
      .then((res) => {
        setSkills(res.skills ?? [])
        setWaitingCount((res.waiting ?? []).length)
      })
      .catch(() => {})
    api<{ codebases: Codebase[] }>("/api/codebases")
      .then((res) => setCodebases(res.codebases ?? []))
      .catch(() => {})
    api<{ token_budget?: number }>("/api/settings")
      .then((res) => {
        if (typeof res.token_budget === "number") setBudget(res.token_budget)
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    reload()
  }, [reload])

  const stableSkillsCount = useMemo(
    () => skills.filter((s) => s.status === "stable").length,
    [skills]
  )
  const stablePersonasCount = useMemo(
    () => personas.filter((p) => p.status === "stable").length,
    [personas]
  )
  const installedSkillsCount = skills.length + waitingCount
  const activeBudget = usage?.tokens?.budget ?? budget
  const tokensTotal = usage?.tokens?.total ?? 0
  const tokensAvg = usage?.tokens?.avg ?? 0
  const tokensMax = usage?.tokens?.max ?? 0

  const skillCallCounts = useMemo(() => {
    const map = new Map<string, number>()
    for (const row of usage?.skills ?? []) {
      map.set(row.id, row.count)
      map.set(row.name, row.count)
    }
    return map
  }, [usage])

  const filteredSkills = useMemo(() => {
    const needle = tableFilter.trim().toLowerCase()
    const list = needle
      ? skills.filter(
          (skill) =>
            skill.title.toLowerCase().includes(needle) ||
            (skill.persona ?? "").toLowerCase().includes(needle) ||
            skill.id.toLowerCase().includes(needle)
        )
      : skills
    return [...list].sort((a, b) => {
      const ca = skillCallCounts.get(a.id) ?? skillCallCounts.get(a.title) ?? 0
      const cb = skillCallCounts.get(b.id) ?? skillCallCounts.get(b.title) ?? 0
      if (cb !== ca) return cb - ca
      return a.title.localeCompare(b.title)
    })
  }, [skills, tableFilter, skillCallCounts])

  const connectCmd = command || "uvx lore-solo connect"
  const workspaceBadge = codebases[0]?.name ? `workspace:${codebases[0].name}` : null

  const copyCommand = () => {
    navigator.clipboard.writeText(connectCmd).then(
      () => toast.success("Copied connect command"),
      () => toast.error("Could not copy to clipboard")
    )
  }

  const copyPrompt = () => {
    navigator.clipboard.writeText(prompt || connectCmd).then(
      () => toast.success("Copied agent prompt"),
      () => toast.error("Could not copy to clipboard")
    )
  }

  return (
    <>
      <ErrorAlert message={error} />

      {/* DASHBOARD HEADER */}
      <PageHero
        title="Overview"
        subtitle="Workspace telemetry, skills, and editor connection."
        action={
          <>
            {workspaceBadge ? (
              <span className="rounded-md bg-[var(--ag-bg-code)] px-2 py-1 font-mono text-xs text-[var(--ag-text-code)]">
                {workspaceBadge}
              </span>
            ) : null}
            <TelemetryExport />
            <DropdownMenu>
              <DropdownMenuTrigger
                render={
                  <Button className="h-8 rounded-lg bg-[var(--ag-bg-cta-primary)] px-3 text-xs font-medium text-[var(--ag-text-on-cta)] hover:opacity-90" />
                }
              >
                <PlusIcon className="size-3.5" />
                New
                <ChevronDownIcon className="size-3 opacity-75" />
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-44 rounded-lg p-1">
                <DropdownMenuItem
                  onClick={() => setModal("skills")}
                  className="cursor-pointer rounded-md px-2.5 py-1.5 text-xs font-medium"
                >
                  <LibraryIcon className="size-3.5" />
                  Add skill
                </DropdownMenuItem>
                <DropdownMenuItem
                  onClick={() => setModal("persona")}
                  className="cursor-pointer rounded-md px-2.5 py-1.5 text-xs font-medium"
                >
                  <UsersIcon className="size-3.5" />
                  Create persona
                </DropdownMenuItem>
                <DropdownMenuItem
                  onClick={() => setModal("convention")}
                  className="cursor-pointer rounded-md px-2.5 py-1.5 text-xs font-medium"
                >
                  <ScrollTextIcon className="size-3.5" />
                  Add convention
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        }
      />

      {/* 4-COLUMN KPI ROW */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="gap-2 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ag-text-muted)]">Total Calls</span>
            <span className="rounded-md bg-[var(--ag-status-success-bg)] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[var(--ag-status-success-fg)]">
              live
            </span>
          </div>
          <div className="text-[28px] leading-[34px] font-semibold tracking-[-0.5px] text-[var(--ag-text-primary)] tabular-nums">
            {(usage?.calls ?? 0).toLocaleString()}
          </div>
          <div className="text-xs text-[var(--ag-text-muted)]">
            {usage?.tokens?.tracked_calls ?? 0} tracked context lookups
          </div>
        </Card>

        <Card className="gap-2 rounded-xl border border-[var(--ag-border-selection)] bg-[var(--ag-bg-selection)] p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ag-text-link)]">Tokens Used</span>
            <span className="rounded-md bg-[var(--ag-bg-surface)]/80 px-1.5 py-0.5 font-mono text-[11px] font-medium text-[var(--ag-text-link)]">
              avg {tokensAvg}
            </span>
          </div>
          <div className="text-[28px] leading-[34px] font-semibold tracking-[-0.5px] text-[var(--ag-text-primary)] tabular-nums">
            {tokensTotal.toLocaleString()}
          </div>
          <div className="text-xs text-[var(--ag-text-secondary)]">
            {activeBudget} tok/call cap · Peak {tokensMax}
          </div>
        </Card>

        <Card className="gap-2 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ag-text-muted)]">Saved Skills</span>
            {waitingCount > 0 ? (
              <span className="rounded-md bg-[var(--ag-status-warning-bg)] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[var(--ag-status-warning-fg)]">
                {waitingCount} inbox
              </span>
            ) : (
              <span className="rounded-md bg-[var(--ag-status-success-bg)] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[var(--ag-status-success-fg)]">
                {stableSkillsCount} ready
              </span>
            )}
          </div>
          <div className="text-[28px] leading-[34px] font-semibold tracking-[-0.5px] text-[var(--ag-text-primary)] tabular-nums">
            {installedSkillsCount}
          </div>
          <div className="text-xs text-[var(--ag-text-muted)]">
            {stableSkillsCount} approved · {skills.length - stableSkillsCount} draft
          </div>
        </Card>

        <Card className="gap-2 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-[var(--ag-text-muted)]">Personas</span>
            <span className="rounded-md bg-[var(--ag-bg-code)] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[var(--ag-text-code)]">
              {stablePersonasCount} active
            </span>
          </div>
          <div className="text-[28px] leading-[34px] font-semibold tracking-[-0.5px] text-[var(--ag-text-primary)] tabular-nums">
            {personas.length}
          </div>
          <div className="text-xs text-[var(--ag-text-muted)]">
            {codebases.length} mapped workspace{codebases.length === 1 ? "" : "s"}
          </div>
        </Card>
      </div>

      {/* 2-COLUMN MIDDLE ROW */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.85fr_1fr]">
        {/* LEFT: TOKEN & CALL ACTIVITY */}
        <Card className="gap-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-[14px] leading-5 font-medium tracking-[-0.1px] text-[var(--ag-text-primary)]">
                Token &amp; Call Activity
              </h2>
              <p className="mt-0.5 text-xs text-[var(--ag-text-muted)]">
                Token telemetry across <code className="font-mono text-[11px]">lore-solo context</code> calls
              </p>
            </div>
            <div className="flex items-center gap-3 rounded-lg bg-[var(--ag-bg-control-subtle)] px-2.5 py-1 text-xs text-[var(--ag-text-muted)]">
              <span>
                Calls <strong className="font-mono text-[var(--ag-text-primary)]">{usage?.calls ?? 0}</strong>
              </span>
              <span>
                Avg <strong className="font-mono text-[var(--ag-text-primary)]">{tokensAvg}</strong>
              </span>
              <span>
                Peak <strong className="font-mono text-[var(--ag-text-primary)]">{tokensMax}</strong>
              </span>
            </div>
          </div>

          <TokenSplineChart series={usage?.tokens?.series ?? []} budget={activeBudget} />
        </Card>

        {/* RIGHT: CONNECTION & SETUP CONTROLS */}
        <Card className="flex flex-col justify-between gap-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-5">
          <div className="flex flex-col gap-3.5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-[14px] leading-5 font-medium tracking-[-0.1px] text-[var(--ag-text-primary)]">
                Connection &amp; Setup
              </h2>
              <div
                role="group"
                aria-label="Setup mode"
                className="inline-flex items-center rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] p-0.5"
              >
                {(
                  [
                    { key: "connect", label: "IDE" },
                    { key: "store", label: "Store" },
                  ] as const
                ).map((tab) => (
                  <button
                    key={tab.key}
                    type="button"
                    onClick={() => setNotchTab(tab.key)}
                    aria-pressed={notchTab === tab.key}
                    className={cn(
                      "rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors",
                      notchTab === tab.key
                        ? "bg-[var(--ag-bg-segmented-active)] text-[var(--ag-text-primary)] shadow-xs"
                        : "text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
                    )}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            </div>

            {notchTab === "connect" ? (
              <div className="flex flex-col divide-y divide-[var(--ag-border-subtle)]">
                <div className="pb-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[13px] font-medium text-[var(--ag-text-primary)]">
                      CLI Connection
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-[var(--ag-text-muted)]">
                    Writes standing rules and Agent Skill for your editor.
                  </p>
                  <div className="mt-2.5 flex items-center justify-between gap-2 rounded-lg border border-[var(--ag-border-default)] bg-[var(--ag-bg-code)] px-2.5 py-1.5">
                    <code className="truncate font-mono text-xs text-[var(--ag-text-code)]">
                      {connectCmd}
                    </code>
                    <Button
                      size="xs"
                      variant="ghost"
                      onClick={copyCommand}
                      className="shrink-0 text-xs"
                    >
                      <CopyIcon className="size-3" />
                      Copy
                    </Button>
                  </div>
                </div>

                <div className="pt-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[13px] font-medium text-[var(--ag-text-primary)]">
                      Agent Prompt
                    </span>
                    <Button size="xs" variant="outline" onClick={copyPrompt}>
                      <CopyIcon className="size-3" />
                      Copy prompt
                    </Button>
                  </div>
                  <p className="mt-0.5 text-xs text-[var(--ag-text-muted)]">
                    Paste into any coding chat to load Lore context immediately.
                  </p>
                </div>
              </div>
            ) : (
              <div className="flex flex-col divide-y divide-[var(--ag-border-subtle)]">
                <div className="flex items-center justify-between pb-3">
                  <div>
                    <div className="text-[13px] font-medium text-[var(--ag-text-primary)]">
                      Approved Skills
                    </div>
                    <div className="text-xs text-[var(--ag-text-muted)]">
                      Ready to serve into context
                    </div>
                  </div>
                  <span className="font-mono text-sm font-semibold text-[var(--ag-text-primary)]">
                    {stableSkillsCount}
                  </span>
                </div>
                <div className="flex items-center justify-between py-3">
                  <div>
                    <div className="text-[13px] font-medium text-[var(--ag-text-primary)]">
                      Inbox Waiting
                    </div>
                    <div className="text-xs text-[var(--ag-text-muted)]">
                      Needs role assignment
                    </div>
                  </div>
                  <span className="font-mono text-sm font-semibold text-[var(--ag-text-primary)]">
                    {waitingCount}
                  </span>
                </div>
                <div className="flex items-center justify-between pt-3">
                  <div>
                    <div className="text-[13px] font-medium text-[var(--ag-text-primary)]">
                      Active Personas
                    </div>
                    <div className="text-xs text-[var(--ag-text-muted)]">
                      Role routers in `.lore/`
                    </div>
                  </div>
                  <span className="font-mono text-sm font-semibold text-[var(--ag-text-primary)]">
                    {personas.length}
                  </span>
                </div>
              </div>
            )}
          </div>

          <div className="flex items-center justify-between border-t border-[var(--ag-border-subtle)] pt-3">
            <Link
              href="/connect"
              className="inline-flex items-center gap-1 text-xs font-medium text-[var(--ag-text-link)] hover:underline"
            >
              View connect guide
              <ArrowRightIcon className="size-3" />
            </Link>
            <Link
              href="/settings"
              className="text-xs text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
            >
              Budget settings
            </Link>
          </div>
        </Card>
      </div>

      {/* FULL-WIDTH BOTTOM TABLE CARD */}
      <Card className="gap-0 overflow-hidden rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] py-0">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--ag-border-default)] px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <h2 className="text-[14px] leading-5 font-medium tracking-[-0.1px] text-[var(--ag-text-primary)]">
              Skills &amp; Activity
            </h2>
            <span className="rounded-md bg-[var(--ag-bg-code)] px-2 py-0.5 font-mono text-[11px] text-[var(--ag-text-code)]">
              {filteredSkills.length} skill{filteredSkills.length === 1 ? "" : "s"}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <div className="relative w-56">
              <SearchIcon className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-[var(--ag-text-muted)]" />
              <Input
                value={tableFilter}
                onChange={(event) => setTableFilter(event.target.value)}
                placeholder="Filter skills, personas..."
                aria-label="Filter skills"
                className="h-8 rounded-lg border-[var(--ag-border-default)] bg-[var(--ag-bg-input)] pl-8 text-xs"
              />
            </div>
            <Link
              href="/skills"
              className="inline-flex h-8 items-center rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-2.5 text-xs font-medium text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control)]"
            >
              Manage all
            </Link>
          </div>
        </div>

        {filteredSkills.length === 0 ? (
          <div className="px-5 py-8 text-center text-xs text-[var(--ag-text-muted)]">
            {skills.length === 0 ? (
              <>
                No skills saved yet.{" "}
                <button
                  type="button"
                  onClick={() => setModal("skills")}
                  className="font-medium text-[var(--ag-text-link)] hover:underline"
                >
                  Add your first skill
                </button>
                .
              </>
            ) : (
              "No skills match that filter."
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-[var(--ag-border-subtle)] bg-[var(--ag-bg-shell)]/60">
                  <th className="px-5 py-2.5 text-[11px] font-medium tracking-[0.2px] text-[var(--ag-text-muted)] uppercase">
                    Skill / Name
                  </th>
                  <th className="px-4 py-2.5 text-[11px] font-medium tracking-[0.2px] text-[var(--ag-text-muted)] uppercase">
                    Persona
                  </th>
                  <th className="px-4 py-2.5 text-[11px] font-medium tracking-[0.2px] text-[var(--ag-text-muted)] uppercase">
                    Status
                  </th>
                  <th className="px-5 py-2.5 text-right text-[11px] font-medium tracking-[0.2px] text-[var(--ag-text-muted)] uppercase">
                    Calls
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--ag-border-subtle)] text-[13px]">
                {filteredSkills.slice(0, 8).map((skill) => {
                  const isStable = skill.status === "stable"
                  const calls =
                    skillCallCounts.get(skill.id) ?? skillCallCounts.get(skill.title) ?? 0
                  return (
                    <tr
                      key={skill.id}
                      className="transition-colors hover:bg-[var(--ag-bg-control-subtle)]/60"
                    >
                      <td className="px-5 py-3">
                        <Link
                          href={skillHref(skill.id)}
                          className="font-medium text-[var(--ag-text-primary)] hover:text-[var(--ag-text-link)] hover:underline"
                        >
                          {skill.title}
                        </Link>
                        {skill.summary ? (
                          <div className="mt-0.5 max-w-md truncate text-xs text-[var(--ag-text-muted)]">
                            {skill.summary}
                          </div>
                        ) : null}
                      </td>
                      <td className="px-4 py-3">
                        {skill.persona ? (
                          <Link
                            href={personaHref(skill.persona)}
                            className="inline-block rounded-md bg-[var(--ag-bg-code)] px-2 py-0.5 font-mono text-xs text-[var(--ag-text-code)] hover:underline"
                          >
                            {skill.persona.replace(/^persona:/, "")}
                          </Link>
                        ) : (
                          <span className="text-xs text-[var(--ag-text-muted)]">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={cn(
                            "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium",
                            isStable
                              ? "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                              : "bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)]"
                          )}
                        >
                          {isStable ? <CheckIcon className="size-3" /> : null}
                          {statusLabel(skill.status)}
                        </span>
                      </td>
                      <td className="px-5 py-3 text-right font-mono text-[13px] text-[var(--ag-text-secondary)] tabular-nums">
                        {calls}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {modal ? (
        <Onboarding
          panel={modal}
          initial={{ completed: true, step: "done" }}
          onDone={() => {
            const kind = modal
            setModal(null)
            toast.success(
              kind === "persona"
                ? "Persona saved as a draft."
                : kind === "convention"
                  ? "Convention saved as a draft."
                  : "Skills added."
            )
            reload()
          }}
          onClose={() => setModal(null)}
        />
      ) : null}
    </>
  )
}
