"use client"

import Link from "next/link"
import { useEffect, useMemo, useRef, useState } from "react"
import {
  ArrowUpRightIcon,
  CheckCircle2Icon,
  CheckIcon,
  Loader2Icon,
  PlayIcon,
  ShieldAlertIcon,
  ShieldCheckIcon,
  TerminalIcon,
} from "lucide-react"
import { toast } from "sonner"

import { PageHero } from "@/components/page-hero"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { teamApi } from "@/lib/api"
import { DEFAULT_TEAM_CONFIG, teamPlaygroundPresets } from "@/lib/demo/config"
import {
  loadTeamDemo,
  requestTeamAmendment,
  routeTeamContext,
  type DemoMember,
  type TeamContextEnvelope,
} from "@/lib/demo/store"
import { cn } from "@/lib/utils"

type AmendmentEnvelope = ReturnType<typeof requestTeamAmendment>

const DEFAULT_PRESETS = teamPlaygroundPresets(DEFAULT_TEAM_CONFIG)

const PIPELINE_STEPS = [
  "Fetching scoped task context from the Control Plane",
  "Scanning .lore/ personas for task fit",
  "Running SkillSpector governance gate (blocking drafts & critical findings)",
  "Packing approved skills within token budget",
  "Querying Graphify codebase map for file hints",
  "Evaluating lore_check_boundary against allowed_paths",
] as const

const AMENDMENT_STEP = "Routing lore_request_amendment to the Control Plane"

function prefersReducedMotion() {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return false
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches
}

