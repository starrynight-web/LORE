import type { NextConfig } from "next"

const dev = process.env.NODE_ENV !== "production"

const nextConfig: NextConfig = {
  allowedDevOrigins: ["127.0.0.1"],
  async rewrites() {
    const solo = (process.env.SOLO_DEMO_ORIGIN || (dev ? "http://127.0.0.1:3000" : "")).replace(/\/$/, "")
    const team = (process.env.TEAM_DEMO_ORIGIN || (dev ? "http://127.0.0.1:3001" : "")).replace(/\/$/, "")
    const enterprise = (process.env.ENTERPRISE_DEMO_ORIGIN || (dev ? "http://127.0.0.1:3002" : "")).replace(/\/$/, "")
    const rules = []
    if (solo) {
      rules.push(
        { source: "/demo/solo", destination: `${solo}/demo/solo` },
        { source: "/demo/solo/:path*", destination: `${solo}/demo/solo/:path*` },
      )
    }
    if (team) {
      rules.push(
        { source: "/demo/team", destination: `${team}/demo/team` },
        { source: "/demo/team/:path*", destination: `${team}/demo/team/:path*` },
      )
    }
    if (enterprise) {
      rules.push(
        { source: "/demo/enterprise", destination: `${enterprise}/demo/enterprise` },
        { source: "/demo/enterprise/:path*", destination: `${enterprise}/demo/enterprise/:path*` },
      )
    }
    return rules
  },
  async redirects() {
    return [
      {
        source: "/enterpriose/:path*",
        destination: "/enterprise/:path*",
        permanent: false,
      },
    ]
  },
}

export default nextConfig

