import { fileURLToPath } from "node:url"

import { defineConfig } from "vitest/config"

// Only pure functions are tested here, so no browser simulation is needed.
export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  test: { include: ["src/**/*.test.ts"] },
})
