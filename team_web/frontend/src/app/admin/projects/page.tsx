"use client";

import React, { useCallback, useEffect, useState } from "react";
import { FolderKanban, Plus, RefreshCw, X } from "lucide-react";
import { TeamProject, teamApi } from "@/lib/api";

export default function AdminProjectsPage() {
  const [projects, setProjects] = useState<TeamProject[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [isModalOpen, setIsModalOpen] = useState<boolean>(false);
  const [creating, setCreating] = useState<boolean>(false);
  const [name, setName] = useState<string>("");
  const [masterPlan, setMasterPlan] = useState<string>("");
  const [apiSchema, setApiSchema] = useState<string>(
    "openapi: '3.1.0'\npaths:\n  /api/v1/health/:\n    get: {}\n"
  );

  const loadProjects = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setProjects(await teamApi.listProjects());
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load team projects."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

  const handleSync = async () => {
    setError(null);
    setSyncMessage(null);
    try {
      const result = await teamApi.syncTeamState();
      setSyncMessage(
        `Synced ${result.projects_synced.length} project(s) to ${result.contract_path}.`
      );
      await loadProjects();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to run sync_team_state."
      );
    }
  };

  const handleCreateSample = async () => {
    setError(null);
    setSyncMessage(null);
    try {
      const existingProjects = await teamApi.listProjects();
      const project =
        existingProjects.find((p) => p.name === "LORE Sample Project") ??
        (await teamApi.createProject({
          name: "LORE Sample Project",
          master_plan:
            "Build governed frontend + backend with shared API contract.",
          api_schema:
            "openapi: '3.1.0'\npaths:\n  /api/v1/health/:\n    get: {}\n",
        }));

      const existingMembers = await teamApi.listMembers();
      const byEmail = new Map(existingMembers.map((m) => [m.email, m]));
      const fe =
        byEmail.get("frontend@lore.dev") ??
        (await teamApi.createMember({
          email: "frontend@lore.dev",
          role: "frontend",
          allowed_paths: ["frontend/**"],
        }));
      const be =
        byEmail.get("backend@lore.dev") ??
        (await teamApi.createMember({
          email: "backend@lore.dev",
          role: "backend",
          allowed_paths: ["backend/**"],
        }));

      const existingTasks = await teamApi.listTasks();
      const projectTaskTitles = new Set(
        existingTasks
          .filter((t) => t.project === project.id)
          .map((t) => t.title)
      );

      let createdTasks = 0;
      if (!projectTaskTitles.has("Build dashboard UI")) {
        await teamApi.createTask({
          project: project.id,
          member: fe.id,
          title: "Build dashboard UI",
          description: "Implement frontend views within frontend/** boundaries.",
          status: "pending",
        });
        createdTasks += 1;
      }
      if (!projectTaskTitles.has("Implement API endpoints")) {
        await teamApi.createTask({
          project: project.id,
          member: be.id,
          title: "Implement API endpoints",
          description: "Implement backend handlers within backend/** boundaries.",
          status: "pending",
        });
        createdTasks += 1;
      }

      setSyncMessage(
        `Sample project "${project.name}" ready with frontend/backend members (${createdTasks} new task(s) created).`
      );
      await loadProjects();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create sample project."
      );
    }
  };

  const handleCreateProject = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Project name is required.");
      return;
    }
    setCreating(true);
    setError(null);
    setSyncMessage(null);
    try {
      const created = await teamApi.createProject({
        name: name.trim(),
        master_plan: masterPlan.trim(),
        api_schema: apiSchema,
      });
      setName("");
      setMasterPlan("");
      setIsModalOpen(false);
      setSyncMessage(`Created project "${created.name}".`);
      await loadProjects();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create project."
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
                backgroundColor: "var(--well-lavender-bg)",
                color: "var(--well-lavender-fg)",
              }}
            >
              <FolderKanban className="w-4 h-4" />
            </span>
            <h1 className="text-2xl font-bold tracking-tight text-[var(--text-primary)]">
              Projects
            </h1>
          </div>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            Master architectural plans and live shared API contracts.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setIsModalOpen(true)}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold border bg-[var(--bg-card)] hover:bg-[var(--bg-muted)] cursor-pointer"
            style={{ borderColor: "var(--border)" }}
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Project</span>
          </button>

          <button
            type="button"
            onClick={() => void handleCreateSample()}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold border bg-[var(--bg-card)] hover:bg-[var(--bg-muted)] cursor-pointer"
            style={{ borderColor: "var(--border)" }}
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Create sample project</span>
          </button>

          <button
            type="button"
            onClick={() => void handleSync()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold cursor-pointer"
            style={{
              backgroundColor: "var(--lavender-deep)",
              color: "#ffffff",
            }}
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Sync Team State</span>
          </button>
        </div>
      </header>

      {syncMessage && (
        <div
          className="p-4 rounded-2xl border text-sm font-medium"
          style={{
            backgroundColor: "var(--green-tint)",
            borderColor: "var(--sage)",
            color: "var(--green-text)",
          }}
        >
          {syncMessage}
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
        <div className="p-6 rounded-2xl border bg-[var(--bg-card)] text-sm text-[var(--text-secondary)]">
          Loading projects...
        </div>
      ) : projects.length === 0 ? (
        <div className="p-8 rounded-2xl border bg-[var(--bg-card)] text-sm text-[var(--text-secondary)]">
          No projects created yet. Add one via Django admin or{" "}
          <code className="font-mono text-xs">POST /api/v1/projects/</code>.
        </div>
      ) : (
        <div className="grid gap-4">
          {projects.map((project) => (
            <section
              key={project.id}
              className="p-5 rounded-2xl border bg-[var(--bg-card)] space-y-3"
              style={{
                borderColor: "var(--border)",
                boxShadow: "var(--shadow-card)",
              }}
            >
              <h2 className="text-lg font-bold text-[var(--text-primary)]">
                {project.name}
              </h2>
              {project.master_plan && (
                <p className="text-sm text-[var(--text-secondary)] whitespace-pre-wrap">
                  {project.master_plan}
                </p>
              )}
              <div>
                <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--text-muted)] mb-1">
                  Shared API Schema
                </div>
                <pre className="p-3.5 rounded-xl bg-[var(--bg-muted)] text-xs font-mono whitespace-pre-wrap text-[var(--text-primary)]">
                  {project.api_schema || "(empty contract)"}
                </pre>
              </div>
            </section>
          ))}
        </div>
      )}

      {isModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="new-project-title"
            className="w-full max-w-lg rounded-2xl border bg-[var(--bg-card)] p-6 space-y-4"
            style={{
              borderColor: "var(--border)",
              boxShadow: "var(--shadow-card)",
            }}
          >
            <div className="flex items-center justify-between">
              <h2
                id="new-project-title"
                className="text-lg font-bold text-[var(--text-primary)]"
              >
                Create Team Project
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

            <form
              onSubmit={(e) => void handleCreateProject(e)}
              className="space-y-4"
            >
              <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                <span>Project Name</span>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="LORE Checkout Service"
                  required
                  className="w-full rounded-xl border px-3 py-2 text-sm bg-[var(--bg-muted)] text-[var(--text-primary)]"
                  style={{ borderColor: "var(--border)" }}
                />
              </label>

              <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                <span>Master Plan</span>
                <textarea
                  rows={3}
                  value={masterPlan}
                  onChange={(e) => setMasterPlan(e.target.value)}
                  placeholder="Architectural goals, module ownership, and milestones..."
                  className="w-full rounded-xl border px-3 py-2 text-sm bg-[var(--bg-muted)] text-[var(--text-primary)]"
                  style={{ borderColor: "var(--border)" }}
                />
              </label>

              <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                <span>API Schema (YAML / JSON)</span>
                <textarea
                  rows={5}
                  value={apiSchema}
                  onChange={(e) => setApiSchema(e.target.value)}
                  className="w-full rounded-xl border px-3 py-2 text-xs font-mono bg-[var(--bg-muted)] text-[var(--text-primary)]"
                  style={{ borderColor: "var(--border)" }}
                />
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
                  disabled={creating}
                  className="px-4 py-2 rounded-xl text-xs font-semibold cursor-pointer disabled:opacity-50"
                  style={{
                    backgroundColor: "var(--lavender-deep)",
                    color: "#ffffff",
                  }}
                >
                  {creating ? "Creating..." : "Create Project"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
