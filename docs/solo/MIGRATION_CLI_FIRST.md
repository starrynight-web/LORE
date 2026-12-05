# Migrating to CLI-first Lore Solo

## What changes

- **Default connect mode is `cli`.** New `lore-solo connect` writes standing instructions that tell agents to run `lore-solo context` / `skill get` / `decision log`, plus a Lore Agent Skill under `.agents/skills/lore-solo/`.
- **MCP is optional.** Use `lore-solo connect --mode mcp` or `--mode both` to keep or re-register MCP server entries.
- **Existing MCP configs are not removed** when you connect with `--mode cli`. They stay until you edit them yourself.
- **Personal conventions** are a new library type (`~/.local/share/lore/.lore/conventions/` on Linux). Attach with `lore-solo convention attach <id>` after approve.

## Recommended steps

1. Upgrade Lore Solo.
2. Run `lore-solo connect --mode cli` in each project (or `--mode both` during transition).
3. Confirm `lore-solo doctor` shows connect mode and agent skill.
4. Optionally `lore-solo map install-hook` for automatic map refresh.
5. Capture reusable methods with `lore-solo convention capture …` then `approve` + `attach`.

## Compatibility

CLI and MCP share `lore/services`. Coding MCP tools remain parity-tested. FastMCP is still installed with the package so `lore-solo mcp` keeps working; the agent coding loop no longer requires it when a shell is available.
