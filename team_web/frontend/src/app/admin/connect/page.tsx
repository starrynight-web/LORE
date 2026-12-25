"use client"

import React, { useMemo, useState } from "react"
import { CheckCircle2Icon, CheckIcon, CopyIcon, RefreshCwIcon } from "lucide-react"

import { PageHero } from "@/components/page-hero"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"

interface HealthResponse {
  status: string
  service: string
}

export default function AdminConnectPage() {
  const [copiedKey, setCopiedKey] = useState<string | null>(null)
  const [verifying, setVerifying] = useState<boolean>(false)
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [verifyError, setVerifyError] = useState<string | null>(null)

  const apiBase = useMemo(() => {
    const raw = process.env.NEXT_PUBLIC_API_URL?.trim()
    if (raw) {
      return raw.replace(/\/+$/, "")
    }
    if (typeof window !== "undefined") {
      return `http://${window.location.hostname}:8000/api/v1`
    }
    return "http://localhost:8000/api/v1"
  }, [])

  const brainOrigin = useMemo(() => apiBase.replace(/\/api\/v1$/, ""), [apiBase])
  const joinCommand = `lore-solo team join ${brainOrigin}`

  const mcpSnippet = useMemo(
    () =>
      JSON.stringify(
        {
          mcpServers: {
            "lore-team": {
              command: "python",
              args: ["-m", "team_mcp.server"],
              cwd: "<PROJECT_ROOT>",
              env: {
                PYTHONPATH: "<PROJECT_ROOT>",
              },
            },
          },
        },
        null,
        2
      ),
    []
  )

  const handleCopy = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedKey(key)
      setTimeout(() => setCopiedKey(null), 1800)
    } catch {
      // Clipboard unavailable in non-HTTPS contexts.
    }
  }

  const handleVerify = async () => {
    setVerifying(true)
    setVerifyError(null)
    setHealth(null)
    if (process.env.NEXT_PUBLIC_DEMO_MODE === "true") {
      await new Promise((resolve) => window.setTimeout(resolve, 420))
      setHealth({ status: "healthy (4 MCP tools · 16ms)", service: "lore-team-demo" })
      setVerifying(false)
      return
    }
    try {
      const res = await fetch(`${apiBase}/health/`, { cache: "no-store" })
      if (!res.ok) {
        throw new Error(`HTTP ${res.status} ${res.statusText}`)
      }
      const data = (await res.json()) as HealthResponse
      setHealth(data)
    } catch (err) {
      setVerifyError(err instanceof Error ? err.message : "Failed to reach Control Plane.")
    } finally {
      setVerifying(false)
    }
  }

  return (
    <div className="space-y-4">
      <PageHero
        title="Connect IDE"
        subtitle="Wire Cursor, VS Code, Claude, or Codex to the LORE Team MCP server."
        action={
          <Button type="button" onClick={() => void handleVerify()} disabled={verifying}>
            <RefreshCwIcon className={`size-3.5 ${verifying ? "animate-spin" : ""}`} />
            {verifying ? "Verifying…" : "Verify Backend"}
          </Button>
        }
      />

      {health ? (
        <Card className="flex items-start gap-3 border-[var(--ag-status-success-fg)]/30 bg-[var(--ag-status-success-bg)] p-4 text-xs text-[var(--ag-status-success-fg)]">
          <CheckCircle2Icon className="mt-0.5 size-4 shrink-0" />
          <div>
            Connected to <strong>{health.service}</strong> (status:{" "}
            <code className="font-mono">{health.status}</code>) at{" "}
            <code className="font-mono">{apiBase}</code>.
          </div>
        </Card>
      ) : null}

      {verifyError ? (
        <Card className="border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] p-3.5 text-xs font-medium text-[var(--ag-status-error-fg)]">
          Verification failed ({apiBase}/health/): {verifyError}
        </Card>
      ) : null}

      <Card className="space-y-3 p-5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-[15px] font-semibold text-foreground">1. Join the Team Workspace</h2>
          <Button type="button" size="xs" variant="outline" onClick={() => void handleCopy("join", joinCommand)}>
            {copiedKey === "join" ? <CheckIcon className="size-3.5" /> : <CopyIcon className="size-3.5" />}
            {copiedKey === "join" ? "Copied" : "Copy"}
          </Button>
        </div>
        <p className="text-[13px] text-[var(--ag-text-secondary)]">
          Run this in your repository root. It writes{" "}
          <code className="font-mono text-xs">.lore/team/member_config.yaml</code>, creates your task branch, installs
          the pre-commit hook, and auto-wires detected editor MCP configs.
        </p>
        <pre className="overflow-x-auto rounded-xl bg-[var(--ag-bg-code)] p-3.5 font-mono text-xs text-[var(--ag-text-code)]">
          {joinCommand}
        </pre>
      </Card>

      <Card className="space-y-3 p-5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-[15px] font-semibold text-foreground">
            2. Editor MCP Configuration (mcp.json)
          </h2>
          <Button type="button" size="xs" variant="outline" onClick={() => void handleCopy("mcp", mcpSnippet)}>
            {copiedKey === "mcp" ? <CheckIcon className="size-3.5" /> : <CopyIcon className="size-3.5" />}
            {copiedKey === "mcp" ? "Copied" : "Copy"}
          </Button>
        </div>
        <p className="text-[13px] text-[var(--ag-text-secondary)]">
          Or run <code className="font-mono text-xs">lore-solo team connect</code> to write this automatically. Note:{" "}
          <code className="font-mono text-xs">cwd</code> MUST point to the project root so{" "}
          <code className="font-mono text-xs">team_mcp</code> finds{" "}
          <code className="font-mono text-xs">.lore/team/member_config.yaml</code>.
        </p>
        <pre className="overflow-x-auto rounded-xl bg-[var(--ag-bg-code)] p-3.5 font-mono text-xs text-[var(--ag-text-code)]">
          {mcpSnippet}
        </pre>
      </Card>
    </div>
  )
}
