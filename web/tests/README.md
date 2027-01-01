# Web tests

Vitest 5, Testing Library, user-event, MSW, and strata-react's test helpers (`strata-react/testing`). Run from `web/`: `npm run test:unit`, `npm run test:integration`, `npm run test:coverage:gate` (unit + integration together, the number CI gates on: floors in `web/coverage-floor.json`, which only ratchet up), `npm run test:coverage:all` (the same run without the gate), `npm run test:coverage` (unit only, informational), `npm run typecheck`, `npm run build`. Screenshots are a separate suite: `npm run test:visual` (below).

## Layout

- `unit/`: node environment, no DOM. Pure functions: URL builders (`api.ts`), the outcome and spoken feedback of a turn and of a checked arrangement (`play/turns.ts`), and that `index.html` inlines Strata's colour-scheme script.
- `integration/`: jsdom. One file per screen (`PlayScreen`, `LearnersScreen`, `LearnerScreen`, `ContentScreen`, `SettingsScreen`) plus `App` for the frame and routing, `reserve` for the rounds kept on the device. Each test opens the app at a URL with `openApp('/settings?tab=appearance')` (`utils/render.tsx`), which renders the app's own route tree (`src/routes.tsx`) through `renderRoutes` from `strata-react/testing`, with a fresh query client (retries off) and ThemeProvider (storage off).
- `utils/`: `server.ts` is the msw server over the app's mock handlers (`src/mocks/handlers.ts`: **every endpoint the app calls needs a handler there**; an unanswered request fails the test). Put the server into another state with the named handlers (`server.use(roundError)`). Speech is recorded by strata-react's `installFakeSpeech()` (`strata-react/testing`; jsdom has none, and it is the one true external): call `uninstall()` after the test. `setup.ts` installs Strata's layout shims so tables and lists measure in jsdom, and the in-memory `localStorage` Node 25+ hides; after each test it lets answers still being sent land, then empties storage (answers waiting, rounds kept) before the mock is reset. `roundUnreachable`, `attemptUnreachable` and `nextUnreachable` drop the connection (`HttpResponse.error()`), as against the 503 of `roundError`. `render.tsx` provides `openApp()`.
- `visual/baselines/`: committed PNGs written by `strata-visual` (see below).

## Conventions

- Test what a user sees: query by role and accessible name, as a person would; no class-name queries, no snapshots.
- One concept per `it`, named as a sentence. Cover the happy path, loading, empty, a server error and the edge values.
- No arbitrary sleeps: `findBy*`, `waitFor`, or fake timers (`vi.useFakeTimers({ shouldAdvanceTime: true })` and `openApp(route, { user: { advanceTimers: vi.advanceTimersByTime } })` to run out the undo window).
- Never mock a module or stub `fetch`: put the server into the state with MSW.
- Copy from strata-react's `format` joins counts with a non-breaking space: match `/^2\sthings$/`, not a typed `"2 things"`.
- A bug found while testing: write `it.todo` or `it.fails`, comment it as a finding, and don't change app behaviour in a test-only change.

## Visual tests

`strata-visual.config.ts` names two targets: every story of the built Storybook (`stories/`, one file per screen, each state set by MSW in the story's `beforeEach`), and the production build's routes at wide and phone sizes, including states reached by a tap (a wrong tile, the right tile with Next). Every shot is taken light and dark. `npm run test:visual` builds both and compares; diffs land in `tests/visual/output/`, which CI uploads as `visual-diffs`. `npm run test:visual:update` rewrites the baselines: look at each diff first and say in the PR which changed and why. Stories tagged `no-visual` need a click to reach their state; `visual-wide` and `visual-phone` pick the viewport.

## Coverage floors

`coverage-floor.json` holds the floors of `npm run test:coverage:gate` (lines, statements, functions, branches). After CI is green, raise them to the new totals; never lower them. `src/mocks/` (the test double) and `src/main.tsx` are outside the measurement.

## Coverage status

| File | % Lines | Status | Notes |
|---|---|---|---|
| `src/api.ts` | 100 | done | unit/logic.test.ts and every integration test |
| `src/routes.tsx` | 100 | done | integration/App.test.tsx |
| `src/screens/Layout.tsx`, `NotFoundScreen.tsx` | 100 | done | integration/App.test.tsx |
| `src/screens/GreetingsScreen.tsx` | 100 | done | integration/GreetingsScreen.test.tsx, unit/logic.test.ts |
| `src/screens/LogScreen.tsx` | 100 | done | integration/LogScreen.test.tsx |
| `src/screens/SystemScreen.tsx` | 100 | done | integration/SystemScreen.test.tsx, unit/logic.test.ts |
| `src/screens/SettingsScreen.tsx` | 100 | done | integration/SettingsScreen.test.tsx |
| `src/screens/ContentScreen.tsx` | 100 | done | integration/ContentScreen.test.tsx |
| `src/screens/RoundsScreen.tsx`, `src/NotThis.tsx` | 100 | done | integration/RoundsScreen.test.tsx: the finding and order, a round opened with nothing recorded, Not this with a note, thinking again, a failed withdrawal, empty, loading and error; in Play: not offered off a made set, a tap ignored, a hold, the sum refused and passed |
| `src/screens/LearnersScreen.tsx` | 100 | done | integration/LearnersScreen.test.tsx: list, add (empty and taken nicknames refused), nobody yet, nobody played, server error |
| `src/screens/LearnerScreen.tsx` | 100 | done | integration/LearnerScreen.test.tsx: finding and both estimators, unobserved on All skills, evidence with reasons, strike with Undo and a failed strike, delete behind a confirm (and a failed one), a missing learner |
| `src/screens/PlayScreen.tsx` (recording) | 100 | done | integration/PlayScreen.test.tsx: nothing sent for Nobody; first answer, tries and outcome sent once; a missed round, a round left half done, a placing round's first arrangement; an answer kept while the server is away and sent with Send now; a refused answer listed until dismissed; a kept round played offline, and one refused rather than replaced; learners that cannot load |
| `play/*` (Board, Rounds, turns, talk, voice) | 100 | done | the play UI shared with the Flashtap player, moved from `src/` in 0.40.0 with its tests unchanged: integration/PlayScreen.test.tsx draws every board through Flashtap's Game and planned session; unit/logic.test.ts (turns), talk.test.ts, voice.test.ts |
| `player/*` (the Flashtap player's page: PlayerScreen, source, api) | 100 | done | integration/PlayerScreen.test.tsx against player/mocks.ts: a name claimed with a password, then its journey played (each round asked for once, answers sent in order); a wrong password and Not Fox; nothing to play yet and Sign out; an answer that did not get through sent again before the next round; a refused answer let go; who is signed in unreadable. Stories: Screens/Player |
| `src/reserve.ts` | 100 | done | integration/reserve.test.ts; offline Play in PlayScreen.test.tsx (kept rounds of the chosen kinds, the engine asked again, faces after their answer) |
