import type { Metadata } from "next"

import { EnterprisePricingPage } from "@/components/enterprise-pricing-page"

export const metadata: Metadata = {
  title: "LORE Enterprise Pricing — Free Self-Hosted, Future Managed Cloud & SLA",
  description:
    "LORE Enterprise is free when configured and self-hosted locally. View future managed cloud, sovereign SLA, and add-on pack pricing.",
}

export default function EnterprisePricingRoute() {
  return <EnterprisePricingPage />
}
