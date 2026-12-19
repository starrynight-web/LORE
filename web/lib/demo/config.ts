import { createSeed, type DemoState } from "@/lib/demo/seed"

export type SoloScenario = "saas" | "payments" | "design"
export type SoloFocus = "frontend" | "backend" | "security"
export type SoloBudget = 800 | 1200 | 2000

export type SoloDemoConfig = {
  scenario: SoloScenario
  focus: SoloFocus
  budget: SoloBudget
}

export const DEFAULT_SOLO_CONFIG: SoloDemoConfig = {
  scenario: "saas",
  focus: "frontend",
  budget: 800,
}

export const SOLO_SCENARIOS: Array<{ id: SoloScenario; title: string; text: string }> = [
  { id: "saas", title: "SaaS web app", text: "Signup validation, checkout UI, and the acme-saas-web map." },
  { id: "payments", title: "Payments gateway", text: "Charge and refund handlers, with secrets kept out of source." },
  { id: "design", title: "Design system", text: "Tokens, focus rings, and component accessibility rules." },
]

export const SOLO_FOCUSES: Array<{ id: SoloFocus; title: string; text: string }> = [
  { id: "frontend", title: "Frontend engineer", text: "Route UI tasks through accessibility and token skills." },
  { id: "backend", title: "Backend engineer", text: "Prefer API validation, storage, and secret hygiene." },
  { id: "security", title: "Security engineer", text: "Fail closed and withhold risky draft skills." },
]

export const SOLO_BUDGETS: Array<{ id: SoloBudget; title: string; text: string }> = [
  { id: 800, title: "800 tokens", text: "Tight pack. Fewer skills fit in the envelope." },
  { id: 1200, title: "1,200 tokens", text: "Room for a second related skill." },
  { id: 2000, title: "2,000 tokens", text: "Wider pack for multi-skill tasks." },
]

export function soloPlaygroundPresets(config: SoloDemoConfig = DEFAULT_SOLO_CONFIG) {
  if (config.scenario === "payments") {
    return [
      { tag: "API", task: "Add idempotent validation to the charge route", file: "api/charges.ts" },
      { tag: "Security", task: "Remove inline payment secrets from the gateway config", file: "lib/secrets.ts" },
      { tag: "Refunds", task: "Keep refund handlers inside the payments boundary", file: "api/refunds.ts" },
      { tag: "SkillSpector", task: "Run with the unapproved shell exec skill", file: "scripts/deploy.sh" },
    ]
  }
  if (config.scenario === "design") {
    return [
      { tag: "UI", task: "Fix the checkout button focus ring and Antigravity glass tokens", file: "components/button.tsx" },
      { tag: "A11y", task: "Restore visible keyboard focus on the modal close control", file: "components/dialog.tsx" },
      { tag: "Tokens", task: "Replace raw hex colors with design-system CSS variables", file: "styles/tokens.css" },
      { tag: "SkillSpector", task: "Run with the unapproved shell exec skill", file: "scripts/deploy.sh" },
    ]
  }
  return [
    { tag: "API", task: "Add input validation to the signup route", file: "app/signup/page.tsx" },
    { tag: "Security", task: "Audit Firebase security rules and remove inline secrets", file: "lib/validators.ts" },
    { tag: "UI", task: "Fix the checkout button focus ring and Antigravity glass tokens", file: "app/checkout/page.tsx" },
    { tag: "SkillSpector", task: "Run with the unapproved shell exec skill", file: "scripts/deploy.sh" },
  ]
}

export function applySoloDemoConfig(config: SoloDemoConfig, completed = true): DemoState {
  const state = createSeed()
  state.demoConfig = config
  state.settings.token_budget = config.budget
  state.onboarding = completed ? { completed: true, step: "done" } : { completed: false, step: "welcome" }

  if (config.scenario === "payments") {
    state.codebases = [
      {
        id: "payments-gateway",
        name: "payments-gateway",
        path: "/demo/workspaces/payments-gateway",
        map: {
          state: "ready",
          time: "2026-12-18T08:00:00Z",
          links: [
            { node: "api/charges.ts", to: "lib/validators.ts", relation: "imports", confidence: "EXTRACTED" },
            { node: "lib/validators.ts", to: "zod", relation: "depends", confidence: "EXTRACTED" },
            { node: "api/refunds.ts", to: "lib/secrets.ts", relation: "imports", confidence: "INFERRED" },
          ],
        },
      },
      {
        id: "acme-saas-web",
        name: "acme-saas-web",
        path: "/demo/workspaces/acme-saas-web",
        map: { state: "idle", links: [] },
      },
    ]
  } else if (config.scenario === "design") {
    state.codebases = [
      {
        id: "lore-design-system",
        name: "lore-design-system",
        path: "/demo/workspaces/lore-design-system",
        map: {
          state: "ready",
          time: "2026-12-18T08:00:00Z",
          links: [
            { node: "components/button.tsx", to: "styles/tokens.css", relation: "imports", confidence: "EXTRACTED" },
            { node: "components/dialog.tsx", to: "components/button.tsx", relation: "imports", confidence: "EXTRACTED" },
            { node: "styles/tokens.css", to: "antigravity", relation: "depends", confidence: "INFERRED" },
          ],
        },
      },
      {
        id: "acme-saas-web",
        name: "acme-saas-web",
        path: "/demo/workspaces/acme-saas-web",
        map: { state: "idle", links: [] },
      },
    ]
  }

  const focusId =
    config.focus === "backend" ? "backend-engineer" : config.focus === "security" ? "security-engineer" : "frontend-engineer"
  state.personas = [...state.personas].sort((a, b) => Number(b.id === focusId) - Number(a.id === focusId))
  return state
}
