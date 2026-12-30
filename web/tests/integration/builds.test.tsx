import { describe, expect, it } from 'vitest'
import { expectOneFilledButton } from 'strata-react/testing'
import { mock } from '../utils/server'
import { openApp, screen } from '../utils/render'

// Charts the learner builds (0.100.0): strata-react's `ChartBuilder` with a row for each category, judged as a choose
// round whose options are every set of counts the chart can hold (the option's id is the counts, "4" or "3,5"), so the
// Check button sends the counts on the screen.

describe('Make a tally', () => {
  it('adds strokes one at a time, shows the tally, and takes the right count with Next', async () => {
    const { user } = openApp('/?mode=make_tally')
    await screen.findByRole('heading', { level: 1, name: 'Make a tally of 4.' })
    expectOneFilledButton()
    expect(screen.getByRole('button', { name: 'Take one Tally off' })).toBeDisabled()
    for (let i = 0; i < 4; i++) await user.click(screen.getByRole('button', { name: 'Add one Tally' }))
    expect(screen.getByRole('status')).toHaveTextContent('Tally, 4')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Check' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Add one Tally' })).toBeDisabled() // the chart stops with the round
  })

  it('lets a wrong count be changed and checked again, and does not check the same counts twice', async () => {
    const { user } = openApp('/?mode=make_tally')
    await screen.findByRole('heading', { level: 1, name: 'Make a tally of 4.' })
    for (let i = 0; i < 3; i++) await user.click(screen.getByRole('button', { name: 'Add one Tally' }))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled() // those counts were checked
    expect(screen.queryByRole('button', { name: /^Next/ })).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Add one Tally' }))
    expect(screen.getByRole('button', { name: 'Check' })).toBeEnabled()
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })
})

describe('Make a pictogram', () => {
  it('has a row for each thing, with its own buttons, and takes the counts in the question', async () => {
    const { user } = openApp('/?mode=make_pictogram')
    await screen.findByRole('heading', { level: 1, name: 'Make a pictogram: 3 horses, 5 ducks.' })
    for (let i = 0; i < 3; i++) await user.click(screen.getByRole('button', { name: 'Add one Horses' }))
    for (let i = 0; i < 5; i++) await user.click(screen.getByRole('button', { name: 'Add one Ducks' }))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })

  it('shows the right counts once the chart has been missed', async () => {
    mock.tries = 1
    const { user } = openApp('/?mode=make_pictogram')
    await screen.findByRole('heading', { level: 1, name: 'Make a pictogram: 3 horses, 5 ducks.' })
    await user.click(screen.getByRole('button', { name: 'Add one Horses' }))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.getByText('Horses, 3')).toBeInTheDocument()
    expect(screen.getByText('Ducks, 5')).toBeInTheDocument()
  })

  it('asks how it was once the tally is right, for a learner whose faces are asked', async () => {
    mock.settings = { ...mock.settings, rate_every: 1 }
    const { user } = openApp(`/?mode=make_tally&learner=${'a'.repeat(32)}`)
    await screen.findByRole('heading', { level: 1, name: 'Make a tally of 4.' })
    for (let i = 0; i < 4; i++) await user.click(screen.getByRole('button', { name: 'Add one Tally' }))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    await user.click(await screen.findByRole('button', { name: /^Next/ }))
    expect(await screen.findByRole('heading', { name: 'How was the last round?' })).toBeInTheDocument()
    expectOneFilledButton()
  })
})