export default function PlaygroundPage() {
  const [presets, setPresets] = useState(DEFAULT_PRESETS)
  const [budgetLimit, setBudgetLimit] = useState<number>(800)
  const [members, setMembers] = useState<DemoMember[]>([])
  const [memberEmail, setMemberEmail] = useState<string>(DEFAULT_PRESETS[0].memberEmail)
  const [task, setTask] = useState<string>(DEFAULT_PRESETS[0].task)
  const [file, setFile] = useState<string>(DEFAULT_PRESETS[0].file)
  const [cmdTab, setCmdTab] = useState<"cli" | "mcp">("cli")

  const [envelope, setEnvelope] = useState<TeamContextEnvelope | null>(null)
  const [amendmentEnvelope, setAmendmentEnvelope] = useState<AmendmentEnvelope | null>(null)
  const [running, setRunning] = useState(false)
  const [requestingAmendment, setRequestingAmendment] = useState(false)
  const [activeStep, setActiveStep] = useState<number>(-1)
  const [showAmendmentStep, setShowAmendmentStep] = useState(false)

  const [logging, setLogging] = useState(false)
  const [loggedIds, setLoggedIds] = useState<Set<string>>(new Set())
  const [history, setHistory] = useState<
    Array<{
      id: string
      task: string
      persona: string
      owner: string
      used: number
      limit: number
      verdict: string
    }>
  >([])
  const runIdRef = useRef(0)

  const cliCommand = useMemo(
    () => `lore-solo context ${JSON.stringify(task)}${file ? ` --file ${file}` : ""} --json`,
    [task, file]
  )

  const mcpCommand = useMemo(
    () =>
      `lore_check_boundary ${JSON.stringify({ file_path: file || "frontend/src/app/page.tsx" })}\nlore-solo team status`,
    [file]
  )

  useEffect(() => {
    const id = window.setTimeout(() => {
      const state = loadTeamDemo()
      const nextPresets = teamPlaygroundPresets(state.demoConfig || DEFAULT_TEAM_CONFIG)
      setPresets(nextPresets)
      setBudgetLimit(state.settings?.token_budget || 800)
      setMembers(state.members)
      setTask(nextPresets[0].task)
      setFile(nextPresets[0].file)
      setMemberEmail(
        state.members.some((m) => m.email === nextPresets[0].memberEmail)
          ? nextPresets[0].memberEmail
          : state.members[0]?.email || DEFAULT_PRESETS[0].memberEmail
      )
    }, 0)
    return () => {
      window.clearTimeout(id)
      runIdRef.current += 1
    }
  }, [])

  const selectedMember = useMemo(
    () => members.find((m) => m.email === memberEmail) || members[0],
    [members, memberEmail]
  )

  async function run(nextTask = task, nextFile = file, nextMember = memberEmail) {
    const token = ++runIdRef.current
    setRunning(true)
    setEnvelope(null)
    setAmendmentEnvelope(null)
    setShowAmendmentStep(false)
    setActiveStep(0)

    const delayMs = prefersReducedMotion() ? 0 : 210
    for (let i = 0; i < PIPELINE_STEPS.length; i += 1) {
      if (runIdRef.current !== token) return
      setActiveStep(i)
      if (delayMs > 0) {
        await new Promise((resolve) => window.setTimeout(resolve, delayMs))
      }
    }

    if (runIdRef.current !== token) return
    const latestState = loadTeamDemo()
    setMembers(latestState.members)
    const result = routeTeamContext(latestState, {
      task: nextTask,
      file: nextFile,
      memberEmail: nextMember,
    })
    setEnvelope(result)
    setActiveStep(PIPELINE_STEPS.length)
    setRunning(false)
    setHistory((prev) => [
      {
        id: result.decision_id,
        task: nextTask,
        persona: result.persona,
        owner: result.team_context.owner,
        used: result.budget.used,
        limit: result.budget.limit,
        verdict: result.verdict,
      },
      ...prev.filter((item) => item.id !== result.decision_id).slice(0, 4),
    ])
    // Persist the playground run into demo state so Overview & Decisions update immediately.
    teamApi
      .logReceipt(result as unknown as Record<string, unknown>)
      .then(() => {
        setLoggedIds((prev) => new Set(prev).add(result.decision_id))
      })
      .catch(() => {})
  }

  async function handleRequestAmendment() {
    if (!envelope || requestingAmendment || running) return
    const token = runIdRef.current
    setRequestingAmendment(true)
    setShowAmendmentStep(true)
    setActiveStep(PIPELINE_STEPS.length)

    const delayMs = prefersReducedMotion() ? 0 : 260
    if (delayMs > 0) {
      await new Promise((resolve) => window.setTimeout(resolve, delayMs))
    }
    if (runIdRef.current !== token) return

    const latest = loadTeamDemo()
    const res = requestTeamAmendment(latest, {
      memberEmail: envelope.team_context.owner,
      file: envelope.boundary.file || file,
      description: `Request access to ${envelope.boundary.file || file} for "${task}"`,
    })
    setAmendmentEnvelope(res)
    setActiveStep(PIPELINE_STEPS.length + 1)
    setRequestingAmendment(false)
    toast.success("Amendment requested. Approve it in Amendments, then re-run.")
  }

  async function logReceipt() {
    if (!envelope || logging || loggedIds.has(envelope.decision_id)) return
    setLogging(true)
    try {
      await teamApi.logReceipt(envelope as unknown as Record<string, unknown>)
      setLoggedIds((prev) => new Set(prev).add(envelope.decision_id))
      toast.success(`Receipt ${envelope.decision_id} logged to Decisions.`)
    } finally {
      setLogging(false)
    }
  }

  const budgetPct = envelope
    ? Math.min(100, Math.round((envelope.budget.used / Math.max(1, envelope.budget.limit)) * 100))
    : 0
  const isLogged = envelope ? loggedIds.has(envelope.decision_id) : false
  const visibleSteps = showAmendmentStep ? [...PIPELINE_STEPS, AMENDMENT_STEP] : [...PIPELINE_STEPS]

  return (
    <>
      <PageHero
        title="Agent playground"
        subtitle="Run a governed lore-solo context call against the in-browser Team sandbox and watch routing, SkillSpector, token packing, and boundary enforcement in real time."
      />
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="flex flex-col gap-4">
          <Card className="flex flex-col gap-3.5 p-5">
            <div>
              <p className="mb-2 text-[11.5px] font-semibold uppercase tracking-wide text-muted-foreground">
                Try a scenario
              </p>
              <div className="flex flex-wrap gap-2">
                {presets.map((preset) => {
                  const selected = task === preset.task && file === preset.file && memberEmail === preset.memberEmail
                  return (
                    <button
                      key={`${preset.tag}-${preset.task}`}
                      type="button"
                      disabled={running || requestingAmendment}
                      onClick={() => {
                        setTask(preset.task)
                        setFile(preset.file)
                        setMemberEmail(preset.memberEmail)
                        void run(preset.task, preset.file, preset.memberEmail)
                      }}
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-left text-[12px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)] disabled:opacity-50",
                        selected
                          ? "border-[var(--lore-lavender)] bg-[var(--ag-bg-control)] font-medium text-foreground"
                          : "border-[var(--ag-border-control)] bg-card text-muted-foreground hover:text-foreground"
                      )}
                    >
                      <span className="font-mono text-[10px] font-semibold uppercase opacity-75">
                        {preset.tag}
                      </span>
                      <span>{preset.task}</span>
                    </button>
                  )
                })}
              </div>
            </div>

            <div>
              <label className="block text-[12px] font-medium text-[var(--ag-text-muted)]">
                Impersonate member
                <select
                  value={memberEmail}
                  onChange={(event) => setMemberEmail(event.target.value)}
                  className="mt-1 w-full rounded-xl border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] px-2.5 py-2 text-[13px] text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
                >
                  {members.map((member) => (
                    <option key={member.email} value={member.email}>
                      {member.email} · {member.role}
                    </option>
                  ))}
                </select>
              </label>
              {selectedMember ? (
                <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                  <span>Active boundaries:</span>
                  {selectedMember.allowed_paths.map((glob) => (
                    <span
                      key={glob}
                      className="rounded-md bg-[var(--lore-sage)]/30 px-2 py-0.5 font-mono text-[10.5px] text-foreground"
                    >
                      {glob}
                    </span>
                  ))}
                </div>
              ) : null}
            </div>

            <label className="text-[12px] font-medium text-[var(--ag-text-muted)]">
              Task prompt
              <textarea
                value={task}
                onChange={(event) => setTask(event.target.value)}
                rows={3}
                className="mt-1 w-full rounded-xl border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] p-2.5 text-[13px] text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
              />
            </label>

            <label className="text-[12px] font-medium text-[var(--ag-text-muted)]">
              Target file (for Graphify map hints)
              <input
                value={file}
                onChange={(event) => setFile(event.target.value)}
                className="mt-1 w-full rounded-xl border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] p-2.5 font-mono text-[12px] text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
              />
            </label>

            <div className="overflow-hidden rounded-xl border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-code)]">
              <div className="flex items-center justify-between border-b border-border/60 px-3 py-1.5 text-[11px] text-muted-foreground">
                <span className="inline-flex items-center gap-2 font-mono">
                  <TerminalIcon className="size-3" />
                  <span>CLI command</span>
                  <span className="inline-flex rounded-md border border-border/70 bg-background/40 p-0.5 text-[10px]">
                    <button
                      type="button"
                      onClick={() => setCmdTab("cli")}
                      className={cn(
                        "rounded px-1.5 py-0.5 transition-colors",
                        cmdTab === "cli"
                          ? "bg-[var(--ag-bg-control)] font-semibold text-foreground"
                          : "text-muted-foreground hover:text-foreground"
                      )}
                    >
                      CLI
                    </button>
                    <button
                      type="button"
                      onClick={() => setCmdTab("mcp")}
                      className={cn(
                        "rounded px-1.5 py-0.5 transition-colors",
                        cmdTab === "mcp"
                          ? "bg-[var(--ag-bg-control)] font-semibold text-foreground"
                          : "text-muted-foreground hover:text-foreground"
                      )}
                    >
                      MCP
                    </button>
                  </span>
                </span>
                <span className="font-mono">schema: lore.agent/1</span>
              </div>
              <pre className="overflow-x-auto p-3 font-mono text-[12px] text-[var(--ag-text-code)]">
                {cmdTab === "cli" ? cliCommand : mcpCommand}
              </pre>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                disabled={running || requestingAmendment || !task.trim()}
                onClick={() => void run()}
              >
                {running ? <Loader2Icon className="size-3.5 animate-spin" /> : <PlayIcon className="size-3.5" />}
                {running ? "Routing context…" : "Run context"}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => void logReceipt()}
                disabled={!envelope || running || logging || isLogged}
              >
                {logging ? (
                  <Loader2Icon className="size-3.5 animate-spin" />
                ) : isLogged ? (
                  <CheckIcon className="size-3.5" />
                ) : null}
                {logging ? "Logging receipt…" : isLogged ? `Logged ${envelope?.decision_id}` : "Log receipt"}
              </Button>
              {isLogged ? (
                <Link
                  href="/decisions"
                  className="inline-flex items-center gap-1 rounded-full border border-border px-3 py-1.5 text-xs font-medium text-foreground hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
                >
                  View in Decisions
                  <ArrowUpRightIcon className="size-3" />
                </Link>
              ) : null}
            </div>
          </Card>

          {history.length > 0 ? (
            <Card className="p-4">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-[13px] font-semibold">Recent playground runs</h2>
                <span className="font-mono text-[11px] text-muted-foreground">{history.length} run(s)</span>
              </div>
              <div className="space-y-1.5">
                {history.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center justify-between gap-2 rounded-lg border border-border/70 px-2.5 py-1.5 text-[12px]"
                  >
                    <div className="min-w-0 truncate">
                      <span className="font-mono text-[11px] text-muted-foreground">{item.id}</span>
                      <span className="mx-1.5 text-muted-foreground">·</span>
                      <span className="font-medium">{item.owner.split("@")[0]}</span>
                      <span className="mx-1 text-muted-foreground">/</span>
                      <span className="text-muted-foreground">{item.persona}</span>
                      <span className="ml-1.5 text-muted-foreground">{item.task}</span>
                    </div>
                    <span className="shrink-0 font-mono text-[11px] text-muted-foreground">
                      {item.used}/{item.limit} tok
                    </span>
                  </div>
                ))}
              </div>
            </Card>
          ) : null}
        </div>

        <Card className="flex flex-col gap-4 p-5">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-[15px] font-semibold tracking-[-0.01em]">Execution &amp; envelope</h2>
              <p className="text-[12px] text-muted-foreground">
                Live deterministic routing trace from the in-browser sandbox.
              </p>
            </div>
            {running || requestingAmendment ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--ag-bg-control)] px-2.5 py-1 text-[11px] font-semibold text-foreground">
                <Loader2Icon className="size-3 animate-spin" />
                Running pipeline
              </span>
            ) : envelope ? (
              <span
                className={cn(
                  "inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold",
                  envelope.verdict === "denied"
                    ? "bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]"
                    : "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                )}
              >
                {envelope.verdict === "denied" ? (
                  <ShieldAlertIcon className="size-3" />
                ) : (
                  <CheckCircle2Icon className="size-3" />
                )}
                {envelope.verdict}
              </span>
            ) : null}
          </div>

          {activeStep >= 0 ? (
            <div
              aria-live="polite"
              className="space-y-1.5 rounded-xl border border-border bg-muted/40 p-3"
            >
              {visibleSteps.map((label, idx) => {
                const done = activeStep > idx
                const active = (running || requestingAmendment) && activeStep === idx
                return (
                  <div key={label} className="flex items-center gap-2 text-[12px]">
                    {done ? (
                      <CheckCircle2Icon className="size-3.5 shrink-0 text-[var(--lore-sage-deep)]" />
                    ) : active ? (
                      <Loader2Icon className="size-3.5 shrink-0 animate-spin text-[var(--lore-lavender)]" />
                    ) : (
                      <span className="size-3.5 shrink-0 rounded-full border border-border" />
                    )}
                    <span
                      className={cn(
                        done ? "text-foreground" : active ? "font-medium text-foreground" : "text-muted-foreground"
                      )}
                    >
                      {label}
                    </span>
                  </div>
                )
              })}
            </div>
          ) : null}

          {envelope ? (
            <div className="space-y-3.5 text-[13px]" aria-live="polite">
              <div className="rounded-xl border border-border bg-card p-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
                  <span>
                    Persona <strong>{envelope.persona_title || envelope.persona}</strong>{" "}
                    <span className="font-mono text-[11px] text-muted-foreground">({envelope.decision_id})</span>
                  </span>
                  <span className="font-mono text-[11.5px]">
                    <strong>{envelope.budget.used}</strong> / {envelope.budget.limit} tokens{" "}
                    <span className="text-[var(--lore-sage-deep)]">
                      ({envelope.savings_pct}% saved vs ~{envelope.raw_tokens})
                    </span>
                  </span>
                </div>
                <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-muted">
                  <div
                    className="h-full rounded-full transition-all duration-500"
                    style={{
                      width: `${budgetPct}%`,
                      background: "linear-gradient(90deg, var(--lore-lavender), var(--ag-status-success-fg))",
                    }}
                  />
                </div>
              </div>

              <div
                className={cn(
                  "flex flex-wrap items-center justify-between gap-2.5 rounded-xl border p-3 text-[12px]",
                  envelope.boundary.verdict === "ok"
                    ? "border-[var(--ag-status-success-fg)]/25 bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                    : "border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]"
                )}
              >
                <div className="flex min-w-0 items-start gap-2">
                  {envelope.boundary.verdict === "ok" ? (
                    <ShieldCheckIcon className="mt-0.5 size-4 shrink-0" />
                  ) : (
                    <ShieldAlertIcon className="mt-0.5 size-4 shrink-0" />
                  )}
                  <div className="min-w-0">
                    <div className="font-semibold">
                      {envelope.boundary.verdict === "ok" ? "ALLOWED · proceed" : "DENIED · stop"}
                    </div>
                    <div className="mt-0.5 text-[11.5px] opacity-90">
                      {envelope.boundary.verdict === "ok" ? (
                        <>
                          Matched <code className="font-mono">{envelope.boundary.matched_pattern}</code> for{" "}
                          <code className="font-mono">{envelope.team_context.owner}</code>
                          {envelope.team_context.task_id ? ` (task #${envelope.team_context.task_id})` : ""}.
                        </>
                      ) : (
                        <>
                          <code className="font-mono">{envelope.boundary.file || file}</code> is outside{" "}
                          <code className="font-mono">{envelope.team_context.owner}</code>&apos;s{" "}
                          <code className="font-mono">
                            [{envelope.boundary.allowed_paths.join(", ") || "none"}]
                          </code>
                          .
                        </>
                      )}
                    </div>
                  </div>
                </div>
                {envelope.boundary.verdict === "denied" ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={requestingAmendment || Boolean(amendmentEnvelope)}
                    onClick={() => void handleRequestAmendment()}
                    className="shrink-0 bg-background/70 text-foreground"
                  >
                    {requestingAmendment ? (
                      <Loader2Icon className="size-3 animate-spin" />
                    ) : null}
                    {amendmentEnvelope ? "Amendment queued" : "Request amendment"}
                  </Button>
                ) : null}
              </div>

              {amendmentEnvelope ? (
                <div className="space-y-2 rounded-xl border border-[var(--ag-status-warning-fg)]/30 bg-[var(--ag-status-warning-bg)] p-3 text-[12px] text-[var(--ag-status-warning-fg)]">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold">
                      {amendmentEnvelope.schema} · {amendmentEnvelope.verdict} / {amendmentEnvelope.directive}
                    </span>
                    <Link
                      href="/admin/amendments"
                      className="inline-flex items-center gap-1 font-semibold underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
                    >
                      Open Amendments
                      <ArrowUpRightIcon className="size-3.5" />
                    </Link>
                  </div>
                  <p className="text-[11.5px] opacity-90">{amendmentEnvelope.summary}</p>
                  <pre className="max-h-[160px] overflow-auto rounded-lg bg-[var(--ag-bg-code)] p-2.5 font-mono text-[11px] text-[var(--ag-text-code)]">
                    {JSON.stringify(amendmentEnvelope, null, 2)}
                  </pre>
                </div>
              ) : null}

              <div className="grid gap-2.5 sm:grid-cols-2">
                <div className="rounded-xl border border-border p-3">
                  <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                    Included skills ({envelope.skills.length})
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {envelope.skills.map((id) => (
                      <Link
                        key={id}
                        href={`/skills?skill=${encodeURIComponent(id)}`}
                        className="rounded-full bg-[var(--lore-sage)]/30 px-2.5 py-0.5 font-mono text-[11px] text-foreground hover:underline"
                      >
                        {id}
                      </Link>
                    ))}
                  </div>
                </div>
                <div className="rounded-xl border border-border p-3">
                  <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                    Withheld drafts ({envelope.withheld.length})
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {envelope.withheld.map((row) => (
                      <Link
                        key={row.id}
                        href={`/skills?skill=${encodeURIComponent(row.id)}`}
                        title={row.reason}
                        className={cn(
                          "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-mono text-[11px] hover:underline",
                          row.severity === "critical"
                            ? "bg-destructive/15 text-destructive"
                            : "bg-muted text-muted-foreground"
                        )}
                      >
                        {row.severity === "critical" ? <ShieldAlertIcon className="size-3" /> : null}
                        {row.id}
                      </Link>
                    ))}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-muted-foreground">
                <span>
                  Conventions:{" "}
                  <strong className="font-mono text-foreground">{envelope.conventions.join(", ") || "none"}</strong>
                </span>
                <span>
                  Map hints:{" "}
                  <strong className="font-mono text-foreground">{envelope.files.join(", ") || "none"}</strong>
                </span>
              </div>

              <pre className="max-h-[340px] overflow-auto rounded-xl bg-[var(--ag-bg-code)] p-3.5 font-mono text-[11px] text-[var(--ag-text-code)]">
                {JSON.stringify(envelope, null, 2)}
              </pre>
            </div>
          ) : !running ? (
            <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-border p-8 text-center">
              <p className="text-[13px] font-medium text-foreground">Pick a scenario or run a custom task</p>
              <p className="mt-1 max-w-sm text-[12px] text-muted-foreground">
                Lore Team will resolve the member&apos;s scoped task, filter drafts with SkillSpector, pack skills
                into the {budgetLimit}-token budget, evaluate <code className="font-mono">allowed_paths</code>, and emit a typed{" "}
                <code className="font-mono">lore.agent/1</code> envelope.
              </p>
            </div>
          ) : null}
        </Card>
      </div>
    </>
  )
}
