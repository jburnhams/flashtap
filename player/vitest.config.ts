// The player's tests run in Node: the rule, sign-in and journey modules directly, and the Worker itself in workerd
// through Miniflare with a real local D1 and R2 (tests/worker.test.ts), as `wrangler dev` would run it.
import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: {
    include: ['tests/**/*.test.ts'],
    testTimeout: 30_000,
    hookTimeout: 120_000,
  },
})
