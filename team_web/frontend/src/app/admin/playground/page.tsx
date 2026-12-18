"use client"

import { useState } from "react"
import { checkBoundary, loadTeamDemo, updateTeamDemo } from "@/lib/demo/store"

export default function TeamPlaygroundPage() {
  const members = loadTeamDemo().members
  const [email, setEmail] = useState(members[0]?.email || "maya@lore.dev")
  const [filePath, setFilePath] = useState("frontend/src/app/page.tsx")
  const [result, setResult] = useState<ReturnType<typeof checkBoundary> | null>(null)
  const [note, setNote] = useState("")

  return (
    <div className="space-y-4">
      <header>
        <h1 className="text-[18px] font-semibold">Boundary playground</h1>
        <p className="text-[13px] text-[var(--ag-text-muted)]">
          Impersonate a member and test lore_check_boundary against the sandbox.
        </p>
      </header>
      <div className="grid gap-4 lg:grid-cols-2">
        <form
          className="space-y-3 rounded-[var(--ag-radius-xl)] border p-4"
          style={{ backgroundColor: "var(--ag-bg-surface)", borderColor: "var(--ag-border-default)" }}
          onSubmit={(event) => {
            event.preventDefault()
            setResult(checkBoundary(email, filePath))
          }}
        >
          <label className="block text-[12px] text-[var(--ag-text-muted)]">
            Member
            <select value={email} onChange={(event) => setEmail(event.target.value)} className="mt-1 w-full rounded-lg border bg-transparent p-2 text-[13px]" style={{ borderColor: "var(--ag-border-control)" }}>
              {members.map((member) => (
                <option key={member.email} value={member.email}>{member.email} · {member.role}</option>
              ))}
            </select>
          </label>
          <label className="block text-[12px] text-[var(--ag-text-muted)]">
            File path
            <input value={filePath} onChange={(event) => setFilePath(event.target.value)} className="mt-1 w-full rounded-lg border bg-transparent p-2 font-mono text-[12px]" style={{ borderColor: "var(--ag-border-control)" }} />
          </label>
          <button type="submit" className="rounded-md px-3 py-1.5 text-[12px] font-medium" style={{ background: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }}>
            Check boundary
          </button>
          <button
            type="button"
            className="ml-2 rounded-md border px-3 py-1.5 text-[12px]"
            style={{ borderColor: "var(--ag-border-control)" }}
            onClick={() => {
              updateTeamDemo((draft) => {
                draft.nextId += 1
                const member = draft.members.find((row) => row.email === email)
                draft.amendments.push({
                  id: draft.nextId,
                  project: 1,
                  project_name: "LORE Cloud Platform",
                  requested_by: member?.id || 1,
                  requested_by_email: email,
                  requested_by_role: member?.role || "member",
                  requested_by_allowed_paths: member?.allowed_paths || [],
                  description: `Request access to ${filePath}`,
                  status: "pending",
                  created_at: new Date().toISOString(),
                })
              })
              setNote("Amendment requested. Open Amendments to approve it.")
            }}
          >
            Request amendment
          </button>
          {note ? <p className="text-[12px] text-[var(--ag-status-success-fg)]">{note}</p> : null}
        </form>
        <pre className="overflow-auto rounded-[var(--ag-radius-xl)] border p-4 font-mono text-[12px]" style={{ backgroundColor: "var(--ag-bg-code)", borderColor: "var(--ag-border-default)", color: "var(--ag-text-code)" }}>
          {result ? JSON.stringify(result, null, 2) : "Run a boundary check."}
        </pre>
      </div>
    </div>
  )
}
