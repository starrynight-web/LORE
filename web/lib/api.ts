export class ApiError extends Error {
  status: number
  body: Record<string, unknown>

  constructor(message: string, status: number, body: Record<string, unknown> = {}) {
    super(message)
    this.name = "ApiError"
    this.status = status
    this.body = body
  }
}

type CacheEntry = { expiresAt: number; data: unknown }

const GET_CACHE_TTL_MS = 15_000
const getCache = new Map<string, CacheEntry>()

export function clearApiCache(prefix?: string) {
  if (!prefix) {
    getCache.clear()
    return
  }
  for (const key of getCache.keys()) {
    if (key.startsWith(prefix)) getCache.delete(key)
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  if (process.env.NEXT_PUBLIC_DEMO_MODE === "true") {
    const { demoApi } = await import("@/lib/demo/router")
    try {
      return await demoApi<T>(path, init)
    } catch (exc) {
      const row = exc as Error & { demoStatus?: number; demoBody?: Record<string, unknown> }
      if (typeof row.demoStatus === "number") {
        throw new ApiError(row.message, row.demoStatus, row.demoBody || {})
      }
      throw exc
    }
  }

  const method = (init?.method ?? "GET").toUpperCase()
  const useCache = method === "GET" && init?.cache !== "no-store"

  if (useCache) {
    const hit = getCache.get(path)
    if (hit && hit.expiresAt > Date.now()) {
      return hit.data as T
    }
  } else if (method !== "GET") {
    getCache.clear()
  }

  const response = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  const text = await response.text();
  let data: T & { error?: string };
  try {
    data = text ? (JSON.parse(text) as T & { error?: string }) : ({} as T & { error?: string });
  } catch {
    throw new ApiError("The setup site could not complete that.", response.status);
  }
  if (!response.ok) {
    throw new ApiError(data.error || "The setup site could not complete that.", response.status, data as Record<string, unknown>);
  }
  if (useCache) {
    getCache.set(path, { expiresAt: Date.now() + GET_CACHE_TTL_MS, data })
  }
  return data;
}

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

export type GovernanceFinding = {
  id: string
  category?: string
  severity: string
  title: string
  evidence?: string[]
  description?: string
}

export type Persona = {
  id: string;
  title: string;
  summary: string;
  status: string;
  body: string;
  skill_ids: string[];
  skills?: Skill[];
  governance?: GovernanceSummary;
};

export type Skill = {
  id: string;
  title: string;
  summary: string;
  status: string;
  body: string;
  persona?: string;
  tags?: string[];
  use_cases?: string[];
  technologies?: string[];
  governance?: GovernanceSummary;
};

export type Onboarding = { completed: boolean; step: string }

export type Rank = { id: string; name: string; count: number }

export type TokenPoint = {
  id: string
  time: string
  tokens_used: number
  token_budget: number
  persona: string
  client: string
}

export type TokenStats = {
  total: number
  avg: number
  max: number
  budget: number
  tracked_calls: number
  series: TokenPoint[]
}

export type Usage = {
  calls: number
  agents: Rank[]
  personas: Rank[]
  skills: Rank[]
  recent: {
    id: string
    time: string
    client: string
    persona: string
    verdict: string
    summary: string
    tokens_used?: number | null
    token_budget?: number | null
  }[]
  tokens?: TokenStats
  tokens_by_persona?: Record<string, number>
}

export type WaitingSkill = { id: string; title: string; summary: string; source: string }

export type RegistrySkill = { name: string; skill_id: string; source: string; installs: number }

export type Codebase = {
  id: string
  name: string
  path: string
  map: { state: string; time?: string; error?: string; links?: { node: string; to: string; relation: string; confidence: string }[] }
}
