import { http, HttpResponse } from 'msw'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { HOLD_MS } from '../../src/NotThis'
import { madeRoundsEmpty, madeRoundsError, madeRoundsLoading, nightFailed, nextMade, nextMadeHeld, notThisError, notThisSlow, rebuildError, withdrawnError, withdrawnRounds } from '../../src/mocks/handlers'
import { roundLink } from '../../src/madeRound'
import { openApp, screen, waitFor, within } from '../utils/render'
import { mock, server } from '../utils/server'

const FOX = 'a'.repeat(32)

describe('Rounds', () => {
  it('leads with how many rounds wait and how many are new, newest templates first', async () => {
    openApp('/rounds')
    expect(await screen.findByRole('heading', { level: 1, name: "Tomorrow's rounds" })).toBeInTheDocument()
    expect(screen.getByText(/^5\srounds made and not yet played, 2 of them new and on watch\./)).toBeInTheDocument()
    const rows = within(screen.getByRole('grid', { name: 'Rounds made ahead' })).getAllByRole('row').slice(1)
    expect(rows[0]).toHaveTextContent('odd even, step 1')
    expect(rows[0]).toHaveTextContent('New, on watch')
    expect(rows[0]).toHaveTextContent('Waiting')
    expect(rows[2]).toHaveTextContent('Not drawn')
    expect(rows[3]).toHaveTextContent('Asks which is not')
    expect(rows[3]).toHaveTextContent('Minor points')
    expect(rows[4]).toHaveTextContent('colours')
    expect(rows[4]).toHaveTextContent('Major finding')
  })

  it('opens a round as a learner meets it, with nothing recorded', async () => {
    openApp('/rounds')
    expect(await screen.findByRole('link', { name: 'odd even, step 1' })).toHaveAttribute('href', '/review/round?template=odd_even&version=2&seed=41&level=0')
    expect(screen.getByRole('link', { name: 'counting, step 2' })).toHaveAttribute('href', '/review/round?mode=counting&seed=7&level=1')
    expect(roundLink({ ...mock.madeRounds[4]! })).toBe('/review/round?mode=colours&seed=3')
  })

  it('withdraws a template on Not this, with the note, and its rounds leave the list', async () => {
    const { user } = openApp('/rounds')
    await user.click(await screen.findByRole('button', { name: 'Not this odd even, step 1' }))
    const dialog = screen.getByRole('dialog', { name: 'Not this round?' })
    expect(within(dialog).queryByLabelText(/what is/)).not.toBeInTheDocument() // no sum here: a grown-up's page
    await user.type(within(dialog).getByLabelText('Note'), 'the picture is wrong')
    await user.click(within(dialog).getByRole('button', { name: 'Withdraw it' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(mock.notThis).toEqual([{ made: 'm1', note: 'the picture is wrong' }])
    expect(await screen.findByText(/^3\srounds made and not yet played, 0 of them new/)).toBeInTheDocument()
  })

  it('keeps the round when the grown-up thinks again, and says so when the server fails', async () => {
    const { user } = openApp('/rounds')
    await user.click(await screen.findByRole('button', { name: 'Not this counting, step 2' }))
    await user.click(screen.getByRole('button', { name: 'Keep it' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(mock.notThis).toEqual([])
    server.use(notThisError)
    await user.click(screen.getByRole('button', { name: 'Not this counting, step 2' }))
    const asked = mock.madeRequests
    await user.click(screen.getByRole('button', { name: 'Withdraw it' }))
    // A reply that never came does not say nothing was kept: the page says so and reads the list again.
    expect(await screen.findByText(/It may not have been withdrawn: look at tomorrow’s rounds to see\./)).toBeInTheDocument()
    await waitFor(() => expect(mock.madeRequests).toBeGreaterThan(asked))
  })

  it('cannot be closed while the withdrawal is out', async () => {
    server.use(notThisSlow)
    const { user } = openApp('/rounds')
    await user.click(await screen.findByRole('button', { name: 'Not this counting, step 2' }))
    await user.click(screen.getByRole('button', { name: 'Withdraw it' }))
    expect(screen.getByRole('button', { name: 'Keep it' })).toBeDisabled()
    await user.keyboard('{Escape}')
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /close|dismiss/i }))
    expect(screen.getByRole('dialog', { name: 'Not this round?' })).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('says when no rounds are made yet, shows a skeleton while loading and the reason on a server error', async () => {
    server.use(madeRoundsEmpty)
    const empty = openApp('/rounds')
    expect(await screen.findByText('No rounds made yet')).toBeInTheDocument()
    empty.unmount()
    server.use(madeRoundsLoading)
    const loading = openApp('/rounds')
    expect(screen.queryByRole('grid')).not.toBeInTheDocument()
    loading.unmount()
    server.use(madeRoundsError)
    openApp('/rounds')
    expect(await screen.findByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})

describe('Withdrawn by the review', () => {
  it('is not there when nothing was withdrawn', async () => {
    openApp('/rounds')
    await screen.findByRole('grid', { name: 'Rounds made ahead' })
    await waitFor(() => expect(mock.withdrawnRequests).toBe(1))
    await waitFor(() => expect(document.querySelector('[aria-busy="true"]')).toBeNull()) // the answer is drawn
    expect(screen.queryByRole('heading', { name: 'Withdrawn by the review' })).not.toBeInTheDocument()
  })

  it('says what was found, opens the round, and puts one back in the list', async () => {
    mock.withdrawnRounds = structuredClone(withdrawnRounds)
    const { user } = openApp('/rounds')
    const table = await screen.findByRole('grid', { name: 'Rounds withdrawn by the review' })
    expect(within(table).getByText(/Two tiles rhyme with "cat"/)).toBeInTheDocument()
    expect(within(table).getByText(/only "hat" is keyed as right/)).toBeInTheDocument()
    expect(within(table).getByRole('link', { name: 'rhyme, step 1' })).toHaveAttribute('href', '/review/round?mode=rhyme&seed=19&level=0')
    // One that could not be played says why in place of the button.
    expect(within(table).getByText('Its template has changed since.')).toBeInTheDocument()
    expect(within(table).queryByRole('button', { name: 'Put back fair share, step 2' })).not.toBeInTheDocument()
    await user.click(within(table).getByRole('button', { name: 'Put back rhyme, step 1' }))
    expect(mock.putBack).toEqual(['w1'])
    expect(await screen.findByText(/^6\srounds made and not yet played/)).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Put back rhyme, step 1' })).not.toBeInTheDocument())
  })

  it('says so when one could not be put back, and reads the list again', async () => {
    mock.withdrawnRounds = structuredClone(withdrawnRounds)
    const { user } = openApp('/rounds')
    const button = await screen.findByRole('button', { name: 'Put back rhyme, step 1' })
    mock.withdrawnRounds = mock.withdrawnRounds.slice(1) // someone else has put it back meanwhile
    await user.click(button)
    expect(await screen.findByText(/That round is not one a review withdrew/)).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('link', { name: 'rhyme, step 1' })).not.toBeInTheDocument())
  })

  it('shows them with no round left to play, and keeps the page when they cannot be read', async () => {
    mock.withdrawnRounds = structuredClone(withdrawnRounds)
    server.use(madeRoundsEmpty)
    const empty = openApp('/rounds')
    expect(await screen.findByRole('button', { name: 'Put back rhyme, step 1' })).toBeInTheDocument()
    empty.unmount()
    server.resetHandlers()
    server.use(withdrawnError)
    openApp('/rounds')
    expect(await screen.findByRole('grid', { name: 'Rounds made ahead' })).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})

describe('Not this round, in Play', () => {
  afterEach(() => vi.useRealTimers())

  it('is not offered for a round that was not made ahead', async () => {
    openApp(`/?mode=next&learner=${FOX}`)
    expect(await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /hold to withdraw/ })).not.toBeInTheDocument()
  })

  it('ignores a tap, opens on a hold, and withdraws only past the sum', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    server.use(nextMade)
    const { user } = openApp(`/?mode=next&learner=${FOX}`, { user: { advanceTimers: vi.advanceTimersByTime } })
    const corner = await screen.findByRole('button', { name: 'For a grown-up: hold to withdraw this round' })
    await user.click(corner)
    vi.advanceTimersByTime(HOLD_MS * 2)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await user.pointer({ keys: '[MouseLeft>]', target: corner })
    vi.advanceTimersByTime(HOLD_MS + 50)
    await user.pointer({ keys: '[/MouseLeft]' })
    // Thinking again closes it with nothing sent; a second hold opens it afresh.
    await user.click(within(await screen.findByRole('dialog', { name: 'Not this round?' })).getByRole('button', { name: 'Keep it' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await user.pointer({ keys: '[MouseLeft>]', target: corner })
    vi.advanceTimersByTime(HOLD_MS + 50)
    const dialog = await screen.findByRole('dialog', { name: 'Not this round?' })
    await user.pointer({ keys: '[/MouseLeft]' })
    const sum = within(dialog).getByLabelText(/For a grown-up: what is \d \+ \d\?/)
    const [a, b] = sum.closest('div')!.parentElement!.textContent!.match(/\d/g)!.map(Number) as [number, number]
    await user.type(sum, String(a + b + 1))
    await user.click(within(dialog).getByRole('button', { name: 'Withdraw it' }))
    expect(await within(dialog).findByText('That is not the answer. This step is for a grown-up.')).toBeInTheDocument()
    expect(mock.notThis).toEqual([])
    await user.clear(sum)
    await user.type(sum, String(a + b))
    await user.click(within(dialog).getByRole('button', { name: 'Withdraw it' }))
    // Withdrawn with nothing answered: Play moves on to the next round.
    expect(await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })).toBeInTheDocument()
    expect(mock.notThis).toEqual([{ decision: 'd0'.padEnd(32, '0'), note: '' }])
    expect(mock.attempts).toEqual([])
  })

  it('steps past a round of the same kind that was already fetched for after the one withdrawn', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    mock.plan = ['counting', 'counting', 'give', 'end']
    server.use(nextMade)
    const { user } = openApp(`/?mode=next&learner=${FOX}`, { user: { advanceTimers: vi.advanceTimersByTime } })
    await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })
    await user.click(screen.getByRole('row', { name: /^3(,|$)/ }))
    await waitFor(() => expect(mock.nextRequests).toContain(1)) // the answer is in, and the round after is fetched
    const corner = screen.getByRole('button', { name: 'For a grown-up: hold to withdraw this round' })
    await user.pointer({ keys: '[MouseLeft>]', target: corner })
    vi.advanceTimersByTime(HOLD_MS + 50)
    const dialog = await screen.findByRole('dialog', { name: 'Not this round?' })
    await user.pointer({ keys: '[/MouseLeft]' })
    const sum = within(dialog).getByLabelText(/For a grown-up: what is \d \+ \d\?/)
    const [a, b] = sum.closest('div')!.parentElement!.textContent!.match(/\d/g)!.map(Number) as [number, number]
    await user.type(sum, String(a + b))
    await user.click(within(dialog).getByRole('button', { name: 'Withdraw it' }))
    // The second Counting round was chosen before the withdrawal, so nothing took it out: Play goes by it unseen.
    expect(await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })).toBeInTheDocument()
    expect(mock.nextRequests).toContain(2)
  })

  it('waits for a round after this one that is still on its way, and steps past it too', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    mock.plan = ['counting', 'counting', 'give', 'end']
    let arrive = () => {}
    const held = new Promise<void>(resolve => { arrive = resolve })
    server.use(nextMadeHeld(held))
    const { user } = openApp(`/?mode=next&learner=${FOX}`, { user: { advanceTimers: vi.advanceTimersByTime } })
    await screen.findByRole('heading', { level: 1, name: 'How many apples are there?' })
    await user.click(screen.getByRole('row', { name: /^3(,|$)/ }))
    await waitFor(() => expect(mock.nextRequests).toContain(1)) // asked for, and not answered yet
    const corner = screen.getByRole('button', { name: 'For a grown-up: hold to withdraw this round' })
    await user.pointer({ keys: '[MouseLeft>]', target: corner })
    vi.advanceTimersByTime(HOLD_MS + 50)
    const dialog = await screen.findByRole('dialog', { name: 'Not this round?' })
    await user.pointer({ keys: '[/MouseLeft]' })
    const sum = within(dialog).getByLabelText(/For a grown-up: what is \d \+ \d\?/)
    const [a, b] = sum.closest('div')!.parentElement!.textContent!.match(/\d/g)!.map(Number) as [number, number]
    await user.type(sum, String(a + b))
    await user.click(within(dialog).getByRole('button', { name: 'Withdraw it' }))
    await waitFor(() => expect(mock.notThis).toHaveLength(1))
    arrive() // the second Counting round lands only now, after the withdrawal
    expect(await screen.findByRole('heading', { level: 1, name: 'Put 3 ducks in the basket.' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 1, name: 'How many apples are there?' })).not.toBeInTheDocument()
  })
})

