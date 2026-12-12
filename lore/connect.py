"""CLI editor connection: standing instructions and Agent Skill installation.

Writes always-on standing rules and the ``lore-solo`` Agent Skill (``SKILL.md``)
for detected editors and the active project workspace so coding agents engage
Lore via ``lore-solo context`` on every prompt.
"""

from __future__ import annotations

import argparse
import os
import platform
from pathlib import Path

from lore.core.instructions import RULE_BEGIN, RULE_END, STANDING_INSTRUCTIONS
from lore.walkthrough import skill_question_lines


def install_command() -> str:
    launcher = os.environ.get("LORE_LAUNCHER", "").strip()
    if launcher and "/" not in launcher and "\\" not in launcher:
        return f"{launcher} connect"
    return "uvx lore-solo connect"


def windows_command(command: str) -> str:
    if command.startswith("uvx "):
        return command
    suffix = " connect"
    if command.endswith(suffix):
        script = command[: -len(suffix)]
        if script.endswith(".ps1"):
            return command
        return f"{script}.ps1 connect"
    return "scripts/lore-solo.ps1 connect"


def agent_prompt(command: str | None = None) -> str:
    chosen = command or install_command()
    windows = windows_command(chosen)
    if windows == chosen:
        steps = f"On macOS, Linux, or Windows, run:\n\n{chosen}\n\n"
    else:
        steps = (
            "On macOS or Linux, run this in the shell:\n\n"
            f"{chosen}\n\n"
            "On Windows, run this in PowerShell:\n\n"
            f"{windows}\n\n"
        )
    return (
        "Connect Lore Solo CLI standing rules and Agent Skills with the editors on this computer. "
        f"{steps}"
        "When it finishes, confirm Lore standing rules and Agent Skills are installed. "
        "A project that already has a .lore directory keeps using that directory.\n\n"
        "Then finish first-run setup with the agent-mediated walkthrough (do not skip this):\n"
        "1. Run `lore-solo walkthrough --status --json`.\n"
        "2. While `completed` is false, AskUser using the returned `question` and `options` "
        "(or plain chat if no AskUser tool). Wait for the user's answer — never proceed on silence.\n"
        "3. Editor auto-approve / YOLO does not authorize skipping AskUser for walkthrough choices. "
        "Editor auto-approve / YOLO does not answer this question.\n"
        "4. Only after the user answers, run the matching non-interactive `lore-solo` verbs for that "
        "step (connect / skill / persona / convention / map). Do not run the interactive TTY "
        "walkthrough inside a tool call.\n"
        "5. Persist with `lore-solo walkthrough advance --to <next-step>` "
        "(or `advance --to done --completed` when finishing or skipping setup at welcome/codebase).\n"
        "6. Repeat from step 1 until status shows `completed: true`.\n"
        "7. Drafts stay drafts — tell the user to approve personas/skills/conventions before agents "
        "can use them. Do not invent Lore JSON if a command fails; report and AskUser retry or skip."
    )


def host_system(value: str | None = None) -> str:
    raw = (value or os.environ.get("LORE_HOST_OS") or platform.system()).lower()
    if raw.startswith("darwin") or raw == "macos":
        return "darwin"
    if raw.startswith("win"):
        return "windows"
    return "linux"


def _workspace() -> Path:
    raw = os.environ.get("LORE_WORKSPACE", "").strip()
    return Path(raw) if raw else Path.cwd()


def detected_editors(home: Path, system: str) -> list[str]:
    """Return display names of coding editors whose config directory exists."""
    if system == "darwin":
        vscode = home / "Library" / "Application Support" / "Code" / "User"
        devin_global = home / "Library" / "Application Support" / "devin"
    elif system == "windows":
        vscode = home / "AppData" / "Roaming" / "Code" / "User"
        devin_global = home / "AppData" / "Roaming" / "devin"
    else:
        vscode = home / ".config" / "Code" / "User"
        devin_global = home / ".config" / "devin"
    found: list[str] = []
    cursor = home / ".cursor"
    if cursor.is_dir() or (cursor / "mcp.json").exists():
        found.append("Cursor")
    if (home / ".claude.json").exists() or (home / ".claude").is_dir():
        found.append("Claude Code")
    if (home / ".codex").is_dir():
        found.append("Codex")
    if vscode.is_dir():
        found.append("VS Code")
    if (home / ".gemini" / "config").is_dir():
        found.append("Antigravity")
    if devin_global.is_dir() or (devin_global / "mcp_config.json").exists():
        found.append("Devin")
    return found


def container_refusal() -> str:
    return (
        "Lore is running inside its container, so it cannot write editor "
        "configs here. Run `lore-solo connect` on the host instead."
    )


def register_agents(
    home: Path | None = None,
    system: str | None = None,
) -> dict[str, list[str]]:
    """Write CLI standing instructions and Agent Skills for detected editors."""
    from lore.container_paths import active

    if active():
        raise SystemExit(container_refusal())
    if home is None:
        raw = os.environ.get("LORE_HOST_HOME", "")
        home = Path(raw) if raw else Path.home()
    del system
    written: list[str] = []
    skipped: list[str] = []
    written.extend(_write_rules(home))
    written.extend(_write_project_files(_workspace(), home=home))
    written.extend(_install_agent_skill(_workspace(), home))
    return {"written": written, "skipped": skipped}


