"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  PlanAmendment,
  TaskAssignment,
  TeamMember,
  TeamProject,
  teamApi,
} from "@/lib/api";

export default function ControlPlaneHomePage() {
  const [projects, setProjects] = useState<TeamProject[]>([]);
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [tasks, setTasks] = useState<TaskAssignment[]>([]);
  const [amendments, setAmendments] = useState<PlanAmendment[]>([]);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setRefreshing(true);
    try {
      const [projectRows, memberRows, taskRows, amendmentRows] = await Promise.all([
        teamApi.listProjects(),
        teamApi.listMembers(),
        teamApi.listTasks(),
        teamApi.listAmendments("pending"),
      ]);
      setProjects(projectRows);
      setMembers(memberRows);
      setTasks(taskRows);
      setAmendments(amendmentRows);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load the control plane.");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const activeTasks = tasks.filter((task) => task.status !== "completed").length;
  const cards = [
    { label: "Projects", value: projects.length, hint: "Shared contracts" },
    { label: "Members", value: members.length, hint: "Path boundaries" },
    { label: "Open tasks", value: activeTasks, hint: `${tasks.length} assigned` },
    { label: "Amendments", value: amendments.length, hint: "Awaiting review" },
  ];

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[18px] font-semibold tracking-tight">Team overview</h1>
          <p className="mt-0.5 text-[13px] text-[var(--ag-text-muted)]">
            Scoped tasks, path boundaries, and contract amendments for this control plane.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={refreshing}
            onClick={() => void load()}
            className="h-8 rounded-[var(--ag-radius-md)] border px-3 text-[12px] font-medium disabled:opacity-60"
            style={{ borderColor: "var(--ag-border-control)", backgroundColor: "var(--ag-bg-control-subtle)" }}
          >
            {refreshing ? "Syncing…" : "Refresh"}
          </button>
          <Link
            href="/admin/playground"
            prefetch={false}
            className="inline-flex h-8 items-center rounded-[var(--ag-radius-md)] border px-3 text-[12px] font-medium"
            style={{ borderColor: "var(--ag-border-control)", backgroundColor: "var(--ag-bg-surface)" }}
          >
            Test boundary
          </Link>
          <Link
            href="/admin/tasks"
            prefetch={false}
            className="inline-flex h-8 items-center rounded-[var(--ag-radius-md)] px-3 text-[12px] font-medium"
            style={{ backgroundColor: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }}
          >
            New task
          </Link>
        </div>
      </header>

      {error && (
        <p
          className="rounded-[var(--ag-radius-lg)] px-3 py-2 text-[13px]"
          style={{ backgroundColor: "var(--ag-status-error-bg)", color: "var(--ag-status-error-fg)" }}
        >
          {error}
        </p>
      )}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((card) => (
          <div
            key={card.label}
            className="rounded-[var(--ag-radius-xl)] border px-4 py-3"
            style={{
              backgroundColor: "var(--ag-bg-surface)",
              borderColor: "var(--ag-border-default)",
              boxShadow: "var(--ag-shadow-card)",
            }}
          >
            <div className="text-[12px] text-[var(--ag-text-muted)]">{card.label}</div>
            <div className="mt-1 text-[28px] leading-none font-semibold tracking-tight">{card.value}</div>
            <div className="mt-2 text-[12px] text-[var(--ag-text-secondary)]">{card.hint}</div>
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
        <section
          className="rounded-[var(--ag-radius-xl)] border p-4"
          style={{ backgroundColor: "var(--ag-bg-surface)", borderColor: "var(--ag-border-default)" }}
        >
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h2 className="text-[15px] font-semibold">Task and amendment activity</h2>
              <p className="text-[12px] text-[var(--ag-text-muted)]">Live assignments and pending contract changes.</p>
            </div>
            <span className="text-[12px] text-[var(--ag-status-warning-fg)]">{amendments.length} pending</span>
          </div>
          <div className="space-y-2">
            {tasks.slice(0, 4).map((task) => (
              <div
                key={task.id}
                className="flex items-center justify-between gap-3 rounded-[var(--ag-radius-lg)] px-3 py-2.5"
                style={{ backgroundColor: "var(--ag-bg-control-subtle)" }}
              >
                <div className="min-w-0">
                  <div className="truncate text-[13px] font-medium">{task.title}</div>
                  <div className="truncate text-[12px] text-[var(--ag-text-muted)]">
                    {task.project_name} · {task.member_email}
                  </div>
                </div>
                <span className="shrink-0 text-[12px] text-[var(--ag-text-code)]">{task.status.replace("_", " ")}</span>
              </div>
            ))}
            {tasks.length === 0 && (
              <p className="text-[13px] text-[var(--ag-text-muted)]">No tasks yet.</p>
            )}
          </div>
        </section>

        <section
          className="rounded-[var(--ag-radius-xl)] border p-4"
          style={{ backgroundColor: "var(--ag-bg-surface)", borderColor: "var(--ag-border-default)" }}
        >
          <h2 className="text-[15px] font-semibold">Boundary ladder</h2>
          <p className="mt-0.5 text-[12px] text-[var(--ag-text-muted)]">Who may write which paths.</p>
          <div className="mt-3 space-y-2">
            {members.slice(0, 5).map((member, index) => (
              <div key={member.id} className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="truncate text-[13px] font-medium">{member.role}</div>
                  <div className="truncate font-mono text-[11px] text-[var(--ag-text-muted)]">
                    {member.allowed_paths.join(", ") || "no globs"}
                  </div>
                </div>
                <span className="text-[11px] text-[var(--ag-text-code)]">{index + 1}</span>
              </div>
            ))}
            {members.length === 0 && (
              <p className="text-[13px] text-[var(--ag-text-muted)]">No members registered.</p>
            )}
          </div>
        </section>
      </div>

      <section
        className="overflow-hidden rounded-[var(--ag-radius-xl)] border"
        style={{ backgroundColor: "var(--ag-bg-surface)", borderColor: "var(--ag-border-default)" }}
      >
        <div className="flex items-center justify-between px-4 py-3">
          <h2 className="text-[15px] font-semibold">Active assignments</h2>
          <span className="text-[12px] text-[var(--ag-text-muted)]">{tasks.length} total</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="text-[11px] tracking-wide text-[var(--ag-text-muted)] uppercase">
              <tr>
                <th className="px-4 py-2 font-medium">Task</th>
                <th className="px-4 py-2 font-medium">Member</th>
                <th className="px-4 py-2 font-medium">Boundary</th>
                <th className="px-4 py-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {tasks.map((task) => (
                <tr key={task.id} className="border-t" style={{ borderColor: "var(--ag-border-subtle)" }}>
                  <td className="px-4 py-2.5 font-medium">{task.title}</td>
                  <td className="px-4 py-2.5 text-[var(--ag-text-secondary)]">{task.member_email}</td>
                  <td className="px-4 py-2.5 font-mono text-[12px] text-[var(--ag-text-code)]">
                    {task.allowed_paths.slice(0, 2).join(", ") || "—"}
                  </td>
                  <td className="px-4 py-2.5">{task.status.replace("_", " ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
