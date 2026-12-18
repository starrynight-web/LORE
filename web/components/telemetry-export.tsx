"use client"

import { useState } from "react"
import { DownloadIcon, FileJsonIcon, FileSpreadsheetIcon } from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { cn } from "@/lib/utils"

type Period = "daily" | "weekly"
type Format = "json" | "csv"

const PERIODS: { period: Period; label: string; hint: string }[] = [
  { period: "daily", label: "Daily", hint: "Last 30 days" },
  { period: "weekly", label: "Weekly", hint: "Last 12 weeks" },
]

function filenameFrom(disposition: string | null, fallback: string) {
  const match = disposition?.match(/filename="?([^";]+)"?/i)
  return match?.[1] ?? fallback
}

/** Download daily/weekly Lore telemetry as JSON or CSV. */
export function TelemetryExport({ className }: { className?: string }) {
  const [busy, setBusy] = useState(false)

  const download = async (period: Period, format: Format) => {
    setBusy(true)
    try {
      if (process.env.NEXT_PUBLIC_DEMO_MODE === "true") {
        const { loadDemoState } = await import("@/lib/demo/store")
        const rows = loadDemoState().decisions
        const name = `lore-telemetry-${period}.${format}`
        const text =
          format === "json"
            ? JSON.stringify(rows, null, 2)
            : ["id,time,persona,tokens_used,token_budget,client", ...rows.map((row) => [row.id, row.time, row.persona, row.tokens_used, row.token_budget, row.client].join(","))].join("\n")
        const blob = new Blob([text], { type: format === "json" ? "application/json" : "text/csv" })
        const url = URL.createObjectURL(blob)
        const link = document.createElement("a")
        link.href = url
        link.download = name
        document.body.appendChild(link)
        link.click()
        link.remove()
        URL.revokeObjectURL(url)
        toast.success(`Exported ${name}`)
        return
      }
      const response = await fetch(`/api/stats/export?period=${period}&format=${format}`)
      if (!response.ok) {
        let message = "Could not export telemetry."
        try {
          const body = (await response.json()) as { error?: string }
          if (body.error) message = body.error
        } catch {
          /* keep the generic message */
        }
        throw new Error(message)
      }
      const blob = await response.blob()
      const name = filenameFrom(
        response.headers.get("content-disposition"),
        `lore-telemetry-${period}.${format}`
      )
      const url = URL.createObjectURL(blob)
      const link = document.createElement("a")
      link.href = url
      link.download = name
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
      toast.success(`Exported ${name}`)
    } catch (exc) {
      toast.error(exc instanceof Error ? exc.message : "Could not export telemetry.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <Button
            variant="outline"
            disabled={busy}
            aria-label="Export telemetry"
            className={cn(
              "h-8 rounded-lg border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-3 text-xs font-medium text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control)]",
              className
            )}
          />
        }
      >
        <DownloadIcon className="size-3.5" />
        Export
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52 rounded-lg p-1">
        {PERIODS.map(({ period, label, hint }, index) => (
          <div key={period}>
            {index > 0 ? <DropdownMenuSeparator /> : null}
            <DropdownMenuGroup>
              <DropdownMenuLabel className="text-[11px] text-[var(--ag-text-muted)]">
                {label} <span className="font-normal">· {hint}</span>
              </DropdownMenuLabel>
              <DropdownMenuItem
                onClick={() => void download(period, "csv")}
                className="cursor-pointer rounded-md px-2.5 py-1.5 text-xs font-medium"
              >
                <FileSpreadsheetIcon className="size-3.5" />
                {label} CSV
              </DropdownMenuItem>
              <DropdownMenuItem
                onClick={() => void download(period, "json")}
                className="cursor-pointer rounded-md px-2.5 py-1.5 text-xs font-medium"
              >
                <FileJsonIcon className="size-3.5" />
                {label} JSON
              </DropdownMenuItem>
            </DropdownMenuGroup>
          </div>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
