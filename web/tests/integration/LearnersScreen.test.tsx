import { describe, expect, it } from 'vitest'
import { expectOneFilledButton } from 'strata-react/testing'
import { learnersError, learnersNone, learnersUnplayed, overlayError } from '../../src/mocks/handlers'
import { openApp, screen, within } from '../utils/render'
import { mock, server } from '../utils/server'

const FOX = 'a'.repeat(32)

describe('Learners', () => {
  it('lists each learner with their rounds, last play and a way to play as them', async () => {
    openApp('/learners')
    expect(await screen.findByRole('heading', { level: 1, name: 'Learners' })).toBeInTheDocument()
    expect(screen.getByText(/3\slearners; Fox played last/)).toBeInTheDocument()
    const table = screen.getByRole('grid', { name: 'Learners' })
    expect(within(table).getByRole('link', { name: 'Fox' })).toHaveAttribute('href', `/learners/${FOX}`)
    expect(within(table).getByRole('link', { name: 'Play as Fox' })).toHaveAttribute('href', `/?learner=${FOX}`)
    expect(within(table).getByText('Never')).toBeInTheDocument()
    expectOneFilledButton()
  })

  it('shows where each learner is on the pathway and how they are getting on, not only a log', async () => {
    openApp('/learners')
    await screen.findByText('First words and counting')
    const table = screen.getByRole('grid', { name: 'Learners' })
    const fox = within(table).getByText('First words and counting').closest('[role=row]') as HTMLElement
    expect(within(fox).getByText('3 of 64')).toBeInTheDocument()
    expect(within(fox).getByText('slowing')).toBeInTheDocument()
    expect(within(fox).getByText(/18\srounds/)).toBeInTheDocument()
    const owl = within(table).getByRole('link', { name: 'Owl' }).closest('[role=row]') as HTMLElement
    expect(within(owl).getByText('First steps')).toBeInTheDocument()
    expect(within(owl).getByText('steady')).toBeInTheDocument()
    expect(mock.overlays).toEqual([[FOX, 'b'.repeat(32), 'd'.repeat(32)]])
  })

  it('keeps the names and says so, with Try again, when the pathway summaries cannot be read', async () => {
    server.use(overlayError)
    openApp('/learners')
    const table = await screen.findByRole('grid', { name: 'Learners' })
    expect(within(table).getByRole('link', { name: 'Fox' })).toBeInTheDocument()
    expect(within(table).getAllByText('–').length).toBeGreaterThanOrEqual(3)
    expect(within(table).queryByText('First steps')).not.toBeInTheDocument()
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('adds a learner, refuses an empty or taken nickname, and says nothing else is kept', async () => {
    const { user } = openApp('/learners')
    const field = await screen.findByRole('textbox', { name: 'Nickname' })
    await user.click(screen.getByRole('button', { name: 'Add learner' }))
    expect(await screen.findByText('Type a nickname first.')).toBeInTheDocument()
    await user.type(field, 'fox')
    await user.click(screen.getByRole('button', { name: 'Add learner' }))
    expect((await screen.findAllByText(/already a learner called fox/)).length).toBeGreaterThan(0)
    await user.clear(field)
    await user.type(field, 'Hedgehog{Enter}')
    expect(await screen.findByRole('link', { name: 'Hedgehog' })).toBeInTheDocument()
    expect(field).toHaveValue('')
    expect(mock.learners.map(x => x.nickname)).toEqual(['Fox', 'Owl', 'Hare', 'Hedgehog'])
    expect(screen.getByText('Each learner is a nickname; nothing else about them is kept')).toBeInTheDocument()
  })

  it('teaches the next step when there is nobody yet', async () => {
    server.use(learnersNone)
    openApp('/learners')
    expect(await screen.findByText('No learners yet')).toBeInTheDocument()
    expect(screen.getByText('Nobody yet: add a learner to start recording rounds.')).toBeInTheDocument()
  })

  it('says when nobody has played yet', async () => {
    server.use(learnersUnplayed)
    openApp('/learners')
    expect(await screen.findByText(/3\slearners; no rounds recorded yet\./)).toBeInTheDocument()
  })

  it('says when the learners cannot be read', async () => {
    server.use(learnersError)
    openApp('/learners')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })
})
