import type { Meta, StoryObj } from '@storybook/react-vite'
import { gameOffered, gameStarted } from '../src/mocks/fixtures'
import { mock } from '../src/mocks/handlers'
import { FOX, OWL } from '../src/mocks/learners'
import { AppAt } from './app-at'

/** A device that can draw games, whatever the browser the stories run in. */
const canDraw = () => Object.defineProperty(navigator, 'gpu', { configurable: true, value: { requestAdapter: () => Promise.resolve({}) } })

const meta = { title: 'Screens/Games', tags: ['visual-wide'] } satisfies Meta
export default meta
type Story = StoryObj<typeof meta>

const play = () => <AppAt route={`/?mode=next&learner=${FOX}`} />

/** Some way into a session: a longer game, or more rounds. */
export const Offered: Story = { render: play, beforeEach: () => { canDraw(); mock.game = { seq: 0, play: gameOffered } } }
export const OfferedPhone: Story = { ...Offered, tags: ['visual-phone'] }
/** The game's own page fills the frame; here it is empty. */
export const Playing: Story = { render: play, beforeEach: () => { canDraw(); mock.game = { seq: 0, play: { ...gameOffered, ...gameStarted } } } }
/** The learner's page: the level each game is on, and opening one now. */
export const Standings: Story = { render: () => <AppAt route={`/learners/${FOX}?show=games`} /> }
export const NoGames: Story = { render: () => <AppAt route={`/learners/${OWL}?show=games`} />, beforeEach: () => { mock.games = [] } }
