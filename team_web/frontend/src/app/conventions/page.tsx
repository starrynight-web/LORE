"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { CheckIcon, PlusIcon, SearchIcon, XIcon } from "lucide-react"
import { toast } from "sonner"

import { PageHero } from "@/components/page-hero"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { teamApi } from "@/lib/api"
import type { DemoConvention } from "@/lib/demo/context-engine"
import { cn } from "@/lib/utils"

export default function ConventionsPage() {
  const [rows, setRows] = useState<DemoConvention[]>([])
  const [attached, setAttached] = useState<string[]>([])
  const [error, setError] = useState("")
  const [filter, setFilter] = useState("")
  const [tab, setTab] = useState<"all" | "attached" | "drafts">("all")
  const [selected, setSelected] = useState<DemoConvention | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)

  const [addOpen, setAddOpen] = useState(false)
  const [title, setTitle] = useState("")
  const [summary, setSummary] = useState("")
  const [body, setBody] = useState("")
  const [techs, setTechs] = useState("")
  const [creating, setCreating] = useState(false)

  const reload = useCallback(() => {
    teamApi
      .listConventions()
      .then((payload) => {
        setRows(payload.conventions || [])
        setAttached(payload.attached || [])
      })
      .catch((exc: unknown) =>
        setError(exc instanceof Error ? exc.message : "Failed to load conventions.")
      )
  }, [])

  useEffect(() => {
    reload()
  }, [reload])

  const visible = useMemo(() => {
    const needle = filter.trim().toLowerCase()
    return rows.filter((row) => {
      if (tab === "attached" && !attached.includes(row.id)) return false
      if (tab === "drafts" && row.status === "stable") return false
      if (!needle) return true
      const hay = [
        row.id,
        row.title,
        row.summary,
        ...(row.technologies || []),
        ...(row.use_cases || []),
      ]
        .join(" ")
        .toLowerCase()
      return hay.includes(needle)
    })
  }, [rows, attached, tab, filter])

  async function act(action: "approve" | "attach" | "detach", name: string) {
    setError("")
    setBusyId(name)
    try {
      await teamApi.mutateConvention({ action, name })
      toast.success(
        action === "approve"
          ? "Convention approved."
          : action === "attach"
            ? "Attached to Team context."
            : "Detached from Team context."
      )
      reload()
      if (selected?.id === name && action === "approve") {
        setSelected((cur) => (cur ? { ...cur, status: "stable" } : cur))
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : `${action} failed`)
    } finally {
      setBusyId(null)
    }
  }

  async function approveAndAttach(name: string) {
    setError("")
    setBusyId(name)
    try {
      await teamApi.mutateConvention({ action: "approve", name })
      await teamApi.mutateConvention({ action: "attach", name })
      toast.success("Approved and attached to Team context.")
      reload()
      if (selected?.id === name) {
        setSelected((cur) => (cur ? { ...cur, status: "stable" } : cur))
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Could not approve and attach convention.")
    } finally {
      setBusyId(null)
    }
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault()
    if (!title.trim()) return
    setCreating(true)
    try {
      await teamApi.mutateConvention({
        title: title.trim(),
        summary: summary.trim(),
        body: body.trim(),
        technologies: techs,
      })
      setTitle("")
      setSummary("")
      setBody("")
      setTechs("")
      setAddOpen(false)
      toast.success("Convention added as draft.")
      reload()
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Could not add convention.")
    } finally {
      setCreating(false)
    }
  }

  const draftCount = rows.filter((row) => row.status !== "stable").length

  return (
    <>
      <PageHero
        title="Conventions"
        subtitle="Portable project rules your agents check alongside skills and path boundaries."
        action={
          <div className="flex flex-wrap items-center gap-2">
            <div
              role="group"
              aria-label="Filter conventions"
              className="inline-flex items-center gap-0.5 rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] p-0.5"
            >
              {(
                [
                  { key: "all", label: "All", count: rows.length },
                  { key: "attached", label: "Attached", count: attached.length },
                  { key: "drafts", label: "Drafts", count: draftCount },
                ] as const
              ).map((item) => (
                <button
                  key={item.key}
                  type="button"
                  aria-pressed={tab === item.key}
                  onClick={() => setTab(item.key)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]",
                    tab === item.key
                      ? "bg-[var(--ag-bg-segmented-active)] text-[var(--ag-text-primary)] shadow-xs"
                      : "text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
                  )}
                >
                  {item.label}
                  {item.count > 0 ? (
                    <span className="rounded-md bg-[var(--ag-bg-code)] px-1.5 py-0.5 font-mono text-[10.5px] text-[var(--ag-text-code)] tabular-nums">
                      {item.count}
                    </span>
                  ) : null}
                </button>
              ))}
            </div>
            <Button type="button" onClick={() => setAddOpen(true)}>
              <PlusIcon className="size-3.5" />
              Add convention
            </Button>
          </div>
        }
      />

      {error ? (
        <Card className="border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] p-3.5 text-xs text-[var(--ag-status-error-fg)]">
          {error}
        </Card>
      ) : null}

      <div className="relative w-full max-w-md">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-muted-foreground" />
        <Input
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Search conventions by title, tech, or use case..."
          aria-label="Search conventions"
          className="h-9 pl-8.5 text-[13px]"
        />
      </div>

      <div className={cn("grid gap-4", selected ? "lg:grid-cols-[1fr_340px]" : "")}>
        <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 lg:grid-cols-3">
          {visible.length === 0 ? (
            <Card className="p-6 text-xs text-muted-foreground">No conventions match that filter.</Card>
          ) : (
            visible.map((row) => {
              const isStable = row.status === "stable"
              const isAttached = attached.includes(row.id)
              const busy = busyId === row.id

              return (
                <Card key={row.id} className="flex flex-col justify-between gap-4 p-4">
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={cn(
                          "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium",
                          isStable
                            ? "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                            : "bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)]"
                        )}
                      >
                        {isStable ? <CheckIcon className="size-3" /> : null}
                        {isStable ? "Ready" : "Draft"}
                      </span>
                      {isAttached ? (
                        <span className="rounded-md bg-[var(--ag-bg-selection)] px-2 py-0.5 font-mono text-[11px] font-medium text-[var(--ag-text-link)]">
                          attached
                        </span>
                      ) : null}
                    </div>

                    <h2 className="mt-2.5 truncate text-[14px] font-medium text-foreground">
                      <button
                        type="button"
                        onClick={() => setSelected(row)}
                        className="text-left hover:text-[var(--ag-text-link)] hover:underline"
                      >
                        {row.title || row.id}
                      </button>
                    </h2>
                    <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                      {row.summary || "No summary yet."}
                    </p>

                    {(row.technologies?.length || row.use_cases?.length) ? (
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {(row.technologies || []).slice(0, 2).map((item) => (
                          <span
                            key={item}
                            className="rounded-md bg-[var(--ag-bg-control-subtle)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--ag-text-secondary)]"
                          >
                            {item}
                          </span>
                        ))}
                        {(row.use_cases || []).slice(0, 2).map((item) => (
                          <span
                            key={item}
                            className="rounded-md border border-[var(--ag-border-default)] px-1.5 py-0.5 text-[10px] text-muted-foreground"
                          >
                            {item}
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--ag-border-subtle)] pt-3">
                    <div className="flex items-center gap-1.5">
                      {!isStable ? (
                        <Button
                          type="button"
                          size="xs"
                          disabled={busy}
                          onClick={() => void approveAndAttach(row.id)}
                        >
                          {busy ? "Working…" : "Approve & attach"}
                        </Button>
                      ) : isAttached ? (
                        <Button
                          type="button"
                          size="xs"
                          variant="outline"
                          disabled={busy}
                          onClick={() => void act("detach", row.id)}
                        >
                          Detach
                        </Button>
                      ) : (
                        <Button
                          type="button"
                          size="xs"
                          disabled={busy}
                          onClick={() => void act("attach", row.id)}
                        >
                          Attach
                        </Button>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => setSelected(row)}
                      className="text-xs font-medium text-[var(--ag-text-link)] hover:underline"
                    >
                      View body
                    </button>
                  </div>
                </Card>
              )
            })
          )}
        </div>

        {selected ? (
          <Card className="sticky top-4 flex h-fit flex-col gap-3 p-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="font-mono text-[11px] text-muted-foreground">{selected.id}</p>
                <h2 className="text-[15px] font-semibold">{selected.title}</h2>
              </div>
              <button
                type="button"
                aria-label="Close convention body"
                onClick={() => setSelected(null)}
                className="rounded-md p-1 text-muted-foreground hover:bg-muted"
              >
                <XIcon className="size-4" />
              </button>
            </div>
            <p className="text-xs text-muted-foreground">{selected.summary}</p>
            <pre className="max-h-[240px] overflow-auto whitespace-pre-wrap rounded-lg bg-[var(--ag-bg-code)] p-3 font-mono text-[11.5px] text-[var(--ag-text-code)]">
              {selected.body}
            </pre>
          </Card>
        ) : null}
      </div>

      {addOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <Card
            role="dialog"
            aria-modal="true"
            aria-labelledby="add-conv-title"
            className="w-full max-w-md space-y-4 bg-[var(--ag-bg-surface-elevated)] p-6"
          >
            <div className="flex items-center justify-between">
              <h2 id="add-conv-title" className="text-[16px] font-semibold">
                Add convention
              </h2>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setAddOpen(false)}
                className="rounded-lg p-1 text-muted-foreground hover:bg-muted"
              >
                <XIcon className="size-4" />
              </button>
            </div>
            <form onSubmit={(e) => void handleCreate(e)} className="space-y-3">
              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Title</span>
                <Input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="No raw SQL string interpolation"
                  required
                />
              </label>
              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Summary</span>
                <Input
                  value={summary}
                  onChange={(e) => setSummary(e.target.value)}
                  placeholder="Use parameterized queries across backend handlers."
                />
              </label>
              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Rule body</span>
                <Textarea
                  rows={3}
                  value={body}
                  onChange={(e) => setBody(e.target.value)}
                  placeholder="Always pass bind params to query builders."
                />
              </label>
              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Technologies (comma separated)</span>
                <Input
                  value={techs}
                  onChange={(e) => setTechs(e.target.value)}
                  placeholder="python, sql"
                />
              </label>
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setAddOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={creating}>
                  {creating ? "Saving…" : "Save draft"}
                </Button>
              </div>
            </form>
          </Card>
        </div>
      ) : null}
    </>
  )
}
