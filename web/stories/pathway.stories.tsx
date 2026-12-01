import type { Meta, StoryObj } from '@storybook/react-vite'
import { pathwayEmpty, pathwayError, pathwayLoading } from '../src/mocks/handlers'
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
export const Loading: Story = { beforeEach: ({ msw }) => msw.use(pathwayLoading) }
export const NothingToShow: Story = { beforeEach: ({ msw }) => msw.use(pathwayEmpty) }
export const ServerError: Story = { beforeEach: ({ msw }) => msw.use(pathwayError) }
export const Phone: Story = { tags: ['visual-phone'] }
