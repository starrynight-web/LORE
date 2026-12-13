# LORE Team Git Workflow: 3 Layers of Defense

To prevent multi-agent and multi-developer merge conflicts, LORE Team enforces path boundaries across **three independent layers**.

## Overview

| Layer | Enforcement Point | Scope | Behavior on Violation |
| --- | --- | --- | --- |
| **1. MCP Enforcement** | `team_mcp/server.py` (`lore_check_boundary`) | AI coding agents (Cursor, Codex, etc.) | Returns `verdict: "denied"`, `directive: "stop"` before edits happen. |
| **2. Branch Isolation** | `lore-solo team join <url>` (`lore/team_cmd.py`) | Local Git workspace | Automatically creates and checks out `lore/task-<task_id>-<owner>`. |
| **3. Pre-Commit Hook** | `.git/hooks/pre-commit` (`scripts/lore_pre_commit_hook.py`) | `git commit` | Inspects `git diff --cached --name-only` and blocks commits touching files outside `allowed_paths`. |

---

## Layer 1: MCP Boundary Enforcement (AI Agent Guard)

Before an AI agent modifies a file, it calls `lore_check_boundary(file_path)`.
`team_mcp/enforcer.py` reads `.lore/team/member_config.yaml` and validates the normalized path against `allowed_paths` using anchored `PurePosixPath` + `fnmatch` glob matching.

- If allowed: returns `lore.result/1` with `verdict: "ok"` and `directive: "proceed"`.
- If outside boundaries: returns `verdict: "denied"` and `directive: "stop"`.
- To expand boundaries or modify shared contracts, the agent calls `lore_request_amendment(change_description)`, routing the request to the Control Plane (`/admin/amendments`).

## Layer 2: Automated Git Branch Isolation

When a team member runs:

```bash
lore-solo team join http://<admin-ip>:8000
```

The CLI writes `.lore/team/member_config.yaml` and automatically runs:

```bash
git checkout -b lore/task-<task_id>-<owner>
```

Each developer/agent works on an isolated task branch so parallel frontend, backend, and contract tasks never collide on a shared working branch. If the command is run outside a Git repository, branch creation is skipped gracefully with a warning.

## Layer 3: Git Pre-Commit Boundary Hook

During `lore-solo team join`, LORE installs `scripts/lore_pre_commit_hook.py` into `.git/hooks/pre-commit` (`chmod 0o755`).

On every `git commit`:

1. If `.lore/team/member_config.yaml` does not exist (e.g., solo mode), the hook exits `0` immediately.
2. Otherwise, it reads `git diff --cached --name-only` (only staged files, keeping the check instantaneous).
3. Every staged path is checked against `allowed_paths` using the same glob rules as `team_mcp/enforcer.py`.
4. If any staged file violates `allowed_paths`, the hook prints a red boundary error and exits `1`, blocking the commit before out-of-scope changes can enter history.
