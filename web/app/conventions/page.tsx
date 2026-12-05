"use client"

import { useEffect, useMemo, useState } from "react"
import { ArrowUpRightIcon, CheckIcon, PlusIcon, SearchIcon, XIcon } from "lucide-react"
import { toast } from "sonner"

import { ErrorAlert } from "@/components/error-alert"
import { Onboarding } from "@/components/onboarding"
import { PageHero } from "@/components/page-hero"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { api } from "@/lib/api"
import { cn } from "@/lib/utils"

type Convention = {
  id: string
  title: string
  status: string
  summary: string
  body?: string
  tags?: string[]
  technologies?: string[]
  use_cases?: string[]
  provenance?: Record<string, unknown>
}

type ConventionsResponse = {
  conventions: Convention[]
  attached: string[]
}

export default function ConventionsPage() {
  const [rows, setRows] = useState<Convention[]>([])
  const [attached, setAttached] = useState<string[]>([])
  const [error, setError] = useState("")
  const [filter, setFilter] = useState("")
  const [tab, setTab] = useState<"all" | "attached" | "drafts">("all")
  const [addOpen, setAddOpen] = useState(false)
  const [selected, setSelected] = useState<Convention | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)

  function reload() {
    api<ConventionsResponse>("/api/conventions")
      .then((payload) => {
        setRows(payload.conventions || [])
        setAttached(payload.attached || [])
      })
      .catch((exc: Error) => setError(exc.message))
  }

  useEffect(() => {
    reload()
  }, [])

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
        ...(row.tags || []),
      ]
        .join(" ")
        .toLowerCase()
      return hay.includes(needle)
    })
  }, [rows, attached, tab, filter])

  async function act(action: string, name: string) {
    setError("")
    setBusyId(name)
    try {
      await api("/api/conventions", {
        method: "POST",
        body: JSON.stringify({ action, name }),
      })
      toast.success(
        action === "approve"
          ? "Convention approved."
          : action === "attach"
            ? "Attached to this project."
            : "Detached from this project."
      )
      reload()
      if (selected?.id === name) {
        const detail = await api<Convention>(`/api/conventions/${encodeURIComponent(name)}`)
        setSelected(detail)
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
      await api("/api/conventions", {
        method: "POST",
        body: JSON.stringify({ action: "approve", name }),
      })
      await api("/api/conventions", {
        method: "POST",
        body: JSON.stringify({ action: "attach", name }),
      })
      toast.success("Approved and attached to this project.")
      reload()
      if (selected?.id === name) {
        const detail = await api<Convention>(`/api/conventions/${encodeURIComponent(name)}`)
        setSelected(detail)
      }
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Could not approve and attach convention.")
    } finally {
      setBusyId(null)
    }
  }

  async function openDetail(id: string) {
    setError("")
    try {
      const detail = await api<Convention>(`/api/conventions/${encodeURIComponent(id)}`)
      setSelected(detail)
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Could not load convention")
    }
  }

  const draftCount = rows.filter((row) => row.status !== "stable").length

  return (
    <>
      <ErrorAlert message={error} />
      <PageHero
        title="Conventions"
        subtitle="Portable project rules your agent checks alongside skills."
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
            <Button
              type="button"
              onClick={() => setAddOpen(true)}
              className="h-8 rounded-lg bg-[var(--ag-bg-cta-primary)] px-3 text-xs font-medium text-[var(--ag-text-on-cta)] hover:opacity-90"
            >
              <PlusIcon className="size-3.5" />
              Add convention
            </Button>
          </div>
        }
      />

      <div className="relative w-full max-w-md">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-[var(--ag-text-muted)]" />
        <Input
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Search conventions by title, tech, or use case..."
          aria-label="Search conventions"
          className="h-9 rounded-lg border-[var(--ag-border-default)] bg-[var(--ag-bg-input)] pl-8.5 text-[13px]"
        />
      </div>

      {rows.length === 0 ? (
        <Card className="flex flex-col items-start gap-3 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-6">
          <div>
            <h2 className="text-[14px] font-medium text-[var(--ag-text-primary)]">
              No conventions yet
            </h2>
            <p className="mt-1 text-xs text-[var(--ag-text-muted)]">
              Add a short rule (like API validation, error handling, or test conventions) and attach it to this project.
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            onClick={() => setAddOpen(true)}
            className="h-8 rounded-lg bg-[var(--ag-bg-cta-primary)] px-3 text-xs font-medium text-[var(--ag-text-on-cta)] hover:opacity-90"
          >
            <PlusIcon className="size-3.5" />
            Add your first convention
          </Button>
        </Card>
      ) : visible.length === 0 ? (
        <Card className="p-6 text-xs text-[var(--ag-text-muted)]">
          No conventions match that filter.
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 lg:grid-cols-3">
          {visible.map((row) => {
            const isStable = row.status === "stable"
            const isAttached = attached.includes(row.id)
            const busy = busyId === row.id
            return (
              <Card
                key={row.id}
                className="flex flex-col justify-between gap-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4"
              >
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

                  <h2 className="mt-2.5 truncate text-[14px] font-medium text-[var(--ag-text-primary)]">
                    <button
                      type="button"
                      onClick={() => void openDetail(row.id)}
                      className="text-left hover:text-[var(--ag-text-link)] hover:underline"
                    >
                      {row.title || row.id}
                    </button>
                  </h2>
                  <p className="mt-1 line-clamp-2 text-xs text-[var(--ag-text-muted)]">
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
                          className="rounded-md border border-[var(--ag-border-default)] px-1.5 py-0.5 text-[10px] text-[var(--ag-text-muted)]"
                        >
                          {item}
                        </span>
                      ))}
                    </div>
                  ) : null}
                </div>

                <div className="flex items-center justify-between gap-2 border-t border-[var(--ag-border-subtle)] pt-3">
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
                    ) : !isAttached ? (
                      <Button
                        type="button"
                        size="xs"
                        disabled={busy}
                        onClick={() => void act("attach", row.id)}
                      >
                        {busy ? "Attaching…" : "Attach"}
                      </Button>
                    ) : (
                      <Button
                        type="button"
                        size="xs"
                        variant="outline"
                        disabled={busy}
                        onClick={() => void act("detach", row.id)}
                      >
                        {busy ? "Detaching…" : "Detach"}
                      </Button>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => void openDetail(row.id)}
                    className="inline-flex h-7 items-center gap-1 rounded-md border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-2.5 text-xs font-medium text-[var(--ag-text-primary)] transition-colors hover:bg-[var(--ag-bg-control)]"
                  >
                    View
                    <ArrowUpRightIcon className="size-3" />
                  </button>
                </div>
              </Card>
            )
          })}
        </div>
      )}

      {selected ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/35 p-4 backdrop-blur-md dark:bg-black/60"
          onClick={() => setSelected(null)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="convention-detail-title"
            onClick={(event) => event.stopPropagation()}
            className="flex max-h-[min(42rem,calc(100vh-2rem))] w-full max-w-xl flex-col overflow-hidden rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface-elevated)] text-[var(--ag-text-primary)] shadow-2xl"
          >
            <div className="flex items-start justify-between gap-3 border-b border-[var(--ag-border-subtle)] px-5 py-4">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={cn(
                      "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium",
                      selected.status === "stable"
                        ? "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                        : "bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)]"
                    )}
                  >
                    {selected.status === "stable" ? "Ready" : "Draft"}
                  </span>
                  {attached.includes(selected.id) ? (
                    <span className="rounded-md bg-[var(--ag-bg-selection)] px-2 py-0.5 font-mono text-[11px] font-medium text-[var(--ag-text-link)]">
                      attached
                    </span>
                  ) : null}
                  <span className="font-mono text-[11px] text-[var(--ag-text-muted)]">
                    {selected.id}
                  </span>
                </div>
                <h2 id="convention-detail-title" className="mt-2 text-base font-semibold">
                  {selected.title || selected.id}
                </h2>
                {selected.summary ? (
                  <p className="mt-0.5 text-xs text-[var(--ag-text-muted)]">{selected.summary}</p>
                ) : null}
              </div>
              <button
                type="button"
                aria-label="Close detail"
                onClick={() => setSelected(null)}
                className="grid size-7 shrink-0 place-items-center rounded-md text-[var(--ag-text-muted)] hover:bg-[var(--ag-bg-control-subtle)] hover:text-[var(--ag-text-primary)]"
              >
                <XIcon className="size-4" />
              </button>
            </div>

            <div className="lore-scroll flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-5 py-4">
              {(selected.technologies?.length || selected.use_cases?.length) ? (
                <div className="flex flex-wrap gap-1.5">
                  {(selected.technologies || []).map((item) => (
                    <span
                      key={`tech-${item}`}
                      className="rounded-md bg-[var(--ag-bg-code)] px-2 py-0.5 font-mono text-[11px] text-[var(--ag-text-code)]"
                    >
                      {item}
                    </span>
                  ))}
                  {(selected.use_cases || []).map((item) => (
                    <span
                      key={`use-${item}`}
                      className="rounded-md border border-[var(--ag-border-default)] px-2 py-0.5 text-[11px] text-[var(--ag-text-muted)]"
                    >
                      {item}
                    </span>
                  ))}
                </div>
              ) : null}

              <pre className="rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-code)] p-3.5 font-mono text-xs whitespace-pre-wrap text-[var(--ag-text-primary)]">
                {selected.body || "No rule body written yet."}
              </pre>

              {selected.provenance && Object.keys(selected.provenance).length > 0 ? (
                <details className="text-xs text-[var(--ag-text-muted)]">
                  <summary className="cursor-pointer font-medium hover:text-[var(--ag-text-primary)]">
                    Provenance metadata
                  </summary>
                  <pre className="mt-2 overflow-auto rounded-lg bg-[var(--ag-bg-control-subtle)] p-3 font-mono text-[11px] whitespace-pre-wrap">
                    {JSON.stringify(selected.provenance, null, 2)}
                  </pre>
                </details>
              ) : null}
            </div>

            <div className="flex items-center justify-between gap-2 border-t border-[var(--ag-border-subtle)] px-5 py-3">
              <div className="flex items-center gap-2">
                {selected.status !== "stable" ? (
                  <>
                    <Button
                      type="button"
                      size="sm"
                      disabled={busyId === selected.id}
                      onClick={() => void approveAndAttach(selected.id)}
                    >
                      Approve &amp; attach
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={busyId === selected.id}
                      onClick={() => void act("approve", selected.id)}
                    >
                      Approve only
                    </Button>
                  </>
                ) : !attached.includes(selected.id) ? (
                  <Button
                    type="button"
                    size="sm"
                    disabled={busyId === selected.id}
                    onClick={() => void act("attach", selected.id)}
                  >
                    Attach to project
                  </Button>
                ) : (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={busyId === selected.id}
                    onClick={() => void act("detach", selected.id)}
                  >
                    Detach from project
                  </Button>
                )}
              </div>
              <Button type="button" size="sm" variant="ghost" onClick={() => setSelected(null)}>
                Close
              </Button>
            </div>
          </div>
        </div>
      ) : null}

      {addOpen ? (
        <Onboarding
          panel="convention"
          initial={{ completed: true, step: "done" }}
          onDone={() => {
            setAddOpen(false)
            toast.success("Convention saved as a draft.")
            reload()
          }}
          onClose={() => setAddOpen(false)}
        />
      ) : null}
    </>
  )
}