def run_connect(argv: list[str] | None = None) -> dict[str, list[str]]:
    parser = argparse.ArgumentParser(prog="lore-solo connect")
    parser.add_argument("--workspace", type=Path, default=None)
    parser.add_argument("--library", type=Path, default=None)
    parser.add_argument(
        "--project-only",
        action="store_true",
        help="Write only this project's standing rules and Agent Skill; leave editor configs alone",
    )
    args = parser.parse_args(list(argv or []))
    if args.workspace is not None:
        os.environ["LORE_WORKSPACE"] = str(args.workspace)
    if args.library is not None:
        os.environ["LORE_LIBRARY"] = str(args.library)
    if args.project_only:
        from lore.container_paths import active

        if active():
            raise SystemExit(container_refusal())
        return {"written": write_project_connect(_workspace()), "skipped": []}
    return register_agents()


def cursor_rule() -> str:
    return (
        "---\n"
        "description: Ask Lore before searching a repository\n"
        "alwaysApply: true\n"
        "---\n\n"
        f"{STANDING_INSTRUCTIONS}\n"
    )


def antigravity_rule() -> str:
    return (
        "---\n"
        "trigger: always_on\n"
        "---\n\n"
        f"{STANDING_INSTRUCTIONS}\n"
    )


def _write_rules(home: Path) -> list[str]:
    """Standing instructions for editors whose config directory already exists."""
    written: list[str] = []
    cursor = home / ".cursor"
    if cursor.is_dir() or (cursor / "mcp.json").exists():
        path = cursor / "rules" / "lore.mdc"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(cursor_rule(), encoding="utf-8")
        written.append(str(path))
    if (home / ".codex").is_dir():
        path = home / ".codex" / "AGENTS.md"
        _upsert_rule(path)
        written.append(str(path))
    if (home / ".claude").is_dir():
        path = home / ".claude" / "CLAUDE.md"
        _upsert_rule(path)
        written.append(str(path))
    return written


def _write_project_files(workspace: Path, *, home: Path) -> list[str]:
    """Repo-root standing rules for Antigravity, Codex, and VS Code."""
    written: list[str] = []
    if not workspace.exists():
        return written
    agents = workspace / "AGENTS.md"
    _upsert_rule(agents)
    written.append(str(agents))

    agents_dir = workspace / ".agents" / "rules"
    gemini_cfg = home / ".gemini" / "config"
    if (workspace / ".agents").exists() or gemini_cfg.is_dir():
        agents_dir.mkdir(parents=True, exist_ok=True)
        path = agents_dir / "lore.md"
        path.write_text(antigravity_rule(), encoding="utf-8")
        written.append(str(path))

    vscode_user = (
        (home / ".config" / "Code" / "User").is_dir()
        or (home / "Library" / "Application Support" / "Code" / "User").is_dir()
        or (home / "AppData" / "Roaming" / "Code" / "User").is_dir()
    )
    if vscode_user or (workspace / ".vscode").exists():
        copilot = workspace / ".github" / "copilot-instructions.md"
        _upsert_rule(copilot)
        written.append(str(copilot))

    return written


def write_project_connect(workspace: Path, *, home: Path | None = None) -> list[str]:
    """Write standing files and Agent Skill into ``workspace`` only.

    Does not touch editor home configs (``~/.cursor``, ``~/.claude``, …).
    ``home`` is only used to detect installed editors that gate optional
    project files (Antigravity rules, Copilot instructions).
    """
    if home is None:
        raw = os.environ.get("LORE_HOST_HOME", "")
        home = Path(raw) if raw else Path.home()
    written = _write_project_files(workspace, home=home)
    written.extend(_install_agent_skill(workspace, home, include_home=False))
    return written


def _upsert_rule(path: Path) -> None:
    block = f"{RULE_BEGIN}\n{STANDING_INSTRUCTIONS}\n{RULE_END}\n"
    existing = path.read_text(encoding="utf-8") if path.is_file() else ""
    if RULE_BEGIN in existing and RULE_END in existing:
        pre, rest = existing.split(RULE_BEGIN, 1)
        _, post = rest.split(RULE_END, 1)
        text = pre.rstrip() + "\n\n" + block + post.lstrip("\n")
    elif existing.strip():
        text = existing.rstrip() + "\n\n" + block
    else:
        text = block
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")


