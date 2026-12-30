import { describe, expect, it } from 'vitest'
import { mock, server } from '../utils/server'
import { openApp, screen } from '../utils/render'

// Music (0.102.0): sounds on strata-react's `PitchLadder` and a row of beats on its `StepSequencer`. A sound is the option
// whose id is its number; a pattern is the option whose id is the steps switched on.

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
    await user.click(await screen.findByRole('button', { name: /^Next/ }))
    expect(await screen.findByRole('heading', { name: 'How was the last round?' })).toBeInTheDocument()
  })
})
