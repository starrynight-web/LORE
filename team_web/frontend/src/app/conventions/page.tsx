"use client"

import { PageHero } from "@/components/page-hero"
import { Card } from "@/components/ui/card"

export default function ConventionsPlaceholderPage() {
  return (
    <>
      <PageHero
        title="Conventions"
        subtitle="Team-wide engineering rules attached to context routing."
      />
      <Card className="p-5 text-[13px] text-muted-foreground">
        Conventions page coming in Prompt 5.
      </Card>
    </>
  )
}