def _agent_skill_body() -> str:
    return (
        "---\n"
        "name: lore-solo\n"
        "description: Use Lore Solo CLI for project knowledge, conventions, skills, "
        "and advisory codebase maps. Invoke for non-trivial coding tasks; skip trivia.\n"
        "---\n\n"
        "# Lore Solo\n\n"
        "Discover commands with `lore-solo help` and `lore-solo <command> -h`.\n\n"
        "## First-run / install walkthrough\n\n"
        "When the user asks to install or set up Lore Solo, or `lore-solo walkthrough --status --json` "
        "shows `completed: false`, finish onboarding with AskUser checkpoints before heavy coding.\n\n"
        "Hard rules:\n"
        "- Ask before each walkthrough step's action, including Skip. Skip is a user choice, not a silent default.\n"
        "- Editor auto-approve / YOLO does not authorize skipping AskUser for walkthrough choices.\n"
        "- Editor auto-approve / YOLO does not answer this question.\n"
        "- One primary question per step. Do not silently run the whole setup.\n"
        "- Do not drive interactive `lore-solo walkthrough` TTY prompts inside a tool call. "
        "Use status JSON, discrete CLI verbs, then `advance`.\n"
        "- Do not invent Lore JSON. On failure, report and AskUser retry or skip.\n"
        "- Drafts stay drafts. Remind the user to approve personas, skills, and conventions "
        "before agents can use them.\n"
        "- Never auto-install SkillSpector; optional install command is informational only.\n\n"
        "Loop:\n"
        "1. `lore-solo walkthrough --status --json`\n"
        "2. If `completed` is true, stop setup coaching and use the normal coding Workflow below.\n"
        "3. If `ask_user_required`, AskUser with `question` / `options` "
        "(plain chat if no AskUser tool) and wait for an answer.\n"
        "4. Run the matching non-interactive verbs for that step.\n"
        "5. `lore-solo walkthrough advance --to <next>|done [--completed]` "
        "only after the user confirmed the step.\n"
        "6. Repeat until `completed` is true.\n\n"
        "Frozen primary AskUser strings (must match status JSON; "
        "connect fills the live editor list):\n"
        f"{skill_question_lines()}\n"
        "Step verbs (after AskUser). `advance` only accepts the next step "
        "(or `done` from welcome/codebase):\n"
        "- welcome `get_started` → `walkthrough advance --to connect` · "
        "`skip_setup` → `advance --to done --completed`\n"
        "- connect `connect_all` → `lore-solo connect` · "
        "`project_only` → `lore-solo connect --project-only` · "
        "`skip` → no write · then `advance --to skills`\n"
        "- skills `local` → `skill add --file|--folder` · "
        "`search` / `featured` → `skill search` / `skill featured` / `skill install` · "
        "`skip` → no write · then `advance --to persona`\n"
        "- persona `already_have` / `skip` → no write · "
        "`create` → `persona create <name> --summary … --body … [--skill …]` · "
        "`ai_draft` → draft in chat then `persona create …`, or point at `lore-solo setup` · "
        "then `advance --to convention`\n"
        "- convention `already_have` / `skip` → no write · "
        "`create` / `capture` → `convention create|capture …` · "
        "then `advance --to codebase`\n"
        "- codebase `map` → `map register <path> [--name …] [--refresh]` "
        "(or `map refresh --workspace <path>` if already registered) · "
        "`skip` or after map → `advance --to done --completed`\n"
        "- Prefer `advance` after AskUser Skip — do not use `walkthrough --skip` "
        "inside a tool call (non-TTY `--skip` is refused)\n\n"
        "## When to use\n\n"
        "- Non-trivial implementation, refactoring, or debugging in a connected project\n"
        "- When reusable skills or personal conventions may apply\n"
        "- When you need advisory file suggestions from the codebase map\n\n"
        "## When not to use\n\n"
        "- Pure chat, trivia, or one-line edits\n"
        "- When Lore is unavailable — continue normally; never invent Lore output\n\n"
        "## Workflow\n\n"
        "1. `lore-solo context \"<task>\" --json`\n"
        "2. `lore-solo skill get <id> [<id> ...] --json` / "
        "`lore-solo convention get <id> [<id> ...] --json` as needed\n"
        "3. `lore-solo map locate|explain|path` when relationships matter\n"
        "4. `lore-solo decision log <decision_id> \"<outcome>\" --rule-id <id> [<id> ...] --json`\n\n"
        "## Batching\n\n"
        "Commands that take ids accept several at once (`skill get a b`, `skill approve a b`, "
        "`convention attach a b`, `map explain f1 f2`). Filter options accept repeats, several "
        "values, or commas (`--tag a b`, `--technology react,vue`). One call beats many; a single "
        "id keeps the original JSON shape and several ids return `items`/`count`.\n"
    )


def _install_agent_skill(
    workspace: Path,
    home: Path,
    *,
    include_home: bool = True,
) -> list[str]:
    """Install ``SKILL.md`` under the project, and optionally under editor homes."""
    written: list[str] = []
    body = _agent_skill_body()
    targets = [workspace / ".agents" / "skills" / "lore-solo" / "SKILL.md"]
    if include_home:
        targets.extend(
            [
                home / ".agents" / "skills" / "lore-solo" / "SKILL.md",
                home / ".claude" / "skills" / "lore-solo" / "SKILL.md",
                home / ".cursor" / "skills" / "lore-solo" / "SKILL.md",
            ]
        )
    for path in targets:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
            written.append(str(path))
        except OSError:
            continue
    return written
