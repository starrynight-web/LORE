"use client"

import { useEffect, useState } from "react"
import { CheckCircle2Icon, ShieldAlertIcon, ShieldCheckIcon } from "lucide-react"

import { PageHero } from "@/components/page-hero"
import { Badge } from "@/components/ui/badge"
import { Card } from "@/components/ui/card"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { teamApi } from "@/lib/api"
import type { DemoDecision } from "@/lib/demo/store"
import { cn } from "@/lib/utils"

export default function DecisionsPage() {
  const [rows, setRows] = useState<DemoDecision[]>([])
  const [selected, setSelected] = useState<DemoDecision | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    teamApi
      .listDecisions()
      .then((res) => {
        const list = [...(res.decisions || [])].reverse()
        setRows(list)
        if (list[0]) setSelected(list[0])
      })
      .catch((exc: unknown) =>
        setError(exc instanceof Error ? exc.message : "Failed to load decisions.")
      )
  }, [])

  return (
    <>
      <PageHero
        title="Decisions"
        subtitle="Audit trail of governed context calls, boundary verdicts, and logged playground receipts."
      />

      {error ? (
        <Card className="border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] p-3.5 text-xs text-[var(--ag-status-error-fg)]">
          {error}
        </Card>
      ) : null}

      {rows.length === 0 ? (
        <Card className="p-6 text-xs text-muted-foreground">
          No decision receipts logged yet. Run a task in Playground and click <strong>Log receipt</strong>.
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
          <Card className="overflow-hidden p-0">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>ID</TableHead>
                  <TableHead>Persona</TableHead>
                  <TableHead>Verdict</TableHead>
                  <TableHead>Boundary</TableHead>
                  <TableHead>Skills</TableHead>
                  <TableHead className="text-right">Tokens</TableHead>
                  <TableHead>Client</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((row) => {
                  const isSelected = selected?.id === row.id
                  const bVerdict = row.boundary?.verdict || (row.verdict === "denied" ? "denied" : "ok")
                  return (
                    <TableRow
                      key={row.id}
                      onClick={() => setSelected(row)}
                      tabIndex={0}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault()
                          setSelected(row)
                        }
                      }}
                      className={cn(
                        "cursor-pointer transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]",
                        isSelected && "bg-[var(--ag-bg-selection)]"
                      )}
                    >
                      <TableCell className="font-mono text-xs font-medium">{row.id}</TableCell>
                      <TableCell className="text-xs">{row.persona || "—"}</TableCell>
                      <TableCell>
                        <Badge
                          className={cn(
                            "text-[10.5px]",
                            row.verdict === "denied"
                              ? "bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]"
                              : row.verdict === "ok_with_notes"
                                ? "bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)]"
                                : "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                          )}
                        >
                          {row.verdict}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        <span
                          className={cn(
                            "inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono text-[10.5px] font-medium",
                            bVerdict === "denied"
                              ? "bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]"
                              : "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                          )}
                        >
                          {bVerdict === "denied" ? (
                            <ShieldAlertIcon className="size-3" />
                          ) : (
                            <ShieldCheckIcon className="size-3" />
                          )}
                          {bVerdict}
                        </span>
                      </TableCell>
                      <TableCell className="max-w-[180px] truncate font-mono text-[11px] text-muted-foreground">
                        {row.included.join(", ") || "none"}
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs tabular-nums">
                        {row.tokens_used}/{row.token_budget}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">{row.client}</TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          </Card>

          {selected ? (
            <Card className="sticky top-4 flex h-fit flex-col gap-3.5 p-5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-mono text-[11px] text-muted-foreground">
                    {selected.id} · {selected.time}
                  </p>
                  <h2 className="text-[15px] font-semibold">
                    {selected.persona || selected.verdict}
                  </h2>
                </div>
                <Badge variant="outline">{selected.client}</Badge>
              </div>

              <p className="text-xs leading-relaxed text-foreground">{selected.summary}</p>

              {selected.boundary ? (
                <div
                  className={cn(
                    "rounded-lg border p-3 text-xs",
                    selected.boundary.verdict === "ok"
                      ? "border-[var(--ag-status-success-fg)]/25 bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                      : "border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] text-[var(--ag-status-error-fg)]"
                  )}
                >
                  <div className="flex items-center gap-1.5 font-semibold">
                    {selected.boundary.verdict === "ok" ? (
                      <CheckCircle2Icon className="size-3.5" />
                    ) : (
                      <ShieldAlertIcon className="size-3.5" />
                    )}
                    Boundary {selected.boundary.verdict} · {selected.boundary.directive}
                  </div>
                  <div className="mt-1 font-mono text-[11px] opacity-90">
                    actor: {selected.boundary.actor}
                    <br />
                    file: {selected.boundary.file || "—"}
                    <br />
                    matched: {selected.boundary.matched_pattern || "none"}
                  </div>
                </div>
              ) : null}

              <div>
                <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                  Included skills ({selected.included.length})
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {selected.included.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-full bg-[var(--lore-sage)]/30 px-2.5 py-0.5 font-mono text-[11px] text-foreground"
                    >
                      {skill}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex items-center justify-between border-t border-border pt-3 font-mono text-xs text-muted-foreground">
                <span>Token budget</span>
                <span>
                  {selected.tokens_used} / {selected.token_budget}
                </span>
              </div>

              <p className="text-[11px] text-muted-foreground">
                Citation receipts record which guidance and boundary verdicts were served; they do not independently verify code changes.
              </p>
            </Card>
          ) : null}
        </div>
      )}
    </>
  )
}
