export function PageHero({
  title,
  subtitle,
  action,
}: {
  title: string
  subtitle?: string
  action?: React.ReactNode
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 className="text-[18px] leading-tight font-semibold tracking-tight text-[var(--ag-text-primary)]">
          {title}
        </h1>
        {subtitle ? (
          <p className="mt-0.5 text-[13px] text-[var(--ag-text-muted)]">{subtitle}</p>
        ) : null}
      </div>
      {action ? <div className="flex flex-wrap items-center gap-2">{action}</div> : null}
    </div>
  )
}
