"use client"

import { PageHero } from "@/components/page-hero"
import { Card } from "@/components/ui/card"

export default function PlaygroundPlaceholderPage() {
  return (
    <>
      <PageHero
        title="Agent playground"
        subtitle="Run a governed context call against the in-browser Team sandbox."
      />
      <Card className="p-5 text-[13px] text-muted-foreground">
        Playground parity view is queued for Prompt 4. Use Boundary lab under Orchestration in the meantime.
      </Card>
    </>
  )
}
