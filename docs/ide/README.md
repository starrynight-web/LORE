# Connecting Lore Solo to your IDE

Lore Solo connects to coding editors via **always-on standing rules** and the `lore-solo` **Agent Skill (`SKILL.md`)**, so agents invoke `lore-solo context "<task>" --json` directly over the shell. No background MCP server is required.

## Before you start

1. Install: `uvx --managed-python --python 3.12 --no-build lore-solo==1.0.0 install` (optional map extra).
2. Register editors: `uvx lore-solo connect` — writes always-on standing rules and `SKILL.md`.
3. Or from a clone: `./scripts/lore-solo install` then `./scripts/lore-solo connect`.

Primary agent CLI commands: `lore-solo context`, `lore-solo skill get`, `lore-solo convention get`, `lore-solo map`, `lore-solo decision log`.

Product promise and loop: [../solo/QUALITY_PLAN.md](../solo/QUALITY_PLAN.md).

## Making agents call Lore on their own

`lore-solo connect` writes standing instructions from `STANDING_INSTRUCTIONS` and installs `SKILL.md` into:

- `AGENTS.md` (project + Codex home `~/.codex/AGENTS.md`)
- `~/.cursor/rules/lore.mdc` (`alwaysApply: true`)
- `.github/copilot-instructions.md` (when VS Code is present)
- `.agents/rules/lore.md` (Antigravity `trigger: always_on`)
- `~/.claude/CLAUDE.md`
- `.agents/skills/lore-solo/SKILL.md` (plus `~/.agents/skills`, `~/.claude/skills`, `~/.cursor/skills`)
