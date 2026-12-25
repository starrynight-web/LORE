"use client"

import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react"
import { useTheme } from "next-themes"
import { ArrowRightIcon, MoonIcon, SunIcon } from "lucide-react"

import {
  DEFAULT_TEAM_CONFIG,
  TEAM_BUDGETS,
  TEAM_SCENARIOS,
  TEAM_SHAPES,
  TEAM_STARTS,
  applyTeamDemoConfig,
  type TeamBudget,
  type TeamDemoConfig,
  type TeamScenario,
  type TeamShape,
  type TeamStart,
} from "@/lib/demo/config"
import { loadTeamDemo, saveTeamDemo, seedTeamDemo } from "@/lib/demo/store"

const ORDER = ["welcome", "scenario", "shape", "start", "budget"] as const
type Step = (typeof ORDER)[number]
const emptySubscribe = () => () => {}

export function DemoSetup({ onDone }: { onDone: () => void }) {
  const titleId = useId()
  const panelRef = useRef<HTMLDivElement>(null)
  const [step, setStep] = useState<Step>("welcome")
  const { resolvedTheme, setTheme } = useTheme()
  const mounted = useSyncExternalStore(emptySubscribe, () => true, () => false)
  const [config, setConfig] = useState<TeamDemoConfig>(DEFAULT_TEAM_CONFIG)
  const index = Math.max(0, ORDER.indexOf(step))
  const previous = index > 0 ? ORDER[index - 1] : null

  useEffect(() => {
    const id = window.setTimeout(() => {
      const saved = loadTeamDemo().demoConfig
      if (saved) {
        setConfig({
          scenario: saved.scenario || "cloud",
          shape: saved.shape || "trio",
          start: saved.start || "amendment",
          budget: saved.budget || 800,
        })
      }
    }, 0)
    return () => window.clearTimeout(id)
  }, [])

  const dark = mounted && resolvedTheme === "dark"

  useEffect(() => {
    panelRef.current?.querySelector<HTMLElement>("button")?.focus()
  }, [step])

  function finish(next: TeamDemoConfig) {
    saveTeamDemo(applyTeamDemoConfig(next, true))
    onDone()
  }

  function skip() {
    const seed = seedTeamDemo()
    seed.onboarding = { completed: true, step: "done" }
    saveTeamDemo(seed)
    onDone()
  }

  return (
    <div
      ref={panelRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex flex-col overflow-hidden bg-[var(--ag-bg-shell)] text-[var(--ag-text-primary)]"
    >
      <div
        aria-hidden="true"
        className="lore-horizon-rise pointer-events-none absolute inset-x-0 bottom-0 h-[72vh] origin-bottom"
      >
        <div
          className="absolute inset-0 dark:hidden"
          style={{
            background:
              "radial-gradient(ellipse 90% 68% at 52% 106%, rgba(124, 111, 214, 0.46) 0%, rgba(165, 155, 243, 0.24) 42%, transparent 74%), radial-gradient(ellipse 68% 52% at 14% 108%, rgba(143, 188, 143, 0.4) 0%, transparent 66%)",
          }}
        />
        <div className="lore-welcome-dots absolute inset-0" />
      </div>

      <header className="relative z-20 flex shrink-0 items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
        <div className="flex items-center gap-2">
          <span
            className="grid size-6 place-items-center rounded-md text-[11px] font-bold text-white"
            style={{ backgroundColor: "#5f52c4" }}
          >
            L
          </span>
          <span className="text-[13px] font-medium">LORE Team demo</span>
        </div>
        <button
          type="button"
          onClick={() => setTheme(dark ? "light" : "dark")}
          className="grid size-9 place-items-center rounded-full border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
          aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
        >
          {dark ? <SunIcon className="size-4" /> : <MoonIcon className="size-4" />}
        </button>
      </header>

      <div className="relative z-10 flex min-h-0 flex-1 flex-col items-center overflow-y-auto px-4 pb-6 sm:px-6">
        {step === "welcome" ? (
          <div className="my-auto flex w-full max-w-xl flex-col items-center py-6 text-center">
            <h1
              id={titleId}
              className="text-[30px] leading-[1.15] font-semibold tracking-[-0.03em] sm:text-[34px]"
            >
              Shape this Team demo
            </h1>
            <p className="mt-2.5 max-w-md text-[14px] leading-6 text-[var(--ag-text-secondary)]">
              Choose the project, team shape, starting board, and token budget. Tasks, members, presets, and boundaries
              follow those choices. Skip to keep the default cloud-platform sandbox.
            </p>
            <div className="mt-7 flex w-full max-w-[380px] flex-col gap-2.5 rounded-[20px] border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4">
              <button
                type="button"
                onClick={() => setStep("scenario")}
                className="flex h-10 w-full items-center justify-center gap-2 rounded-full bg-[var(--ag-bg-cta-primary)] px-4 text-[13.5px] font-medium text-[var(--ag-text-on-cta)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
              >
                Configure the demo
                <ArrowRightIcon className="size-3.5" />
              </button>
              <button
                type="button"
                onClick={skip}
                className="flex h-10 w-full items-center justify-center rounded-full border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-4 text-[13px] font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
              >
                Skip and use the default demo
              </button>
            </div>
          </div>
        ) : (
          <div className="my-auto flex w-full max-w-2xl flex-col overflow-hidden rounded-[24px] border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]">
            <div className="flex flex-col gap-4 px-6 py-5">
              {step === "scenario" ? (
                <ChoiceStep
                  titleId={titleId}
                  title="Choose the demo project"
                  text="This replaces the seeded project, contract, codebase map, and task titles."
                  options={TEAM_SCENARIOS}
                  value={config.scenario}
                  onChange={(scenario) =>
                    setConfig((current) => ({ ...current, scenario: scenario as TeamScenario }))
                  }
                />
              ) : null}
              {step === "shape" ? (
                <ChoiceStep
                  titleId={titleId}
                  title="Choose the team shape"
                  text="Members, linked skills, and allowed_paths change with this choice."
                  options={TEAM_SHAPES}
                  value={config.shape}
                  onChange={(shape) =>
                    setConfig((current) => ({ ...current, shape: shape as TeamShape }))
                  }
                />
              ) : null}
              {step === "start" ? (
                <ChoiceStep
                  titleId={titleId}
                  title="Choose the starting board"
                  text="Decide whether the demo opens mid-work, with a pending amendment, or empty."
                  options={TEAM_STARTS}
                  value={config.start}
                  onChange={(start) =>
                    setConfig((current) => ({ ...current, start: start as TeamStart }))
                  }
                />
              ) : null}
              {step === "budget" ? (
                <ChoiceStep
                  titleId={titleId}
                  title="Choose the token budget"
                  text="The playground packs approved skills until this token budget is full."
                  options={TEAM_BUDGETS.map((item) => ({ ...item, id: String(item.id) }))}
                  value={String(config.budget || 800)}
                  onChange={(budget) =>
                    setConfig((current) => ({ ...current, budget: Number(budget) as TeamBudget }))
                  }
                />
              ) : null}
            </div>
            <div
              className="flex flex-wrap items-center justify-between gap-2 border-t px-6 py-4"
              style={{ borderColor: "var(--ag-border-subtle)" }}
            >
              <button
                type="button"
                onClick={() => previous && setStep(previous)}
                className="rounded-full px-3 py-1.5 text-[13px] text-[var(--ag-text-secondary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
              >
                Back
              </button>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={skip}
                  className="rounded-full border px-3 py-1.5 text-[13px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
                  style={{ borderColor: "var(--ag-border-control)" }}
                >
                  Skip to default
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (step === "scenario") setStep("shape")
                    else if (step === "shape") setStep("start")
                    else if (step === "start") setStep("budget")
                    else finish(config)
                  }}
                  className="rounded-full px-4 py-1.5 text-[13px] font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
                  style={{ background: "var(--ag-bg-cta-primary)", color: "var(--ag-text-on-cta)" }}
                >
                  {step === "budget" ? "Apply and open demo" : "Continue"}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

function ChoiceStep({
  titleId,
  title,
  text,
  options,
  value,
  onChange,
}: {
  titleId: string
  title: string
  text: string
  options: Array<{ id: string; title: string; text: string }>
  value: string
  onChange: (id: string) => void
}) {
  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 id={titleId} className="text-xl font-semibold tracking-[-0.02em]">
          {title}
        </h2>
        <p className="mt-1 text-[13px] leading-5 text-[var(--ag-text-muted)]">{text}</p>
      </div>
      <div className="grid gap-2">
        {options.map((option) => {
          const selected = option.id === value
          return (
            <button
              key={option.id}
              type="button"
              onClick={() => onChange(option.id)}
              className="rounded-xl border px-3 py-3 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ag-border-focus)]"
              style={{
                borderColor: selected ? "var(--ag-bg-cta-primary)" : "var(--ag-border-default)",
                background: selected ? "var(--ag-bg-control-subtle)" : "transparent",
              }}
            >
              <div className="text-[13px] font-semibold">{option.title}</div>
              <div className="mt-0.5 text-[12px] text-[var(--ag-text-muted)]">{option.text}</div>
            </button>
          )
        })}
      </div>
    </div>
  )
}
