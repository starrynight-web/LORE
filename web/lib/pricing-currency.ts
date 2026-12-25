export type MarketCode = "USD" | "BDT"

export type MarketPricingConfig = {
  code: MarketCode
  label: string
  zero: string
  teamAnnualSeat: string
  teamMonthlySeat: string
  teamAnnualFloor: string
  teamMonthlyFloor: string
  enterpriseFloor: string
  enterpriseAcv: string
  addonOcr: string
  addonCompliance: string
  addonOnboarding: string
  marketNote: string
}

export const MARKET_PRICING: Record<MarketCode, MarketPricingConfig> = {
  USD: {
    code: "USD",
    label: "Global (USD $)",
    zero: "$0",
    teamAnnualSeat: "$15",
    teamMonthlySeat: "$19",
    teamAnnualFloor: "$75",
    teamMonthlyFloor: "$95",
    enterpriseFloor: "$25,000+",
    enterpriseAcv: "$45K–$75K",
    addonOcr: "$5,000–$10,000 / yr",
    addonCompliance: "$5,000–$15,000 / yr",
    addonOnboarding: "$5,000–$25,000 one-time",
    marketNote:
      "Global list pricing benchmarked against 2025–2026 AI search, agent memory & governance competitors (Glean, Onyx, Dust, Context7).",
  },
  BDT: {
    code: "BDT",
    label: "Bangladesh (BDT ৳)",
    zero: "৳0",
    teamAnnualSeat: "৳490",
    teamMonthlySeat: "৳650",
    teamAnnualFloor: "৳2,450",
    teamMonthlyFloor: "৳3,250",
    enterpriseFloor: "৳6,00,000+",
    enterpriseAcv: "৳10L–৳18L",
    addonOcr: "৳1,50,000–৳3,00,000 / yr",
    addonCompliance: "৳1,50,000–৳4,00,000 / yr",
    addonOnboarding: "৳1,50,000–৳6,00,000 one-time",
    marketNote:
      "Bangladesh local market pricing (PPP-adjusted vs. BD cloud SaaS ৳500–৳1,000/seat/mo, enterprise AMC 15–20%, and local OCR benchmarks). Published BDT rates exclude 15% VAT.",
  },
}

// Legacy alias kept to avoid breaking external imports
export type CurrencyCode = MarketCode
