# Final checklist for Lore-Solo

1. [x] As it is now cli-first, check out if every one of the cli commands work properly or not.
   - Every command accepts `--workspace` / `--json` before or after the subcommand
     (`lore/cli_common.py`); `LORE_WORKSPACE` is honored everywhere.
   - `help <command>` works for all commands (including `context`, `decision`, `convention`,
     `map`, `connect`, `mcp`); `mcp -h` no longer starts the server; `map -h` no longer refreshes.
   - `scripts/lore-solo[.ps1]` forward `context`, `decision`, `convention`.
   - Fixed `locate_skill` (matched every lookup to the first skill, breaking `govern scan <id>`,
     `skill export`, `skill approve` by name).
2. [x] make sure that the cli commands that needs it pass multiple values at once
   - Ids: `skill get|adopt|approve|remove|export`, `persona show|approve|delete`,
     `govern scan|check|approve`, `convention get|attach|detach|approve`, `map explain`.
   - Options: `--tag/--use-case/--technology/--applies-to/--skill/--rule-id` accept repeats,
     several values, or commas. Within one option values are OR'ed; across options AND'ed.
   - One id keeps the original JSON shape; several ids return `items`/`count`/`failed`
     (exit 1 when any item fails). Agent instructions and the Agent Skill mention batching.
3. [x] add the ability to download daily/weekly telemetry data of using lore solo
   - CLI: `lore-solo stats export --period daily|weekly --format json|csv [--days N] [-o PATH]`.
   - Web: **Export** menu on the Dashboard and Decisions pages (`GET /api/stats/export`).
   - Buckets are UTC days / ISO weeks (Monday start); empty buckets are kept; CSV is
     formula-injection safe.
4. [x] apply the design made on figma, but keep the purple-green theme from the main website in the main branch.
   - Figma file `ZCOvgHef503yX8SiQsWNSR` (Page 04 core app). Applied the shell: window top bar
     (Lore / Workspace / View / Window menus), workspace badge, pill nav with active border,
     Projects tree, dashboard header with Connect IDE | MCP | Store, Skills Saved | Inbox switch
     and single filter row. Colors stay on the lavender/sage tokens (light + dark).
   - Not changed: the Figma obsidian/peach/bronze palette, and screens that already matched.
