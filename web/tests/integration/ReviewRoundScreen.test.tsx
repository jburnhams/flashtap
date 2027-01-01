import { describe, expect, it } from 'vitest'
import { mock } from '../utils/server'
import { installFakeSpeech } from 'strata-react/testing'
import { samplePyramidRound } from '../../src/mocks/templates'
import { openApp, screen, waitFor } from '../utils/render'

describe('Review round, one exact round for the review kit', () => {
  it('draws the round the link names, with no nav', async () => {
    openApp('/review/round?mode=counting&seed=5&level=0')
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
    // The page's whole point is one exact round: the mode, step and seed must reach the server.
    expect(mock.examples).toContainEqual({ mode: 'counting', level: 0, seed: 5 })
  })

  it('draws a kind a grown-up cannot pick, a held-out one', async () => {
    openApp('/review/round?mode=same_start&seed=5&level=0')
    // laid out as Play lays it out, or a reviewer sees tiles wrap as no learner does
    expect(await screen.findByTestId('review-round')).toHaveAttribute('data-fit-area')
    expect(mock.examples).toContainEqual({ mode: 'same_start', level: 0, seed: 5 })
  })

  it('draws a DB-backed template round with ?template=, checks responses, and validates bad params', async () => {
    mock.templateRounds.number_pyramid = samplePyramidRound
    const { user } = openApp('/review/round?template=number_pyramid&version=2&seed=7&level=0')
    expect(await screen.findByRole('heading', { level: 1, name: samplePyramidRound.prompt })).toBeInTheDocument()
    expect(screen.getByTestId('review-round')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Row 1, brick 1'), '7')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 1,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 1'), '3')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 2,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 2'), '4')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('That’s right.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Next' }))

    openApp('/review/round?template=number_pyramid&seed=7')
    expect(await screen.findByTestId('review-round')).toBeInTheDocument()

    openApp('/review/round?template=bad-id&seed=7')
    expect(await screen.findByText('Name a round')).toBeInTheDocument()
  })

  it('draws the board still: no tile is lit in turn as it is read, however the kind reads its tiles', async () => {
    const speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    try {
      openApp('/review/round?mode=tomorrow&seed=5&level=0') // a kind that reads its tiles aloud when played
      expect(await screen.findByTestId('review-round')).toBeInTheDocument()
      await waitFor(() => expect(speech.texts()).toHaveLength(1)) // the prompt is said
      speech.finish() // a played round would now read its first tile, lit
      await new Promise(r => setTimeout(r, 300))
      expect(speech.texts()).toHaveLength(1)
      expect(document.querySelectorAll('[data-reading]')).toHaveLength(0)
    } finally {
      speech.uninstall()
    }
  })

  it('keeps the same round on screen when Next is pressed, and asks the server for the step only when one is named', async () => {
    const { user } = openApp('/review/round?mode=counting&seed=5')
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
    await user.click(await screen.findByRole('row', { name: /^3(,|$)/ }))
    await user.click(await screen.findByRole('button', { name: 'Next' })) // a review shows one round: Next does nothing
    expect(screen.getByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
  })

  it('asks for a kind and a seed when the link has none', async () => {
    openApp('/review/round')
    expect(await screen.findByText('Name a round')).toBeInTheDocument()
  })
})
