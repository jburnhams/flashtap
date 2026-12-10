import { describe, expect, it } from 'vitest'
import { rounds } from '../../src/mocks/fixtures'
import { framesAndNumbersRound } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen } from '../utils/render'

// Frames and numbers (0.74.0): ten frames to put with their numerals. The pieces are drawn frames, named by how many
// counters they hold, and the round is answered by moving them. The tap kinds of the same change are in early.test.tsx.

const piece = (name: RegExp) => screen.getByRole('button', { name })

describe('Frames and numbers', () => {
  it('puts each frame with its numeral and takes the right arrangement', async () => {
    server.use(framesAndNumbersRound)
    const { user } = openApp('/')
    await screen.findByRole('heading', { level: 1, name: rounds.frames_and_numbers.prompt })
    for (const p of rounds.frames_and_numbers.places) {
      const n = p.id.replace('number', '')
      await user.click(piece(new RegExp(`^${n} counters?`)))
      await user.click(piece(new RegExp(`^Put ${n} counters? in ${n}`)))
    }
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByText('That’s right.')).toBeInTheDocument()
  })
})
