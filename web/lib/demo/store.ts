"use client"

import { createSeed, type DemoState } from "@/lib/demo/seed"

const KEY = "lore-solo-demo:v4"

export function loadDemoState(): DemoState {
  if (typeof window === "undefined") return createSeed()
  try {
    const raw = window.localStorage.getItem(KEY)
    if (!raw) {
      const seed = createSeed()
      window.localStorage.setItem(KEY, JSON.stringify(seed))
      return seed
    }
    const parsed = JSON.parse(raw) as DemoState
    if (!parsed.demoConfig) {
      parsed.demoConfig = { scenario: "saas", focus: "frontend", budget: 800 }
    }
    if (!parsed.onboarding || typeof parsed.onboarding !== "object") {
      parsed.onboarding = { completed: false, step: "welcome" }
    }
    return parsed
  } catch {
    return createSeed()
  }
}

export function saveDemoState(state: DemoState) {
  if (typeof window === "undefined") return
  window.localStorage.setItem(KEY, JSON.stringify(state))
}

export function updateDemoState(mutate: (state: DemoState) => void): DemoState {
  const state = loadDemoState()
  mutate(state)
  saveDemoState(state)
  return state
}

export function resetDemoStore() {
  if (typeof window === "undefined") return
  window.localStorage.removeItem(KEY)
  saveDemoState(createSeed())
}
