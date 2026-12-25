"use client"

import Link from "next/link"
import { useEffect, useMemo, useRef, useState } from "react"
import {
  ArrowUpRight,
  CheckCircle2,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  Wand2,
} from "lucide-react"
import {
  checkBoundary,
  generateContractMock,
  loadTeamDemo,
  updateTeamDemo,
  type DemoMcpEvent,
  type DemoMember,
  type DemoProject,
} from "@/lib/demo/store"

const PRESETS = [
  { label: "Allowed · Frontend", email: "maya@lore.dev", path: "frontend/src/app/page.tsx" },
  { label: "Blocked · Cross-boundary", email: "maya@lore.dev", path: "backend/api/serializers.py" },
  { label: "Allowed · Backend MCP", email: "sam@lore.dev", path: "team_mcp/enforcer.py" },
  { label: "Blocked · Docs-only", email: "alex@lore.dev", path: "backend/payments/charges.py" },
] as const

const BOUNDARY_STEPS = [
  "Connecting to lore-team stdio MCP server",
  "Loading member allowed_paths globs from Control Plane",
  "Evaluating lore_check_boundary verdict",
] as const

const MOCK_STEPS = [
  "Reading .lore/team/contracts/api_schema.yaml",
  "Validating OpenAPI 3.1 response schema",
  "Synthesizing deterministic mock fixture",
] as const

function extractEndpoints(schema: string): string[] {
  const matches = [...schema.matchAll(/^\s*(\/[^\s:]+):/gm)].map((m) => m[1])
  return matches.length ? matches : ["/api/v1/health/"]
}

