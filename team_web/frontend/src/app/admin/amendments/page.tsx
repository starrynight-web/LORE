"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  FileCode2,
  RefreshCw,
  X,
} from "lucide-react";
import { PlanAmendment, teamApi } from "@/lib/api";

export default function PendingAmendmentsPage() {
  const [amendments, setAmendments] = useState<PlanAmendment[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [processingId, setProcessingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);

  const loadPending = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await teamApi.listAmendments("pending");
      setAmendments(data);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load pending amendments from Control Plane API."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPending();
  }, [loadPending]);

  const handleApprove = async (amendment: PlanAmendment) => {
    setProcessingId(amendment.id);
    setError(null);
    setBanner(null);
    try {
      const updated = await teamApi.approveAmendment(amendment.id);
      setAmendments((prev) => prev.filter((item) => item.id !== amendment.id));
      const target =
        updated.contract_path ?? ".lore/team/contracts/api_schema.yaml";
      setBanner(
        `Approved amendment #${amendment.id}. Updated TeamProject.api_schema and synced contract to ${target}.`
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to approve amendment."
      );
    } finally {
      setProcessingId(null);
    }
  };

  const handleReject = async (amendment: PlanAmendment) => {
    setProcessingId(amendment.id);
    setError(null);
    setBanner(null);
    try {
      await teamApi.rejectAmendment(amendment.id);
      setAmendments((prev) => prev.filter((item) => item.id !== amendment.id));
      setBanner(`Rejected amendment #${amendment.id}.`);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to reject amendment."
      );
    } finally {
      setProcessingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <span
              className="w-8 h-8 rounded-xl flex items-center justify-center"
              style={{
                backgroundColor: "var(--well-amber-bg)",
                color: "var(--well-amber-fg)",
              }}
            >
              <AlertTriangle className="w-4 h-4" />
            </span>
            <h1 className="text-2xl font-bold tracking-tight text-[var(--text-primary)]">
              Pending Amendments
            </h1>
            <span
              className="text-xs font-semibold px-2.5 py-0.5 rounded-full"
              style={{
                backgroundColor: "var(--well-amber-bg)",
                color: "var(--well-amber-fg)",
              }}
            >
              {amendments.length} pending
            </span>
          </div>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            Review agent contract or boundary amendment requests. Approving
            updates{" "}
            <code className="font-mono text-xs px-1.5 py-0.5 rounded bg-[var(--bg-muted)]">
              TeamProject.api_schema
            </code>{" "}
            and writes{" "}
            <code className="font-mono text-xs px-1.5 py-0.5 rounded bg-[var(--bg-muted)]">
              .lore/team/contracts/api_schema.yaml
            </code>
            .
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadPending()}
          disabled={loading}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold border transition-colors cursor-pointer bg-[var(--bg-card)] hover:bg-[var(--bg-muted)] disabled:opacity-60"
          style={{ borderColor: "var(--border)" }}
        >
          <RefreshCw
            className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`}
          />
          <span>Refresh</span>
        </button>
      </header>

      {banner && (
        <div
          className="p-4 rounded-2xl border flex items-start gap-3 text-sm"
          style={{
            backgroundColor: "var(--green-tint)",
            borderColor: "var(--sage)",
            color: "var(--green-text)",
          }}
        >
          <CheckCircle2 className="w-4 h-4 mt-0.5 shrink-0" />
          <div className="font-medium">{banner}</div>
        </div>
      )}

      {error && (
        <div
          className="p-4 rounded-2xl border text-sm font-medium"
          style={{
            backgroundColor: "var(--red-tint)",
            borderColor: "var(--red-text)",
            color: "var(--red-text)",
          }}
        >
          {error}
        </div>
      )}

      {loading ? (
        <div
          className="p-8 rounded-2xl border bg-[var(--bg-card)] text-sm text-[var(--text-secondary)]"
          style={{
            borderColor: "var(--border)",
            boxShadow: "var(--shadow-card)",
          }}
        >
          Loading pending amendments...
        </div>
      ) : amendments.length === 0 ? (
        <div
          className="p-10 rounded-2xl border bg-[var(--bg-card)] text-center space-y-2"
          style={{
            borderColor: "var(--border)",
            boxShadow: "var(--shadow-card)",
          }}
        >
          <CheckCircle2
            className="w-8 h-8 mx-auto"
            style={{ color: "var(--sage-deep)" }}
          />
          <h2 className="text-base font-semibold text-[var(--text-primary)]">
            No pending amendments
          </h2>
          <p className="text-sm text-[var(--text-secondary)]">
            All agent boundary and API contract requests have been resolved.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {amendments.map((item) => {
            const busy = processingId === item.id;
            return (
              <article
                key={item.id}
                className="p-5 rounded-2xl border bg-[var(--bg-card)] transition-shadow"
                style={{
                  borderColor: "var(--border)",
                  boxShadow: "var(--shadow-card)",
                }}
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="space-y-2 min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-mono font-semibold px-2 py-0.5 rounded-md bg-[var(--bg-muted)] text-[var(--text-primary)]">
                        #{item.id}
                      </span>
                      <span
                        className="text-xs font-semibold px-2 py-0.5 rounded-md"
                        style={{
                          backgroundColor: "var(--well-lavender-bg)",
                          color: "var(--well-lavender-fg)",
                        }}
                      >
                        {item.project_name}
                      </span>
                      <span
                        className="text-xs font-semibold px-2 py-0.5 rounded-md uppercase"
                        style={{
                          backgroundColor: "var(--orange-tint)",
                          color: "var(--orange-text)",
                        }}
                      >
                        {item.status}
                      </span>
                      <span className="text-xs text-[var(--text-muted)]">
                        {new Date(item.created_at).toLocaleString()}
                      </span>
                    </div>

                    <div className="text-sm text-[var(--text-secondary)] flex flex-wrap items-center gap-2">
                      <span>Requested by</span>
                      <strong className="text-[var(--text-primary)] font-semibold">
                        {item.requested_by_email}
                      </strong>
                      <span className="text-xs px-2 py-0.5 rounded-md bg-[var(--bg-muted)]">
                        {item.requested_by_role}
                      </span>
                    </div>

                    <div className="grid gap-3 md:grid-cols-2">
                      <div className="rounded-[var(--ag-radius-lg)] border p-3" style={{ borderColor: "var(--ag-border-default)", backgroundColor: "var(--ag-bg-control-subtle)" }}>
                        <div className="mb-1.5 text-[11px] font-semibold tracking-wide text-[var(--ag-text-muted)] uppercase">
                          Proposed change
                        </div>
                        <pre className="font-mono text-xs whitespace-pre-wrap text-[var(--ag-text-primary)]">
                          {item.description}
                        </pre>
                        <p className="mt-2 text-[11px] text-[var(--ag-text-muted)]">
                          {item.requested_by_role} · {item.requested_by_allowed_paths.join(", ") || "no extra paths"}
                        </p>
                      </div>
                      <div className="rounded-[var(--ag-radius-lg)] border p-3" style={{ borderColor: "var(--ag-border-default)", backgroundColor: "var(--ag-bg-surface)" }}>
                        <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-[var(--ag-text-muted)] uppercase">
                          <FileCode2 className="h-3.5 w-3.5" />
                          Existing boundary
                        </div>
                        <p className="text-[13px] text-[var(--ag-text-secondary)]">
                          Current member globs stay in force until this amendment is approved and synced to{" "}
                          <span className="font-mono text-[12px]">.lore/team/contracts/api_schema.yaml</span>.
                        </p>
                        <p className="mt-2 font-mono text-[12px] text-[var(--ag-text-code)]">
                          {item.requested_by_allowed_paths.join("\n") || "(no paths on file)"}
                        </p>
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => void handleReject(item)}
                      disabled={busy}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border transition-colors cursor-pointer disabled:opacity-50"
                      style={{
                        backgroundColor: "var(--red-tint)",
                        borderColor: "transparent",
                        color: "var(--red-text)",
                      }}
                    >
                      <X className="w-3.5 h-3.5" />
                      <span>Reject</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => void handleApprove(item)}
                      disabled={busy}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold transition-colors cursor-pointer disabled:opacity-50"
                      style={{
                        backgroundColor: "var(--lavender-deep)",
                        color: "#ffffff",
                      }}
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>{busy ? "Syncing..." : "Approve"}</span>
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
