// The Flashtap player's page (web/player/), served by player/mocks.ts as its Worker would: signed out, playing, and
// signed in with nothing to play yet. Choosing a password needs a tap and is in tests/integration/PlayerScreen.test.tsx.
import type { Meta, StoryObj } from '@storybook/react-vite'
import { useState } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { nothingYet, playerHandlers, resetPlayerMock, signedIn } from '../player/mocks'
import { routes } from '../player/routes'

function PlayerAt() {
  const [router] = useState(() => createMemoryRouter(routes, { initialEntries: ['/'] }))
  return <RouterProvider router={router} />
}

const meta = {
  title: 'Screens/Player',
  render: () => <PlayerAt />,
  tags: ['visual-phone'], // the player is played on a phone or tablet
  beforeEach: ({ msw }) => {
    resetPlayerMock()
    msw.use(...playerHandlers)
  },
} satisfies Meta
export default meta
type Story = StoryObj<typeof meta>

export const SignIn: Story = {}
export const Playing: Story = { beforeEach: ({ msw }) => msw.use(signedIn) }
export const PlayingWide: Story = { tags: ['visual-wide'], beforeEach: ({ msw }) => msw.use(signedIn) }
export const NothingYet: Story = { beforeEach: ({ msw }) => msw.use(nothingYet) }
