import type { Metadata } from "next"

import { SoloPricingPage } from "@/components/solo-pricing-page"

export const metadata: Metadata = {
  title: "Lore Solo Pricing — Always Local, Always Free",
  description:
    "Lore Solo is 100% local-first, MIT-licensed, and free forever — no cloud subscription, no accounts, no telemetry.",
}

export default function SoloPricingRoute() {
  return <SoloPricingPage />
}
