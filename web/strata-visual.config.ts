// The visual suite, run by strata-react's own runner (`strata-visual`, from strata-react/visual):
// Playwright Chromium screenshots, light and dark, compared with committed baselines in
// tests/visual/baselines/ by pixelmatch. Two targets:
//
// - storybook: every story of the built Storybook (each screen in each server state);
// - app: the production build served as the Python server would (history fallback), each route at
//   a wide and a phone viewport, with every request answered in Node by the same MSW handlers the
//   jsdom tests use. Route states here are the ones a story cannot reach without a tap: a wrong
//   tile greyed out, the right one found, and a field's error.
//
// `npm run test:visual` builds both and compares; `npm run test:visual:update` writes new
// baselines. Look at a diff in tests/visual/output/ before accepting it.
import { defineVisualConfig } from 'strata-react/visual'
import { handlers, nextRated, nextTemplate, nextWithCue } from './src/mocks/handlers'
import { FOX, OWL } from './src/mocks/learners'
import { sampleCompareRound, samplePatternRound } from './src/mocks/templates'

export default defineVisualConfig({
  storybook: 'storybook-static',
  app: {
    dir: 'dist-visual',
    handlers,
    viewports: ['wide', 'phone'],
    routes: [
      {
        name: 'play',
        path: '/',
        states: {
          ready: [],
          wrong: {
            setup: async page => {
              await page.getByRole('row', { name: 'duck', exact: true }).click()
              await page.getByText('Not this one').waitFor()
            },
          },
          right: {
            setup: async page => {
              await page.getByRole('row', { name: 'cow', exact: true }).click()
              await page.getByRole('button', { name: 'Next' }).waitFor()
            },
          },
        },
      },
      { name: 'counting', path: '/?mode=counting' },
      {
        // Exercise boards filling the screen: a pattern on one line where it can be, and two groups to compare.
        name: 'board',
        path: `/?mode=next&learner=${FOX}`,
        states: {
          pattern: { handlers: nextTemplate(samplePatternRound) },
          compare: { handlers: nextTemplate(sampleCompareRound) },
        },
      },
      {
        // A planned round with its sign beside the question (the server's `cues.py`).
        name: 'cue',
        path: `/?mode=next&learner=${FOX}`,
        states: { sign: [nextWithCue({ sign: 'count', label: 'Count', say: '', known: false, explain: false })] },
      },
      {
        // Play inside another app's frame: no nav, ends after the rounds the link asks for.
        name: 'break',
        path: `/break?learner=${FOX}&rounds=1`,
        states: {
          ready: [],
          over: {
            setup: async page => {
              await page.getByRole('row', { name: '3', exact: true }).click()
              await page.getByRole('button', { name: 'Next' }).click()
              await page.getByText('That’s the break over.', { exact: false }).waitFor()
            },
          },
        },
      },
      {
        // The three faces under a finished round, asked every few rounds (Settings, Sessions).
        name: 'rated',
        path: `/?mode=next&learner=${FOX}`,
        states: {
          faces: {
            handlers: [nextRated],
            setup: async page => {
              await page.getByRole('row', { name: 'cow', exact: true }).click()
              await page.getByRole('button', { name: 'Next' }).click() // the faces have a screen of their own, after the round
              await page.getByRole('heading', { name: 'How was the last round?' }).waitFor()
            },
          },
        },
      },
      {
        name: 'order',
        path: '/?mode=order',
        states: {
          // Every number placed and checked (first and fourth right, second and third not yet; the Check waits for all
          // four in an order), then 4 picked up again.
          checked: {
            setup: async page => {
              for (const [n, where] of [['1', 'first'], ['7', 'second'], ['4', 'third'], ['9', 'fourth']]) {
                await page.getByRole('button', { name: n, exact: true }).click()
                await page.getByRole('button', { name: `Put ${n} in ${where}` }).click()
              }
              await page.getByRole('button', { name: 'Check' }).click()
              await page.getByRole('button', { name: '4', exact: true }).click()
              await page.getByText('Not yet').first().waitFor()
            },
          },
        },
      },
      { name: 'give', path: '/?mode=give' },
      { name: 'learners', path: '/learners' },
      {
        name: 'learner',
        path: `/learners/${FOX}?show=seen`,
        states: {
          seen: [],
          appraisal: { path: `/learners/${FOX}` },
          recent: { path: `/learners/${FOX}?show=recent` },
          evidence: { path: `/learners/${FOX}?show=seen&open=maths.counting.objects` },
          delete: {
            setup: async page => {
              await page.getByRole('button', { name: 'Delete' }).click()
              await page.getByRole('alertdialog').waitFor()
            },
          },
          tell: {
            setup: async page => {
              await page.getByRole('button', { name: 'Say what Fox can do: Count a set of things' }).click()
              await page.getByRole('dialog').waitFor()
            },
          },
        },
      },
      { name: 'pathway', path: '/pathway', states: { bands: [], example: { path: '/pathway?open=counting' }, learners: { path: `/pathway?learners=${FOX},${OWL}` } } },
      { name: 'stories', path: '/stories', states: { needing: { path: '/stories?show=needs_review' }, story: { path: '/stories/red-hen' }, attempt: { path: '/stories/red-hen?open=2' } } },
      {
        // "Not this" on a row: the dialog with its note, which a story cannot reach without a tap.
        name: 'rounds',
        path: '/rounds',
        states: {
          list: [],
          again: {
            setup: async page => {
              await page.getByRole('button', { name: 'Make again', exact: true }).click()
              await page.getByRole('dialog').waitFor()
            },
          },
          asked: {
            setup: async page => {
              await page.getByRole('button', { name: 'Not this odd even, step 1' }).click()
              await page.getByRole('dialog').waitFor()
            },
          },
        },
      },
      { name: 'content', path: '/content', states: { skills: [], curriculum: { path: '/content?tab=curriculum' } } },
      {
        // A sound's Record dialog before a take (recording itself needs a microphone: the jsdom tests use a fake one).
        name: 'sounds',
        path: '/sounds',
        states: {
          list: [],
          record: {
            setup: async page => {
              await page.getByRole('button', { name: 'Record the first sound in pan' }).click()
              await page.getByRole('dialog', { name: 'Record the first sound in pan' }).waitFor()
            },
          },
        },
      },
      { name: 'settings', path: '/settings', states: { play: [], sessions: { path: '/settings?tab=sessions' }, appearance: { path: '/settings?tab=appearance' } } },
    ],
  },
})
