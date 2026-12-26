import type { NextConfig } from "next"

const nextConfig: NextConfig = {
  // Plain files for Render's free static hosting: no Node server runs.
  output: "export",
  // /session/ becomes the real file session/index.html, which any host can serve.
  trailingSlash: true,
  // `next dev` would write an AGENTS.md into the repo; our rules are in CLAUDE.md.
  agentRules: false,
  turbopack: {
    rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } },
  },
}

export default nextConfig
