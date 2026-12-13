"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckSquare, Plus, RefreshCw, Shield, X } from "lucide-react";
import {
  TaskAssignment,
  TaskStatus,
  TeamMember,
  TeamProject,
  teamApi,
} from "@/lib/api";

const STATUS_BADGES: Record<
  TaskStatus,
  { label: string; bg: string; fg: string }
> = {
  pending: {
    label: "pending",
    bg: "var(--orange-tint)",
    fg: "var(--orange-text)",
  },
  in_progress: {
    label: "in_progress",
    bg: "var(--well-lavender-bg)",
    fg: "var(--well-lavender-fg)",
  },
  completed: {
    label: "completed",
    bg: "var(--green-tint)",
    fg: "var(--green-text)",
  },
};

export default function AdminTasksPage() {
  const [tasks, setTasks] = useState<TaskAssignment[]>([]);
  const [projects, setProjects] = useState<TeamProject[]>([]);
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [updatingId, setUpdatingId] = useState<number | null>(null);

  const [isModalOpen, setIsModalOpen] = useState<boolean>(false);
  const [creating, setCreating] = useState<boolean>(false);
  const [projectId, setProjectId] = useState<string>("");
  const [memberId, setMemberId] = useState<string>("");
  const [title, setTitle] = useState<string>("");
  const [description, setDescription] = useState<string>("");
  const [newStatus, setNewStatus] = useState<TaskStatus>("pending");
  const [allowedPathsOverride, setAllowedPathsOverride] = useState<string>("");

  const loadTasks = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [taskList, projectList, memberList] = await Promise.all([
        teamApi.listTasks(),
        teamApi.listProjects(),
        teamApi.listMembers(),
      ]);
      setTasks(taskList);
      setProjects(projectList);
      setMembers(memberList);
      if (projectList.length > 0) {
        setProjectId((prev) => prev || String(projectList[0].id));
      }
      if (memberList.length > 0) {
        setMemberId((prev) => {
          const resolvedId = prev || String(memberList[0].id);
          const selected = memberList.find((m) => String(m.id) === resolvedId);
          if (selected) {
            setAllowedPathsOverride((cur) =>
              cur || selected.allowed_paths.join(", ")
            );
          }
          return resolvedId;
        });
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to load task assignments from Control Plane API."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadTasks();
  }, [loadTasks]);

  const handleStatusChange = async (task: TaskAssignment, status: TaskStatus) => {
    setUpdatingId(task.id);
    setError(null);
    try {
      const updated = await teamApi.updateTaskStatus(task.id, status);
      setTasks((prev) =>
        prev.map((item) => (item.id === task.id ? updated : item))
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to update task status."
      );
    } finally {
      setUpdatingId(null);
    }
  };

  const handleCreateTask = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!projectId || !memberId || !title.trim()) {
      setError("Project, team member, and task title are required.");
      return;
    }
    setCreating(true);
    setError(null);
    try {
      const selectedMember = members.find((m) => String(m.id) === memberId);
      const parsedOverride = allowedPathsOverride
        .split(/[\n,]+/)
        .map((p) => p.trim())
        .filter((p, idx, arr) => p.length > 0 && arr.indexOf(p) === idx);

      if (
        selectedMember &&
        allowedPathsOverride.trim().length > 0 &&
        JSON.stringify(parsedOverride) !==
          JSON.stringify(selectedMember.allowed_paths)
      ) {
        await teamApi.updateMemberPaths(selectedMember.id, parsedOverride);
      }

      await teamApi.createTask({
        project: Number(projectId),
        member: Number(memberId),
        title: title.trim(),
        description: description.trim(),
        status: newStatus,
      });
      setTitle("");
      setDescription("");
      setNewStatus("pending");
      setIsModalOpen(false);
      await loadTasks();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create task assignment."
      );
    } finally {
      setCreating(false);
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
                backgroundColor: "var(--well-sky-bg)",
                color: "var(--well-sky-fg)",
              }}
            >
              <CheckSquare className="w-4 h-4" />
            </span>
            <h1 className="text-2xl font-bold tracking-tight text-[var(--text-primary)]">
              Task Assignments
            </h1>
            <span
              className="text-xs font-semibold px-2.5 py-0.5 rounded-full"
              style={{
                backgroundColor: "var(--well-sky-bg)",
                color: "var(--well-sky-fg)",
              }}
            >
              {tasks.length} total
            </span>
          </div>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            Distributed engineering tasks, assigned team members, and enforced{" "}
            <code className="font-mono text-xs px-1.5 py-0.5 rounded bg-[var(--bg-muted)]">
              allowed_paths
            </code>{" "}
            boundaries.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadTasks()}
            disabled={loading}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold border transition-colors cursor-pointer bg-[var(--bg-card)] hover:bg-[var(--bg-muted)] disabled:opacity-60"
            style={{ borderColor: "var(--border)" }}
          >
            <RefreshCw
              className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`}
            />
            <span>Refresh</span>
          </button>

          <button
            type="button"
            onClick={() => setIsModalOpen(true)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold transition-colors cursor-pointer"
            style={{
              backgroundColor: "var(--lavender-deep)",
              color: "#ffffff",
            }}
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Task</span>
          </button>
        </div>
      </header>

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
          Loading task assignments...
        </div>
      ) : tasks.length === 0 ? (
        <div
          className="p-10 rounded-2xl border bg-[var(--bg-card)] text-center space-y-2"
          style={{
            borderColor: "var(--border)",
            boxShadow: "var(--shadow-card)",
          }}
        >
          <CheckSquare
            className="w-8 h-8 mx-auto"
            style={{ color: "var(--lavender-deep)" }}
          />
          <h2 className="text-base font-semibold text-[var(--text-primary)]">
            No task assignments yet
          </h2>
          <p className="text-sm text-[var(--text-secondary)]">
            Click <strong>New Task</strong> above or post to{" "}
            <code className="font-mono text-xs">/api/v1/tasks/</code>.
          </p>
        </div>
      ) : (
        <div
          className="rounded-2xl border bg-[var(--bg-card)] overflow-hidden"
          style={{
            borderColor: "var(--border)",
            boxShadow: "var(--shadow-card)",
          }}
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[var(--border)] bg-[var(--bg-muted)] text-[11px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
                  <th className="py-3 px-4">Task</th>
                  <th className="py-3 px-4">Project</th>
                  <th className="py-3 px-4">Assigned Member</th>
                  <th className="py-3 px-4">Allowed Paths</th>
                  <th className="py-3 px-4">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)] text-sm">
                {tasks.map((task) => {
                  const badge = STATUS_BADGES[task.status];
                  return (
                    <tr
                      key={task.id}
                      className="hover:bg-[var(--bg-muted)]/50 transition-colors align-top"
                    >
                      <td className="py-3.5 px-4 max-w-xs">
                        <div className="font-semibold text-[var(--text-primary)]">
                          {task.title}
                        </div>
                        {task.description && (
                          <p className="text-xs text-[var(--text-secondary)] mt-1 line-clamp-2">
                            {task.description}
                          </p>
                        )}
                      </td>
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <span
                          className="text-xs font-semibold px-2 py-0.5 rounded-md"
                          style={{
                            backgroundColor: "var(--well-lavender-bg)",
                            color: "var(--well-lavender-fg)",
                          }}
                        >
                          {task.project_name}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <div className="font-medium text-[var(--text-primary)]">
                          {task.member_email}
                        </div>
                        <div className="text-xs text-[var(--text-muted)]">
                          {task.member_role}
                        </div>
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="flex flex-wrap gap-1.5">
                          {(task.allowed_paths ?? []).length > 0 ? (
                            task.allowed_paths.map((glob) => (
                              <span
                                key={glob}
                                className="inline-flex items-center gap-1 font-mono text-xs px-2 py-0.5 rounded-md"
                                style={{
                                  backgroundColor: "var(--well-sage-bg)",
                                  color: "var(--well-sage-fg)",
                                }}
                              >
                                <Shield className="w-3 h-3" />
                                {glob}
                              </span>
                            ))
                          ) : (
                            <span className="text-xs text-[var(--text-muted)]">
                              (none)
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          <span
                            className="text-xs font-semibold px-2.5 py-1 rounded-full"
                            style={{
                              backgroundColor: badge.bg,
                              color: badge.fg,
                            }}
                          >
                            {badge.label}
                          </span>
                          <select
                            aria-label={`Change status for ${task.title}`}
                            value={task.status}
                            disabled={updatingId === task.id}
                            onChange={(e) =>
                              void handleStatusChange(
                                task,
                                e.target.value as TaskStatus
                              )
                            }
                            className="text-xs rounded-lg border px-2 py-1 bg-[var(--bg-card)] text-[var(--text-primary)]"
                            style={{ borderColor: "var(--border)" }}
                          >
                            <option value="pending">pending</option>
                            <option value="in_progress">in_progress</option>
                            <option value="completed">completed</option>
                          </select>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {isModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="new-task-title"
            className="w-full max-w-lg rounded-2xl border bg-[var(--bg-card)] p-6 space-y-4"
            style={{
              borderColor: "var(--border)",
              boxShadow: "var(--shadow-card)",
            }}
          >
            <div className="flex items-center justify-between">
              <h2
                id="new-task-title"
                className="text-lg font-bold text-[var(--text-primary)]"
              >
                Create Task Assignment
              </h2>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setIsModalOpen(false)}
                className="p-1.5 rounded-lg hover:bg-[var(--bg-muted)] text-[var(--text-secondary)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={(e) => void handleCreateTask(e)} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                  <span>Project</span>
                  <select
                    value={projectId}
                    onChange={(e) => setProjectId(e.target.value)}
                    required
                    className="w-full rounded-xl border px-3 py-2 text-sm bg-[var(--bg-muted)] text-[var(--text-primary)]"
                    style={{ borderColor: "var(--border)" }}
                  >
                    {projects.length === 0 ? (
                      <option value="">No projects found</option>
                    ) : (
                      projects.map((p) => (
                        <option key={p.id} value={String(p.id)}>
                          {p.name}
                        </option>
                      ))
                    )}
                  </select>
                </label>

                <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                  <span>Assign To</span>
                  <select
                    value={memberId}
                    onChange={(e) => {
                      const nextId = e.target.value;
                      setMemberId(nextId);
                      const chosen = members.find(
                        (m) => String(m.id) === nextId
                      );
                      setAllowedPathsOverride(
                        chosen ? chosen.allowed_paths.join(", ") : ""
                      );
                    }}
                    required
                    className="w-full rounded-xl border px-3 py-2 text-sm bg-[var(--bg-muted)] text-[var(--text-primary)]"
                    style={{ borderColor: "var(--border)" }}
                  >
                    {members.length === 0 ? (
                      <option value="">No team members found</option>
                    ) : (
                      members.map((m) => (
                        <option key={m.id} value={String(m.id)}>
                          {m.email} ({m.role})
                        </option>
                      ))
                    )}
                  </select>
                </label>
              </div>

              <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                <span>Task Title</span>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Implement checkout UI"
                  required
                  className="w-full rounded-xl border px-3 py-2 text-sm bg-[var(--bg-muted)] text-[var(--text-primary)]"
                  style={{ borderColor: "var(--border)" }}
                />
              </label>

              <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                <span>Description</span>
                <textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Scope, expected endpoints, and acceptance criteria..."
                  className="w-full rounded-xl border px-3 py-2 text-sm bg-[var(--bg-muted)] text-[var(--text-primary)]"
                  style={{ borderColor: "var(--border)" }}
                />
              </label>

              <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                <span>Allowed Paths Override (updates member boundaries)</span>
                <input
                  type="text"
                  value={allowedPathsOverride}
                  onChange={(e) => setAllowedPathsOverride(e.target.value)}
                  placeholder="frontend/**, shared/types.ts"
                  className="w-full rounded-xl border px-3 py-2 text-xs font-mono bg-[var(--bg-muted)] text-[var(--text-primary)]"
                  style={{ borderColor: "var(--border)" }}
                />
              </label>

              <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                <span>Initial Status</span>
                <select
                  value={newStatus}
                  onChange={(e) => setNewStatus(e.target.value as TaskStatus)}
                  className="w-full rounded-xl border px-3 py-2 text-sm bg-[var(--bg-muted)] text-[var(--text-primary)]"
                  style={{ borderColor: "var(--border)" }}
                >
                  <option value="pending">pending</option>
                  <option value="in_progress">in_progress</option>
                  <option value="completed">completed</option>
                </select>
              </label>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsModalOpen(false)}
                  className="px-4 py-2 rounded-xl text-xs font-semibold border bg-[var(--bg-card)] hover:bg-[var(--bg-muted)] cursor-pointer"
                  style={{ borderColor: "var(--border)" }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={
                    creating || projects.length === 0 || members.length === 0
                  }
                  className="px-4 py-2 rounded-xl text-xs font-semibold cursor-pointer disabled:opacity-50"
                  style={{
                    backgroundColor: "var(--lavender-deep)",
                    color: "#ffffff",
                  }}
                >
                  {creating ? "Creating..." : "Create Task"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
