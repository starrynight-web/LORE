"use client"

import { ThemeProvider as NextThemesProvider, useTheme } from "next-themes"
import { useEffect } from "react"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"

function LegacyThemeMigration() {
  const { setTheme } = useTheme()

  useEffect(() => {
    try {
      const legacy = window.localStorage.getItem("lore_theme")
      if (legacy === "dark" || legacy === "light") {
        setTheme(legacy)
      }
      if (legacy !== null) {
        window.localStorage.removeItem("lore_theme")
      }
    } catch {
      // ignore storage errors
    }
  }, [setTheme])

  return null
}

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const defaultTheme = process.env.NEXT_PUBLIC_DEMO_MODE === "true" ? "dark" : "system"

  return (
    <NextThemesProvider attribute="class" defaultTheme={defaultTheme} enableSystem>
      <LegacyThemeMigration />
      <TooltipProvider>
        {children}
        <Toaster />
      </TooltipProvider>
    </NextThemesProvider>
  )
}
