import { PricingCurrencyProvider } from "@/components/pricing-currency-toggle"

export default function PricingLayout({ children }: { children: React.ReactNode }) {
  return <PricingCurrencyProvider>{children}</PricingCurrencyProvider>
}
