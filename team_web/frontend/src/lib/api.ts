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

export interface SyncTeamStateResult {
  contract_path: string;
  projects_synced: Array<{
    id: number;
    name: string;
    approved_amendments: number;
  }>;
  schema_bytes: number;
}

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000/api/v1";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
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
};
