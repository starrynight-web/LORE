# Connecting Lore to your IDE

- **Lore Solo (`solo` branch, `v1.0.1`):** 100% CLI-first (MCP removed). `lore-solo connect` installs always-on standing rules and the `lore-solo` Agent Skill (`SKILL.md`) so agents call `lore-solo context` directly over the shell.
- **LORE Enterprise (`enterprise` branch):** Runs as a local MCP server over stdio (`lore-enterprise-mcp`).

> **Important compatibility rule:** For Enterprise, register **`lore-enterprise-mcp`** (do not use the deprecated `lore` Go binary key on `dev`).

## Option 1: Lore Solo (`solo` branch — 100% CLI-First)

1. Install with `uv`:
   ```bash
   uvx --managed-python --python 3.12 --no-build lore-solo==1.0.1 install
   ```
2. Run auto-connect to install standing rules and `SKILL.md` for your project and installed editors:
   ```bash
   lore-solo connect
   ```
3. Agents then invoke the CLI directly:
   ```bash
   lore-solo context "<task description>" --json
   lore-solo skill get <id> --json
   lore-solo decision log <decision_id> "<one-line outcome>" --rule-id <id> --json
   ```

## Option 2: LORE Enterprise (`enterprise` branch)

1. Clone the `enterprise` branch and install `backend/requirements.txt`.
2. Verify the server directly:
   ```bash
   cd backend
   python mcp_server.py --list-tools
   python mcp_server.py --test
   ```
3. Register `lore-enterprise-mcp` in your IDE's MCP config:
   ```json
   {
     "mcpServers": {
       "lore-enterprise-mcp": {
         "command": "python",
         "args": ["/path/to/lore-enterprise/backend/mcp_server.py"],
         "env": {
           "PYTHONIOENCODING": "utf-8"
         }
       }
     }
   }
   ```

## Clients

| Client | Page | Status |
| --- | --- | --- |
| Cursor | [cursor.md](cursor.md) | smoke-tested target |
| VS Code (Copilot agent mode) | [vscode.md](vscode.md) | smoke-tested target |
| Google Antigravity | [antigravity.md](antigravity.md) | smoke-tested target |
| Claude Desktop | [claude-desktop.md](claude-desktop.md) | smoke-tested target (chat, prompts, resources) |
| Claude Code | [claude-code.md](claude-code.md) | config example, not verified |
| Devin Desktop | [devin-desktop.md](devin-desktop.md) | config example, not verified |
| OpenAI Codex | [codex.md](codex.md) | config example, not verified |
| JetBrains (AI Assistant, Junie) | [jetbrains.md](jetbrains.md) | config example, not verified |
| Zed | [zed.md](zed.md) | config example, not verified |

Results go in [compat-matrix.md](compat-matrix.md); the test script is [smoke-test.md](smoke-test.md).

## Making agents call Lore on their own

Server instructions are sent at connect time, but not every client shows them to the model. Add a short standing rule file so the agent calls Lore unprompted (`lore-solo connect` writes these automatically for Solo):

- `AGENTS.md`, read by Codex, Antigravity, Devin, Zed, Cursor and others
- `.cursor/rules/lore.mdc` (Cursor)
- `.github/copilot-instructions.md` (VS Code Copilot)
- `.agents/rules/lore.md` (Antigravity)
