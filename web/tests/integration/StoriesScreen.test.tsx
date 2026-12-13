import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { mock, storiesError, storiesLoading, storiesNone, storyError } from '../../src/mocks/handlers'
import { openApp, screen, waitFor, within } from '../utils/render'
import { server } from '../utils/server'

describe('Stories', () => {
  it('leads with how many stories need a look and lists each with where it stands', async () => {
    openApp('/stories')
    expect(await screen.findByRole('heading', { level: 1, name: 'Stories' })).toBeInTheDocument()
    expect(screen.getByText('4 stories: 2 to look at, 1 approved.')).toBeInTheDocument()
    const table = screen.getByRole('grid', { name: 'Stories' })
    const row = (id: string) => within(table).getAllByRole('row').find(r => r.textContent?.includes(id))!
    expect(row('The Red Hen')).toHaveTextContent('Edit requested')
    expect(row('The Red Hen')).toHaveTextContent('Yours: attempt 1') // a person's pick, not the best
    expect(row('The Red Hen')).toHaveTextContent('Needs a look')
    expect(row('The Lost Bag')).toHaveTextContent('Best so far: attempt 4') // nobody has picked
    expect(row('The Long Walk')).not.toHaveTextContent('attempt') // nothing written yet
    expect(row('The Blue Boat')).toHaveTextContent('Approved')
    expect(row('The Blue Boat')).not.toHaveTextContent('Needs a look')
    expect(within(table).getByRole('link', { name: 'The Lost Bag' })).toHaveAttribute('href', expect.stringContaining('/stories/lost-bag'))
  })

  it('filters by what needs a look or by status, kept in the URL', async () => {
    const { user, router } = openApp('/stories')
    await screen.findByRole('grid', { name: 'Stories' })
    await user.selectOptions(screen.getByRole('combobox', { name: 'Show' }), 'review')
    expect(router.state.location.search).toBe('?show=review')
    const table = screen.getByRole('grid', { name: 'Stories' })
    expect(within(table).queryByRole('link', { name: 'The Lost Bag' })).toBeNull()
    expect(within(table).getByRole('link', { name: 'The Red Hen' })).toBeInTheDocument()
    await user.selectOptions(screen.getByRole('combobox', { name: 'Show' }), 'needs_review')
    expect(within(screen.getByRole('grid', { name: 'Stories' })).queryByRole('link', { name: 'The Blue Boat' })).toBeNull()
    expect(within(screen.getByRole('grid', { name: 'Stories' })).getByRole('link', { name: 'The Lost Bag' })).toBeInTheDocument()
    await user.selectOptions(screen.getByRole('combobox', { name: 'Show' }), 'retired')
    expect(await screen.findByText('None of these')).toBeInTheDocument()
  })

  it('teaches the next step when nothing is written', async () => {
    server.use(storiesNone)
    openApp('/stories')
    expect(await screen.findByText('No stories yet')).toBeInTheDocument()
  })

  it('says the read failed with a way to try again', async () => {
    server.use(storiesError)
    openApp('/stories')
    expect(await screen.findByRole('button', { name: /try again/i })).toBeInTheDocument()
  })

  it('is in the navigation', async () => {
    const { user } = openApp('/')
    await user.click((await screen.findAllByRole('link', { name: 'Stories' }))[0])
    expect(await screen.findByRole('heading', { level: 1, name: 'Stories' })).toBeInTheDocument()
  })
})

