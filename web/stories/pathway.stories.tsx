import type { Meta, StoryObj } from '@storybook/react-vite'
import { learnersError, overlayError, overlayLoading, pathwayEmpty, pathwayError, pathwayLoading } from '../src/mocks/handlers'
import { AppAt } from './app-at'

const meta = {
  title: 'Screens/Pathway',
  render: () => <AppAt route="/pathway" />,
  tags: ['visual-wide'],
} satisfies Meta
export default meta
type Story = StoryObj<typeof meta>

export const Bands: Story = {}
/** A kind opened in place: a real round of it, with the step to look at and another one. */
export const ExampleOpen: Story = { render: () => <AppAt route="/pathway?open=counting" /> }
/** Fox and Owl laid over the bands: how each skill stands for them, their step, and the band each has reached. */
export const LearnersOver: Story = { render: () => <AppAt route="/pathway?learners=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa,bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb" /> }
export const LearnersLoading: Story = { render: () => <AppAt route="/pathway?learners=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" />, beforeEach: ({ msw }) => msw.use(overlayLoading) }
export const LearnersFailed: Story = { render: () => <AppAt route="/pathway?learners=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" />, beforeEach: ({ msw }) => msw.use(overlayError) }
export const Loading: Story = { beforeEach: ({ msw }) => msw.use(pathwayLoading) }
export const NothingToShow: Story = { beforeEach: ({ msw }) => msw.use(pathwayEmpty) }
export const ServerError: Story = { beforeEach: ({ msw }) => msw.use(pathwayError) }
export const Phone: Story = { tags: ['visual-phone'] }
export const LearnersUnreadable: Story = { beforeEach: ({ msw }) => msw.use(learnersError) }
