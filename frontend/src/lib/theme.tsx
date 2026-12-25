'use client';

import React from 'react';
import { ThemeProvider as NextThemesProvider, useTheme as useNextTheme } from 'next-themes';

type Theme = 'light' | 'dark';

interface ThemeContextType {
  theme: Theme;
  setTheme: (theme: Theme) => void;
  toggleTheme: () => void;
}

const isDemoMode = process.env.NEXT_PUBLIC_DEMO_MODE === 'true';

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  return (
    <NextThemesProvider
      attribute="class"
      defaultTheme={isDemoMode ? 'light' : 'dark'}
      enableSystem={!isDemoMode}
      storageKey={isDemoMode ? 'lore_demo_theme' : 'lore_theme'}
      disableTransitionOnChange
    >
      {children}
    </NextThemesProvider>
  );
};

export const useTheme = (): ThemeContextType => {
  const { resolvedTheme, theme: rawTheme, setTheme: setNextTheme } = useNextTheme();
  const effective = resolvedTheme || rawTheme || (isDemoMode ? 'light' : 'dark');
  const current: Theme = effective === 'light' ? 'light' : 'dark';

  const setTheme = (newTheme: Theme) => {
    setNextTheme(newTheme);
    try {
      localStorage.setItem('lore_theme', newTheme);
      localStorage.setItem('lore-theme', newTheme);
    } catch {
      // ignore storage errors
    }
  };

  const toggleTheme = () => {
    setTheme(current === 'light' ? 'dark' : 'light');
  };

  return {
    theme: current,
    setTheme,
    toggleTheme,
  };
};
