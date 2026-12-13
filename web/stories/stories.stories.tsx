import type { Meta, StoryObj } from '@storybook/react-vite'
import { storiesError, storiesLoading, storiesNone, storyError, storyLoading } from '../src/mocks/handlers'
import { AppAt } from './app-at'

const meta = {
  title: 'Screens/Stories',
  render: () => <AppAt route="/stories" />,
  tags: ['visual-wide'],
} satisfies Meta
export default meta
type Story = StoryObj<typeof meta>

export const Ready: Story = {}
export const NeedingALook: Story = { render: () => <AppAt route="/stories?show=needs_review" /> }
export const NoneWritten: Story = { beforeEach: ({ msw }) => msw.use(storiesNone) }
export const Loading: Story = { beforeEach: ({ msw }) => msw.use(storiesLoading) }
export const ServerError: Story = { beforeEach: ({ msw }) => msw.use(storiesError) }
export const Phone: Story = { tags: ['visual-phone'] }

/** A story with three attempts, the pick not the best one, and a hand change the judge has not read. */
export const OneStory: Story = { render: () => <AppAt route="/stories/red-hen" /> }
export const AnAttemptOpen: Story = { render: () => <AppAt route="/stories/red-hen?open=2" /> }
export const AStoryLoading: Story = { render: () => <AppAt route="/stories/red-hen" />, beforeEach: ({ msw }) => msw.use(storyLoading) }
export const AStoryError: Story = { render: () => <AppAt route="/stories/red-hen" />, beforeEach: ({ msw }) => msw.use(storyError) }

/** The first story waiting for a yes or a no, with its text and questions. */
export const Reviewing: Story = { render: () => <AppAt route="/stories/review" /> }
