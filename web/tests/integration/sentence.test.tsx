import { createElement } from 'react'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { Board, type Round } from '../../play'
import { rounds } from '../../src/mocks/fixtures'

const piece = rounds.order.pieces[0]!
const texts: Record<string, string> = { t0: 'dog', t1: 'the', capital: 'Aa', stop: '.' }
const round: Round = {
  ...rounds.order,
  prompt: 'Build the sentence you hear.',
  builder: { capital: true, stop: true },
  ring: null,
  read_aloud: false,
  show: '',
  tries: 1,
  pieces: Object.entries(texts).map(([id, word]) => ({ ...piece, id, word, picture: '', caption: '', drawing: null })),
  places: ['capital', 't1', 't0', 'stop'].map((id, i) => ({ ...rounds.order.places[0]!, id: `slot-${i}`, word: `word ${i + 1}`, picture: '', takes: [id], holds: 1 })),
}

describe('Build a sentence', () => {
  it('puts the word, capital and full stop tiles in their slots and checks them', async () => {
    const user = userEvent.setup()
    const answered = vi.fn()
    render(createElement(Board, { round, onNext: () => undefined, onAnswered: answered }))
    for (const [i, name] of ['capital letter', 'the', 'dog', 'full stop'].entries()) {
      await user.click(screen.getByRole('button', { name: new RegExp(`^${name}`, 'i') }))
      await user.click(screen.getByRole('button', { name: new RegExp(`in word ${i + 1}$`) }))
    }
    await user.click(screen.getByRole('button', { name: /check/i }))
    expect(answered).toHaveBeenCalled()
    expect(answered.mock.calls[0]![0]).toMatchObject({ outcome: 'right' })
  })
})
