"use client";

import { useEffect, useId, useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  Copy,
  Moon,
  Sun,
} from "lucide-react";
import {
  TeamMember,
  TeamProject,
  teamApi,
  type TeamOnboardingState,
} from "@/lib/api";

const ORDER = ["welcome", "project", "members", "task", "connect"] as const;
type Step = (typeof ORDER)[number];

const PREVIEW = [
  { n: "1", title: "Project & Contract", text: "Create the shared OpenAPI contract." },
  { n: "2", title: "Members & Boundaries", text: "Assign roles and allowed_paths." },
  { n: "3", title: "Task & Connect", text: "Assign work and wire the IDE." },
];

const ROLE_PATHS: Record<string, string[]> = {
  frontend: ["frontend/**", "team_web/frontend/**"],
  backend: ["backend/**", "team_mcp/**"],
  fullstack: ["frontend/**", "backend/**", "docs/**"],
};

const STARTER_SCHEMA =
  "openapi: '3.1.0'\ninfo:\n  title: Team API\n  version: '1.0.0'\npaths:\n  /api/v1/health/:\n    get:\n      summary: Control plane heartbeat\n";

function startStep(initial: string): Step {
  if (
    initial === "project" ||
    initial === "members" ||
    initial === "task" ||
    initial === "connect" ||
    initial === "welcome"
  ) {
    return initial;
  }
  return "welcome";
}

