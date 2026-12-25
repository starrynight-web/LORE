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
  TerminalIcon,
} from "lucide-react"
import { toast } from "sonner"

import { PageHero } from "@/components/page-hero"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { api } from "@/lib/api"
import { DEFAULT_SOLO_CONFIG, soloPlaygroundPresets } from "@/lib/demo/config"
import { routeContext } from "@/lib/demo/context-engine"
import { loadDemoState } from "@/lib/demo/store"
import { skillHref } from "@/lib/routes"
import { cn } from "@/lib/utils"

type Envelope = ReturnType<typeof routeContext>

const DEFAULT_PRESETS = soloPlaygroundPresets(DEFAULT_SOLO_CONFIG)

const PIPELINE_STEPS = [
  "Scanning .lore/ personas for task fit",
  "Running SkillSpector governance gate (blocking drafts & critical findings)",
  "Packing approved skills within token budget",
  "Querying Graphify codebase map for file hints",
] as const

export default function PlaygroundPage() {
  const [presets, setPresets] = useState(DEFAULT_PRESETS)
  const [task, setTask] = useState<string>(DEFAULT_PRESETS[0].task)
  const [file, setFile] = useState<string>(DEFAULT_PRESETS[0].file)
  const [envelope, setEnvelope] = useState<Envelope | null>(null)
  const [running, setRunning] = useState(false)
  const [activeStep, setActiveStep] = useState<number>(-1)
  const [logging, setLogging] = useState(false)
  const [loggedIds, setLoggedIds] = useState<Set<string>>(new Set())
  const [history, setHistory] = useState<Array<{ id: string; task: string; persona: string; used: number; limit: number; verdict: string }>>([])
  const runIdRef = useRef(0)

  const command = useMemo(
    () => `lore-solo context ${JSON.stringify(task)}${file ? ` --file ${file}` : ""} --json`,
    [task, file]
  )

  useEffect(() => {
    const next = soloPlaygroundPresets(loadDemoState().demoConfig || DEFAULT_SOLO_CONFIG)
    setPresets(next)
    setTask(next[0].task)
    setFile(next[0].file)
    return () => {
      runIdRef.current += 1
    }
  }, [])

  async function run(nextTask = task, nextFile = file) {
    const token = ++runIdRef.current
    setRunning(true)
    setEnvelope(null)
    setActiveStep(0)

    for (let i = 0; i < PIPELINE_STEPS.length; i += 1) {
      if (runIdRef.current !== token) return
      setActiveStep(i)
      await new Promise((resolve) => window.setTimeout(resolve, 210))
    }

    if (runIdRef.current !== token) return
    const result = routeContext(loadDemoState(), nextTask, nextFile)
    setEnvelope(result)
    setActiveStep(PIPELINE_STEPS.length)
    setRunning(false)
    setHistory((prev) => [
      {
        id: result.decision_id,
        task: nextTask,
        persona: result.persona,
        used: result.budget.used,
        limit: result.budget.limit,
        verdict: result.verdict,
      },
      ...prev.filter((item) => item.id !== result.decision_id).slice(0, 4),
    ])
    // Persist the playground run into demo state so Overview & Decisions update immediately.
    api("/api/demo/receipt", { method: "POST", body: JSON.stringify({ envelope: result }) })
      .then(() => {
        setLoggedIds((prev) => new Set(prev).add(result.decision_id))
      })
      .catch(() => {})
  }

  async function logReceipt() {
    if (!envelope || logging || loggedIds.has(envelope.decision_id)) return
    setLogging(true)
    try {
      await api("/api/demo/receipt", { method: "POST", body: JSON.stringify({ envelope }) })
      setLoggedIds((prev) => new Set(prev).add(envelope.decision_id))
      toast.success(`Receipt ${envelope.decision_id} logged to Decisions.`)
    } finally {
      setLogging(false)
    }
  }

  const budgetPct = envelope ? Math.min(100, Math.round((envelope.budget.used / Math.max(1, envelope.budget.limit)) * 100)) : 0
  const isLogged = envelope ? loggedIds.has(envelope.decision_id) : false

  return (
    <>
      <PageHero
        title="Agent playground"
        subtitle="Run a governed lore-solo context call against the in-browser sandbox and watch routing, SkillSpector, and token packing in real time."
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
                  const selected = task === preset.task
                  return (
                    <button
                      key={preset.task}
                      type="button"
                      disabled={running}
                      onClick={() => {
                        setTask(preset.task)
                        setFile(preset.file)
                        void run(preset.task, preset.file)
                      }}
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-left text-[12px] transition-colors",
                        selected
                          ? "border-[var(--lore-lavender)] bg-[var(--ag-bg-control)] text-foreground font-medium"
                          : "border-[var(--ag-border-control)] bg-card text-muted-foreground hover:text-foreground"
                      )}
                    >
                      <span className="font-mono text-[10px] font-semibold uppercase opacity-75">{preset.tag}</span>
                      <span>{preset.task}</span>
                    </button>
                  )
                })}
              </div>
            </div>

            <label className="text-[12px] font-medium text-[var(--ag-text-muted)]">
              Task prompt
              <textarea
                value={task}
                onChange={(event) => setTask(event.target.value)}
                rows={3}
                className="mt-1 w-full rounded-xl border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] p-2.5 text-[13px] text-foreground"
              />
            </label>

            <label className="text-[12px] font-medium text-[var(--ag-text-muted)]">
              Target file (for Graphify map hints)
              <input
                value={file}
                onChange={(event) => setFile(event.target.value)}
                className="mt-1 w-full rounded-xl border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] p-2.5 font-mono text-[12px] text-foreground"
              />
            </label>

            <div className="overflow-hidden rounded-xl border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-code)]">
              <div className="flex items-center justify-between border-b border-white/10 px-3 py-1.5 text-[11px] text-white/60">
                <span className="inline-flex items-center gap-1.5 font-mono">
                  <TerminalIcon className="size-3" />
                  CLI command
                </span>
                <span className="font-mono">schema: lore.agent/1</span>
              </div>
              <pre className="overflow-x-auto p-3 font-mono text-[12px] text-[var(--ag-text-code)]">{command}</pre>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button type="button" disabled={running || !task.trim()} onClick={() => void run()}>
                {running ? <Loader2Icon className="size-3.5 animate-spin" /> : <PlayIcon className="size-3.5" />}
                {running ? "Routing context…" : "Run context"}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={() => void logReceipt()}
                disabled={!envelope || running || logging || isLogged}
              >
                {logging ? <Loader2Icon className="size-3.5 animate-spin" /> : isLogged ? <CheckIcon className="size-3.5" /> : null}
                {logging ? "Logging receipt…" : isLogged ? `Logged ${envelope?.decision_id}` : "Log receipt"}
              </Button>
              {isLogged ? (
                <Link
                  href="/replay"
                  className="inline-flex items-center gap-1 rounded-full border border-border px-3 py-1.5 text-xs font-medium text-foreground hover:bg-muted"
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
                      <span className="font-medium">{item.persona}</span>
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
            {running ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--ag-bg-control)] px-2.5 py-1 text-[11px] font-semibold text-foreground">
                <Loader2Icon className="size-3 animate-spin" />
                Running pipeline
              </span>
            ) : envelope ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-[var(--ag-status-success-bg)] px-2.5 py-1 text-[11px] font-semibold text-[var(--ag-status-success-fg)]">
                <CheckCircle2Icon className="size-3" />
                {envelope.verdict}
              </span>
            ) : null}
          </div>

          {activeStep >= 0 ? (
            <div className="space-y-1.5 rounded-xl border border-border bg-muted/40 p-3">
              {PIPELINE_STEPS.map((label, idx) => {
                const done = activeStep > idx
                const active = running && activeStep === idx
                return (
                  <div key={label} className="flex items-center gap-2 text-[12px]">
                    {done ? (
                      <CheckCircle2Icon className="size-3.5 shrink-0 text-[var(--lore-sage-deep)]" />
                    ) : active ? (
                      <Loader2Icon className="size-3.5 shrink-0 animate-spin text-[var(--lore-lavender)]" />
                    ) : (
                      <span className="size-3.5 shrink-0 rounded-full border border-border" />
                    )}
                    <span className={cn(done ? "text-foreground" : active ? "font-medium text-foreground" : "text-muted-foreground")}>
                      {label}
                    </span>
                  </div>
                )
              })}
            </div>
          ) : null}

          {envelope ? (
            <div className="space-y-3.5 text-[13px]">
              <div className="rounded-xl border border-border bg-card p-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-[12px]">
                  <span>
                    Persona <strong>{envelope.persona_title || envelope.persona}</strong>{" "}
                    <span className="font-mono text-[11px] text-muted-foreground">({envelope.decision_id})</span>
                  </span>
                  <span className="font-mono text-[11.5px]">
                    <strong>{envelope.budget.used}</strong> / {envelope.budget.limit} tokens{" "}
                    <span className="text-[var(--lore-sage-deep)]">({envelope.savings_pct}% saved vs ~{envelope.raw_tokens})</span>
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

              <div className="grid gap-2.5 sm:grid-cols-2">
                <div className="rounded-xl border border-border p-3">
                  <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                    Included skills ({envelope.skills.length})
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {envelope.skills.map((id) => (
                      <Link
                        key={id}
                        href={skillHref(id)}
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
                        href={skillHref(row.id)}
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
                  Conventions: <strong className="font-mono text-foreground">{envelope.conventions.join(", ") || "none"}</strong>
                </span>
                <span>
                  Map hints: <strong className="font-mono text-foreground">{envelope.files.join(", ") || "none"}</strong>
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
                Lore Solo will resolve an approved persona, filter drafts with SkillSpector, pack skills into the 800-token budget, and emit a typed <code className="font-mono">lore.agent/1</code> envelope.
              </p>
            </div>
          ) : null}
        </Card>
      </div>
    </>
  )
}
