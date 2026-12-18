import type { DemoState } from "@/lib/demo/seed"

const STOP = new Set(["the", "a", "an", "to", "for", "and", "or", "of", "in", "on", "with", "add", "fix"])

export function routeContext(state: DemoState, task: string, file = "") {
  const words = task.toLowerCase().split(/[^a-z0-9]+/).filter((word) => word && !STOP.has(word))
  const approvedPersonas = state.personas.filter((persona) => persona.status === "approved")
  const persona =
    approvedPersonas.find((item) => words.some((word) => item.title.toLowerCase().includes(word) || item.summary.toLowerCase().includes(word))) ||
    approvedPersonas[0]
  const approvedSkills = state.skills.filter((skill) => skill.status === "approved")
  const matched = approvedSkills.filter((skill) => {
    const hay = `${skill.title} ${skill.summary} ${skill.body} ${(skill.technologies || []).join(" ")}`.toLowerCase()
    return words.some((word) => hay.includes(word)) || (persona?.skill_ids || []).includes(skill.id)
  })
  const picked = (matched.length ? matched : approvedSkills).slice(0, state.settings.max_items)
  const withheld = state.skills.filter((skill) => skill.status !== "approved")
  const budget = state.settings.token_budget
  let used = 0
  const included: typeof picked = []
  for (const skill of picked) {
    const cost = Math.min(180, 40 + skill.summary.length)
    if (used + cost > budget) break
    used += cost
    included.push(skill)
  }
  const conventions = state.conventions.filter((row) => state.attached.includes(row.id) && row.status === "approved")
  const hints = file
    ? [file]
    : state.codebases.find((row) => row.map.state === "ready")?.map.links?.slice(0, 3).map((link) => link.node) || []
  const idNumber = state.decisions.length + 100
  return {
    ok: true,
    schema: "lore.agent/1",
    decision_id: `dec-${String(idNumber).padStart(4, "0")}`,
    tool: "context",
    verdict: withheld.some((skill) => skill.governance?.highest_severity === "critical") ? "ok_with_notes" : "ok",
    directive: "proceed_and_cite",
    summary: `Routed ${included.length} approved skill${included.length === 1 ? "" : "s"} for “${task}”.`,
    persona: persona?.id || "",
    skills: included.map((skill) => skill.id),
    withheld: withheld.map((skill) => ({
      id: skill.id,
      reason: skill.governance?.highest_severity === "critical" ? "SkillSpector critical finding" : "draft",
    })),
    conventions: conventions.map((row) => row.id),
    files: hints,
    budget: { limit: budget, used },
    raw_tokens: 4600,
    data: {
      decision_id: `dec-${String(idNumber).padStart(4, "0")}`,
      persona: persona?.id || "",
      skills: included.map((skill) => skill.id),
      conventions: conventions.map((row) => row.id),
    },
  }
}
