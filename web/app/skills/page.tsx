"use client"

import Link from "next/link"
import { useEffect, useMemo, useState } from "react"
import { ArrowUpRightIcon, CheckIcon, SearchIcon, Trash2Icon } from "lucide-react"
import { toast } from "sonner"

import { ErrorAlert } from "@/components/error-alert"
import { Onboarding } from "@/components/onboarding"
import { PageHero } from "@/components/page-hero"
import { api, type Persona, type Skill, type WaitingSkill } from "@/lib/api"
import { personaHref, skillHref } from "@/lib/routes"
import { SKILL_SORT_OPTIONS, sortBySkillOption, statusLabel, type SkillSort } from "@/lib/sort"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Field, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

function matchesQuery(title: string, summary: string, query: string) {
  const needle = query.trim().toLowerCase()
  if (!needle) return true
  return title.toLowerCase().includes(needle) || summary.toLowerCase().includes(needle)
}

export default function SkillsPage() {
  const [skills, setSkills] = useState<Skill[]>([])
  const [waiting, setWaiting] = useState<WaitingSkill[]>([])
  const [personas, setPersonas] = useState<Persona[]>([])
  const [error, setError] = useState("")
  const [addOpen, setAddOpen] = useState(false)
  const [accepting, setAccepting] = useState<WaitingSkill | null>(null)
  const [filter, setFilter] = useState("")
  const [sort, setSort] = useState<SkillSort>("name-asc")
  const [techFilter, setTechFilter] = useState("all")
  const [useCaseFilter, setUseCaseFilter] = useState("all")
  const [importPersona, setImportPersona] = useState("")
  const [importBusy, setImportBusy] = useState(false)
  const [view, setView] = useState<"saved" | "inbox">("saved")
  const [viewChosen, setViewChosen] = useState(false)

  function reload() {
    api<{ skills: Skill[]; waiting: WaitingSkill[] }>("/api/skills")
      .then((row) => {
        setSkills(row.skills)
        setWaiting(row.waiting)
        if (row.skills.length === 0 && row.waiting.length > 0) {
          setView((current) => (viewChosen ? current : "inbox"))
        }
      })
      .catch((exc: Error) => setError(exc.message))
    api<{ personas: Persona[] }>("/api/personas")
      .then((row) => {
        setPersonas(row.personas)
        if (!importPersona && row.personas[0]?.id) {
          setImportPersona(row.personas[0].id)
        }
      })
      .catch((exc: Error) => setError(exc.message))
  }

  useEffect(() => {
    reload()
  }, [])

  async function removeWaiting(skillId: string) {
    setError("")
    await api(`/api/inbox/${encodeURIComponent(skillId)}`, { method: "DELETE" })
    reload()
  }

  async function remove(skillId: string) {
    setError("")
    await api(`/api/skills/${skillId.split("/").map(encodeURIComponent).join("/")}`, { method: "DELETE" })
    toast.success("Skill removed.")
    reload()
  }

  const technologies = useMemo(() => {
    const values = new Set<string>()
    for (const skill of skills) {
      for (const item of skill.technologies || []) values.add(item)
    }
    return Array.from(values).sort((a, b) => a.localeCompare(b))
  }, [skills])

  const useCases = useMemo(() => {
    const values = new Set<string>()
    for (const skill of skills) {
      for (const item of skill.use_cases || []) values.add(item)
    }
    return Array.from(values).sort((a, b) => a.localeCompare(b))
  }, [skills])

  const visibleWaiting = waiting.filter((skill) => matchesQuery(skill.title, skill.summary || "", filter))
  const visibleSkills = useMemo(
    () =>
      sortBySkillOption(
        skills.filter((skill) => {
          if (!matchesQuery(skill.title, skill.summary || "", filter)) return false
          if (techFilter !== "all" && !(skill.technologies || []).includes(techFilter)) return false
          if (useCaseFilter !== "all" && !(skill.use_cases || []).includes(useCaseFilter)) return false
          return true
        }),
        sort,
      ),
    [skills, filter, sort, techFilter, useCaseFilter],
  )

  async function importAgentskill() {
    setError("")
    setImportBusy(true)
    try {
      const folder = await api<{ path: string }>("/api/pick-folder", {
        method: "POST",
        body: JSON.stringify({ title: "Choose an agentskills.io folder" }),
      })
      if (!folder.path) return
      if (!importPersona) {
        setError("Choose a persona before importing.")
        return
      }
      await api("/api/skills/agentskills/import", {
        method: "POST",
        body: JSON.stringify({ path: folder.path, persona: importPersona }),
      })
      toast.success("Imported agentskills.io folder.")
      reload()
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Import failed.")
    } finally {
      setImportBusy(false)
    }
  }

  async function exportAgentskill(skillId: string) {
    setError("")
    try {
      const folder = await api<{ path: string }>("/api/pick-folder", {
        method: "POST",
        body: JSON.stringify({ title: "Choose an export folder" }),
      })
      if (!folder.path) return
      const res = await api<{ folder: string }>("/api/skills/agentskills/export", {
        method: "POST",
        body: JSON.stringify({ skill_id: skillId, path: folder.path }),
      })
      toast.success(`Exported to ${res.folder}`)
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Export failed.")
    }
  }

  return (
    <>
      <ErrorAlert message={error} />
      <PageHero
        title="Skills"
        subtitle="Instructions a role can hand to your coding agent."
        action={
          <div className="flex flex-wrap items-center gap-2">
            <div
              role="group"
              aria-label="Skills view"
              className="inline-flex items-center gap-0.5 rounded-lg border border-[var(--ag-border-subtle)] bg-[var(--ag-bg-control-subtle)] p-0.5"
            >
              {(
                [
                  { key: "saved", label: "Saved", count: null },
                  { key: "inbox", label: "Inbox", count: waiting.length },
                ] as const
              ).map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  aria-pressed={view === tab.key}
                  onClick={() => {
                    setView(tab.key)
                    setViewChosen(true)
                  }}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]",
                    view === tab.key
                      ? "bg-[var(--ag-bg-segmented-active)] text-[var(--ag-text-primary)] shadow-xs"
                      : "text-[var(--ag-text-muted)] hover:text-[var(--ag-text-primary)]"
                  )}
                >
                  {tab.label}
                  {tab.count ? (
                    <span className="rounded-md bg-[var(--ag-bg-selection)] px-1.5 py-0.5 font-mono text-[10.5px] text-[var(--ag-text-link)] tabular-nums">
                      {tab.count}
                    </span>
                  ) : null}
                </button>
              ))}
            </div>
            <Button
              type="button"
              variant="outline"
              disabled={importBusy || !importPersona}
              onClick={() => void importAgentskill()}
              className="h-8 rounded-lg border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-3 text-xs font-medium text-[var(--ag-text-primary)] hover:bg-[var(--ag-bg-control)]"
            >
              {importBusy ? "Importing…" : "Import agentskills.io"}
            </Button>
            <Button
              type="button"
              onClick={() => setAddOpen(true)}
              className="h-8 rounded-lg bg-[var(--ag-bg-cta-primary)] px-3 text-xs font-medium text-[var(--ag-text-on-cta)] hover:opacity-90"
            >
              + Add skill
            </Button>
          </div>
        }
      />
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="contents">
          <div className="relative w-full max-w-md flex-1 lg:mr-auto">
            <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-[var(--ag-text-muted)]" />
            <Input
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              placeholder={view === "inbox" ? "Search inbox skills..." : "Search saved skills..."}
              aria-label={view === "inbox" ? "Search inbox skills" : "Search saved skills"}
              className="h-9 rounded-lg border-[var(--ag-border-default)] bg-[var(--ag-bg-input)] pl-8.5 text-[13px]"
            />
          </div>
          <div className="order-last w-full sm:w-40">
            <Select
              items={SKILL_SORT_OPTIONS}
              value={sort}
              onValueChange={(value) => {
                if (value === "name-asc" || value === "name-desc" || value === "status") setSort(value)
              }}
            >
              <SelectTrigger id="skill-sort" aria-label="Sort skills" className="h-9 w-full rounded-lg border-[var(--ag-border-default)] bg-[var(--ag-bg-input)] px-3 text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {SKILL_SORT_OPTIONS.map((item) => (
                    <SelectItem key={item.value} value={item.value}>
                      {item.label}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
        </div>
        <div className="contents">
          <div className="w-full sm:w-44">
            <Select
              items={[{ value: "all", label: "All technologies" }, ...technologies.map((item) => ({ value: item, label: item }))]}
              value={techFilter}
              onValueChange={(value) => setTechFilter(value || "all")}
            >
              <SelectTrigger aria-label="Filter by technology" className="h-9 w-full rounded-lg border-[var(--ag-border-default)] bg-[var(--ag-bg-input)] px-3 text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="all">All technologies</SelectItem>
                  {technologies.map((item) => (
                    <SelectItem key={item} value={item}>
                      {item}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
          <div className="w-full sm:w-44">
            <Select
              items={[{ value: "all", label: "All use cases" }, ...useCases.map((item) => ({ value: item, label: item }))]}
              value={useCaseFilter}
              onValueChange={(value) => setUseCaseFilter(value || "all")}
            >
              <SelectTrigger aria-label="Filter by use case" className="h-9 w-full rounded-lg border-[var(--ag-border-default)] bg-[var(--ag-bg-input)] px-3 text-xs">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="all">All use cases</SelectItem>
                  {useCases.map((item) => (
                    <SelectItem key={item} value={item}>
                      {item}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
          {personas.length > 0 ? (
            <div className="w-full sm:w-48">
              <Select
                items={personas.map((persona) => ({
                  value: persona.id,
                  label: persona.title || persona.id,
                }))}
                value={importPersona}
                onValueChange={(value) => setImportPersona(value || "")}
              >
                <SelectTrigger aria-label="Import persona" className="h-9 w-full rounded-lg border-[var(--ag-border-default)] bg-[var(--ag-bg-input)] px-3 text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {personas.map((persona) => (
                      <SelectItem key={persona.id} value={persona.id}>
                        {persona.title || persona.id}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </div>
          ) : null}
        </div>
      </div>

      {view === "inbox" ? (
        <section className="flex flex-col gap-3">
          <div>
            <h2 className="text-[14px] font-medium tracking-[-0.1px] text-[var(--ag-text-primary)]">
              Waiting for a role
            </h2>
            <p className="text-xs text-[var(--ag-text-muted)]">
              Inbox skills ready to be filed under a persona.
            </p>
          </div>
          {visibleWaiting.length === 0 ? (
            <Card className="p-6 text-xs text-[var(--ag-text-muted)]">
              {waiting.length === 0
                ? "Your inbox is empty. Skills you install or add land here until you choose a role."
                : "No waiting skills match that search."}
            </Card>
          ) : null}
          <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 lg:grid-cols-3">
            {visibleWaiting.map((skill) => (
              <Card
                key={skill.id}
                className="flex flex-col justify-between gap-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4"
              >
                <div>
                  <span className="inline-flex rounded-md bg-[var(--ag-bg-selection)] px-2 py-0.5 font-mono text-[11px] font-medium text-[var(--ag-text-link)]">
                    inbox
                  </span>
                  <h3 className="mt-2.5 truncate text-[14px] font-medium text-[var(--ag-text-primary)]">
                    {skill.title}
                  </h3>
                  <p className="mt-1 line-clamp-2 text-xs text-[var(--ag-text-muted)]">
                    {skill.summary || "No summary yet."}
                  </p>
                </div>
                <div className="flex items-center justify-between border-t border-[var(--ag-border-subtle)] pt-3">
                  <button
                    type="button"
                    onClick={() => removeWaiting(skill.id).catch((exc: Error) => setError(exc.message))}
                    aria-label={`Delete ${skill.title}`}
                    className="grid size-7 place-items-center rounded-md text-[var(--ag-text-muted)] transition-colors hover:bg-[var(--ag-status-error-bg)] hover:text-[var(--ag-status-error-fg)]"
                  >
                    <Trash2Icon className="size-3.5" />
                  </button>
                  <Button type="button" size="xs" onClick={() => setAccepting(skill)}>
                    Choose a role
                  </Button>
                </div>
              </Card>
            ))}
          </div>
        </section>
      ) : null}

      {view === "saved" ? (
        <section className="flex flex-col gap-3">
          <div>
            <h2 className="text-[14px] font-medium tracking-[-0.1px] text-[var(--ag-text-primary)]">
              Saved skills
            </h2>
            <p className="text-xs text-[var(--ag-text-muted)]">
              Skills filed under personas and ready for review.
            </p>
          </div>
          {skills.length === 0 ? (
            <Card className="p-6 text-xs text-[var(--ag-text-muted)]">
              No skills are filed under a role yet.
            </Card>
          ) : null}
          {skills.length > 0 && visibleSkills.length === 0 ? (
            <Card className="p-6 text-xs text-[var(--ag-text-muted)]">
              No saved skills match that search.
            </Card>
          ) : null}
          <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 lg:grid-cols-3">
            {visibleSkills.map((skill) => {
              const isStable = skill.status === "stable"
              return (
                <Card
                  key={skill.id}
                  className="flex flex-col justify-between gap-4 rounded-xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={cn(
                          "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium",
                          isStable
                            ? "bg-[var(--ag-status-success-bg)] text-[var(--ag-status-success-fg)]"
                            : "bg-[var(--ag-status-warning-bg)] text-[var(--ag-status-warning-fg)]"
                        )}
                      >
                        {isStable ? <CheckIcon className="size-3" /> : null}
                        {statusLabel(skill.status)}
                      </span>
                      {skill.persona ? (
                        <Link
                          href={personaHref(skill.persona)}
                          className="truncate rounded-md bg-[var(--ag-bg-code)] px-2 py-0.5 font-mono text-[11px] text-[var(--ag-text-code)] hover:underline"
                        >
                          {skill.persona.replace(/^persona:/, "")}
                        </Link>
                      ) : null}
                    </div>
                    <h3 className="mt-2.5 truncate text-[14px] font-medium text-[var(--ag-text-primary)]">
                      <Link href={skillHref(skill.id)} className="hover:text-[var(--ag-text-link)] hover:underline">
                        {skill.title}
                      </Link>
                    </h3>
                    <p className="mt-1 line-clamp-2 text-xs text-[var(--ag-text-muted)]">
                      {skill.summary || "No summary yet."}
                    </p>
                    {(skill.technologies?.length || skill.use_cases?.length) ? (
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {(skill.technologies || []).slice(0, 2).map((item) => (
                          <span
                            key={item}
                            className="rounded-md bg-[var(--ag-bg-control-subtle)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--ag-text-secondary)]"
                          >
                            {item}
                          </span>
                        ))}
                        {(skill.use_cases || []).slice(0, 2).map((item) => (
                          <span
                            key={item}
                            className="rounded-md border border-[var(--ag-border-default)] px-1.5 py-0.5 text-[10px] text-[var(--ag-text-muted)]"
                          >
                            {item}
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </div>

                  <div className="flex items-center justify-between border-t border-[var(--ag-border-subtle)] pt-3">
                    <button
                      type="button"
                      onClick={() => remove(skill.id).catch((exc: Error) => setError(exc.message))}
                      aria-label={`Delete ${skill.title}`}
                      className="grid size-7 place-items-center rounded-md text-[var(--ag-text-muted)] transition-colors hover:bg-[var(--ag-status-error-bg)] hover:text-[var(--ag-status-error-fg)]"
                    >
                      <Trash2Icon className="size-3.5" />
                    </button>
                    <div className="flex items-center gap-1.5">
                      <Button
                        type="button"
                        size="xs"
                        variant="ghost"
                        onClick={() => exportAgentskill(skill.id).catch((exc: Error) => setError(exc.message))}
                        className="text-xs text-[var(--ag-text-secondary)]"
                      >
                        Export
                      </Button>
                      <Link
                        href={skillHref(skill.id)}
                        className="inline-flex h-7 items-center gap-1 rounded-md border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-2.5 text-xs font-medium text-[var(--ag-text-primary)] transition-colors hover:bg-[var(--ag-bg-control)]"
                      >
                        Open
                        <ArrowUpRightIcon className="size-3" />
                      </Link>
                    </div>
                  </div>
                </Card>
              )
            })}
          </div>
        </section>
      ) : null}
      {addOpen ? (
        <Onboarding
          panel="skills"
          initial={{ completed: true, step: "done" }}
          onDone={() => {
            setAddOpen(false)
            reload()
          }}
          onClose={() => {
            setAddOpen(false)
            reload()
          }}
        />
      ) : null}
      {accepting ? (
        <RoleDialog
          skill={accepting}
          personas={personas}
          onClose={() => setAccepting(null)}
          onDone={() => {
            setAccepting(null)
            toast.success("Skill filed under that role.")
            reload()
          }}
          onError={(message) => setError(message)}
        />
      ) : null}
    </>
  )
}

function RoleDialog({
  skill,
  personas,
  onClose,
  onDone,
  onError,
}: {
  skill: WaitingSkill
  personas: Persona[]
  onClose: () => void
  onDone: () => void
  onError: (message: string) => void
}) {
  const [persona, setPersona] = useState(personas[0]?.id ?? "")
  const [name, setName] = useState("")
  const [busy, setBusy] = useState(false)
  const items = personas.map((item) => ({ label: item.title, value: item.id }))

  async function accept(event: React.FormEvent) {
    event.preventDefault()
    setBusy(true)
    try {
      let chosen = persona
      const fresh = name.trim()
      if (fresh) {
        const created = await api<Persona>("/api/personas", {
          method: "POST",
          body: JSON.stringify({ name: fresh, summary: "", steps: "" }),
        })
        chosen = created.id
      }
      if (!chosen) {
        onError("Choose a role for this skill, or name a new one.")
        return
      }
      await api(`/api/inbox/${encodeURIComponent(skill.id)}/adopt`, {
        method: "POST",
        body: JSON.stringify({ persona: chosen }),
      })
      onDone()
    } catch (exc) {
      onError(exc instanceof Error ? exc.message : "The skill could not be filed.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-background/70 p-4 backdrop-blur-md">
      <div role="dialog" aria-modal="true" aria-labelledby="role-title" className="w-full max-w-md rounded-xl border bg-card p-6 shadow-lg">
        <form className="flex flex-col gap-4" onSubmit={(event) => accept(event)}>
          <div>
            <h2 id="role-title" className="text-lg font-medium">Which role should use this skill?</h2>
            <p className="mt-1 text-sm leading-6 text-muted-foreground">
              {skill.title} is waiting. Pick a role, or name a new one.
            </p>
          </div>
          {items.length > 0 ? (
            <Field>
              <FieldLabel htmlFor="accept-persona">Role</FieldLabel>
              <Select items={items} value={persona} onValueChange={(value) => value && setPersona(value)}>
                <SelectTrigger id="accept-persona" className="w-full">
                  <SelectValue placeholder="Choose a role" />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {items.map((item) => (
                      <SelectItem key={item.value} value={item.value}>{item.label}</SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
          ) : (
            <p className="text-sm text-muted-foreground">You have not created a role yet. Name one and this skill will go there.</p>
          )}
          <Field>
            <FieldLabel htmlFor="accept-name">{items.length > 0 ? "Or create a role" : "Role name"}</FieldLabel>
            <Input id="accept-name" value={name} onChange={(event) => setName(event.target.value)} required={items.length === 0} />
          </Field>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose} disabled={busy}>
              Cancel
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? "Adding…" : "Add to this role"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}
