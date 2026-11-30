// The player's route tree, shared by its entry (main.tsx) and its tests: one screen, at every path, since the Worker
// serves this page for any path it does not answer itself.
import type { RouteObject } from 'react-router'
import { PlayerScreen } from './PlayerScreen'

export const routes: RouteObject[] = [{ path: '*', element: <PlayerScreen /> }]