describe('A story', () => {
  it('shows the pick against the best and every attempt, best first', async () => {
    openApp('/stories/red-hen')
    expect(await screen.findByRole('heading', { level: 1, name: 'The Red Hen' })).toBeInTheDocument()
    expect(screen.getByText('You picked attempt 1 (0.74); the best is attempt 2 (0.88).')).toBeInTheDocument()
    const rows = within(screen.getByRole('grid', { name: 'Attempts' })).getAllByRole('row').slice(1)
    expect(rows).toHaveLength(3)
    expect(rows[0]).toHaveTextContent('#2')
    expect(rows[0]).toHaveTextContent('Best')
    expect(rows[1]).toHaveTextContent('Hand change')
    expect(rows[1]).toHaveTextContent('Not judged')
    expect(rows[2]).toHaveTextContent('In use')
  })

  it('says so when a run has made nothing yet', async () => {
    openApp('/stories/long-walk')
    expect(await screen.findByText('No attempt yet: the run is queued or has failed.')).toBeInTheDocument()
    expect(screen.getByText('No attempts yet')).toBeInTheDocument()
  })

  it('names what the checks found, and does not offer to pick the attempt already in use', async () => {
    openApp('/stories/red-hen?open=1')
    expect(await screen.findByText('q1: The text gives the answer away. (answer_stated_outright, minor)')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Use this one' })).toBeDisabled()
  })

  it('says what to do when attempts exist but none can be used automatically', async () => {
    mock.stories['lost-bag'].auto = null
    mock.stories['lost-bag'].best = null
    openApp('/stories/lost-bag')
    expect(await screen.findByText('1 attempt, but none can be used automatically yet: pick one.')).toBeInTheDocument()
  })

  it('shows a dash for a score the list lacks, and copes with a question without choices and a sequence', async () => {
    const hen = mock.stories['red-hen']
    hen.best = 99
    hen.candidate_list[0].story = { ...hen.candidate_list[0].story, questions: [{ id: 'q1', prompt: 'Put it in order', key: 'first>last' }] }
    openApp('/stories/red-hen?open=1')
    expect(await screen.findByText('You picked attempt 1 (0.74); the best is attempt 99 (–).')).toBeInTheDocument()
    expect(screen.getByText('Put it in order')).toBeInTheDocument()
    expect(screen.getByText('Right order: first, then last')).toBeInTheDocument()
  })

  it('refreshes on request, and says when the status could not be set', async () => {
    const { user } = openApp('/stories/red-hen')
    await user.click(await screen.findByRole('button', { name: 'Refresh' }))
    expect(await screen.findByRole('button', { name: 'Refreshed' })).toBeInTheDocument()
    server.use(http.put('*/api/v1/stories/:id/status', () => HttpResponse.json({ detail: 'no' }, { status: 400 })))
    await user.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'approved')
    expect(await screen.findByText('The request was refused: no.')).toBeInTheDocument()
  })

  it('says the best is in use when nobody has picked', async () => {
    openApp('/stories/lost-bag')
    expect(await screen.findByText('Nobody has picked, so the best is in use: attempt 4 (0.7).')).toBeInTheDocument()
  })

  it('opens an attempt to read it and use it, which moves the pick', async () => {
    const { user, router } = openApp('/stories/red-hen')
    await screen.findByRole('grid', { name: 'Attempts' })
    await user.click(screen.getByRole('button', { name: 'Read attempt 2' }))
    expect(router.state.location.search).toContain('open=2')
    expect(await screen.findByText('The pot was red.')).toBeInTheDocument()
    expect(screen.getByText('What did the hen have?')).toBeInTheDocument()
    expect(screen.getByText(/a seed \(the answer\)/)).toBeInTheDocument()
    expect(screen.getByRole('meter', { name: 'Judged: level fit' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Use this one' }))
    await waitFor(() => expect(mock.storyWrites).toEqual(['chosen red-hen 2']))
    expect(await screen.findByText('You picked attempt 2 (0.88), the best of 3 attempts.')).toBeInTheDocument()
  })

  it('judges an attempt again and queues more attempts', async () => {
    const { user } = openApp('/stories/red-hen?open=3')
    await user.click(await screen.findByRole('button', { name: 'Judge again' }))
    await waitFor(() => expect(mock.storyWrites).toEqual(['judge red-hen 3']))
    await user.click(screen.getByRole('button', { name: 'More attempts' }))
    await waitFor(() => expect(mock.storyWrites).toEqual(['judge red-hen 3', 'runs red-hen 3']))
  })

  it('clears a person\'s pick, so the best is in use again', async () => {
    const { user } = openApp('/stories/red-hen')
    await user.click(await screen.findByRole('button', { name: 'Clear my pick' }))
    await waitFor(() => expect(mock.storyWrites).toEqual(['chosen red-hen null']))
    expect(await screen.findByText('Nobody has picked, so the best is in use: attempt 2 (0.88).')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Clear my pick' })).toBeNull()
  })

  it('sets the status', async () => {
    const { user } = openApp('/stories/red-hen')
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Status' }), 'approved')
    await waitFor(() => expect(mock.storyWrites).toEqual(['status red-hen approved']))
  })

  it('says so when the story is not there', async () => {
    server.use(storyError)
    openApp('/stories/missing')
    expect(await screen.findByRole('button', { name: /try again/i })).toBeInTheDocument()
  })
})

describe('Review', () => {
  it('offers Review on the list, and shows the first story waiting for a decision', async () => {
    const { user, router } = openApp('/stories')
    await user.click(await screen.findByRole('link', { name: 'Review' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'The Long Walk' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/stories/review')
    expect(screen.getByText('No attempt to read')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Approve' })).toBeDisabled() // nothing written to approve
  })

  it('approves or rejects, moves on to the next story, and returns to the list when none is left', async () => {
    mock.storyWrites.length = 0
    const { user, router } = openApp('/stories/review')
    expect(await screen.findByRole('heading', { level: 1, name: 'The Long Walk' })).toBeInTheDocument()
    expect(screen.getByText(/2 stories to decide/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reject' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'The Lost Bag' })).toBeInTheDocument()
    expect(screen.getByText('The duck lost a bag.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Approve' }))
    // The Red Hen has an edit asked for, so it is not asked about: the queue is empty and the list is next.
    expect(await screen.findByRole('heading', { level: 1, name: 'Stories' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/stories')
    expect(mock.storyWrites).toEqual(['status long-walk retired', 'status lost-bag approved'])
    expect(screen.queryByRole('link', { name: 'Review' })).toBeNull()
  })

  it('goes straight back to the list when every story is decided', async () => {
    for (const s of Object.values(mock.stories)) s.status = 'approved'
    const { router } = openApp('/stories/review')
    expect(await screen.findByRole('heading', { level: 1, name: 'Stories' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/stories')
  })

  it('keeps the same story when a decision fails, and moves on only after a retry works', async () => {
    mock.storyWrites.length = 0
    let fail = true
    server.use(http.put('*/api/v1/stories/:id/status', async ({ params, request }) => {
      if (fail) return HttpResponse.json({ detail: 'down' }, { status: 503 })
      const story = mock.stories[String(params.id)]
      story.status = ((await request.json()) as { status: string }).status
      return HttpResponse.json(story)
    }))
    const { user } = openApp('/stories/review')
    expect(await screen.findByRole('heading', { level: 1, name: 'The Long Walk' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reject' }))
    expect(await screen.findByRole('button', { name: /try again/i })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'The Long Walk' })).toBeInTheDocument()
    fail = false
    await user.click(screen.getByRole('button', { name: /try again/i }))
    expect(await screen.findByRole('heading', { level: 1, name: 'The Lost Bag' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /try again/i })).toBeNull() // the next story starts clean
  })

  it('shows a way to try again when the list cannot be read, and nothing while it loads', async () => {
    server.use(storiesLoading)
    const first = openApp('/stories/review')
    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
    first.unmount()
    server.use(storiesError)
    openApp('/stories/review')
    expect(await screen.findByRole('button', { name: /try again/i })).toBeInTheDocument()
  })

  it('sends a suggested edit to the editor and moves on, skipping the story until the edit is made', async () => {
    mock.storyWrites.length = 0
    mock.stories['long-walk'].status = 'approved' // leave The Lost Bag as the one waiting
    const { user, router } = openApp('/stories/review')
    expect(await screen.findByRole('heading', { level: 1, name: 'The Lost Bag' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ask for an edit' })).toBeDisabled() // nothing typed yet
    await user.type(screen.getByRole('textbox', { name: 'Suggest an edit' }), 'make the duck a hen')
    await user.click(screen.getByRole('button', { name: 'Ask for an edit' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Stories' })).toBeInTheDocument() // nothing else to decide
    expect(router.state.location.pathname).toBe('/stories')
    expect(mock.storyWrites).toEqual(['edit lost-bag make the duck a hen'])
    expect(within(screen.getByRole('grid', { name: 'Stories' })).getAllByRole('row').find(r => r.textContent?.includes('The Lost Bag'))).toHaveTextContent('Edit requested')
  })

  it('shows the story page box, and says why a story that is not a draft cannot be sent', async () => {
    openApp('/stories/red-hen') // an edit is already waiting
    expect(await screen.findByText('An edit is already waiting for this story.')).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Suggest an edit' })).toBeDisabled()
  })

  it('does not offer Edit requested as a status to pick by hand, unless the story is already in it', async () => {
    openApp('/stories/lost-bag')
    const select = await screen.findByRole('combobox', { name: 'Status' })
    expect(within(select).queryByRole('option', { name: 'Edit requested' })).toBeNull()
  })

  it('offers another go, keeping the words, when an edit cannot be queued', async () => {
    server.use(http.post('*/api/v1/stories/:id/edit', () => HttpResponse.json({ detail: 'an edit is already waiting for this story' }, { status: 400 })))
    const { user } = openApp('/stories/lost-bag')
    await user.type(await screen.findByRole('textbox', { name: 'Suggest an edit' }), 'shorter please')
    await user.click(screen.getByRole('button', { name: 'Ask for an edit' }))
    expect(await screen.findByRole('button', { name: /try again/i })).toBeInTheDocument()
    expect(screen.getByRole('textbox', { name: 'Suggest an edit' })).toHaveValue('shorter please') // kept, to send again
  })
})
