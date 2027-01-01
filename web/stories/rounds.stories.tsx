import type { Meta, StoryObj } from '@storybook/react-vite'
import { madeRoundsEmpty, madeRoundsError, madeRoundsLoading, nightDone, nightFailed, mock, rebuildGoing, withdrawnRounds } from '../src/mocks/handlers'
import { AppAt } from './app-at'

const meta = {
  title: 'Screens/Rounds',
  render: () => <AppAt route="/rounds" />,
  tags: ['visual-wide'],
} satisfies Meta
export default meta
type Story = StoryObj<typeof meta>

/** Tomorrow's rounds: the template on watch first, each with its marks, its review and a way to withdraw it. */
export const List: Story = {}
export const Loading: Story = { beforeEach: ({ msw }) => msw.use(madeRoundsLoading) }
export const NothingMade: Story = { beforeEach: ({ msw }) => msw.use(madeRoundsEmpty) }
export const ServerError: Story = { beforeEach: ({ msw }) => msw.use(madeRoundsError) }
/** How the night went, above the list. */
export const NightDone: Story = { beforeEach: ({ msw }) => msw.use(nightDone) }
/** A set fell short: the reason is here, and the set before stays in play. */
export const NightFailed: Story = { beforeEach: ({ msw }) => msw.use(nightFailed) }
/** A rebuild by hand while it runs. */
export const Making: Story = { beforeEach: ({ msw }) => msw.use(rebuildGoing) }
/** What the review withdrew, under the list: why, and a way to put a good one back. */
export const WithdrawnByReview: Story = { beforeEach: () => { mock.withdrawnRounds = structuredClone(withdrawnRounds) } }
export const WithdrawnPhone: Story = { tags: ['visual-phone'], beforeEach: () => { mock.withdrawnRounds = structuredClone(withdrawnRounds) } }
export const Phone: Story = { tags: ['visual-phone'] }
