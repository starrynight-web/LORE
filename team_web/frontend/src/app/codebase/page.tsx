"use client"

import { PageHero } from "@/components/page-hero"
import { Card } from "@/components/ui/card"

export default function CodebasePlaceholderPage() {
  return (
    <>
      <PageHero
        title="Codebase map"
        subtitle="Explore project dependency links and per-member boundary verdicts."
      />
      <Card className="p-5 text-[13px] text-muted-foreground">
        Codebase boundary map coming in Prompt 5.
      </Card>
    </>
  )
}
