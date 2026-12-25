"use client"

import { PageHero } from "@/components/page-hero"
import { Card } from "@/components/ui/card"

export default function SkillsPlaceholderPage() {
  return (
    <>
      <PageHero
        title="Skills Library"
        subtitle="Inspect SkillSpector governance scores, draft status, and approved skills."
      />
      <Card className="p-5 text-[13px] text-muted-foreground">
        Skills Library page coming in Prompt 5.
      </Card>
    </>
  )
}
