"use client"

import { useEffect, useId, useRef, useState } from "react"
import { ArrowRightIcon, MoonIcon, SunIcon } from "lucide-react"
import { useTheme } from "next-themes"

import {
  DEFAULT_SOLO_CONFIG,
  SOLO_BUDGETS,
  SOLO_FOCUSES,
  SOLO_SCENARIOS,
  applySoloDemoConfig,
  type SoloBudget,
  type SoloDemoConfig,
  type SoloFocus,
  type SoloScenario,
} from "@/lib/demo/config"
import { saveDemoState } from "@/lib/demo/store"

const ORDER = ["welcome", "scenario", "focus", "budget"] as const
type Step = (typeof ORDER)[number]

export function DemoSetup({ onDone }: { onDone: () => void }) {
  const titleId = useId()
  const panelRef = useRef<HTMLDivElement>(null)
  const { resolvedTheme, setTheme } = useTheme()
  const [mounted, setMounted] = useState(false)
  const [step, setStep] = useState<Step>("welcome")
  const [config, setConfig] = useState<SoloDemoConfig>(DEFAULT_SOLO_CONFIG)
  const isDark = mounted && resolvedTheme === "dark"
  const index = Math.max(0, ORDER.indexOf(step))
  const previous = index > 0 ? ORDER[index - 1] : null

  useEffect(() => setMounted(true), [])

  useEffect(() => {
    const node = panelRef.current
    node?.querySelector<HTMLElement>("button, [href]")?.focus()
  }, [step])

  function finish(next: SoloDemoConfig) {
    saveDemoState(applySoloDemoConfig(next, true))
    onDone()
  }

  function skip() {
    finish(DEFAULT_SOLO_CONFIG)
  }

  return (
    <div
      ref={panelRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className="fixed inset-0 z-50 flex flex-col overflow-hidden bg-[var(--ag-bg-shell)] text-[var(--ag-text-primary)]"
    >
      <div aria-hidden="true" className="lore-horizon-rise pointer-events-none absolute inset-x-0 bottom-0 h-[72vh] origin-bottom">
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
          <span className="grid size-6 place-items-center rounded-md text-[11px] font-bold text-white" style={{ backgroundColor: "#5f52c4" }}>
            L
          </span>
          <span className="text-[13px] font-medium">Lore Solo demo</span>
        </div>
        <button
          type="button"
          className="grid size-9 place-items-center rounded-full border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]"
          aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
          onClick={() => setTheme(isDark ? "light" : "dark")}
        >
          {isDark ? <SunIcon className="size-4" /> : <MoonIcon className="size-4" />}
        </button>
      </header>

      <div className="relative z-10 flex min-h-0 flex-1 flex-col items-center overflow-y-auto px-4 pb-6 sm:px-6">
        {step === "welcome" ? (
          <div className="my-auto flex w-full max-w-xl flex-col items-center py-6 text-center">
            <h1 id={titleId} className="text-[30px] leading-[1.15] font-semibold tracking-[-0.03em] sm:text-[34px]">
              Shape this Solo demo
            </h1>
            <p className="mt-2.5 max-w-md text-[14px] leading-6 text-[var(--ag-text-secondary)]">
              Pick a project, a role, and a token budget. The playground, skills, and codebase map follow those choices.
              Skip to keep the default SaaS sandbox.
            </p>
            <div className="mt-7 flex w-full max-w-[380px] flex-col gap-2.5 rounded-[20px] border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4">
              <button
                type="button"
                onClick={() => setStep("scenario")}
                className="flex h-10 w-full items-center justify-center gap-2 rounded-full bg-[var(--ag-bg-cta-primary)] px-4 text-[13.5px] font-medium text-[var(--ag-text-on-cta)]"
              >
                Configure the demo
                <ArrowRightIcon className="size-3.5" />
              </button>
              <button
                type="button"
                onClick={skip}
                className="flex h-10 w-full items-center justify-center rounded-full border border-[var(--ag-border-control)] bg-[var(--ag-bg-control-subtle)] px-4 text-[13px] font-medium"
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
                  text="This changes the mapped workspace and the playground tasks."
                  options={SOLO_SCENARIOS}
                  value={config.scenario}
                  onChange={(scenario) => setConfig((current) => ({ ...current, scenario: scenario as SoloScenario }))}
                />
              ) : null}
              {step === "focus" ? (
                <ChoiceStep
                  titleId={titleId}
                  title="Choose the routing role"
                  text="Context calls prefer this persona when the task could fit more than one role."
                  options={SOLO_FOCUSES}
                  value={config.focus}
                  onChange={(focus) => setConfig((current) => ({ ...current, focus: focus as SoloFocus }))}
                />
              ) : null}
              {step === "budget" ? (
                <ChoiceStep
                  titleId={titleId}
                  title="Choose the token budget"
                  text="The playground packs approved skills until this budget is full."
                  options={SOLO_BUDGETS.map((item) => ({ ...item, id: String(item.id) }))}
                  value={String(config.budget)}
                  onChange={(budget) => setConfig((current) => ({ ...current, budget: Number(budget) as SoloBudget }))}
                />
              ) : null}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 border-t px-6 py-4" style={{ borderColor: "var(--ag-border-subtle)" }}>
              <button
                type="button"
                onClick={() => previous && setStep(previous)}
                className="rounded-full px-3 py-1.5 text-[13px] text-[var(--ag-text-secondary)]"
              >
                Back
              </button>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={skip}
                  className="rounded-full border px-3 py-1.5 text-[13px]"
                  style={{ borderColor: "var(--ag-border-control)" }}
                >
                  Skip to default
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (step === "scenario") setStep("focus")
                    else if (step === "focus") setStep("budget")
                    else finish(config)
                  }}
                  className="rounded-full px-4 py-1.5 text-[13px] font-medium"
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
              className="rounded-xl border px-3 py-3 text-left"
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
