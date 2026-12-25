import type { Metadata } from "next"

import { TeamPricingPage } from "@/components/team-pricing-page"

export const metadata: Metadata = {
  title: "Lore Team Pricing — Free Local, Future Managed Cloud",
  description:
    "Lore Team is free forever when self-hosted locally. View future managed cloud pricing with zero credit overages.",
}

export default function TeamPricingRoute() {
  return <TeamPricingPage />
}