describe('Making rounds again', () => {
  it('keeps the run just asked for when an older read of the status answers after it', async () => {
    let answer = () => {}
    const held = new Promise<void>(done => (answer = done))
    let reads = 0
    server.use(
      http.get('*/api/v1/made/rebuild', async () => {
        reads += 1
        if (reads > 1) return undefined // the mock's own answer from the second read on
        await held
        return HttpResponse.json(null)
      }),
    )
    const { user } = openApp('/rounds')
    await user.click(await screen.findByRole('button', { name: 'Make again' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Make again' }))
    const job = await screen.findByRole('region', { name: 'Making rounds' })
    answer()
    await new Promise(done => setTimeout(done, 100))
    expect(job).toBeInTheDocument()
    expect(within(job).getByText('Waiting')).toBeInTheDocument()
  })

  it('starts a quick rebuild, shows how it goes, and reads the list again when it ends', async () => {
    const { user } = openApp('/rounds')
    await user.click(await screen.findByRole('button', { name: 'Make again' }))
    const dialog = screen.getByRole('dialog', { name: 'Make rounds again?' })
    expect(within(dialog).getByRole('radio', { name: /^Quick/ })).toBeChecked()
    const read = mock.madeRequests
    await user.click(within(dialog).getByRole('button', { name: 'Make again' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(mock.rebuilds).toEqual([{ size: 'quick' }])
    expect(await within(await screen.findByRole('region', { name: 'Making rounds' })).findByText('Waiting')).toBeInTheDocument()
    expect(await screen.findByText(/^31\srounds made, 49 as they were and 3 dropped by a check, for 2\slearners/, {}, { timeout: 8000 })).toBeInTheDocument()
    await waitFor(() => expect(mock.madeRequests).toBeGreaterThan(read))
  }, 12000)

  it('runs the whole night job when asked, and one kind from its row', async () => {
    const { user } = openApp('/rounds')
    await user.click(await screen.findByRole('button', { name: 'Make again' }))
    await user.click(screen.getByRole('radio', { name: /^The whole night job/ }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Make again' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await user.click(screen.getByRole('button', { name: 'Make again counting, step 2' }))
    const one = screen.getByRole('dialog', { name: 'Make counting again?' })
    expect(within(one).queryByRole('radio')).not.toBeInTheDocument()
    await user.click(within(one).getByRole('button', { name: 'Make again' }))
    await waitFor(() => expect(mock.rebuilds).toEqual([{ size: 'full' }, { size: 'quick', template: 'counting' }]))
  })

  it('says why a set was not made, and looks again when asking for a rebuild fails', async () => {
    server.use(nightFailed, rebuildError)
    const { user } = openApp('/rounds')
    expect(await screen.findByText('Not all made')).toBeInTheDocument()
    expect(screen.getByText(/Only 12 of 40 rounds could be made; the set before stays in play\./)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Make again' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Make again' }))
    expect(await screen.findByText(/It may not have started: the page says so if it has\./)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('says when a run that was stopped ended, with no counts to give', async () => {
    server.use(http.get('*/api/v1/made/rebuild', () => HttpResponse.json({ id: 1, state: 'cancelled', size: null, at: '2027-01-02T03:10:00Z', learners: 0, made: 0, carried: 0, dropped: 0, failed: [] })))
    openApp('/rounds')
    expect(await screen.findByText(/^It ended on /)).toBeInTheDocument()
  })

  it('cannot be closed while the rebuild is being asked for', async () => {
    let answer = () => {}
    const held = new Promise<void>(done => (answer = done))
    server.use(
      http.post('*/api/v1/made/rebuild', async () => {
        await held
        return HttpResponse.json({ detail: 'The queue is down.' }, { status: 503 })
      }),
    )
    const { user } = openApp('/rounds')
    await user.click(await screen.findByRole('button', { name: 'Make again' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Make again' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /close|dismiss/i }))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    answer()
    expect(await screen.findByText(/It may not have started/)).toBeInTheDocument()
  })

  it('can make rounds when there are none', async () => {
    server.use(madeRoundsEmpty)
    const { user } = openApp('/rounds')
    await user.click(await screen.findByRole('button', { name: 'Make rounds now' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Make again' }))
    await waitFor(() => expect(mock.rebuilds).toEqual([{ size: 'quick' }]))
  })
})
