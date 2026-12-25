import type {
  DemoCodebase,
  DemoConvention,
  DemoSkill,
} from "@/lib/demo/context-engine";
import type { DemoDecision } from "@/lib/demo/store";

export interface TeamProject {
  id: number;
  name: string;
  master_plan: string;
  api_schema: string;
}

export interface TeamMember {
  id: number;
  email: string;
  role: string;
  allowed_paths: string[];
}

export type TaskStatus = "pending" | "in_progress" | "completed";

export interface TaskAssignment {
  id: number;
  project: number;
  project_name: string;
  member: number;
  member_email: string;
  member_role: string;
  allowed_paths: string[];
  title: string;
  description: string;
  status: TaskStatus;
}

export interface CreateTaskPayload {
  project: number;
  member: number;
  title: string;
  description?: string;
  status?: TaskStatus;
}

export type AmendmentStatus = "pending" | "approved" | "rejected";

export interface PlanAmendment {
  id: number;
  project: number;
  project_name: string;
  requested_by: number;
  requested_by_email: string;
  requested_by_role: string;
  requested_by_allowed_paths: string[];
  description: string;
  status: AmendmentStatus;
  created_at: string;
  contract_path?: string;
}

export type TeamOnboardingStep =
  | "welcome"
  | "project"
  | "members"
  | "task"
  | "connect"
  | "done";

export interface TeamOnboardingState {
  completed: boolean;
  step: TeamOnboardingStep | string;
}

export interface TeamHealthResponse {
  status: string;
  service: string;
}

export interface SyncTeamStateResult {
  contract_path: string;
  projects_synced: Array<{
    id: number;
    name: string;
    approved_amendments: number;
  }>;
  schema_bytes: number;
}

const DEFAULT_API_URL = "http://localhost:8000/api/v1";
const envApiUrl = process.env.NEXT_PUBLIC_API_URL?.trim();
if (!envApiUrl) {
  console.warn(
    `[LORE] NEXT_PUBLIC_API_URL is unset; defaulting to ${DEFAULT_API_URL}. ` +
      "This MUST match the port used by `lore-solo team serve`."
  );
}
const API_BASE = (envApiUrl || DEFAULT_API_URL).replace(/\/+$/, "");

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  if (process.env.NEXT_PUBLIC_DEMO_MODE === "true") {
    const { demoTeamApi } = await import("@/lib/demo/router")
    return demoTeamApi<T>(path, init)
  }
  const token = process.env.NEXT_PUBLIC_TEAM_TOKEN?.trim();
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { "X-LORE-TOKEN": token } : {}),
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`API ${res.status}: ${body || res.statusText}`);
  }
  return (await res.json()) as T;
}

export const teamApi = {
  listProjects: (): Promise<TeamProject[]> =>
    requestJson<TeamProject[]>("/projects/"),

  createProject: (payload: Omit<TeamProject, "id">): Promise<TeamProject> =>
    requestJson<TeamProject>("/projects/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listMembers: (): Promise<TeamMember[]> =>
    requestJson<TeamMember[]>("/members/"),

  createMember: (payload: Omit<TeamMember, "id">): Promise<TeamMember> =>
    requestJson<TeamMember>("/members/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateMemberPaths: (
    id: number,
    allowed_paths: string[]
  ): Promise<TeamMember> =>
    requestJson<TeamMember>(`/members/${id}/`, {
      method: "PATCH",
      body: JSON.stringify({ allowed_paths }),
    }),

  listTasks: (status?: TaskStatus): Promise<TaskAssignment[]> => {
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    return requestJson<TaskAssignment[]>(`/tasks/${query}`);
  },

  createTask: (payload: CreateTaskPayload): Promise<TaskAssignment> =>
    requestJson<TaskAssignment>("/tasks/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateTaskStatus: (id: number, status: TaskStatus): Promise<TaskAssignment> =>
    requestJson<TaskAssignment>(`/tasks/${id}/`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),

  listAmendments: (status?: AmendmentStatus): Promise<PlanAmendment[]> => {
    const query = status ? `?status=${encodeURIComponent(status)}` : "";
    return requestJson<PlanAmendment[]>(`/amendments/${query}`);
  },

  approveAmendment: (id: number): Promise<PlanAmendment> =>
    requestJson<PlanAmendment>(`/amendments/${id}/approve/`, {
      method: "POST",
      body: JSON.stringify({}),
    }),

  rejectAmendment: (id: number): Promise<PlanAmendment> =>
    requestJson<PlanAmendment>(`/amendments/${id}/reject/`, {
      method: "POST",
      body: JSON.stringify({}),
    }),

  syncTeamState: (projectId?: number): Promise<SyncTeamStateResult> =>
    requestJson<SyncTeamStateResult>("/sync-team-state/", {
      method: "POST",
      body: JSON.stringify(projectId !== undefined ? { project_id: projectId } : {}),
    }),

  getOnboarding: (): Promise<TeamOnboardingState> =>
    requestJson<TeamOnboardingState>("/onboarding/"),

  saveOnboarding: (payload: {
    step: string;
    completed?: boolean;
  }): Promise<TeamOnboardingState> =>
    requestJson<TeamOnboardingState>("/onboarding/", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getHealth: (): Promise<TeamHealthResponse> =>
    requestJson<TeamHealthResponse>("/health/"),

  listDecisions: (): Promise<{ decisions: DemoDecision[] }> =>
    requestJson<{ decisions: DemoDecision[] }>("/decisions"),

  logReceipt: (envelope: Record<string, unknown>): Promise<{ ok: boolean; id: string }> =>
    requestJson<{ ok: boolean; id: string }>("/receipt", {
      method: "POST",
      body: JSON.stringify({ envelope }),
    }),

  listSkills: (): Promise<{ skills: DemoSkill[]; memberSkillIds: Record<string, string[]> }> =>
    requestJson<{ skills: DemoSkill[]; memberSkillIds: Record<string, string[]> }>("/skills"),

  approveItem: (id: string, acceptRisk = false): Promise<{ id: string; status: string }> =>
    requestJson<{ id: string; status: string }>(`/items/${encodeURIComponent(id)}/approve/`, {
      method: "POST",
      body: JSON.stringify({ accept_risk: acceptRisk }),
    }),

  listConventions: (): Promise<{ conventions: DemoConvention[]; attached: string[] }> =>
    requestJson<{ conventions: DemoConvention[]; attached: string[] }>("/conventions"),

  mutateConvention: (payload: Record<string, unknown>): Promise<Record<string, unknown>> =>
    requestJson<Record<string, unknown>>("/conventions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listCodebases: (): Promise<{ codebases: DemoCodebase[] }> =>
    requestJson<{ codebases: DemoCodebase[] }>("/codebases"),
};
