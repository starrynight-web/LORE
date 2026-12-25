"use client"

import Link from "next/link"
import React, { useCallback, useEffect, useState } from "react"
import { CheckSquareIcon, PlusIcon, RefreshCwIcon, ShieldIcon, SparklesIcon, XIcon } from "lucide-react"
import { toast } from "sonner"

import { PageHero } from "@/components/page-hero"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { teamApi, type TaskAssignment, type TeamMember } from "@/lib/api"

function parseGlobList(raw: string): string[] {
  return raw
    .split(/[\n,]+/)
    .map((item) => item.trim())
    .filter((item, idx, arr) => item.length > 0 && arr.indexOf(item) === idx)
}

export default function AdminMembersPage() {
  const [members, setMembers] = useState<TeamMember[]>([])
  const [tasks, setTasks] = useState<TaskAssignment[]>([])
  const [memberSkillIds, setMemberSkillIds] = useState<Record<string, string[]>>({})
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [successMsg, setSuccessMsg] = useState<string | null>(null)

  const [isModalOpen, setIsModalOpen] = useState<boolean>(false)
  const [creating, setCreating] = useState<boolean>(false)
  const [email, setEmail] = useState<string>("")
  const [role, setRole] = useState<string>("frontend")
  const [pathsText, setPathsText] = useState<string>("frontend/**")

  const loadMembers = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [mList, tList, skillsRes] = await Promise.all([
        teamApi.listMembers(),
        teamApi.listTasks().catch(() => [] as TaskAssignment[]),
        teamApi.listSkills().catch(() => ({ skills: [], memberSkillIds: {} })),
      ])
      setMembers(mList)
      setTasks(tList)
      setMemberSkillIds(skillsRes.memberSkillIds || {})
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load team members.")
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const id = window.setTimeout(() => {
      void loadMembers()
    }, 0)
    return () => window.clearTimeout(id)
  }, [loadMembers])

  const handleCreateMember = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const trimmedEmail = email.trim()
    if (!trimmedEmail || !trimmedEmail.includes("@")) {
      setError("Please enter a valid member email address.")
      return
    }
    const allowedPaths = parseGlobList(pathsText)
    if (allowedPaths.length === 0) {
      setError("Provide at least one allowed_paths glob pattern.")
      return
    }

    setCreating(true)
    setError(null)
    setSuccessMsg(null)
    try {
      const created = await teamApi.createMember({
        email: trimmedEmail,
        role: role.trim() || "member",
        allowed_paths: allowedPaths,
      })
      setEmail("")
      setRole("frontend")
      setPathsText("frontend/**")
      setIsModalOpen(false)
      const msg = `Added member ${created.email} (${created.role}).`
      setSuccessMsg(msg)
      toast.success(msg)
      await loadMembers()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create team member.")
    } finally {
      setCreating(false)
    }
  }

  return (
    <div className="space-y-4">
      <PageHero
        title="Team Members"
        subtitle="Developer personas with enforced allowed_paths boundaries, linked skills, and active task counts."
        action={
          <>
            <Button
              type="button"
              variant="outline"
              onClick={() => void loadMembers()}
              disabled={loading}
            >
              <RefreshCwIcon className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </Button>
            <Button type="button" onClick={() => setIsModalOpen(true)}>
              <PlusIcon className="size-3.5" />
              Add Member
            </Button>
          </>
        }
      />

      {successMsg ? (
        <Card className="border-[var(--ag-status-success-fg)]/30 bg-[var(--ag-status-success-bg)] p-3.5 text-xs font-medium text-[var(--ag-status-success-fg)]">
          {successMsg}
        </Card>
      ) : null}

      {error ? (
        <Card className="border-[var(--ag-status-error-fg)]/30 bg-[var(--ag-status-error-bg)] p-3.5 text-xs font-medium text-[var(--ag-status-error-fg)]">
          {error}
        </Card>
      ) : null}

      {loading ? (
        <Card className="p-6 text-xs text-muted-foreground">Loading team members…</Card>
      ) : members.length === 0 ? (
        <Card className="p-6 text-xs text-muted-foreground">
          No team members registered yet. Click <strong>Add Member</strong> above or POST to{" "}
          <code className="font-mono">/api/v1/members/</code>.
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {members.map((member) => {
            const linkedSkills = memberSkillIds[String(member.id)] || []
            const activeTasks = tasks.filter(
              (t) =>
                (t.member === member.id || t.member_email === member.email) &&
                t.status !== "completed"
            ).length

            return (
              <Card key={member.id} className="flex flex-col justify-between gap-4 p-5">
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-[14px] font-semibold text-foreground">{member.email}</div>
                    <div className="flex items-center gap-1.5">
                      <Badge variant="secondary" className="font-mono text-[10.5px]">
                        {member.role}
                      </Badge>
                      <Badge variant="outline" className="gap-1 text-[10.5px]">
                        <CheckSquareIcon className="size-3" />
                        {activeTasks} active
                      </Badge>
                    </div>
                  </div>

                  <div>
                    <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                      Allowed path boundaries
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {member.allowed_paths.length > 0 ? (
                        member.allowed_paths.map((glob) => (
                          <span
                            key={glob}
                            className="inline-flex items-center gap-1 rounded-md bg-[var(--ag-status-success-bg)] px-2 py-0.5 font-mono text-[11px] text-[var(--ag-status-success-fg)]"
                          >
                            <ShieldIcon className="size-3" />
                            {glob}
                          </span>
                        ))
                      ) : (
                        <span className="text-xs text-muted-foreground">No allowed_paths assigned</span>
                      )}
                    </div>
                  </div>

                  <div>
                    <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                      Linked skills ({linkedSkills.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {linkedSkills.length > 0 ? (
                        linkedSkills.map((skillId) => (
                          <Link
                            key={skillId}
                            href={`/skills?skill=${encodeURIComponent(skillId)}`}
                            className="inline-flex items-center gap-1 rounded-full bg-[var(--ag-bg-selection)] px-2.5 py-0.5 font-mono text-[11px] text-[var(--ag-text-link)] hover:underline"
                          >
                            <SparklesIcon className="size-3" />
                            {skillId}
                          </Link>
                        ))
                      ) : (
                        <span className="text-xs text-muted-foreground">Default role skills</span>
                      )}
                    </div>
                  </div>
                </div>
              </Card>
            )
          })}
        </div>
      )}

      {isModalOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <Card
            role="dialog"
            aria-modal="true"
            aria-labelledby="add-member-title"
            className="w-full max-w-lg space-y-4 bg-[var(--ag-bg-surface-elevated)] p-6"
          >
            <div className="flex items-center justify-between">
              <h2 id="add-member-title" className="text-[16px] font-semibold text-foreground">
                Add Team Member
              </h2>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setIsModalOpen(false)}
                className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
              >
                <XIcon className="size-4" />
              </button>
            </div>

            <form onSubmit={(e) => void handleCreateMember(e)} className="space-y-4">
              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Member Email (must match git config user.email)</span>
                <Input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="bob@example.com"
                  required
                />
              </label>

              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Role</span>
                <select
                  value={role}
                  onChange={(e) => {
                    const nextRole = e.target.value
                    setRole(nextRole)
                    if (nextRole === "frontend") {
                      setPathsText("frontend/**")
                    } else if (nextRole === "backend") {
                      setPathsText("backend/**")
                    }
                  }}
                  className="h-9 w-full rounded-lg border border-[var(--ag-border-control)] bg-[var(--ag-bg-input)] px-3 text-sm text-foreground"
                >
                  <option value="frontend">frontend</option>
                  <option value="backend">backend</option>
                  <option value="fullstack">fullstack</option>
                  <option value="security">security</option>
                  <option value="member">member</option>
                </select>
              </label>

              <label className="block space-y-1 text-xs font-medium text-muted-foreground">
                <span>Allowed Paths (comma or newline separated globs)</span>
                <Textarea
                  rows={3}
                  value={pathsText}
                  onChange={(e) => setPathsText(e.target.value)}
                  placeholder="backend/**, shared/types.ts"
                  required
                  className="font-mono text-xs"
                />
              </label>

              <div className="flex items-center justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setIsModalOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={creating}>
                  {creating ? "Adding…" : "Create Member"}
                </Button>
              </div>
            </form>
          </Card>
        </div>
      ) : null}
    </div>
  )
}