export function TeamWalkthrough({
  initial,
  onDone,
}: {
  initial: TeamOnboardingState;
  onDone: () => void;
}) {
  const titleId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const [step, setStep] = useState<Step>(startStep(String(initial.step)));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dark, setDark] = useState(false);
  const [projects, setProjects] = useState<TeamProject[]>([]);
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<number | "new">("new");
  const [projectName, setProjectName] = useState("LORE Team Project");
  const [masterPlan, setMasterPlan] = useState(
    "Ship scoped tasks with path boundaries and a shared API contract."
  );
  const [apiSchema, setApiSchema] = useState(STARTER_SCHEMA);
  const [memberEmail, setMemberEmail] = useState("frontend@lore.dev");
  const [memberRole, setMemberRole] = useState("frontend");
  const [taskTitle, setTaskTitle] = useState("First scoped task");
  const [taskMemberId, setTaskMemberId] = useState<number | "">("");
  const [health, setHealth] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);

  const index = Math.max(0, ORDER.indexOf(step));
  const previous = index > 0 ? ORDER[index - 1] : null;
  const selectedMember = members.find((row) => row.id === taskMemberId) || members[0];
  const brainOrigin =
    typeof window !== "undefined"
      ? (process.env.NEXT_PUBLIC_API_URL?.replace(/\/api\/v1\/?$/, "") ||
          `http://${window.location.hostname}:8000`)
      : "http://localhost:8000";
  const joinCommand = `lore-solo team join ${brainOrigin}`;
  const mcpSnippet = JSON.stringify(
    {
      mcpServers: {
        "lore-team": {
          command: "python",
          args: ["-m", "team_mcp.server"],
          cwd: "<PROJECT_ROOT>",
          env: { PYTHONPATH: "<PROJECT_ROOT>" },
        },
      },
    },
    null,
    2
  );

  useEffect(() => {
    const id = window.setTimeout(() => {
      setDark(document.documentElement.classList.contains("dark"));
    }, 0);
    return () => window.clearTimeout(id);
  }, []);

  useEffect(() => {
    const node = panelRef.current;
    const focusable = node?.querySelector<HTMLElement>("button, input, textarea, select, [href]");
    focusable?.focus();
  }, [step]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Tab" || !panelRef.current) return;
      const items = [
        ...panelRef.current.querySelectorAll<HTMLElement>(
          "button, input, textarea, select, a[href], [tabindex='0']"
        ),
      ].filter((item) => !item.hasAttribute("disabled"));
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", onKey, true);
    return () => document.removeEventListener("keydown", onKey, true);
  }, []);

  useEffect(() => {
    if (step === "project" || step === "task") {
      teamApi.listProjects().then((rows) => {
        setProjects(rows);
        if (rows.length > 0) setSelectedProjectId(rows[0].id);
      }).catch((exc: Error) => setError(exc.message));
    }
    if (step === "members" || step === "task") {
      teamApi.listMembers().then((rows) => {
        setMembers(rows);
        if (rows.length > 0) setTaskMemberId(rows[0].id);
      }).catch((exc: Error) => setError(exc.message));
    }
  }, [step]);

  function setTheme(nextDark: boolean) {
    setDark(nextDark);
    document.documentElement.classList.toggle("dark", nextDark);
    localStorage.setItem("lore_theme", nextDark ? "dark" : "light");
  }

  async function persist(next: Step | "done", completed = false) {
    await teamApi.saveOnboarding({
      step: completed ? "done" : next,
      completed,
    });
    if (completed) onDone();
    else if (next !== "done") setStep(next);
  }

  async function go(next: Step) {
    setError("");
    setBusy(true);
    try {
      await persist(next);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "That step could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function saveProject() {
    setError("");
    setBusy(true);
    try {
      let projectId: number;
      if (selectedProjectId === "new" || projects.length === 0) {
        if (!projectName.trim()) throw new Error("A project needs a name.");
        const created = await teamApi.createProject({
          name: projectName.trim(),
          master_plan: masterPlan.trim(),
          api_schema: apiSchema.trim() || STARTER_SCHEMA,
        });
        projectId = created.id;
      } else {
        projectId = selectedProjectId;
      }
      await teamApi.syncTeamState(projectId);
      await persist("members");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "The project could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function saveMember() {
    setError("");
    setBusy(true);
    try {
      const email = memberEmail.trim();
      if (email) {
        const existing = members.find((row) => row.email.toLowerCase() === email.toLowerCase());
        if (!existing) {
          await teamApi.createMember({
            email,
            role: memberRole,
            allowed_paths: ROLE_PATHS[memberRole] || ["docs/**"],
          });
        }
      } else if (members.length === 0) {
        throw new Error("Add at least one team member, or skip this step.");
      }
      await persist("task");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "The member could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function saveTask() {
    setError("");
    setBusy(true);
    try {
      const projectId =
        typeof selectedProjectId === "number" ? selectedProjectId : projects[0]?.id;
      const memberId = typeof taskMemberId === "number" ? taskMemberId : members[0]?.id;
      if (!projectId || !memberId) {
        throw new Error("Create a project and member before assigning a task.");
      }
      if (!taskTitle.trim()) throw new Error("A task needs a title.");
      await teamApi.createTask({
        project: projectId,
        member: memberId,
        title: taskTitle.trim(),
        description: "Assigned during the Team setup walkthrough.",
        status: "pending",
      });
      await persist("connect");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "The task could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function verifyHealth() {
    setError("");
    setBusy(true);
    try {
      const row = await teamApi.getHealth();
      setHealth(`${row.service} · ${row.status}`);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Control Plane health check failed.");
    } finally {
      setBusy(false);
    }
  }

  function copyValue(key: string, text: string) {
    navigator.clipboard.writeText(text).then(
      () => {
        setCopied(key);
        window.setTimeout(() => setCopied(null), 1600);
      },
      () => setError("Could not copy to clipboard.")
    );
  }

  const stepContent = (
    <>
      {error ? (
        <p
          className="rounded-xl px-3 py-2 text-[13px]"
          style={{ backgroundColor: "var(--ag-status-error-bg)", color: "var(--ag-status-error-fg)" }}
        >
          {error}
        </p>
      ) : null}

      {step === "project" ? (
        <div className="flex flex-col gap-4">
          <div>
            <h2 id={titleId} className="text-xl font-semibold tracking-[-0.02em]">
              Create the team project
            </h2>
            <p className="mt-1 text-[13px] leading-5 text-[var(--ag-text-muted)]">
              The Control Plane stores the master plan and OpenAPI contract that members inherit.
            </p>
          </div>
          {projects.length > 0 ? (
            <label className="flex flex-col gap-1.5 text-[13px]">
              <span className="font-medium">Use an existing project</span>
              <select
                className="h-10 rounded-xl border px-3"
                style={{ borderColor: "var(--ag-border-control)", background: "var(--ag-bg-surface)" }}
                value={selectedProjectId === "new" ? "new" : String(selectedProjectId)}
                onChange={(event) =>
                  setSelectedProjectId(event.target.value === "new" ? "new" : Number(event.target.value))
                }
              >
                {projects.map((project) => (
                  <option key={project.id} value={project.id}>
                    {project.name}
                  </option>
                ))}
                <option value="new">Create a new project</option>
              </select>
            </label>
          ) : null}
          {selectedProjectId === "new" || projects.length === 0 ? (
            <>
              <label className="flex flex-col gap-1.5 text-[13px]">
                <span className="font-medium">Project name</span>
                <input
                  className="h-10 rounded-xl border px-3"
                  style={{ borderColor: "var(--ag-border-control)", background: "var(--ag-bg-surface)" }}
                  value={projectName}
                  onChange={(event) => setProjectName(event.target.value)}
                />
              </label>
              <label className="flex flex-col gap-1.5 text-[13px]">
                <span className="font-medium">Master plan</span>
                <textarea
                  rows={3}
                  className="rounded-xl border px-3 py-2"
                  style={{ borderColor: "var(--ag-border-control)", background: "var(--ag-bg-surface)" }}
                  value={masterPlan}
                  onChange={(event) => setMasterPlan(event.target.value)}
                />
              </label>
              <label className="flex flex-col gap-1.5 text-[13px]">
                <span className="font-medium">OpenAPI contract</span>
                <textarea
                  rows={7}
                  className="rounded-xl border px-3 py-2 font-mono text-[12px]"
                  style={{ borderColor: "var(--ag-border-control)", background: "var(--ag-bg-code)" }}
                  value={apiSchema}
                  onChange={(event) => setApiSchema(event.target.value)}
                />
              </label>
            </>
          ) : null}
        </div>
      ) : null}

      {step === "members" ? (
        <div className="flex flex-col gap-4">
          <div>
            <h2 id={titleId} className="text-xl font-semibold tracking-[-0.02em]">
              Register members and path boundaries
            </h2>
            <p className="mt-1 text-[13px] leading-5 text-[var(--ag-text-muted)]">
              Role presets fill <code className="font-mono text-[11px]">allowed_paths</code>. Existing members stay in place.
            </p>
          </div>
          {members.length > 0 ? (
            <ul className="flex flex-col gap-2">
              {members.map((member) => (
                <li
                  key={member.id}
                  className="rounded-xl border px-3 py-2 text-[13px]"
                  style={{ borderColor: "var(--ag-border-default)", background: "var(--ag-bg-control-subtle)" }}
                >
                  <div className="font-medium">{member.email}</div>
                  <div className="text-[12px] text-[var(--ag-text-muted)]">
                    {member.role} · {member.allowed_paths.join(", ") || "no globs"}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-[13px] text-[var(--ag-text-muted)]">No members yet.</p>
          )}
          <label className="flex flex-col gap-1.5 text-[13px]">
            <span className="font-medium">Add a member</span>
            <input
              className="h-10 rounded-xl border px-3"
              style={{ borderColor: "var(--ag-border-control)", background: "var(--ag-bg-surface)" }}
              value={memberEmail}
              onChange={(event) => setMemberEmail(event.target.value)}
              placeholder="developer@company.dev"
            />
          </label>
          <div className="flex flex-wrap gap-2">
            {(["frontend", "backend", "fullstack"] as const).map((role) => (
              <button
                key={role}
                type="button"
                onClick={() => setMemberRole(role)}
                className="rounded-full px-3 py-1.5 text-[12px] font-medium"
                style={{
                  background: memberRole === role ? "var(--ag-bg-cta-primary)" : "var(--ag-bg-control)",
                  color: memberRole === role ? "var(--ag-text-on-cta)" : "var(--ag-text-primary)",
                }}
              >
                {role}
              </button>
            ))}
          </div>
          <p className="font-mono text-[12px] text-[var(--ag-text-code)]">
            {(ROLE_PATHS[memberRole] || []).join(", ")}
          </p>
        </div>
      ) : null}

      {step === "task" ? (
        <div className="flex flex-col gap-4">
          <div>
            <h2 id={titleId} className="text-xl font-semibold tracking-[-0.02em]">
              Assign the first task
            </h2>
            <p className="mt-1 text-[13px] leading-5 text-[var(--ag-text-muted)]">
              The member inherits the project contract and their path boundary.
            </p>
          </div>
          <label className="flex flex-col gap-1.5 text-[13px]">
            <span className="font-medium">Task title</span>
            <input
              className="h-10 rounded-xl border px-3"
              style={{ borderColor: "var(--ag-border-control)", background: "var(--ag-bg-surface)" }}
              value={taskTitle}
              onChange={(event) => setTaskTitle(event.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1.5 text-[13px]">
            <span className="font-medium">Member</span>
            <select
              className="h-10 rounded-xl border px-3"
              style={{ borderColor: "var(--ag-border-control)", background: "var(--ag-bg-surface)" }}
              value={taskMemberId === "" ? "" : String(taskMemberId)}
              onChange={(event) => setTaskMemberId(Number(event.target.value))}
            >
              {members.map((member) => (
                <option key={member.id} value={member.id}>
                  {member.email} · {member.role}
                </option>
              ))}
            </select>
          </label>
          <div
            className="rounded-xl border px-3 py-2 text-[12px]"
            style={{ borderColor: "var(--ag-border-default)", background: "var(--ag-bg-control-subtle)" }}
          >
            Inherited boundary:{" "}
            <span className="font-mono text-[var(--ag-text-code)]">
              {selectedMember?.allowed_paths.join(", ") || "none yet"}
            </span>
          </div>
        </div>
      ) : null}

      {step === "connect" ? (
        <div className="flex flex-col gap-4">
          <div>
            <h2 id={titleId} className="text-xl font-semibold tracking-[-0.02em]">
              Connect the Control Plane and IDE
            </h2>
            <p className="mt-1 text-[13px] leading-5 text-[var(--ag-text-muted)]">
              Verify the Local Brain, then share the join command and MCP config with members.
            </p>
          </div>
          <div className="flex items-center justify-between gap-3 rounded-xl border px-3 py-3" style={{ borderColor: "var(--ag-border-default)" }}>
            <div>
              <div className="text-sm font-semibold">Control Plane health</div>
              <div className="text-[12px] text-[var(--ag-text-muted)]">
                {health || "Run a check against /api/v1/health/."}
              </div>
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={() => void verifyHealth()}
              className="rounded-full px-3 py-1.5 text-[12px] font-medium"
              style={{ background: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }}
            >
              {busy ? "Checking…" : "Verify"}
            </button>
          </div>
          <CopyRow
            label="Member join command"
            value={joinCommand}
            copied={copied === "join"}
            onCopy={() => copyValue("join", joinCommand)}
          />
          <CopyRow
            label="Editor MCP config"
            value={mcpSnippet}
            copied={copied === "mcp"}
            onCopy={() => copyValue("mcp", mcpSnippet)}
            multiline
          />
        </div>
      ) : null}
    </>
  );

  const stepFooter = (
    <div className="flex flex-wrap items-center justify-between gap-2 border-t px-6 py-4" style={{ borderColor: "var(--ag-border-subtle)" }}>
      <div>
        {previous ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => void go(previous)}
            className="rounded-full px-3 py-1.5 text-[13px] text-[var(--ag-text-secondary)]"
          >
            Back
          </button>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center justify-end gap-2">
        {step !== "connect" ? (
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void go(step === "project" ? "members" : step === "members" ? "task" : "connect")
            }
            className="rounded-full border px-3 py-1.5 text-[13px]"
            style={{ borderColor: "var(--ag-border-control)" }}
          >
            Skip for now
          </button>
        ) : (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setBusy(true);
              persist("done", true)
                .catch((exc: Error) => setError(exc.message))
                .finally(() => setBusy(false));
            }}
            className="rounded-full border px-3 py-1.5 text-[13px]"
            style={{ borderColor: "var(--ag-border-control)" }}
          >
            Skip for now
          </button>
        )}
        {step === "project" ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => void saveProject()}
            className="rounded-full px-4 py-1.5 text-[13px] font-medium"
            style={{ background: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }}
          >
            {busy ? "Saving…" : "Save and continue"}
          </button>
        ) : null}
        {step === "members" ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => void saveMember()}
            className="rounded-full px-4 py-1.5 text-[13px] font-medium"
            style={{ background: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }}
          >
            {busy ? "Saving…" : "Save and continue"}
          </button>
        ) : null}
        {step === "task" ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => void saveTask()}
            className="rounded-full px-4 py-1.5 text-[13px] font-medium"
            style={{ background: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }}
          >
            {busy ? "Saving…" : "Assign and continue"}
          </button>
        ) : null}
        {step === "connect" ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setBusy(true);
              persist("done", true)
                .catch((exc: Error) => setError(exc.message))
                .finally(() => setBusy(false));
            }}
            className="rounded-full px-4 py-1.5 text-[13px] font-medium"
            style={{ background: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }}
          >
            Finish & open control plane
          </button>
        ) : null}
      </div>
    </div>
  );

  return (
    <div
      ref={panelRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex flex-col overflow-hidden bg-[var(--ag-bg-shell)] text-[var(--ag-text-primary)]"
    >
      <div aria-hidden="true" className="lore-horizon-rise pointer-events-none absolute inset-x-0 bottom-0 h-[72vh] origin-bottom">
        <div
          className="absolute inset-0 dark:hidden"
          style={{
            background:
              "radial-gradient(ellipse 90% 68% at 52% 106%, rgba(124, 111, 214, 0.46) 0%, rgba(165, 155, 243, 0.24) 42%, transparent 74%), radial-gradient(ellipse 68% 52% at 14% 108%, rgba(143, 188, 143, 0.4) 0%, transparent 66%), radial-gradient(ellipse 62% 48% at 88% 106%, rgba(165, 155, 243, 0.34) 0%, transparent 66%)",
          }}
        />
        <div
          className="absolute inset-0 hidden dark:block"
          style={{
            background:
              "radial-gradient(ellipse 90% 68% at 52% 106%, rgba(124, 108, 210, 0.48) 0%, rgba(95, 82, 196, 0.22) 42%, transparent 74%), radial-gradient(ellipse 68% 52% at 14% 108%, rgba(95, 143, 106, 0.34) 0%, transparent 66%), radial-gradient(ellipse 62% 48% at 88% 106%, rgba(180, 170, 247, 0.26) 0%, transparent 66%)",
          }}
        />
        <div className="lore-welcome-dots absolute inset-0" />
      </div>

      <header className="relative z-20 flex shrink-0 items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
        <div className="flex items-center gap-2">
          <span className="grid size-6 place-items-center rounded-md text-[11px] font-bold text-white" style={{ backgroundColor: "#5f52c4" }}>
            L
          </span>
          <span className="text-[13px] font-semibold tracking-tight">LORE Team</span>
        </div>
        {step !== "welcome" ? (
          <div className="hidden flex-wrap items-center justify-center gap-1.5 sm:flex">
            {ORDER.map((item, idx) => {
              const active = item === step;
              const done = idx < index;
              const label =
                item === "welcome"
                  ? "Welcome"
                  : item === "project"
                    ? "1. Project"
                    : item === "members"
                      ? "2. Members"
                      : item === "task"
                        ? "3. Task"
                        : "4. Connect";
              return (
                <span
                  key={item}
                  className={
                    active
                      ? "rounded-full bg-[var(--ag-bg-cta-primary)] px-3 py-1 text-[11px] font-semibold text-[var(--ag-text-on-cta)]"
                      : done
                        ? "rounded-full bg-[var(--ag-status-success-bg)] px-3 py-1 text-[11px] font-semibold text-[var(--ag-status-success-fg)]"
                        : "rounded-full bg-[var(--ag-bg-surface)] px-3 py-1 text-[11px] font-medium text-[var(--ag-text-muted)]"
                  }
                >
                  {label}
                </span>
              );
            })}
          </div>
        ) : null}
        <button
          type="button"
          onClick={() => setTheme(!dark)}
          title={dark ? "Switch to light theme" : "Switch to dark theme"}
          aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
          className="grid size-9 shrink-0 place-items-center rounded-full border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]"
        >
          {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
        </button>
      </header>

      <div className="relative z-10 flex min-h-0 flex-1 flex-col items-center overflow-y-auto px-4 pb-6 sm:px-6">
        {step === "welcome" ? (
          <div className="my-auto flex w-full max-w-xl flex-col items-center py-6 text-center">
            <div className="lore-rise-in mb-5 grid size-14 place-items-center rounded-2xl border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]">
              <span className="grid size-9 place-items-center rounded-lg text-sm font-bold text-white" style={{ backgroundColor: "#5f52c4" }}>
                L
              </span>
            </div>
            <h1 id={titleId} className="lore-rise-in text-[30px] leading-[1.15] font-semibold tracking-[-0.03em] sm:text-[34px]">
              Welcome to LORE Team
            </h1>
            <p className="lore-rise-in mt-2.5 max-w-md text-[14px] leading-6 text-[var(--ag-text-secondary)]">
              Set up the Control Plane: project contract, member boundaries, first task, and IDE connect.
            </p>
            {error ? (
              <p className="mt-3 text-[13px]" style={{ color: "var(--ag-status-error-fg)" }}>
                {error}
              </p>
            ) : null}
            <div className="lore-rise-in mt-7 flex w-full max-w-[380px] flex-col gap-2.5 rounded-[20px] border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4">
              <button
                type="button"
                disabled={busy}
                onClick={() => void go("project")}
                className="flex h-10 w-full items-center justify-center gap-2 rounded-full bg-[var(--ag-bg-cta-primary)] px-4 text-[13.5px] font-medium text-[var(--ag-text-on-cta)]"
              >
                <span>Get started</span>
                <ArrowRight className="size-3.5" />
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  setBusy(true);
                  persist("done", true)
                    .catch((exc: Error) => setError(exc.message))
                    .finally(() => setBusy(false));
                }}
                className="flex h-10 w-full items-center justify-center rounded-full border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-4 text-[13px] font-medium"
              >
                Skip setup for now
              </button>
            </div>
            <ol className="lore-rise-in mt-6 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-[12px] text-[var(--ag-text-muted)]">
              {PREVIEW.map((item) => (
                <li key={item.n} className="inline-flex items-center gap-1.5">
                  <span className="grid size-4 place-items-center rounded-full bg-[var(--ag-bg-code)] text-[10px] font-semibold text-[var(--ag-text-code)]">
                    {item.n}
                  </span>
                  <span>{item.title}</span>
                </li>
              ))}
            </ol>
          </div>
        ) : (
          <div className="lore-rise-in my-auto flex max-h-full w-full max-w-2xl flex-col overflow-hidden rounded-[24px] border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] shadow-[var(--ag-shadow-card)]">
            <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-6 py-5">{stepContent}</div>
            {stepFooter}
          </div>
        )}
      </div>
    </div>
  );
}

function CopyRow({
  label,
  value,
  copied,
  onCopy,
  multiline = false,
}: {
  label: string;
  value: string;
  copied: boolean;
  onCopy: () => void;
  multiline?: boolean;
}) {
  return (
    <div className="rounded-xl border px-3 py-3" style={{ borderColor: "var(--ag-border-default)" }}>
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="text-[12px] font-semibold">{label}</span>
        <button type="button" onClick={onCopy} className="inline-flex items-center gap-1 text-[12px]">
          {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      {multiline ? (
        <pre className="overflow-x-auto rounded-lg bg-[var(--ag-bg-code)] p-2 font-mono text-[11px]">{value}</pre>
      ) : (
        <code className="block truncate font-mono text-[12px]">{value}</code>
      )}
    </div>
  );
}
