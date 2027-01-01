import { describe, expect, it, vi } from 'vitest'
import { http, HttpResponse } from 'msw'
import { learnersError, nextUnreachable } from '../../src/mocks/handlers'
import { openApp, screen } from '../utils/render'
import { mock, server } from '../utils/server'
import { RIGHT_CEILING, rightFrom, roundsFrom } from '../../src/screens/BreakScreen'

const FOX = 'a'.repeat(32)
const tile = (word: string) => new RegExp(`^${word}(,|$)`)
const over = (n: string) => screen.findByRole('heading', { name: new RegExp(`^Played ${n}$`) })

describe('Break, Play inside another app', () => {
  it('plays the rounds chosen for the learner, with no nav, and ends after the rounds asked for', async () => {
    const { user } = openApp(`/break?learner=${FOX}&rounds=1`)
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: 'Kind of round' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: tile('3') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await over('1\\sround')).toBeInTheDocument()
    expect(screen.getByText(/Back to what you were watching/)).toBeInTheDocument()
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
    expect(mock.attempts[0]).toMatchObject({ learner_id: FOX, asked: 'next' })
  })

  it('counts a round once when Next is pressed again while the reply to its answer is still out', async () => {
    let land = () => {}
    const landed = new Promise<void>(resolve => { land = resolve })
    server.use(http.post('*/api/attempts', async () => {
      await landed
      return HttpResponse.json({ event_id: 'x', first_correct: true, duplicate: false })
    }))
    const { user } = openApp(`/break?learner=${FOX}&rounds=2`)
    try {
      await user.click(await screen.findByRole('row', { name: tile('3') }))
      await user.click(screen.getByRole('button', { name: 'Next' }))
      await user.click(screen.getByRole('button', { name: 'Next' }))
      expect(await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' }, { timeout: 4000 })).toBeInTheDocument()
      expect(screen.queryByRole('heading', { name: /^Played/ })).not.toBeInTheDocument()
    } finally {
      land()
    }
  })

  it('ends on right first answers when the link asks for them, however few rounds that took', async () => {
    const { user } = openApp(`/break?learner=${FOX}&mode=matching&right=2`)
    for (const n of [1, 2]) {
      await user.click(await screen.findByRole('row', { name: tile('cow') }))
      await user.click(screen.getByRole('button', { name: 'Next' }))
      if (n < 2) await vi.waitFor(() => expect(screen.queryByRole('button', { name: 'Next' })).not.toBeInTheDocument())
    }
    expect(await over('2\\srounds')).toBeInTheDocument()
  })

  it('does not count a round missed first time, and stops at the ceiling', async () => {
    const { user } = openApp(`/break?learner=${FOX}&mode=matching&right=1&rounds=2`)
    for (const n of [1, 2]) {
      await user.click(await screen.findByRole('row', { name: tile('duck') }))
      await user.click(screen.getByRole('row', { name: tile('cow') }))
      await user.click(screen.getByRole('button', { name: 'Next' }))
      if (n < 2) await vi.waitFor(() => expect(screen.queryByRole('button', { name: 'Next' })).not.toBeInTheDocument())
    }
    expect(await over('2\\srounds')).toBeInTheDocument()
  })

  it('reads how many right the link asks for, and gives such a break six rounds at most', () => {
    expect([rightFrom('3'), rightFrom(''), rightFrom('0'), rightFrom('x'), rightFrom('1.5')]).toEqual([3, 0, 0, 0, 0])
    expect(RIGHT_CEILING).toBe(6)
    expect([roundsFrom('abc', RIGHT_CEILING), roundsFrom('0', RIGHT_CEILING), roundsFrom('4', RIGHT_CEILING), roundsFrom('')]).toEqual([6, 6, 4, 3])
  })

  it('ends when the engine offers a break or ends the session', async () => {
    mock.plan = ['break']
    openApp(`/break?learner=${FOX}`)
    expect(await over('0\\srounds')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Keep playing' })).not.toBeInTheDocument()
    mock.plan = ['matching', 'end']
    const { user } = openApp(`/break?learner=${FOX}&rounds=5`)
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await over('1\\sround')).toBeInTheDocument()
  })

  it('counts kept rounds played while the engine cannot be reached', async () => {
    const { user } = openApp(`/break?learner=${FOX}&rounds=2`)
    await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })
    await vi.waitFor(() => expect(mock.keptRequests).toEqual([8]))
    server.use(nextUnreachable)
    await user.click(screen.getByRole('row', { name: tile('3') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByText(/one kept on this device/)).toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: tile('3') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await over('2\\srounds')).toBeInTheDocument()
  })

  it('plays one kind of round, for nobody, when the link names a kind and no learner', async () => {
    const { user } = openApp('/break?mode=matching&rounds=1')
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await over('1\\sround')).toBeInTheDocument()
    expect(mock.attempts).toEqual([])
  })

  it('records one kind of round for the learner named', async () => {
    const { user } = openApp(`/break?learner=${FOX}&mode=matching&rounds=1`)
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await over('1\\sround')).toBeInTheDocument()
    await vi.waitFor(() => expect(mock.attempts).toHaveLength(1))
    expect(mock.attempts[0]).toMatchObject({ learner_id: FOX, asked: 'matching' })
  })

  it('shows the learner’s running score, the same one Play shows, and goes on by itself as Play does', async () => {
    mock.settings = { ...mock.settings, next_after: 1 }
    const { user } = openApp(`/break?learner=${FOX}&mode=matching&rounds=1`)
    const score = () => screen.getByRole('list', { name: 'Score' }).textContent
    await vi.waitFor(() => expect(score()).toBe('12 right3 wrong'))
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(score()).toBe('13 right3 wrong')
    expect(await over('1\\sround')).toBeInTheDocument() // no tap on Next: it counted down
  })

  it('ends by itself when the last round asks how it was and no face is tapped', async () => {
    mock.settings = { ...mock.settings, next_after: 1, rate_every: 1 }
    const { user } = openApp(`/break?learner=${FOX}&mode=matching&rounds=1`)
    await user.click(await screen.findByRole('row', { name: tile('cow') }))
    expect(await screen.findByRole('heading', { name: 'How was the last round?' }, { timeout: 3000 })).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: /^Played 1\sround$/ }, { timeout: 9000 })).toBeInTheDocument()
    expect(mock.ratings).toEqual([])
  }, 15_000)

  it('shows no score for nobody', async () => {
    openApp('/break?mode=matching')
    await screen.findByRole('row', { name: tile('cow') })
    expect(screen.queryByRole('list', { name: 'Score' })).not.toBeInTheDocument()
  })

  it('says what is missing from the link', async () => {
    openApp('/break')
    expect(await screen.findByText('Choose who is playing')).toBeInTheDocument()
    openApp(`/break?learner=${'f'.repeat(32)}`)
    expect(await screen.findByText('No such learner')).toBeInTheDocument()
  })

  it('says when the learners cannot be read', async () => {
    server.use(learnersError)
    openApp(`/break?learner=${FOX}`)
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })
})
