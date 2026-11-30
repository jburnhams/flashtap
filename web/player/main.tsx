// The Flashtap player's page (docs/player.md): a second build of web/ (vite.player.config.ts) over the play UI
// Flashtap draws its own rounds with, served by the player's Worker. Faces, stylesheet and providers as web/src/main.tsx.
import '@fontsource/andika/400.css'
import '@fontsource/andika/700.css'
import 'twemoji-colr-font/twemoji.css'
import './app.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router'
import { appBase, StrataQueryProvider, ThemeProvider } from 'strata-react'
import { routes } from './routes'

const router = createBrowserRouter(routes, { basename: appBase() || '/' })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <StrataQueryProvider>
        <RouterProvider router={router} />
      </StrataQueryProvider>
    </ThemeProvider>
  </StrictMode>,
)
