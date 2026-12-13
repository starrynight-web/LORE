"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Shield, Users } from "lucide-react";
import { TeamMember, teamApi } from "@/lib/api";

export default function AdminMembersPage() {
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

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

  return (
    <div className="space-y-6">
      <header>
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
        </div>
        <p className="text-sm text-[var(--text-secondary)] mt-1">
          Registered developers and their enforced file boundary globs.
        </p>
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
        <div className="p-6 rounded-2xl border bg-[var(--bg-card)] text-sm text-[var(--text-secondary)]">
          Loading team members...
        </div>
      ) : members.length === 0 ? (
        <div className="p-8 rounded-2xl border bg-[var(--bg-card)] text-sm text-[var(--text-secondary)]">
          No team members registered yet. Add one via Django admin or{" "}
          <code className="font-mono text-xs">POST /api/v1/members/</code>.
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
                {member.allowed_paths.map((glob) => (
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
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
