export type GovernanceSummary = {
  score: number
  highest_severity: string
  finding_count: number
  freshness: string
  verified_at?: string | null
  accepted_risk: boolean
  skillspector: boolean
  tool: string
}

export type DemoSkill = {
  id: string
  title: string
  summary: string
  status: string
  body: string
  persona?: string
  tags?: string[]
  use_cases?: string[]
  technologies?: string[]
  governance?: GovernanceSummary
}

export type DemoPersona = {
  id: string
  title: string
  summary: string
  status: string
  body: string
  skill_ids: string[]
  governance?: GovernanceSummary
}

export type DemoConvention = {
  id: string
  title: string
  status: string
  summary: string
  body: string
  technologies: string[]
  use_cases: string[]
}

export type DemoCodebaseLink = {
  node: string
  to: string
  relation: string
  confidence: string
}

export type DemoCodebase = {
  id: string
  name: string
  path: string
  projectId?: number
  map: {
    state: string
    time?: string
    error?: string
    links?: DemoCodebaseLink[]
  }
}

export type ContextEngineInputState = {
  personas: DemoPersona[]
  skills: DemoSkill[]
  conventions: DemoConvention[]
  attached: string[]
  codebases: DemoCodebase[]
  decisions: Array<{ id: string }>
  settings: { token_budget: number; max_items: number }
  demoConfig?: { focus?: "frontend" | "backend" | "security" }
}

const STOP = new Set([
  "the",
  "a",
  "an",
  "to",
  "for",
  "and",
  "or",
  "of",
  "in",
  "on",
  "with",
  "add",
  "fix",
  "run",
  "from",
])

function isApproved(status: string) {
  return status === "stable" || status === "approved"
}

/**
 * Verbatim port of Solo's deterministic context routing & token-packing engine.
 */
export function routeContext(state: ContextEngineInputState, task: string, file = "") {
  const words = `${task} ${file}`
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((word) => word && word.length > 1 && !STOP.has(word))

  const approvedPersonas = state.personas.filter((persona) => isApproved(persona.status))
  const scoredPersonas = approvedPersonas
    .map((item) => {
      const hay = `${item.id} ${item.title} ${item.summary} ${item.body}`.toLowerCase()
      let score = words.reduce((acc, word) => acc + (hay.includes(word) ? 2 : 0), 0)
      if (/security|audit|secret|shell|firebase|rule|auth/i.test(task) && item.id === "security-engineer") score += 4
      if (/api|route|signup|validation|backend|sql|database|payment/i.test(task) && item.id === "backend-engineer") score += 3
      if (/button|focus|ui|css|layout|bento|token|a11y|component/i.test(task) && item.id === "frontend-engineer") score += 4
      if (state.demoConfig?.focus === "security" && item.id === "security-engineer") score += 2
      if (state.demoConfig?.focus === "backend" && item.id === "backend-engineer") score += 2
      if (state.demoConfig?.focus === "frontend" && item.id === "frontend-engineer") score += 2
      return { item, score }
    })
    .sort((a, b) => b.score - a.score)

  const persona = scoredPersonas[0]?.item || approvedPersonas[0]
  const approvedSkills = state.skills.filter((skill) => isApproved(skill.status))

  const scoredSkills = approvedSkills
    .map((skill) => {
      const hay = `${skill.id} ${skill.title} ${skill.summary} ${skill.body} ${(skill.technologies || []).join(" ")} ${(skill.use_cases || []).join(" ")}`.toLowerCase()
      const wordHits = words.reduce((acc, word) => acc + (hay.includes(word) ? 2 : 0), 0)
      const linked = (persona?.skill_ids || []).includes(skill.id) ? 1 : 0
      return { skill, score: wordHits + linked }
    })
    .filter((row) => row.score > 0)
    .sort((a, b) => b.score - a.score)

  const picked = (scoredSkills.length ? scoredSkills.map((row) => row.skill) : approvedSkills).slice(
    0,
    state.settings.max_items
  )
  const withheld = state.skills.filter((skill) => !isApproved(skill.status))
  const budget = state.settings.token_budget
  let used = 0
  const included: typeof picked = []
  for (const skill of picked) {
    const cost = Math.min(180, 48 + skill.summary.length)
    if (used + cost > budget) break
    used += cost
    included.push(skill)
  }

  const conventions = state.conventions.filter((row) => state.attached.includes(row.id) && isApproved(row.status))
  const graphLinks = state.codebases.find((row) => row.map.state === "ready")?.map.links || []
  const relatedFromGraph = file
    ? graphLinks
        .filter((link) => link.node === file || link.to === file)
        .map((link) => (link.node === file ? link.to : link.node))
    : graphLinks.slice(0, 3).map((link) => link.node)
  const hints = Array.from(new Set([...(file ? [file] : []), ...relatedFromGraph])).slice(0, 4)

  const idNumber = state.decisions.length + 100
  const decisionId = `dec-${String(idNumber).padStart(4, "0")}`
  const hasCriticalBlocked = withheld.some((skill) => skill.governance?.highest_severity === "critical")
  const rawTokens = 4600
  const savingsPct = Math.max(0, Math.round(((rawTokens - used) / rawTokens) * 100))

  return {
    ok: true,
    schema: "lore.agent/1",
    decision_id: decisionId,
    tool: "context",
    verdict: hasCriticalBlocked ? "ok_with_notes" : "ok",
    directive: "proceed_and_cite",
    summary: `Routed ${included.length} approved skill${included.length === 1 ? "" : "s"} for “${task}”.`,
    persona: persona?.id || "",
    persona_title: persona?.title || "",
    skills: included.map((skill) => skill.id),
    withheld: withheld.map((skill) => ({
      id: skill.id,
      title: skill.title,
      reason: skill.governance?.highest_severity === "critical" ? "SkillSpector critical finding" : "draft",
      severity: skill.governance?.highest_severity || "info",
    })),
    conventions: conventions.map((row) => row.id),
    files: hints,
    budget: { limit: budget, used },
    raw_tokens: rawTokens,
    savings_pct: savingsPct,
    data: {
      decision_id: decisionId,
      persona: persona?.id || "",
      skills: included.map((skill) => skill.id),
      conventions: conventions.map((row) => row.id),
    },
  }
}
