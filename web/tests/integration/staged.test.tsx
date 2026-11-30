import { afterEach, describe, expect, it } from 'vitest'
import { installFakeSpeech } from 'strata-react/testing'
import { sameSound } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, waitFor, within } from '../utils/render'

// A question set out in steps (0.44.0; the owner, 2026-11-30: "explain the premise in a couple of steps, then reveal
// choices"): Same first sound names its picture and says its first sound, and only then shows the pictures to pick from.

describe('A question set out in steps', () => {
  let speech: ReturnType<typeof installFakeSpeech>
  afterEach(() => speech.uninstall())

  it('shows its steps and holds the pictures back until the question is said', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    server.use(sameSound)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'This is a fork. Listen to how fork starts.' })).toBeInTheDocument()
    const held = () => document.querySelector('[data-staged]')
    expect(held()).not.toBeNull()
    expect(held()?.className).toContain('invisible')
    // everything said in turn: the steps, the sound, the question
    await waitFor(() => {
      speech.finish()
      expect(screen.getByRole('heading', { level: 1, name: 'What starts with the same sound as fork?' })).toBeInTheDocument()
    })
    expect(held()).toBeNull()
    const grid = screen.getByRole('grid', { name: 'Choices' })
    await user.click(within(grid).getByRole('row', { name: /^fire/ }))
    expect(within(screen.getByRole('row', { name: /^fire/ })).getByText('Right')).toBeInTheDocument()
  })
})
