"use client"

import { createSeed, type DemoState } from "@/lib/demo/seed"

const KEY = "lore-solo-demo:v1"

export function loadDemoState(): DemoState {
  if (typeof window === "undefined") return createSeed()
  try {
    const raw = window.localStorage.getItem(KEY)
    if (!raw) {
      const seed = createSeed()
      window.localStorage.setItem(KEY, JSON.stringify(seed))
      return seed
    }
    return JSON.parse(raw) as DemoState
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
