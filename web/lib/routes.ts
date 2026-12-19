export function personaHref(id: string) {
  return `/personas/${encodeURIComponent(id)}`
}

export function skillHref(id: string) {
  return `/skills/${id.split("/").map((part) => encodeURIComponent(part)).join("/")}`
}

export function codebaseHref(id: string) {
  return `/codebase/${encodeURIComponent(id)}`
}

export const CODEBASES_CHANGED = "lore-codebases-changed"

export function notifyCodebasesChanged() {
  if (typeof window === "undefined") return
  window.dispatchEvent(new Event(CODEBASES_CHANGED))
}
