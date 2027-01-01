// The app's route tree, in its own module so the app (main.tsx), the jsdom tests (renderRoutes from
// strata-react/testing) and the stories build their routers from the same objects.
//
// Routes are real paths (/settings?tab=appearance), not #hashes: the server answers every page path
// with the app (src/flashtap/server/app.py), so a reload or a shared link opens that screen.
import { RouteError } from 'strata-react'
import type { RouteObject } from 'react-router'
import { ContentScreen } from './screens/ContentScreen'
import { BreakScreen } from './screens/BreakScreen'
import { Bare, Layout } from './screens/Layout'
import { KindScreen } from './screens/KindScreen'
import { KindsScreen } from './screens/KindsScreen'
import { LearnerScreen } from './screens/LearnerScreen'
import { LearnersScreen } from './screens/LearnersScreen'
import { NotFoundScreen } from './screens/NotFoundScreen'
import { PathwayScreen } from './screens/PathwayScreen'
import { PlayScreen } from './screens/PlayScreen'
import { RoundsScreen } from './screens/RoundsScreen'
import { ReviewRoundScreen } from './screens/ReviewRoundScreen'
import { SettingsScreen } from './screens/SettingsScreen'
import { SoundsScreen } from './screens/SoundsScreen'
import { StoriesScreen } from './screens/StoriesScreen'
import { StoryReviewScreen } from './screens/StoryReviewScreen'
import { StoryScreen } from './screens/StoryScreen'

export const routes: RouteObject[] = [
  // Play inside another app's frame (a video player's break): no nav, ends by telling the parent page.
  { path: 'break', element: <Bare />, children: [{ index: true, element: <BreakScreen /> }] },
  // One exact round on its own, for the round review kit's screenshots (src/flashtap/reviewkit.py).
  { path: 'review/round', element: <Bare />, children: [{ index: true, element: <ReviewRoundScreen /> }] },
  {
    element: <Layout />,
    // a throw outside the shell's own boundaries shows Strata's page, not the router's
    errorElement: <RouteError />,
    children: [
      { index: true, element: <PlayScreen /> },
      { path: 'learners', element: <LearnersScreen /> },
      { path: 'learners/:id', element: <LearnerScreen /> },
      { path: 'pathway', element: <PathwayScreen /> },
      { path: 'kinds', element: <KindsScreen /> },
      { path: 'kinds/:mode', element: <KindScreen /> },
      { path: 'rounds', element: <RoundsScreen /> },
      { path: 'content', element: <ContentScreen /> },
      { path: 'sounds', element: <SoundsScreen /> },
      { path: 'stories', element: <StoriesScreen /> },
      { path: 'stories/review', element: <StoryReviewScreen /> },
      { path: 'stories/:id', element: <StoryScreen /> },
      { path: 'settings', element: <SettingsScreen /> },
      { path: '*', element: <NotFoundScreen /> },
    ],
  },
]
