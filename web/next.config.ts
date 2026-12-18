import type { NextConfig } from "next";

const port = process.env.LORE_API_PORT || "7421";
const demoMode = process.env.NEXT_PUBLIC_DEMO_MODE === "true";
const basePath = process.env.NEXT_PUBLIC_BASE_PATH || "";

const nextConfig: NextConfig = {
  ...(demoMode ? {} : { output: "standalone" as const }),
  ...(basePath ? { basePath } : {}),
  allowedDevOrigins: ["127.0.0.1"],
  experimental: {
    optimizePackageImports: ["lucide-react"],
  },
  async rewrites() {
    if (demoMode) return [];
    return [
      {
        source: "/api/:path*",
        destination: `http://127.0.0.1:${port}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
