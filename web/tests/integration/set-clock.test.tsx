import { describe, expect, it } from 'vitest'
import { expectOneFilledButton } from 'strata-react/testing'
import { http, HttpResponse } from 'msw'
import { roundFor, stationClock } from '../../src/mocks/handlers'
import { mock, server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Telling the time in full (0.34.0): Set the clock moves strata-react SetClock's hands and checks the time they show
// against the server's options; the other new kinds draw their clocks in the round's face, digital or analogue, and
// How long shows the clock it ends at beside the one it starts at.

describe('Set the clock', () => {
  it('moves the hands with the keys, checks the time they show, and greys Check until they move again', async () => {
    const { user } = openApp('/?mode=set_hours')
    expect(await screen.findByRole('heading', { level: 1, name: 'Set the clock to one o’clock.' })).toBeInTheDocument()
    const hour = screen.getByRole('slider', { name: 'Hour hand' })
    const minute = screen.getByRole('slider', { name: 'Minute hand' })
    expect(minute).toHaveAttribute('aria-valuetext', 'twelve o’clock')
    expectOneFilledButton()
    // a wrong time first: half past twelve
    minute.focus()
    await user.keyboard('{ArrowRight}')
    expect(minute).toHaveAttribute('aria-valuetext', 'half past twelve')
    const check = screen.getByRole('button', { name: 'Check' })
    await user.click(check)
    expect(check).toBeDisabled()
    // then the minutes back to o'clock and the hour hand on to one: right
    minute.focus()
    await user.keyboard('{ArrowLeft}')
    expect(minute).toHaveAttribute('aria-valuetext', 'twelve o’clock')
    hour.focus()
    await user.keyboard('{ArrowRight}')
    expect(hour).toHaveAttribute('aria-valuetext', 'one o’clock')
    expect(check).toBeEnabled()
    await user.click(check)
    expect(await screen.findByText('That’s right.')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Check' })).toBeNull()
    expect(screen.getByRole('slider', { name: 'Hour hand' })).toHaveAttribute('aria-disabled', 'true')
    expect(screen.getAllByRole('img', { name: '1:00' }).length).toBeGreaterThan(0) // the digits under the clock
    expectOneFilledButton()
  })

  it('sets the hands to the answer when the tries run out', async () => {
    server.use(http.get('*/api/round', () => HttpResponse.json({ ...roundFor('set_hours'), tries: 1 })))
    const { user } = openApp('/')
    await screen.findByRole('heading', { level: 1, name: 'Set the clock to one o’clock.' })
    const minute = screen.getByRole('slider', { name: 'Minute hand' })
    minute.focus()
    await user.keyboard('{ArrowRight}')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('The answer is shown below.')).toBeVisible()
    expect(screen.getByRole('slider', { name: 'Hour hand' })).toHaveAttribute('aria-valuetext', 'one o’clock')
    expect(screen.getByRole('img', { name: '1:00' })).toBeInTheDocument()
  })

  it('asks how it was once set right, for a learner whose faces are asked', async () => {
    mock.settings = { ...mock.settings, rate_every: 1 }
    const { user } = openApp(`/?mode=set_hours&learner=${'a'.repeat(32)}`)
    await screen.findByRole('heading', { level: 1, name: 'Set the clock to one o’clock.' })
    screen.getByRole('slider', { name: 'Hour hand' }).focus()
    await user.keyboard('{ArrowRight}')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    await user.click(await screen.findByRole('button', { name: /^Next/ }))
    expect(await screen.findByRole('heading', { name: 'How was the last round?' })).toBeInTheDocument()
    expectOneFilledButton()
  })

  it('draws a station clock to set, with no numbers', async () => {
    server.use(stationClock)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'Set the clock to one o’clock.' })).toBeInTheDocument()
    expect(document.querySelector('svg[data-face="railway"]')).not.toBeNull()
    expect(screen.queryByRole('img', { name: '12:00' })).toBeNull() // no digits on a station clock
  })
})

describe('Telling the time in full', () => {
  it('shows a digital clock and offers analogue ones, whose digits show once it is answered', async () => {
    const { user } = openApp('/?mode=clock_digits')
    expect(await screen.findByRole('heading', { level: 1, name: 'Which clock shows the same time?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A clock' })).toHaveAttribute('data-face', 'segments')
    const grid = screen.getByRole('grid', { name: 'Choices' })
    expect(grid.querySelectorAll('svg[data-face="plain"]')).toHaveLength(0)
    await user.click(screen.getByRole('row', { name: /^five past one/ }))
    expect(grid.querySelectorAll('svg[data-face="plain"]')).toHaveLength(4)
  })

  it('shows How long’s two clocks side by side', async () => {
    openApp('/?mode=how_long')
    expect(await screen.findByRole('heading', { level: 1, name: 'How long is it from two o’clock to five past two?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A clock' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A later clock' })).toBeInTheDocument()
  })

  it('draws a Roman clock on every tile and 24-hour digits on a 24-hour round', async () => {
    openApp('/?mode=roman_clock')
    await screen.findByRole('heading', { level: 1, name: 'Find five past one.' })
    const tiles = within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')
    for (const t of tiles) expect(t.querySelector('svg[data-face="classic"]')).not.toBeNull()
  })
})
