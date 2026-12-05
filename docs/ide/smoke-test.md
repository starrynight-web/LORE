# IDE smoke test (Solo)

1. `uvx --managed-python --python 3.12 --no-build lore-solo==1.0.0 install` (or `./scripts/lore-solo install` from a checkout).
2. `uvx lore-solo connect` in a sample project (or `examples/persona-pack`).
3. Confirm `AGENTS.md` and `.agents/skills/lore-solo/SKILL.md` were written.
4. Ask your coding agent to change something small; expect `lore-solo context "<task>" --json` before edits, `lore-solo skill get` when a summary is not enough, then `lore-solo decision log` at the end.
5. Optional container path: `docker build --target core -t lore-solo:1.0.0-core .` and `docker build --target full -t lore-solo:1.0.0-full .`.
