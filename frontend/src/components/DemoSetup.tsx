'use client';

import { useEffect, useId, useRef, useState } from 'react';
import { ArrowRight, Moon, Sun } from 'lucide-react';
import { useTheme } from '@/lib/theme';
import {
  DEFAULT_ENTERPRISE_CONFIG,
  ENTERPRISE_DOMAINS,
  ENTERPRISE_GOVERNANCE,
  applyEnterpriseDemoConfig,
  type EnterpriseDemoConfig,
  type EnterpriseDomain,
  type EnterpriseGovernance,
} from '@/lib/demo/config';
import { saveEnterpriseDemo, seedEnterpriseDemo } from '@/lib/demo/store';

const ORDER = ['welcome', 'domain', 'governance'] as const;
type Step = (typeof ORDER)[number];

export function DemoSetup({ onDone }: { onDone: () => void }) {
  const titleId = useId();
  const panelRef = useRef<HTMLDivElement>(null);
  const { theme, toggleTheme } = useTheme();
  const [step, setStep] = useState<Step>('welcome');
  const [config, setConfig] = useState<EnterpriseDemoConfig>(DEFAULT_ENTERPRISE_CONFIG);
  const index = Math.max(0, ORDER.indexOf(step));
  const previous = index > 0 ? ORDER[index - 1] : null;
  const isDark = theme === 'dark';

  useEffect(() => {
    panelRef.current?.querySelector<HTMLElement>('button')?.focus();
  }, [step]);

  function finish(next: EnterpriseDemoConfig) {
    saveEnterpriseDemo(applyEnterpriseDemoConfig(next, true));
    onDone();
  }

  function skip() {
    const seed = seedEnterpriseDemo();
    seed.onboarding = { completed: true, step: 'done' };
    saveEnterpriseDemo(seed);
    onDone();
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
              'radial-gradient(ellipse 90% 68% at 52% 106%, rgba(124, 111, 214, 0.46) 0%, rgba(165, 155, 243, 0.24) 42%, transparent 74%), radial-gradient(ellipse 68% 52% at 14% 108%, rgba(143, 188, 143, 0.4) 0%, transparent 66%)',
          }}
        />
        <div className="lore-welcome-dots absolute inset-0" />
      </div>

      <header className="relative z-20 flex shrink-0 items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
        <div className="flex items-center gap-2">
          <span className="grid size-6 place-items-center rounded-md text-[11px] font-bold text-white" style={{ backgroundColor: '#5f52c4' }}>
            L
          </span>
          <span className="text-[13px] font-medium">LORE Enterprise demo</span>
        </div>
        <button
          type="button"
          onClick={toggleTheme}
          className="grid size-9 place-items-center rounded-full border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)]"
          aria-label={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
        >
          {isDark ? <Sun className="size-4" /> : <Moon className="size-4" />}
        </button>
      </header>

      <div className="relative z-10 flex min-h-0 flex-1 flex-col items-center overflow-y-auto px-4 pb-6 sm:px-6">
        {step === 'welcome' ? (
          <div className="my-auto flex w-full max-w-xl flex-col items-center py-6 text-center">
            <h1 id={titleId} className="text-[30px] leading-[1.15] font-semibold tracking-[-0.03em] sm:text-[34px]">
              Shape this Enterprise demo
            </h1>
            <p className="mt-2.5 max-w-md text-[14px] leading-6 text-[var(--ag-text-secondary)]">
              Choose the knowledge domain and the governance story. Workspaces, review queue, and Ask answers follow those choices.
              Skip to keep the default finance sandbox.
            </p>
            <div className="mt-7 flex w-full max-w-[380px] flex-col gap-2.5 rounded-[20px] border border-[var(--ag-border-default)] bg-[var(--ag-bg-surface)] p-4">
              <button
                type="button"
                onClick={() => setStep('domain')}
                className="flex h-10 w-full items-center justify-center gap-2 rounded-full bg-[var(--ag-bg-cta-primary)] px-4 text-[13.5px] font-medium text-[var(--ag-text-on-cta)]"
              >
                Configure the demo
                <ArrowRight className="size-3.5" />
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
              {step === 'domain' ? (
                <ChoiceStep
                  titleId={titleId}
                  title="Choose the demo domain"
                  text="This sets the default workspace and the seeded Ask conversation."
                  options={ENTERPRISE_DOMAINS}
                  value={config.domain}
                  onChange={(domain) => setConfig((current) => ({ ...current, domain: domain as EnterpriseDomain }))}
                />
              ) : (
                <ChoiceStep
                  titleId={titleId}
                  title="Choose the governance story"
                  text="This changes the review queue and how Ask resolves authority."
                  options={ENTERPRISE_GOVERNANCE}
                  value={config.governance}
                  onChange={(governance) => setConfig((current) => ({ ...current, governance: governance as EnterpriseGovernance }))}
                />
              )}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 border-t px-6 py-4" style={{ borderColor: 'var(--ag-border-subtle)' }}>
              <button type="button" onClick={() => previous && setStep(previous)} className="rounded-full px-3 py-1.5 text-[13px] text-[var(--text-secondary)]">
                Back
              </button>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={skip}
                  className="rounded-full border px-3 py-1.5 text-[13px]"
                  style={{ borderColor: 'var(--ag-border-control)' }}
                >
                  Skip to default
                </button>
                <button
                  type="button"
                  onClick={() => {
                    if (step === 'domain') setStep('governance');
                    else finish(config);
                  }}
                  className="rounded-full px-4 py-1.5 text-[13px] font-medium"
                  style={{ background: 'var(--ag-bg-cta-primary)', color: 'var(--ag-text-on-cta)' }}
                >
                  {step === 'governance' ? 'Apply and open demo' : 'Continue'}
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function ChoiceStep({
  titleId,
  title,
  text,
  options,
  value,
  onChange,
}: {
  titleId: string;
  title: string;
  text: string;
  options: Array<{ id: string; title: string; text: string }>;
  value: string;
  onChange: (id: string) => void;
}) {
  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 id={titleId} className="text-xl font-semibold tracking-[-0.02em]">{title}</h2>
        <p className="mt-1 text-[13px] leading-5 text-[var(--text-muted)]">{text}</p>
      </div>
      <div className="grid gap-2">
        {options.map((option) => {
          const selected = option.id === value;
          return (
            <button
              key={option.id}
              type="button"
              onClick={() => onChange(option.id)}
              className="rounded-xl border px-3 py-3 text-left"
              style={{
                borderColor: selected ? 'var(--ag-bg-cta-primary)' : 'var(--ag-border-default)',
                background: selected ? 'var(--ag-bg-control-subtle)' : 'transparent',
              }}
            >
              <div className="text-[13px] font-semibold">{option.title}</div>
              <div className="mt-0.5 text-[12px] text-[var(--text-muted)]">{option.text}</div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
