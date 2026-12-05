# Main features implemented / to implement:

1. Skill Library: storing and organizing skills based on their use-case. **Implemented** (persona-owned OKF + tags/use_cases/technologies + agentskills.io import/export).
2. Persona Library: creating head of the skills for the skill groups. **Implemented** (role prompt distinct from personal conventions).
3. Codebase Mapping: creating a graph of the working codebase for easier navigation and understanding for the coding agent. **Implemented** (`map status|locate|explain|path|refresh|install-hook`).
4. Personal Rules & Conventions: portable hot-loadable methods across projects. **Implemented** (`lore-solo convention …`, attach/detach, capture/approve, context enrichment + conflict reporting).
5. Moving away from the MCP: CLI-first coding loop; MCP optional adapter. **Implemented** (`connect --mode cli|mcp|both`, default `cli`; shared `lore/services`).
6. Enhanced CLI system: provoke agents to use CLI when needed. **Implemented** (agent verbs `context`/`decision`/`map`/`convention`/`skill get`, standing instructions, Lore Agent Skill, doctor connect check).

See also: [ARCHITECTURE_CLI_FIRST.md](ARCHITECTURE_CLI_FIRST.md), [TASKLIST.md](TASKLIST.md).
