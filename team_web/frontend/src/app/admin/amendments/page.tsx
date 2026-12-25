"use client"

import Link from "next/link"
import React, { useCallback, useEffect, useState } from "react"
import {
  CheckCircle2Icon,
  CheckIcon,
  FileCode2Icon,
  RefreshCwIcon,
  XIcon,
} from "lucide-react"
import { toast } from "sonner"

import { PageHero } from "@/components/page-hero"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { PlanAmendment, teamApi } from "@/lib/api"

export default function PendingAmendmentsPage() {
  const [amendments, setAmendments] = useState<PlanAmendment[]>([])
  const [loading, setLoading] = useState<boolean>(true)
  const [processingId, setProcessingId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [banner, setBanner] = useState<string | null>(null)

  const loadPending = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await teamApi.listAmendments("pending")
      setAmendments(data)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load pending amendments from Control Plane API."
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const id = window.setTimeout(() => {
      void loadPending()
    }, 0)
    return () => window.clearTimeout(id)
  }, [loadPending])

  const handleApprove = async (amendment: PlanAmendment) => {
    setProcessingId(amendment.id)
    setError(null)
    setBanner(null)
    try {
      const updated = await teamApi.approveAmendment(amendment.id)
      setAmendments((prev) => prev.filter((item) => item.id !== amendment.id))
      const target = updated.contract_path ?? ".lore/team/contracts/api_schema.yaml"
      const msg = `Approved amendment #${amendment.id}. Updated TeamProject.api_schema and synced contract to ${target}.`
      setBanner(msg)
      toast.success(`Amendment #${amendment.id} approved and boundary widened.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to approve amendment.")
    } finally {
      setProcessingId(null)
    }
  }

  const handleReject = async (amendment: PlanAmendment) => {
    setProcessingId(amendment.id)
    setError(null)
    setBanner(null)
    try {
      await teamApi.rejectAmendment(amendment.id)
      setAmendments((prev) => prev.filter((item) => item.id !== amendment.id))
      setBanner(`Rejected amendment #${amendment.id}.`)
      toast.message(`Rejected amendment #${amendment.id}.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reject amendment.")
    } finally {
      setProcessingId(null)
    }
  }

  return (
    <div className="space-y-4">
      <PageHero
        title="Pending Amendments"
        subtitle="Review agent contract or boundary requests. Approving updates TeamProject.api_schema and widens allowed_paths."
        action={
          <>
            <Badge className="bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)]">
              {amendments.length} pending
            </Badge>
            <Button
              type="button"
              variant="outline"
              onClick={() => void loadPending()}
              disabled={loading}
            >
              <RefreshCwIcon className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
          </>
        }
      />

      {banner ? (
        <Card className="flex flex-wrap items-center justify-between gap-3 border-[var(--ag-status-success-fg)]/30 bg-[var(--ag-status-success-bg)] p-4 text-xs text-[var(--ag-status-success-fg)]">
          <div className="flex items-start gap-2.5 font-medium">
            <CheckCircle2Icon className="mt-0.5 size-4 shrink-0" />
            <span>{banner}</span>
          </div>
          <Link href="/playground" className="font-semibold underline">
            Re-run in Playground →
          </Link>
        </Card>
      ) : null}

      {error ? (
        <Card className="border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] p-3.5 text-xs font-medium text-[var(--ag-status-error-fg)]">
          {error}
        </Card>
      ) : null}

      {loading ? (
        <Card className="p-6 text-xs text-muted-foreground">Loading pending amendments…</Card>
      ) : amendments.length === 0 ? (
        <Card className="flex flex-col items-center gap-2 p-10 text-center">
          <CheckCircle2Icon className="size-7 text-[var(--ag-status-success-fg)]" />
          <h2 className="text-[15px] font-semibold">No pending amendments</h2>
          <p className="text-xs text-muted-foreground">
            All agent boundary and API contract requests have been resolved.
          </p>
        </Card>
      ) : (
        <div className="space-y-4">
          {amendments.map((item) => {
            const busy = processingId === item.id
            return (
              <Card key={item.id} className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="min-w-0 flex-1 space-y-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="outline" className="font-mono">
                        #{item.id}
                      </Badge>
                      <Badge variant="secondary">{item.project_name}</Badge>
                      <Badge className="bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)] uppercase">
                        {item.status}
                      </Badge>
                      <span className="text-xs text-muted-foreground">
                        {new Date(item.created_at).toLocaleString()}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-2 text-[13px] text-[var(--ag-text-secondary)]">
                      <span>Requested by</span>
                      <strong className="font-semibold text-foreground">
                        {item.requested_by_email}
                      </strong>
                      <Badge variant="outline" className="font-mono text-[10.5px]">
                        {item.requested_by_role}
                      </Badge>
                    </div>

                    <div className="grid gap-3 md:grid-cols-2">
                      <div className="rounded-lg border border-border bg-[var(--ag-bg-control-subtle)] p-3">
                        <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                          Proposed change
                        </div>
                        <pre className="whitespace-pre-wrap font-mono text-xs text-foreground">
                          {item.description}
                        </pre>
                        <p className="mt-2 text-[11px] text-muted-foreground">
                          {item.requested_by_role} ·{" "}
                          {item.requested_by_allowed_paths.join(", ") || "no extra paths"}
                        </p>
                      </div>
                      <div className="rounded-lg border border-border bg-card p-3">
                        <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                          <FileCode2Icon className="size-3.5" />
                          Existing boundary
                        </div>
                        <p className="text-[12.5px] text-[var(--ag-text-secondary)]">
                          Current member globs stay in force until approved and synced to{" "}
                          <span className="font-mono text-[11.5px]">
                            .lore/team/contracts/api_schema.yaml
                          </span>
                          .
                        </p>
                        <p className="mt-2 font-mono text-[11.5px] text-[var(--ag-text-code)]">
                          {item.requested_by_allowed_paths.join("\n") || "(no paths on file)"}
                        </p>
                      </div>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    <Button
                      type="button"
                      variant="destructive"
                      onClick={() => void handleReject(item)}
                      disabled={busy}
                    >
                      <XIcon className="size-3.5" />
                      Reject
                    </Button>
                    <Button
                      type="button"
                      onClick={() => void handleApprove(item)}
                      disabled={busy}
                    >
                      <CheckIcon className="size-3.5" />
                      {busy ? "Syncing…" : "Approve"}
                    </Button>
                  </div>
                </div>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
