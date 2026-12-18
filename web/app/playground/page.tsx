"use client"

import { useMemo, useState } from "react"
import { toast } from "sonner"

import { PageHero } from "@/components/page-hero"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { routeContext } from "@/lib/demo/context-engine"
import { loadDemoState } from "@/lib/demo/store"
import { api } from "@/lib/api"

const PRESETS = [
  "Add input validation to the signup route",
  "Audit Firebase security rules",
  "Fix the checkout button focus ring",
  "Run with the unapproved shell skill",
]

export default function PlaygroundPage() {
  const [task, setTask] = useState(PRESETS[0])
  const [file, setFile] = useState("app/signup/page.tsx")
  const [envelope, setEnvelope] = useState<ReturnType<typeof routeContext> | null>(null)

  const command = useMemo(
    () => `lore-solo context ${JSON.stringify(task)}${file ? ` --file ${file}` : ""} --json`,
    [task, file]
  )

  function run() {
    setEnvelope(routeContext(loadDemoState(), task, file))
  }

  async function logReceipt() {
    if (!envelope) return
    await api("/api/demo/receipt", { method: "POST", body: JSON.stringify({ envelope }) })
    toast.success("Receipt logged. Open Decisions to see it.")
  }

  return (
    <>
      <PageHero
        title="Agent playground"
        subtitle="Run a governed lore-solo context call against the in-browser sandbox."
      />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="flex flex-col gap-3 p-4">
          <div className="flex flex-wrap gap-2">
            {PRESETS.map((preset) => (
              <button
                key={preset}
                type="button"
                onClick={() => setTask(preset)}
                className="rounded-full border border-[var(--ag-border-control)] px-2.5 py-1 text-left text-[12px]"
              >
                {preset}
              </button>
            ))}
          </div>
          <label className="text-[12px] text-[var(--ag-text-muted)]">
            Task
            <textarea
              value={task}
              onChange={(event) => setTask(event.target.value)}
              rows={3}
              className="mt-1 w-full rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] p-2 text-[13px]"
            />
          </label>
          <label className="text-[12px] text-[var(--ag-text-muted)]">
            File
            <input
              value={file}
              onChange={(event) => setFile(event.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-surface)] p-2 font-mono text-[12px]"
            />
          </label>
          <pre className="overflow-x-auto rounded-lg bg-[var(--ag-bg-code)] p-3 font-mono text-[12px] text-[var(--ag-text-code)]">{command}</pre>
          <div className="flex gap-2">
            <Button type="button" onClick={run}>Run context</Button>
            <Button type="button" variant="outline" onClick={() => void logReceipt()} disabled={!envelope}>
              Log receipt
            </Button>
          </div>
        </Card>
        <Card className="p-4">
          {envelope ? (
            <div className="space-y-3 text-[13px]">
              <p>
                Persona <strong>{envelope.persona}</strong> · {envelope.budget.used}/{envelope.budget.limit} tokens
                <span className="text-[var(--ag-text-muted)]"> (raw library ~{envelope.raw_tokens})</span>
              </p>
              <p>Included: {envelope.skills.join(", ") || "none"}</p>
              <p>Withheld: {envelope.withheld.map((row) => `${row.id} (${row.reason})`).join(", ") || "none"}</p>
              <p>Conventions: {envelope.conventions.join(", ")}</p>
              <p>Files: {envelope.files.join(", ") || "none"}</p>
              <pre className="max-h-[420px] overflow-auto rounded-lg bg-[var(--ag-bg-code)] p-3 font-mono text-[11px]">{JSON.stringify(envelope, null, 2)}</pre>
            </div>
          ) : (
            <p className="text-[13px] text-[var(--ag-text-muted)]">Run a task to see the lore.agent/1 envelope.</p>
          )}
        </Card>
      </div>
    </>
  )
}
