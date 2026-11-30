import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// The Flashtap player's page (docs/player.md): a second build of this app, rooted at player/ (its index.html, screen
// and Worker client) over the play UI in play/, written where the player's Worker serves its assets.
// `npm run dev:player` proxies /api and /clips to `wrangler dev` (port 8787) in player/.
export default defineConfig({
  root: 'player',
  base: './',
  plugins: [react(), tailwindcss()],
  build: {
    outDir: '../../player/public',
    emptyOutDir: true,
    chunkSizeWarningLimit: 1000, // as vite.config.ts: one bundle, mostly React, TanStack and Strata
  },
  server: { proxy: { '/api': 'http://127.0.0.1:8787', '/clips': 'http://127.0.0.1:8787' } },
})
