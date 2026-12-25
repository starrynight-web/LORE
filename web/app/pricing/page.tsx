import type { Metadata } from "next"

import { PricingPage } from "@/components/pricing-page"

export const metadata: Metadata = {
  title: "Pricing — LORE",
  description:
    "Open-core distribution, zero-LLM governance cost, and predictable pricing — from free MIT Lore Solo to managed Team and air-gapped Enterprise.",
}

export default function PricingRoute() {
  return <PricingPage />
}
