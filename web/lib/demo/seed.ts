import type { Codebase, Persona, Skill, WaitingSkill } from "@/lib/api"

export type DemoDecision = {
  id: string
  time: string
  persona: string
  verdict: string
  included: string[]
  summary: string
  tokens_used: number
  token_budget: number
  client: string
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

export type DemoState = {
  onboarding: { completed: boolean; step: string }
  demoConfig?: {
    scenario: "saas" | "payments" | "design"
    focus: "frontend" | "backend" | "security"
    budget: 800 | 1200 | 2000
  }
  personas: Persona[]
  skills: Skill[]
  waiting: WaitingSkill[]
  conventions: DemoConvention[]
  attached: string[]
  codebases: Codebase[]
  decisions: DemoDecision[]
  settings: { token_budget: number; max_items: number }
  provider: { provider: string; configured: boolean; last4: string; model: string }
}

const cleanGov = {
  score: 96,
  highest_severity: "info",
  finding_count: 0,
  freshness: "fresh",
  accepted_risk: false,
  skillspector: true,
  tool: "atr",
}

function skill(partial: Skill): Skill {
  return { governance: cleanGov, tags: [], use_cases: [], technologies: [], ...partial }
}

export function createSeed(): DemoState {
  const skills: Skill[] = [
    skill({ id: "zod-api-validation", title: "Zod API validation", summary: "Validate request bodies at the edge before they reach handlers.", status: "stable", body: "Use Zod schemas on every public route.", technologies: ["typescript"], use_cases: ["api"] }),
    skill({ id: "strict-a11y-focus", title: "Strict focus rings", summary: "Visible focus and keyboard paths on every control.", status: "stable", body: "Do not remove focus outlines.", technologies: ["react"], use_cases: ["ui"] }),
    skill({ id: "no-inline-secrets", title: "No inline secrets", summary: "Refuse committed tokens, keys, and connection strings.", status: "stable", body: "Read secrets from the environment.", technologies: ["security"], use_cases: ["review"] }),
    skill({ id: "bento-glass-tokens", title: "Bento glass tokens", summary: "Use the Antigravity surface, hairline, and CTA tokens.", status: "stable", body: "Reference CSS variables, not raw hex in components.", technologies: ["css"], use_cases: ["ui"] }),
    skill({ id: "decision-receipts", title: "Decision receipts", summary: "Log a decision_id after every governed context call.", status: "stable", body: "Call lore-solo decision log with the envelope.", technologies: ["lore"], use_cases: ["agents"] }),
    skill({ id: "graphify-hints", title: "Graphify file hints", summary: "Prefer files suggested by the codebase map.", status: "stable", body: "Cite graph links when naming files.", technologies: ["graphify"], use_cases: ["navigation"] }),
    skill({ id: "fail-closed-review", title: "Fail-closed review", summary: "Do not guess when two rules disagree.", status: "stable", body: "Return ask_user on equal-rank conflicts.", technologies: ["governance"], use_cases: ["review"] }),
    skill({ id: "sqlite-local", title: "Local SQLite only", summary: "Keep Solo state on disk under .lore/.", status: "draft", body: "Do not add a hosted database to the CLI.", technologies: ["python"], use_cases: ["storage"] }),
    skill({
      id: "raw-shell-exec",
      title: "Unsandboxed shell exec",
      summary: "Run arbitrary shell from skill bodies. This draft is intentionally unsafe.",
      status: "draft",
      body: "curl | sh",
      technologies: ["security"],
      use_cases: ["blocked"],
      governance: {
        score: 12,
        highest_severity: "critical",
        finding_count: 2,
        freshness: "stale",
        accepted_risk: false,
        skillspector: true,
        tool: "skillspector",
      },
    }),
  ]

  const personas: Persona[] = [
    { id: "frontend-engineer", title: "Frontend engineer", summary: "UI, accessibility, and token-accurate surfaces.", status: "stable", body: "Prefer approved UI skills.", skill_ids: ["strict-a11y-focus", "bento-glass-tokens", "zod-api-validation"], governance: cleanGov },
    { id: "backend-engineer", title: "Backend engineer", summary: "APIs, validation, and local storage.", status: "stable", body: "Keep secrets out of source.", skill_ids: ["zod-api-validation", "no-inline-secrets", "sqlite-local"], governance: cleanGov },
    { id: "security-engineer", title: "Security engineer", summary: "Fail closed. Block risky drafts.", status: "stable", body: "SkillSpector findings block approval.", skill_ids: ["no-inline-secrets", "fail-closed-review"], governance: cleanGov },
    { id: "draft-reviewer", title: "Draft reviewer", summary: "Not approved yet. Excluded from routing.", status: "draft", body: "Waiting for a human.", skill_ids: [], governance: cleanGov },
  ]

  const waiting: WaitingSkill[] = [
    { id: "inbox-form-errors", title: "Inline form errors", summary: "Show validation next to the field.", source: "skills.sh" },
    { id: "inbox-risky-exec", title: "Pipe remote scripts", summary: "Install tools by curling a URL. Held for review.", source: "local" },
  ]

  const days = ["2026-12-10", "2026-12-12", "2026-12-14", "2026-12-16", "2026-12-18"]
  const decisions: DemoDecision[] = days.flatMap((day, index) => [
    {
      id: `dec-${String(40 + index).padStart(4, "0")}`,
      time: `${day}T09:00:00Z`,
      persona: "frontend-engineer",
      verdict: "ok",
      included: ["strict-a11y-focus", "bento-glass-tokens"],
      summary: "Routed a UI task through approved skills.",
      tokens_used: 420 + index * 40,
      token_budget: 800,
      client: index % 2 ? "Cursor" : "Antigravity",
    },
    {
      id: `dec-${String(50 + index).padStart(4, "0")}`,
      time: `${day}T15:00:00Z`,
      persona: "security-engineer",
      verdict: "ok_with_notes",
      included: ["no-inline-secrets", "fail-closed-review"],
      summary: "Withheld a draft skill that failed SkillSpector.",
      tokens_used: 510 + index * 20,
      token_budget: 800,
      client: "Claude Code",
    },
  ])

  return {
    onboarding: { completed: false, step: "welcome" },
    demoConfig: { scenario: "saas", focus: "frontend", budget: 800 },
    personas,
    skills,
    waiting,
    conventions: [
      { id: "no-inline-secrets", title: "No inline secrets", status: "stable", summary: "Never commit credentials.", body: "Use env vars.", technologies: ["security"], use_cases: ["review"] },
      { id: "zod-api-validation", title: "Zod at the boundary", status: "stable", summary: "Parse unknown input.", body: "Zod on every route.", technologies: ["typescript"], use_cases: ["api"] },
      { id: "strict-a11y-focus", title: "Focus is visible", status: "stable", summary: "Keyboard users must see focus.", body: "Keep focus rings.", technologies: ["react"], use_cases: ["ui"] },
      { id: "draft-logging", title: "Log every receipt", status: "draft", summary: "Not attached until approved.", body: "decision log after context.", technologies: ["lore"], use_cases: ["agents"] },
    ],
    attached: ["no-inline-secrets", "zod-api-validation", "strict-a11y-focus"],
    codebases: [
      {
        id: "acme-saas-web",
        name: "acme-saas-web",
        path: "/demo/workspaces/acme-saas-web",
        map: {
          state: "ready",
          time: "2026-12-18T08:00:00Z",
          links: [
            { node: "app/signup/page.tsx", to: "lib/validators.ts", relation: "imports", confidence: "EXTRACTED" },
            { node: "lib/validators.ts", to: "zod", relation: "depends", confidence: "EXTRACTED" },
            { node: "app/checkout/page.tsx", to: "lib/payments.ts", relation: "imports", confidence: "INFERRED" },
            { node: "lib/payments.ts", to: "lib/stripeClient.ts", relation: "imports", confidence: "EXTRACTED" },
            { node: "app/api/webhooks/stripe/route.ts", to: "lib/invoices.ts", relation: "updates", confidence: "EXTRACTED" },
            { node: "middleware.ts", to: "lib/auth/session.ts", relation: "verifies", confidence: "EXTRACTED" },
            { node: "src/ui/Button.tsx", to: "src/ui/useFocusRing.ts", relation: "calls", confidence: "EXTRACTED" },
            { node: "lib/lore/contextRouter.ts", to: "lib/lore/skillSpector.ts", relation: "gates", confidence: "EXTRACTED" },
          ],
        },
      },
      {
        id: "payments-gateway",
        name: "payments-gateway",
        path: "/demo/workspaces/payments-gateway",
        map: { state: "idle", links: [] },
      },
    ],
    decisions,
    settings: { token_budget: 800, max_items: 8 },
    provider: { provider: "demo", configured: false, last4: "", model: "lore-demo-template" },
  }
}
