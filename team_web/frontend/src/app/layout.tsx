import type { Metadata } from "next";
import "@fontsource-variable/plus-jakarta-sans/wght.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/500.css";
import "@fontsource/ibm-plex-mono/600.css";

import "./globals.css";
import { TeamShell } from "@/components/TeamShell";
import { ThemeProvider } from "@/components/theme-provider";

export const metadata: Metadata = {
  title: "LORE Team Control Plane",
  description:
    "Admin dashboard for task distribution, team boundaries, and contract amendment approval.",
  icons: {
    icon: [
      { url: "/favicon.ico" },
      { url: "/favicon-96x96.png", sizes: "96x96", type: "image/png" },
      { url: "/favicon.svg", type: "image/svg+xml" },
    ],
    apple: [{ url: "/apple-touch-icon.png", sizes: "180x180" }],
  },
  manifest: "/site.webmanifest",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="h-full font-sans antialiased" suppressHydrationWarning>
      <body className="h-full">
        <ThemeProvider>
          <TeamShell>{children}</TeamShell>
        </ThemeProvider>
      </body>
    </html>
  );
}
