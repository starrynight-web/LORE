"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Plus, RefreshCw, Shield, Users, X } from "lucide-react";
import { TeamMember, teamApi } from "@/lib/api";

function parseGlobList(raw: string): string[] {
  return raw
    .split(/[\n,]+/)
    .map((item) => item.trim())
    .filter((item, idx, arr) => item.length > 0 && arr.indexOf(item) === idx);
}

export default function AdminMembersPage() {
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const [isModalOpen, setIsModalOpen] = useState<boolean>(false);
  const [creating, setCreating] = useState<boolean>(false);
  const [email, setEmail] = useState<string>("");
  const [role, setRole] = useState<string>("frontend");
  const [pathsText, setPathsText] = useState<string>("frontend/**");

  const loadMembers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setMembers(await teamApi.listMembers());
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load team members."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadMembers();
  }, [loadMembers]);

  const handleCreateMember = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const trimmedEmail = email.trim();
    if (!trimmedEmail || !trimmedEmail.includes("@")) {
      setError("Please enter a valid member email address.");
      return;
    }
    const allowedPaths = parseGlobList(pathsText);
    if (allowedPaths.length === 0) {
      setError("Provide at least one allowed_paths glob pattern.");
      return;
    }

    setCreating(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const created = await teamApi.createMember({
        email: trimmedEmail,
        role: role.trim() || "member",
        allowed_paths: allowedPaths,
      });
      setEmail("");
      setRole("frontend");
      setPathsText("frontend/**");
      setIsModalOpen(false);
      setSuccessMsg(`Added member ${created.email} (${created.role}).`);
      await loadMembers();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create team member."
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
                backgroundColor: "var(--well-sage-bg)",
                color: "var(--well-sage-fg)",
              }}
            >
              <Users className="w-4 h-4" />
            </span>
            <h1 className="text-2xl font-bold tracking-tight text-[var(--text-primary)]">
              Team Members
            </h1>
            <span
              className="text-xs font-semibold px-2.5 py-0.5 rounded-full"
              style={{
                backgroundColor: "var(--well-sage-bg)",
                color: "var(--well-sage-fg)",
              }}
            >
              {members.length} total
            </span>
          </div>
          <p className="text-sm text-[var(--text-secondary)] mt-1">
            Registered developers and their enforced file boundary globs.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadMembers()}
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
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold cursor-pointer"
            style={{
              backgroundColor: "var(--lavender-deep)",
              color: "#ffffff",
            }}
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add Member</span>
          </button>
        </div>
      </header>

      {successMsg && (
        <div
          className="p-4 rounded-2xl border text-sm font-medium"
          style={{
            backgroundColor: "var(--green-tint)",
            borderColor: "var(--sage)",
            color: "var(--green-text)",
          }}
        >
          {successMsg}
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
          Loading team members...
        </div>
      ) : members.length === 0 ? (
        <div className="p-8 rounded-2xl border bg-[var(--bg-card)] text-sm text-[var(--text-secondary)]">
          No team members registered yet. Click <strong>Add Member</strong>{" "}
          above or POST to{" "}
          <code className="font-mono text-xs">/api/v1/members/</code>.
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {members.map((member) => (
            <div
              key={member.id}
              className="p-5 rounded-2xl border bg-[var(--bg-card)] space-y-3"
              style={{
                borderColor: "var(--border)",
                boxShadow: "var(--shadow-card)",
              }}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="font-semibold text-[var(--text-primary)]">
                  {member.email}
                </div>
                <span
                  className="text-xs font-semibold px-2 py-0.5 rounded-md"
                  style={{
                    backgroundColor: "var(--well-lavender-bg)",
                    color: "var(--well-lavender-fg)",
                  }}
                >
                  {member.role}
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {member.allowed_paths.length > 0 ? (
                  member.allowed_paths.map((glob) => (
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
                    No allowed_paths assigned
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {isModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="add-member-title"
            className="w-full max-w-lg rounded-2xl border bg-[var(--bg-card)] p-6 space-y-4"
            style={{
              borderColor: "var(--border)",
              boxShadow: "var(--shadow-card)",
            }}
          >
            <div className="flex items-center justify-between">
              <h2
                id="add-member-title"
                className="text-lg font-bold text-[var(--text-primary)]"
              >
                Add Team Member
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
              onSubmit={(e) => void handleCreateMember(e)}
              className="space-y-4"
            >
              <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                <span>Member Email (must match git config user.email)</span>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="bob@example.com"
                  required
                  className="w-full rounded-xl border px-3 py-2 text-sm bg-[var(--bg-muted)] text-[var(--text-primary)]"
                  style={{ borderColor: "var(--border)" }}
                />
              </label>

              <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                <span>Role</span>
                <select
                  value={role}
                  onChange={(e) => {
                    const nextRole = e.target.value;
                    setRole(nextRole);
                    if (nextRole === "frontend") {
                      setPathsText("frontend/**");
                    } else if (nextRole === "backend") {
                      setPathsText("backend/**");
                    }
                  }}
                  className="w-full rounded-xl border px-3 py-2 text-sm bg-[var(--bg-muted)] text-[var(--text-primary)]"
                  style={{ borderColor: "var(--border)" }}
                >
                  <option value="frontend">frontend</option>
                  <option value="backend">backend</option>
                  <option value="fullstack">fullstack</option>
                  <option value="member">member</option>
                </select>
              </label>

              <label className="block space-y-1 text-xs font-semibold text-[var(--text-secondary)]">
                <span>Allowed Paths (comma or newline separated globs)</span>
                <textarea
                  rows={3}
                  value={pathsText}
                  onChange={(e) => setPathsText(e.target.value)}
                  placeholder="backend/**, shared/types.ts"
                  required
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
                  {creating ? "Adding..." : "Create Member"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
