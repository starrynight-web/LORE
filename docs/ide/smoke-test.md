# IDE smoke test (Solo)

1. `uvx --managed-python --python 3.12 --no-build lore-solo==1.0.0 install` (or `./scripts/lore-solo install` from a checkout).
2. `uvx lore-solo connect` in a sample project (or `examples/persona-pack`).
3. Confirm `AGENTS.md` and `.agents/skills/lore-solo/SKILL.md` were written.
4. Ask your coding agent to change something small; expect `lore-solo context "<task>" --json` before edits, `lore-solo skill get` when a summary is not enough, then `lore-solo decision log` at the end.
5. Agent install: with auto-approve/YOLO on, agent still AskUser (or chat-asks) before each walkthrough step; status JSON `note` / prompt contains “YOLO does not”
6. `lore-solo walkthrough --status --json` returns `schema: lore.walkthrough/1` and frozen `question`/`options` for the current step
7. From a checkout: `python3 scripts/smoke_walkthrough_prompt.py` (agent_prompt / SKILL / standing YOLO + AskUser wording; frozen `STEP_ASK`)
8. Optional: human CLI twin — `lore-solo walkthrough --status` then interactive `lore-solo walkthrough` on a TTY (see [../solo/WALKTHROUGH.md](../solo/WALKTHROUGH.md))
9. Optional container path: `docker build --target core -t lore-solo:1.0.0-core .` and `docker build --target full -t lore-solo:1.0.0-full .`.
