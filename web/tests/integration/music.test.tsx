import { act } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { mock, server } from '../utils/server'
import { quickBeat } from '../../src/mocks/handlers'
import { openApp, screen } from '../utils/render'

// Music (0.102.0): a pulse on strata-react's `BeatTap`, sounds on its `PitchLadder` and a row of beats on its
// `StepSequencer`. A pulse's taps are timed and sent as the verdict they make (steady, early or late); a sound is the
// option whose id is its number; a pattern is the option whose id is the steps switched on.

// The taps are timed with the clock, so a test steps a fake one between them instead of waiting on the real one.
const wait = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms) })
afterEach(() => { vi.useRealTimers() })

describe('Tap the beat', () => {
  it('sends "steady" when the taps keep with the beat, and says so', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    server.use(quickBeat)
    const { user } = openApp('/?mode=tap_beat', { user: { advanceTimers: vi.advanceTimersByTime } })
    await screen.findByRole('heading', { level: 1, name: /^Tap along with the beat/ })
    expect(screen.getByRole('button', { name: 'Tap' })).toBeDisabled() // nothing to tap along with yet
    await user.click(screen.getByRole('button', { name: 'Start' }))
    await user.click(screen.getByRole('button', { name: 'Tap' }))
    await wait(200)
    await user.click(screen.getByRole('button', { name: 'Tap' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.getByRole('status')).toHaveTextContent('Your taps kept the beat')
  })

  it('says the taps came late when there are none, and lets the learner start again while the round allows', async () => {
    server.use(quickBeat)
    const { user } = openApp('/?mode=tap_beat')
    await screen.findByRole('heading', { level: 1, name: /^Tap along with the beat/ })
    await user.click(screen.getByRole('button', { name: 'Start' }))
    expect(await screen.findByText(/Your taps came a little late/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Next/ })).toBeNull()
    expect(screen.getByRole('button', { name: 'Start' })).toBeEnabled() // another go
  })

  it('stops after the tries the settings allow', async () => {
    mock.tries = 1
    server.use(quickBeat)
    const { user } = openApp('/?mode=tap_beat')
    await screen.findByRole('heading', { level: 1, name: /^Tap along with the beat/ })
    await user.click(screen.getByRole('button', { name: 'Start' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })

  it('asks how it was once it is right, for a learner whose faces are asked', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    mock.settings = { ...mock.settings, rate_every: 1 }
    server.use(quickBeat)
    const { user } = openApp(`/?mode=tap_beat&learner=${'a'.repeat(32)}`, { user: { advanceTimers: vi.advanceTimersByTime } })
    await screen.findByRole('heading', { level: 1, name: /^Tap along with the beat/ })
    await user.click(screen.getByRole('button', { name: 'Start' }))
    await user.click(screen.getByRole('button', { name: 'Tap' }))
    await wait(200)
    await user.click(screen.getByRole('button', { name: 'Tap' }))
    expect(await screen.findByRole('heading', { name: 'How was that one?' })).toBeInTheDocument()
  })
})

describe('Which sound is higher and louder', () => {
  it('takes the higher sound, after a wrong pick that is marked and can be tried again', async () => {
    const { user } = openApp('/?mode=hear_higher')
    await screen.findByRole('heading', { level: 1, name: 'Listen to the sounds. Which one is higher?' })
    await user.click(screen.getByRole('button', { name: 'Hear sound 1' })) // a sound is heard, not picked
    expect(screen.getByRole('button', { name: /^Pick sound 2/ })).toHaveAccessibleName('Pick sound 2') // no rung to read its height from
    expect(screen.queryByRole('button', { name: /^Next/ })).toBeNull()
    await user.click(screen.getByRole('button', { name: /^Pick sound 2/ })) // the lower one
    expect(screen.queryByRole('button', { name: /^Next/ })).toBeNull()
    await user.click(screen.getByRole('button', { name: /^Pick sound 1/ }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })

  it('does not count a second pick of the same wrong sound as another try', async () => {
    mock.tries = 2
    const { user } = openApp('/?mode=hear_higher')
    await screen.findByRole('heading', { level: 1, name: 'Listen to the sounds. Which one is higher?' })
    await user.click(screen.getByRole('button', { name: /^Pick sound 2/ }))
    await user.click(screen.getByRole('button', { name: /^Pick sound 2/ }))
    expect(screen.queryByRole('button', { name: /^Next/ })).toBeNull() // one try is left
    await user.click(screen.getByRole('button', { name: /^Pick sound 1/ }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })

  it('shows the louder sound as the answer when the tries run out', async () => {
    mock.tries = 1
    const { user } = openApp('/?mode=hear_louder')
    await screen.findByRole('heading', { level: 1, name: 'Listen to the sounds. Which one is louder?' })
    await user.click(screen.getByRole('button', { name: /^Pick sound 1/ })) // the quieter one
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.getByRole('button', { name: /^Pick sound 2/ }).closest('[data-state]')).toHaveAttribute('data-state', 'right')
  })
})

describe('Copy the rhythm', () => {
  const beat = (n: number, on = false) => ({ name: `Drum, beat ${n}, ${on ? 'on' : 'off'}` })

  it('takes the rhythm switched on and checks the pattern on the screen', async () => {
    const { user } = openApp('/?mode=copy_rhythm')
    await screen.findByRole('heading', { level: 1, name: 'Switch on the beats to make this rhythm: tap, tap, rest, rest.' })
    await user.click(screen.getByRole('button', beat(1)))
    await user.click(screen.getByRole('button', beat(2)))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Check' })).toBeNull()
    await user.click(screen.getByRole('button', beat(3, false))) // the round is over: the pattern stays
    expect(screen.getByRole('button', beat(3, false))).toBeInTheDocument()
  })

  it('lets a wrong pattern be changed and checked again when the round allows more than one try', async () => {
    mock.tries = 2
    const { user } = openApp('/?mode=copy_rhythm')
    await screen.findByRole('heading', { level: 1, name: /^Switch on the beats/ })
    await user.click(screen.getByRole('button', beat(3)))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled() // that pattern was checked
    expect(screen.queryByRole('button', { name: /^Next/ })).toBeNull()
    await user.click(screen.getByRole('button', beat(3, true))) // taken off again
    await user.click(screen.getByRole('button', beat(1)))
    await user.click(screen.getByRole('button', beat(2)))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })

  it('shows the right pattern when the tries run out', async () => {
    mock.tries = 1
    const { user } = openApp('/?mode=copy_rhythm')
    await screen.findByRole('heading', { level: 1, name: /^Switch on the beats/ })
    await user.click(screen.getByRole('button', beat(4)))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.getByRole('button', beat(1, true))).toBeInTheDocument()
    expect(screen.getByRole('button', beat(4, false))).toBeInTheDocument()
  })

  it('asks how it was once it is right, for a learner whose faces are asked', async () => {
    mock.settings = { ...mock.settings, rate_every: 1 }
    const { user } = openApp(`/?mode=copy_rhythm&learner=${'a'.repeat(32)}`)
    await screen.findByRole('heading', { level: 1, name: /^Switch on the beats/ })
    await user.click(screen.getByRole('button', beat(1)))
    await user.click(screen.getByRole('button', beat(2)))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('heading', { name: 'How was that one?' })).toBeInTheDocument()
  })
})
