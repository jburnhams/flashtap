import type { Meta, StoryObj } from '@storybook/react-vite'
import { kindError, kindLoading, kindsEmpty, kindsError, kindsLoading, mock } from '../src/mocks/handlers'
import { sampleTrialQueue } from '../src/mocks/templates'
import { AppAt } from './app-at'

const meta = {
  title: 'Screens/Kinds',
  render: () => <AppAt route="/kinds" />,
  tags: ['visual-wide'],
} satisfies Meta
export default meta
type Story = StoryObj<typeof meta>

export const List: Story = {}
/** Active WIP-capped canary trials, provenance badges, easiest-first queue, and 1-click rollback. */
export const CanaryTrials: Story = {
  beforeEach: () => {
    mock.templateTrials = structuredClone(sampleTrialQueue)
  },
}
/** A draft kind opened: the draft banner, a round to play at each step, and its details. */
export const DraftKind: Story = { render: () => <AppAt route="/kinds/give" /> }
/** A kind in use: how often it has been played at each step, and how it went. */
export const LiveKind: Story = { render: () => <AppAt route="/kinds/matching?step=2" /> }
/** Review mode: stepping through the drafts only. */
export const Review: Story = { render: () => <AppAt route="/kinds/give?review=1" /> }
export const Loading: Story = { beforeEach: ({ msw }) => msw.use(kindsLoading) }
export const NothingToShow: Story = { beforeEach: ({ msw }) => msw.use(kindsEmpty) }
export const ServerError: Story = { beforeEach: ({ msw }) => msw.use(kindsError) }
export const KindLoading: Story = { render: () => <AppAt route="/kinds/give" />, beforeEach: ({ msw }) => msw.use(kindLoading) }
export const KindFailed: Story = { render: () => <AppAt route="/kinds/give" />, beforeEach: ({ msw }) => msw.use(kindError) }
export const Phone: Story = { tags: ['visual-phone'] }
