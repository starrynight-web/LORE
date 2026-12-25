"use client"

import { createContext, useContext, useState } from "react"

import type { MarketCode } from "@/lib/pricing-currency"

type PricingCurrencyContextValue = {
  currency: MarketCode
  setCurrency: (currency: MarketCode) => void
}

const PricingCurrencyContext = createContext<PricingCurrencyContextValue>({
  currency: "USD",
  setCurrency: () => {},
})

export function PricingCurrencyProvider({ children }: { children: React.ReactNode }) {
  const [currency, setCurrency] = useState<MarketCode>("USD")
  return (
    <PricingCurrencyContext.Provider value={{ currency, setCurrency }}>
      {children}
    </PricingCurrencyContext.Provider>
  )
}

export function usePricingCurrency() {
  return useContext(PricingCurrencyContext)
}

export function CurrencyToggle() {
  const { currency, setCurrency } = usePricingCurrency()

  return (
    <div
      className="inline-flex items-center gap-1 p-1.5 rounded-full"
      style={{
        background: "var(--card)",
        border: "1px solid var(--border-strong)",
        boxShadow: "var(--lore-card-shadow)",
      }}
      role="group"
      aria-label="Market pricing region"
    >
      <button
        type="button"
        onClick={() => setCurrency("USD")}
        aria-pressed={currency === "USD"}
        className="rounded-full px-3.5 py-1.5 text-xs sm:text-sm font-semibold transition-all whitespace-nowrap"
        style={{
          background: currency === "USD" ? "var(--lore-lavender-active)" : "transparent",
          color: currency === "USD" ? "#ffffff" : "var(--muted-foreground)",
        }}
      >
        Global · USD $
      </button>
      <button
        type="button"
        onClick={() => setCurrency("BDT")}
        aria-pressed={currency === "BDT"}
        className="rounded-full px-3.5 py-1.5 text-xs sm:text-sm font-semibold transition-all whitespace-nowrap"
        style={{
          background: currency === "BDT" ? "var(--lore-lavender-active)" : "transparent",
          color: currency === "BDT" ? "#ffffff" : "var(--muted-foreground)",
        }}
      >
        BD · BDT ৳
      </button>
    </div>
  )
}