export default function TeamPlaygroundPage() {
  const [members, setMembers] = useState<DemoMember[]>([])
  const [projects, setProjects] = useState<DemoProject[]>([])
  const [events, setEvents] = useState<DemoMcpEvent[]>([])
  const [mode, setMode] = useState<"boundary" | "mock">("boundary")

  const [email, setEmail] = useState("maya@lore.dev")
  const [filePath, setFilePath] = useState("frontend/src/app/page.tsx")
  const [result, setResult] = useState<ReturnType<typeof checkBoundary> | null>(null)
  const [checking, setChecking] = useState(false)
  const [activeStep, setActiveStep] = useState(-1)
  const [requesting, setRequesting] = useState(false)
  const [note, setNote] = useState("")

  const [projectId, setProjectId] = useState<number>(1)
  const [endpoint, setEndpoint] = useState<string>("/api/v1/tasks/")
  const [mockResult, setMockResult] = useState<ReturnType<typeof generateContractMock> | null>(null)

  const runTokenRef = useRef(0)

  function syncFromStore() {
    const state = loadTeamDemo()
    setMembers(state.members)
    setProjects(state.projects)
    setEvents(state.mcpEvents)
  }

  useEffect(() => {
    const id = window.setTimeout(() => {
      syncFromStore()
    }, 0)
    return () => {
      window.clearTimeout(id)
      runTokenRef.current += 1
    }
  }, [])

  const selectedMember = useMemo(
    () => members.find((m) => m.email === email) || members[0],
    [members, email]
  )

  const selectedProject = useMemo(
    () => projects.find((p) => p.id === projectId) || projects[0],
    [projects, projectId]
  )

  const endpoints = useMemo(
    () => extractEndpoints(selectedProject?.api_schema || ""),
    [selectedProject]
  )

  async function runBoundaryCheck(nextEmail = email, nextPath = filePath) {
    const token = ++runTokenRef.current
    setChecking(true)
    setNote("")
    setResult(null)
    for (let i = 0; i < BOUNDARY_STEPS.length; i += 1) {
      if (runTokenRef.current !== token) return
      setActiveStep(i)
      await new Promise((resolve) => window.setTimeout(resolve, 190))
    }
    if (runTokenRef.current !== token) return
    const res = checkBoundary(nextEmail, nextPath)
    setResult(res)
    setActiveStep(BOUNDARY_STEPS.length)
    setChecking(false)
    syncFromStore()
  }

  async function runMockGen() {
    const token = ++runTokenRef.current
    setChecking(true)
    setMockResult(null)
    for (let i = 0; i < MOCK_STEPS.length; i += 1) {
      if (runTokenRef.current !== token) return
      setActiveStep(i)
      await new Promise((resolve) => window.setTimeout(resolve, 210))
    }
    if (runTokenRef.current !== token) return
    const res = generateContractMock(projectId, endpoint, email)
    setMockResult(res)
    setActiveStep(MOCK_STEPS.length)
    setChecking(false)
    syncFromStore()
  }

  async function requestAmendment() {
    setRequesting(true)
    setNote("")
    await new Promise((resolve) => window.setTimeout(resolve, 420))
    updateTeamDemo((draft) => {
      draft.nextId += 1
      const member = draft.members.find((row) => row.email === email)
      draft.amendments.push({
        id: draft.nextId,
        project: selectedProject?.id || 1,
        project_name: selectedProject?.name || "LORE Cloud Platform",
        requested_by: member?.id || 1,
        requested_by_email: email,
        requested_by_role: member?.role || "member",
        requested_by_allowed_paths: member?.allowed_paths || [],
        description: `Request access to ${filePath}`,
        status: "pending",
        created_at: new Date().toISOString(),
      })
      draft.mcpEvents.unshift({
        id: `trc_amd_${draft.nextId}`,
        time: new Date().toISOString(),
        tool: "lore_request_amendment",
        actor: email,
        target: filePath,
        verdict: "queued",
        latency_ms: 19,
      })
      draft.mcpEvents = draft.mcpEvents.slice(0, 12)
    })
    setRequesting(false)
    setNote("Amendment queued. Approve it in Amendments Review, then re-run this check to see it flip to ALLOWED.")
    syncFromStore()
  }

  const steps = mode === "boundary" ? BOUNDARY_STEPS : MOCK_STEPS

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[18px] font-semibold tracking-tight">Boundary &amp; Auto-Mock playground</h1>
          <p className="mt-0.5 text-[13px] text-[var(--ag-text-muted)]">
            Impersonate a team member to test <code className="font-mono text-[12px]">lore_check_boundary</code> and{" "}
            <code className="font-mono text-[12px]">lore_generate_mock</code> against the live sandbox.
          </p>
        </div>
        <div
          className="inline-flex rounded-[var(--ag-radius-md)] border p-0.5"
          style={{ borderColor: "var(--ag-border-control)", backgroundColor: "var(--ag-bg-surface)" }}
        >
          <button
            type="button"
            onClick={() => {
              setMode("boundary")
              setActiveStep(-1)
            }}
            className="rounded-[6px] px-3 py-1 text-[12px] font-medium transition-colors"
            style={
              mode === "boundary"
                ? { backgroundColor: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }
                : { color: "var(--ag-text-muted)" }
            }
          >
            Boundary check
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("mock")
              setActiveStep(-1)
              if (endpoints[0] && !endpoints.includes(endpoint)) setEndpoint(endpoints[0])
            }}
            className="rounded-[6px] px-3 py-1 text-[12px] font-medium transition-colors"
            style={
              mode === "mock"
                ? { backgroundColor: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }
                : { color: "var(--ag-text-muted)" }
            }
          >
            Auto-Mock API
          </button>
        </div>
      </header>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-4">
          {mode === "boundary" ? (
            <form
              className="space-y-3.5 rounded-[var(--ag-radius-xl)] border p-5"
              style={{ backgroundColor: "var(--ag-bg-surface)", borderColor: "var(--ag-border-default)" }}
              onSubmit={(event) => {
                event.preventDefault()
                void runBoundaryCheck()
              }}
            >
              <div>
                <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-[var(--ag-text-muted)]">
                  Quick test scenarios
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {PRESETS.map((preset) => (
                    <button
                      key={preset.label}
                      type="button"
                      disabled={checking}
                      onClick={() => {
                        setEmail(preset.email)
                        setFilePath(preset.path)
                        void runBoundaryCheck(preset.email, preset.path)
                      }}
                      className="rounded-full border px-2.5 py-1 text-[11.5px] font-medium transition-colors hover:opacity-85 disabled:opacity-50"
                      style={{ borderColor: "var(--ag-border-control)", backgroundColor: "var(--ag-bg-control-subtle)" }}
                    >
                      {preset.label}
                    </button>
                  ))}
                </div>
              </div>

              <label className="block text-[12px] font-medium text-[var(--ag-text-muted)]">
                Impersonate member
                <select
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  className="mt-1 w-full rounded-lg border bg-transparent p-2 text-[13px] text-[var(--ag-text-primary)]"
                  style={{ borderColor: "var(--ag-border-control)" }}
                >
                  {members.map((member) => (
                    <option key={member.email} value={member.email}>
                      {member.email} · {member.role}
                    </option>
                  ))}
                </select>
              </label>

              {selectedMember ? (
                <div className="flex flex-wrap items-center gap-1.5 text-[11.5px] text-[var(--ag-text-muted)]">
                  <span>Active globs:</span>
                  {selectedMember.allowed_paths.map((glob) => (
                    <span
                      key={glob}
                      className="rounded-md px-2 py-0.5 font-mono text-[11px]"
                      style={{ backgroundColor: "var(--well-sage-bg)", color: "var(--well-sage-fg)" }}
                    >
                      {glob}
                    </span>
                  ))}
                </div>
              ) : null}

              <label className="block text-[12px] font-medium text-[var(--ag-text-muted)]">
                Target file path
                <input
                  value={filePath}
                  onChange={(event) => setFilePath(event.target.value)}
                  className="mt-1 w-full rounded-lg border bg-transparent p-2 font-mono text-[12px] text-[var(--ag-text-primary)]"
                  style={{ borderColor: "var(--ag-border-control)" }}
                />
              </label>

              <div className="flex flex-wrap items-center gap-2 pt-1">
                <button
                  type="submit"
                  disabled={checking || !filePath.trim()}
                  className="inline-flex items-center gap-1.5 rounded-md px-3.5 py-2 text-[12px] font-semibold disabled:opacity-60"
                  style={{ background: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }}
                >
                  {checking ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ShieldCheck className="h-3.5 w-3.5" />}
                  {checking ? "Checking MCP boundary…" : "Check boundary"}
                </button>
                <button
                  type="button"
                  disabled={requesting || !filePath.trim()}
                  className="inline-flex items-center gap-1.5 rounded-md border px-3 py-2 text-[12px] font-medium disabled:opacity-60"
                  style={{ borderColor: "var(--ag-border-control)" }}
                  onClick={() => void requestAmendment()}
                >
                  {requesting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                  {requesting ? "Queuing amendment…" : "Request amendment"}
                </button>
              </div>

              {note ? (
                <div
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg px-3 py-2 text-[12px]"
                  style={{ backgroundColor: "var(--well-sage-bg)", color: "var(--well-sage-fg)" }}
                >
                  <span>{note}</span>
                  <Link href="/admin/amendments" prefetch={false} className="inline-flex items-center gap-1 font-semibold underline">
                    Open Amendments
                    <ArrowUpRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              ) : null}
            </form>
          ) : (
            <form
              className="space-y-3.5 rounded-[var(--ag-radius-xl)] border p-5"
              style={{ backgroundColor: "var(--ag-bg-surface)", borderColor: "var(--ag-border-default)" }}
              onSubmit={(event) => {
                event.preventDefault()
                void runMockGen()
              }}
            >
              <label className="block text-[12px] font-medium text-[var(--ag-text-muted)]">
                Project contract
                <select
                  value={projectId}
                  onChange={(event) => {
                    const nextId = Number(event.target.value)
                    setProjectId(nextId)
                    const proj = projects.find((p) => p.id === nextId)
                    const eps = extractEndpoints(proj?.api_schema || "")
                    if (eps[0]) setEndpoint(eps[0])
                  }}
                  className="mt-1 w-full rounded-lg border bg-transparent p-2 text-[13px] text-[var(--ag-text-primary)]"
                  style={{ borderColor: "var(--ag-border-control)" }}
                >
                  {projects.map((proj) => (
                    <option key={proj.id} value={proj.id}>
                      {proj.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block text-[12px] font-medium text-[var(--ag-text-muted)]">
                OpenAPI endpoint
                <select
                  value={endpoint}
                  onChange={(event) => setEndpoint(event.target.value)}
                  className="mt-1 w-full rounded-lg border bg-transparent p-2 font-mono text-[12px] text-[var(--ag-text-primary)]"
                  style={{ borderColor: "var(--ag-border-control)" }}
                >
                  {endpoints.map((ep) => (
                    <option key={ep} value={ep}>
                      {ep}
                    </option>
                  ))}
                </select>
              </label>

              <button
                type="submit"
                disabled={checking}
                className="inline-flex items-center gap-1.5 rounded-md px-3.5 py-2 text-[12px] font-semibold disabled:opacity-60"
                style={{ background: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }}
              >
                {checking ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Wand2 className="h-3.5 w-3.5" />}
                {checking ? "Synthesizing mock…" : "Generate contract mock"}
              </button>
            </form>
          )}

          {/* Live MCP Enforcement Feed */}
          <div
            className="rounded-[var(--ag-radius-xl)] border p-4"
            style={{ backgroundColor: "var(--ag-bg-surface)", borderColor: "var(--ag-border-default)" }}
          >
            <div className="mb-2.5 flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-[12.5px] font-semibold">
                <Terminal className="h-3.5 w-3.5 text-[var(--ag-text-muted)]" />
                Live MCP enforcement log
              </span>
              <span className="font-mono text-[11px] text-[var(--ag-text-muted)]">{events.length} call(s)</span>
            </div>
            <div className="space-y-1.5">
              {events.slice(0, 6).map((evt) => (
                <div
                  key={evt.id}
                  className="flex items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-[11.5px]"
                  style={{ borderColor: "var(--ag-border-subtle)" }}
                >
                  <div className="min-w-0 truncate">
                    <span className="font-mono font-semibold">{evt.tool}</span>
                    <span className="mx-1.5 text-[var(--ag-text-muted)]">·</span>
                    <span className="text-[var(--ag-text-muted)]">{evt.actor}</span>
                    <span className="mx-1.5 text-[var(--ag-text-muted)]">→</span>
                    <span className="font-mono">{evt.target}</span>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <span className="font-mono text-[10.5px] text-[var(--ag-text-muted)]">{evt.latency_ms}ms</span>
                    <span
                      className="rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold uppercase"
                      style={
                        evt.verdict === "ok"
                          ? { backgroundColor: "var(--well-sage-bg)", color: "var(--well-sage-fg)" }
                          : evt.verdict === "denied"
                            ? { backgroundColor: "var(--orange-tint)", color: "var(--orange-text)" }
                            : { backgroundColor: "var(--well-lavender-bg)", color: "var(--well-lavender-fg)" }
                      }
                    >
                      {evt.verdict}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right panel: Live MCP Pipeline & Envelope */}
        <div
          className="flex flex-col gap-3.5 rounded-[var(--ag-radius-xl)] border p-5"
          style={{ backgroundColor: "var(--ag-bg-surface)", borderColor: "var(--ag-border-default)" }}
        >
          <div className="flex items-center justify-between">
            <h2 className="text-[14px] font-semibold">MCP tool response</h2>
            {checking ? (
              <span
                className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold"
                style={{ backgroundColor: "var(--well-lavender-bg)", color: "var(--well-lavender-fg)" }}
              >
                <Loader2 className="h-3 w-3 animate-spin" />
                Evaluating…
              </span>
            ) : mode === "boundary" && result ? (
              <span
                className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase"
                style={
                  result.verdict === "ok"
                    ? { backgroundColor: "var(--well-sage-bg)", color: "var(--well-sage-fg)" }
                    : { backgroundColor: "var(--orange-tint)", color: "var(--orange-text)" }
                }
              >
                {result.verdict === "ok" ? <ShieldCheck className="h-3 w-3" /> : <ShieldAlert className="h-3 w-3" />}
                {result.verdict === "ok" ? "ALLOWED · proceed" : "DENIED · stop"}
              </span>
            ) : mode === "mock" && mockResult ? (
              <span
                className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-mono text-[11px] font-semibold"
                style={{ backgroundColor: "var(--well-sage-bg)", color: "var(--well-sage-fg)" }}
              >
                HTTP {mockResult.http_status} · {mockResult.latency_ms}ms
              </span>
            ) : null}
          </div>

          {activeStep >= 0 ? (
            <div
              className="space-y-1.5 rounded-lg border p-3"
              style={{ borderColor: "var(--ag-border-subtle)", backgroundColor: "var(--ag-bg-control-subtle)" }}
            >
              {steps.map((label, idx) => {
                const done = activeStep > idx
                const active = checking && activeStep === idx
                return (
                  <div key={label} className="flex items-center gap-2 text-[12px]">
                    {done ? (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[var(--green-text)]" />
                    ) : active ? (
                      <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-[var(--lavender-deep)]" />
                    ) : (
                      <span className="h-3.5 w-3.5 shrink-0 rounded-full border border-[var(--ag-border-control)]" />
                    )}
                    <span className={done || active ? "text-[var(--ag-text-primary)]" : "text-[var(--ag-text-muted)]"}>
                      {label}
                    </span>
                  </div>
                )
              })}
            </div>
          ) : null}

          {mode === "boundary" && result ? (
            <p className="text-[12.5px] text-[var(--ag-text-secondary)]">{result.summary}</p>
          ) : null}

          <pre
            className="flex-1 overflow-auto whitespace-pre-wrap break-words rounded-xl border p-4 font-mono text-[12px]"
            style={{
              backgroundColor: "var(--ag-bg-code)",
              borderColor: "var(--ag-border-default)",
              color: "var(--ag-text-code)",
              minHeight: 260,
            }}
          >
            {mode === "boundary"
              ? result
                ? JSON.stringify(result, null, 2)
                : "Select a preset or run a boundary check to inspect the lore.result/1 MCP envelope."
              : mockResult
                ? JSON.stringify(mockResult, null, 2)
                : "Choose an OpenAPI endpoint and generate a deterministic mock payload from api_schema.yaml."}
          </pre>
        </div>
      </div>
    </div>
  )
}
