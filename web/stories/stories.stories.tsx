import type { Meta, StoryObj } from '@storybook/react-vite'
import { storiesEmpty, storiesError, storiesLoading } from '../src/mocks/handlers'
import { AppAt } from './app-at'

const meta = {
  title: 'Screens/Stories',
  render: () => <AppAt route="/stories" />,
  tags: ['visual-wide'],
} satisfies Meta
export default meta
type Story = StoryObj<typeof meta>

/** The stories, the ones that need a pick first. */
export const List: Story = {}
export const Loading: Story = { beforeEach: ({ msw }) => msw.use(storiesLoading) }
export const NoStories: Story = { beforeEach: ({ msw }) => msw.use(storiesEmpty) }
export const ServerError: Story = { beforeEach: ({ msw }) => msw.use(storiesError) }
/** One story: three candidates, the machine's best in use, a candidate opened to read. */
export const Candidates: Story = { render: () => <AppAt route="/stories/red-hen?open=1" /> }
export const ListPhone: Story = { tags: ['visual-phone'] }
export const CandidatesPhone: Story = { tags: ['visual-phone'], render: () => <AppAt route="/stories/red-hen" /> }
