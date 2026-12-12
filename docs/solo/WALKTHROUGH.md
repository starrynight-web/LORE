# First-run walkthrough: GUI, human CLI, and agent-mediated

Lore Solo first-run setup uses one shared step list and one state file. Pick the surface that fits the machine and who is driving choices.

**Shared SoT**

| Piece | Location |
| --- | --- |
| Step ids | `lore.core.onboarding.STEPS` — `welcome` → `connect` → `skills` → `persona` → `convention` → `codebase` → `done` |
| Progress | `<library>/.lore/onboarding.json` |
| Frozen AskUser copy | `lore.walkthrough.STEP_ASK` (also returned by `lore-solo walkthrough --status --json`) |

You can start on one surface and resume on another. Hybrid example: abandon the GUI mid-wizard, then `lore-solo walkthrough --resume` or an agent reading `--status --json`.

---

## Three paths

### 1. GUI (setup site)

```bash
lore-solo setup
```

Opens the full-screen wizard in the browser. Best when you want the visual editor connect UI, featured-skill picker, and (optional) model-draft persona.

Docs: [README Quick start](../../README.md#quick-start) · IDE overview: [../ide/README.md](../ide/README.md).

### 2. Human CLI (interactive TTY)

```bash
lore-solo walkthrough
# resume: lore-solo walkthrough --resume
# progress only: lore-solo walkthrough --status [--json]
```

CLI twin of the setup wizard for Node-less or shell-first machines. Requires an interactive terminal. Non-TTY invocations refuse the full wizard (exit `1`) and point you at `--status --json` or the GUI.

If setup was left mid-way, plain `lore-solo walkthrough` asks whether to continue at the saved step or start over from welcome; `--resume` continues without asking.

Under the hood it reuses the same connect / skill / persona / convention / codebase services as the GUI — drafts stay drafts until you approve them later.

Content steps ask whether you **already have** the artifact on this device versus install/create now: skills import local or fetch from the internet; roles keep existing / write yourself / draft with AI; conventions keep existing / create / capture from the project.

### 3. Agent-mediated (chat AskUser)

Triggered when you ask an agent to install Lore Solo, or paste the connect prompt from the setup site. After `install` / `connect`, the agent must **not** silently finish product setup.

Required loop:

1. `lore-solo walkthrough --status --json`
2. While `completed` is false: AskUser (or plain chat) with the returned `question` / `options` — **including Skip**
3. Only after you answer: run matching non-interactive `lore-solo` verbs (connect `project_only` → `lore-solo connect --project-only`; codebase `map` → `lore-solo map register <path> [--refresh]`)
4. `lore-solo walkthrough advance --to <next>|done [--completed]`
5. Repeat until `completed: true`

`advance` only accepts the step right after the saved one (or `done` from welcome and codebase), so an agent cannot jump past steps it never asked about. Repeating the current step is a no-op. Non-TTY `walkthrough --skip` is refused — AskUser Skip, then `advance`.

Hard rule (verbatim in status `note`, Agent Skill, and connect prompt):

> Editor auto-approve / YOLO does not answer this question.

And:

> Editor auto-approve / YOLO does not authorize skipping AskUser for walkthrough choices.

Agents must **not** drive the interactive TTY wizard inside a tool call. Harnesses without an AskUser tool ask in chat and wait for the next user message — never proceed on silence.

Details: [../ide/README.md#agent-mediated-first-run-walkthrough](../ide/README.md#agent-mediated-first-run-walkthrough) · smoke checklist: [../ide/smoke-test.md](../ide/smoke-test.md).

---

## Side-by-side

| Concern | GUI (`setup`) | Human CLI (`walkthrough`) | Agent-mediated |
| --- | --- | --- | --- |
| Who chooses | You in the browser | You in the terminal | You in chat (AskUser) |
| Driver | Next.js wizard | Interactive stdin prompts | Status JSON + discrete verbs + `advance` |
| TTY required | No (browser) | Yes for the wizard | No — refuse TTY wizard in tools |
| Model-draft persona | Yes (provider key) | `ai_draft` tips → GUI | `ai_draft` → draft in chat then `persona create`, or GUI |
| SkillSpector | Informational only | Informational only | Informational only (never auto-install) |
| Persistence | Same `onboarding.json` | Same | Same |
| YOLO / auto-approve | N/A | N/A | Does **not** replace AskUser |

---

## Agent status JSON (dry-run / resume)

```bash
lore-solo walkthrough --status --json
```

Schema id: `lore.walkthrough/1`. Incomplete steps set `ask_user_required: true` plus frozen `question`, `options`, and the YOLO `note`. Completed setup clears AskUser fields.

Wording smoke (checkout): `python3 scripts/smoke_walkthrough_prompt.py`.

---

## Related

- README: [Quick start](../../README.md#quick-start) and [Agent install](../../README.md#agent-install-askuser-walkthrough)
- IDE connect + agent rules: [../ide/README.md](../ide/README.md)
- Manual IDE smoke: [../ide/smoke-test.md](../ide/smoke-test.md)
