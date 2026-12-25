"use client"

import { PageHero } from "@/components/page-hero"
import { Card } from "@/components/ui/card"

export default function DecisionsPlaceholderPage() {
  return (
    <>
      <PageHero
        title="Decisions"
        subtitle="Replay governed routing receipts and boundary verdicts."
      />
      <Card className="p-5 text-[13px] text-muted-foreground">
        Decisions replay page coming in Prompt 5.
      </Card>
    </>
  )
}
