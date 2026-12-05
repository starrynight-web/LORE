"use client"

import { useEffect, useState } from "react"
import { toast } from "sonner"

import { ErrorAlert } from "@/components/error-alert"
import { PageHero } from "@/components/page-hero"
import { api } from "@/lib/api"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"

type Install = {
  command: string
  prompt: string
  agent_skill?: boolean
}

export default function ConnectPage() {
  const [install, setInstall] = useState<Install | null>(null)
  const [config, setConfig] = useState("")
  const [connected, setConnected] = useState<string[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  useEffect(() => {
    api<Install>("/api/connect")
      .then(setInstall)
      .catch((exc: Error) => setError(exc.message))
  }, [])

  const command = install?.command || "uvx lore-solo connect"
  const prompt = install?.prompt || ""

  async function copy(text: string, label: string) {
    await navigator.clipboard.writeText(text)
    toast.success(label)
  }

  async function connectEditors() {
    setError("")
    setBusy(true)
    try {
      const res = await api<{ written?: string[] }>("/api/connect/agents", {
        method: "POST",
        body: JSON.stringify({}),
      })
      const written = res.written ?? []
      setConnected(written)
      setInstall((prev) => (prev ? { ...prev, agent_skill: true } : prev))
      if (written.length > 0) {
        toast.success(`Connected ${written.length} editor config(s).`)
      } else {
        toast.info("No editors detected automatically; use the command or project config below.")
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Could not connect editors.")
    } finally {
      setBusy(false)
    }
  }

  async function writeConfig() {
    setError("")
    setBusy(true)
    try {
      const data = await api<{ written?: string[] } & Record<string, unknown>>("/api/connect", {
        method: "POST",
        body: JSON.stringify({}),
      })
      setConfig(JSON.stringify(data, null, 2))
      setInstall((prev) => (prev ? { ...prev, agent_skill: true } : prev))
      toast.success("Project CLI standing files written.")
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Could not write project configs.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <ErrorAlert message={error} />
      <PageHero
        title="Connect"
        subtitle="Wire Lore CLI standing instructions and Agent Skills into your coding editors."
        action={
          <Button type="button" disabled={busy} onClick={() => void connectEditors()}>
            {busy ? "Connecting…" : "Connect installed editors"}
          </Button>
        }
      />
      {connected !== null ? (
        <p className="text-xs text-muted-foreground">
          {connected.length > 0
            ? `Updated: ${connected.join(", ")}`
            : "No editors auto-detected. Use the universal command or project config below."}
        </p>
      ) : null}

      <div className="grid grid-cols-1 gap-4 @3xl/main:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>
              <h2>Prompt for your agent</h2>
            </CardTitle>
            <CardDescription>
              Installs always-on standing rules and the Lore Agent Skill so agents call{" "}
              <code className="font-mono text-[11px]">lore-solo context</code> on every coding task.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {install ? (
              <FieldGroup>
                <Field>
                  <FieldLabel htmlFor="agent-prompt">Prompt</FieldLabel>
                  <Textarea id="agent-prompt" readOnly rows={7} value={prompt} />
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => copy(prompt, "Prompt copied.").catch((exc: Error) => setError(exc.message))}
                  >
                    Copy prompt
                  </Button>
                </Field>
                <Field>
                  <FieldLabel htmlFor="agent-command">Command</FieldLabel>
                  <Input id="agent-command" readOnly value={command} className="font-mono" />
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => copy(command, "Command copied.").catch((exc: Error) => setError(exc.message))}
                  >
                    Copy command
                  </Button>
                </Field>
                <FieldDescription>
                  {install.agent_skill
                    ? "Agent Skill is present in this project."
                    : "Connecting writes the Lore Agent Skill and standing instructions."}
                </FieldDescription>
              </FieldGroup>
            ) : (
              <p className="text-sm text-muted-foreground">Loading the install command…</p>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>
              <h2>One project only</h2>
            </CardTitle>
            <CardDescription>
              Write project-local standing instructions and the Lore Agent Skill directly into this workspace.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <FieldDescription>
              Writes <code className="font-mono text-[11px]">AGENTS.md</code>,{" "}
              <code className="font-mono text-[11px]">.agents/rules/lore.md</code>,{" "}
              <code className="font-mono text-[11px]">.github/copilot-instructions.md</code> (when VS Code is present), and{" "}
              <code className="font-mono text-[11px]">.agents/skills/lore-solo/SKILL.md</code>.
            </FieldDescription>
            <Button
              type="button"
              variant="outline"
              disabled={busy}
              onClick={() => writeConfig().catch((exc: Error) => setError(exc.message))}
            >
              Write project CLI files
            </Button>
            {config ? (
              <>
                <pre className="overflow-x-auto rounded-lg bg-muted p-3 font-mono text-xs whitespace-pre-wrap">{config}</pre>
                <Button type="button" onClick={() => copy(config, "Config copied.").catch((exc: Error) => setError(exc.message))}>
                  Copy
                </Button>
              </>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </>
  )
}
