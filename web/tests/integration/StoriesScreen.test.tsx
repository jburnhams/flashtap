import { describe, expect, it } from 'vitest'
import { mock, storiesEmpty, storiesError } from '../../src/mocks/handlers'
import { openApp, screen, within } from '../utils/render'
import { server } from '../utils/server'

describe('Stories', () => {
  it('leads with how many stories need a pick, and lists them with the ones that do first', async () => {
    openApp('/stories')
    expect(await screen.findByRole('heading', { level: 1, name: 'Stories' })).toBeInTheDocument()
    expect(await screen.findByText('1 story need a pick.')).toBeInTheDocument()
    const rows = within(screen.getByRole('grid', { name: 'Stories' })).getAllByRole('row').slice(1)
    expect(rows[0]).toHaveTextContent('The Red Hen')
    expect(rows[0]).toHaveTextContent('Pick one')
    expect(rows[1]).toHaveTextContent('The Bell')
    expect(rows[1]).toHaveTextContent('approved')
  })

  it('filters by status, kept in the URL', async () => {
    const { user, router } = openApp('/stories')
    await screen.findByText('The Red Hen')
    await user.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'approved')
    expect(router.state.location.search).toBe('?status=approved')
    expect(await screen.findByText('The Bell')).toBeInTheDocument()
    expect(screen.queryByText('The Red Hen')).not.toBeInTheDocument()
  })

  it('says so when there are no stories, and when the server is down', async () => {
    server.use(storiesEmpty)
    const first = openApp('/stories')
    expect(await screen.findByText('No stories yet')).toBeInTheDocument()
    first.unmount()
    server.use(storiesError)
    openApp('/stories')
    expect(await screen.findByRole('alert')).toHaveTextContent('The server could not answer (503)')
  })
})

describe('A story', () => {
  it('names the candidate in use and lists every candidate with its score', async () => {
    openApp('/stories/red-hen')
    expect(await screen.findByRole('heading', { level: 1, name: 'The Red Hen' })).toBeInTheDocument()
    expect(await screen.findByText(/Rounds use the machine’s pick, scored 81%/)).toBeInTheDocument()
    const rows = within(screen.getByRole('grid', { name: 'Candidates' })).getAllByRole('row').slice(1)
    expect(rows).toHaveLength(3)
    expect(rows[0]).toHaveTextContent('edit, round 1')
    expect(rows[0]).toHaveTextContent('Machine’s pick')
    expect(rows.find(r => r.textContent?.includes('manual'))).toHaveTextContent('Code checks only')
  })

  it('opens a candidate to read it: numbered sentences, the keyed question and the issues', async () => {
    const { user, router } = openApp('/stories/red-hen')
    await user.click(await screen.findByRole('button', { name: 'Read candidate 1' }))
    expect(router.state.location.search).toBe('?open=1')
    expect(await screen.findByText('She put it in a pot.')).toBeInTheDocument()
    expect(screen.getByText(/a seed \(key\)/)).toBeInTheDocument()
    expect(screen.getByText(/The word pot may be new to some\./)).toBeInTheDocument()
  })

  it('uses a candidate as the person\'s pick, and clears it again', async () => {
    const { user } = openApp('/stories/red-hen')
    const table = await screen.findByRole('grid', { name: 'Candidates' })
    await user.click(within(table).getByRole('button', { name: /Use this one.*candidate 1/ }))
    expect(await screen.findByText(/Rounds use your pick, scored 72%/)).toBeInTheDocument()
    expect(mock.stories.find(s => s.id === 'red-hen')?.chosen).toBe(1)
    await user.click(screen.getByRole('button', { name: 'Clear my pick' }))
    expect(await screen.findByText(/Rounds use the machine’s pick/)).toBeInTheDocument()
    expect(mock.stories.find(s => s.id === 'red-hen')?.chosen).toBeNull()
  })

  it('sets the status and asks for more attempts', async () => {
    const { user } = openApp('/stories/red-hen')
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Status' }), 'review')
    await screen.findByDisplayValue('review')
    expect(mock.stories.find(s => s.id === 'red-hen')?.status).toBe('review')
    await user.click(screen.getByRole('button', { name: /More attempts/ }))
    await screen.findAllByText('Queued')
    expect(mock.storyRuns).toEqual([{ id: 'red-hen', n: 2 }])
  })

  it('says so when the story is not there', async () => {
    openApp('/stories/nope')
    expect(await screen.findByText(/no story nope/)).toBeInTheDocument()
  })
})
