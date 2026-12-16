import { describe, expect, it } from 'vitest'
import { kindError, kindLoading, kindRefused, kindsEmpty, kindsError, kindsLoading } from '../../src/mocks/handlers'
import { openApp, screen, waitFor, within } from '../utils/render'
import { mock, server } from '../utils/server'

describe('Kinds', () => {
  it('leads with how many kinds are live and how many are drafts, and lists each with how much it has been played', async () => {
    openApp('/kinds')
    expect(await screen.findByRole('heading', { level: 1, name: 'Kinds' })).toBeInTheDocument()
    expect(screen.getByText('2 kinds live, 1 kind still drafts.')).toBeInTheDocument()
    const table = screen.getByRole('grid', { name: 'Kinds of round' })
    const give = within(table).getAllByRole('row').find(r => r.textContent?.includes('Give'))!
    expect(give).toHaveTextContent('Draft')
    expect(give).toHaveTextContent('not yet reviewed')
    const counting = within(table).getAllByRole('row').find(r => r.textContent?.includes('Counting'))!
    expect(counting).toHaveTextContent('Live')
    expect(counting).toHaveTextContent('52')
  })

  it('filters to the drafts or the live kinds, kept in the link', async () => {
    const { user, router } = openApp('/kinds')
    await screen.findByRole('grid', { name: 'Kinds of round' })
    await user.selectOptions(screen.getByLabelText('Show'), 'draft')
    expect(router.state.location.search).toBe('?show=draft')
    const table = screen.getByRole('grid', { name: 'Kinds of round' })
    expect(within(table).queryByText('Counting')).not.toBeInTheDocument()
    expect(within(table).getByText('Give')).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Show'), 'live')
    expect(within(screen.getByRole('grid', { name: 'Kinds of round' })).queryByText('Give')).not.toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Show'), 'all')
    expect(router.state.location.search).toBe('')
  })

  it('starts a review of the drafts from the first one', async () => {
    const { user, router } = openApp('/kinds')
    await user.click(await screen.findByRole('link', { name: 'Review drafts' }))
    expect(router.state.location.pathname).toBe('/kinds/give')
    expect(router.state.location.search).toBe('?review=1')
  })

  it('offers no review once nothing is a draft', async () => {
    mock.kinds = mock.kinds.map(k => ({ ...k, status: 'live' }))
    openApp('/kinds')
    await screen.findByRole('heading', { level: 1, name: 'Kinds' })
    expect(screen.queryByRole('link', { name: 'Review drafts' })).not.toBeInTheDocument()
  })

  it('says when there are no kinds, while it loads and when it cannot be read', async () => {
    server.use(kindsEmpty)
    openApp('/kinds')
    expect(await screen.findByText('No kinds')).toBeInTheDocument()
    server.use(kindsLoading)
    const first = openApp('/kinds')
    expect(screen.queryByRole('heading', { level: 1, name: 'Kinds' })).toBeNull()
    first.unmount()
    server.use(kindsError)
    openApp('/kinds')
    expect(await screen.findByRole('button', { name: /try again/i })).toBeInTheDocument()
  })
})

describe('Kind', () => {
  it('plays a round of the kind at its first step, with nothing recorded', async () => {
    openApp('/kinds/give')
    expect(await screen.findByRole('heading', { level: 1, name: 'Give' })).toBeInTheDocument()
    expect(screen.getByText('Draft: never played by a learner.')).toBeInTheDocument()
    expect(screen.getByText('Draft: learners are never given this kind until it is published.')).toBeInTheDocument()
    expect(screen.getByText(/Played here as a learner would play it. Nothing you tap is recorded./)).toBeInTheDocument()
    await waitFor(() => expect(mock.examples).toEqual([{ mode: 'give', level: 0, seed: 1 }]))
  })

  it('shows one round from each step on request, and another question of the same step', async () => {
    const { user, router } = openApp('/kinds/counting')
    await screen.findByRole('heading', { level: 1, name: 'Counting' })
    const group = screen.getByRole('group', { name: 'Step of difficulty' })
    expect(within(group).getAllByRole('button', { pressed: false }).map(b => b.textContent)).toEqual(['Step 2', 'Step 3'])
    await user.click(within(group).getByRole('button', { name: 'Step 3' }))
    expect(router.state.location.search).toBe('?step=3')
    await waitFor(() => expect(mock.examples.at(-1)).toEqual({ mode: 'counting', level: 2, seed: 1 }))
    await user.click(within(group).getByRole('button', { name: 'Next question' }))
    await waitFor(() => expect(mock.examples.at(-1)).toEqual({ mode: 'counting', level: 2, seed: 2 }))
    expect(screen.getByText(/Step 3 of 3: numbers to 10, 4 to pick from/)).toBeInTheDocument()
  })

  it('opens at the step the link names, or the nearest when it names none', async () => {
    openApp('/kinds/counting?step=2')
    await waitFor(() => expect(mock.examples.at(-1)).toEqual({ mode: 'counting', level: 1, seed: 1 }))
    openApp('/kinds/counting?step=99')
    await waitFor(() => expect(mock.examples.at(-1)).toEqual({ mode: 'counting', level: 2, seed: 1 }))
    openApp('/kinds/counting?step=abc')
    await waitFor(() => expect(mock.examples.at(-1)).toEqual({ mode: 'counting', level: 0, seed: 1 }))
  })

  it('lists the round’s parameters and everything known of the kind, step by step', async () => {
    const { user } = openApp('/kinds/matching')
    await screen.findByRole('heading', { level: 1, name: 'Matching' })
    expect(screen.getByText('Live: played 31 times by 2 learners.')).toBeInTheDocument()
    await user.click(await screen.findByText('This round’s parameters'))
    expect(screen.getByText('Seed')).toBeInTheDocument()
    expect(screen.getByText('Packs')).toBeInTheDocument()

    const about = screen.getByRole('region', { name: 'About this kind' })
    expect(within(about).getByText('language.vocabulary.receptive (primary)')).toBeInTheDocument()
    const steps = screen.getByRole('grid', { name: 'Steps of difficulty' })
    const second = within(steps).getAllByRole('row')[2]
    expect(second).toHaveTextContent('4 to pick from')
    expect(second).toHaveTextContent('heard, not shown')
    expect(second).toHaveTextContent('shown 1.5 s')
    expect(second).toHaveTextContent('2 looks again')
    expect(second).toHaveTextContent('55%')
    expect(second).toHaveTextContent('1.8')
  })

  it('goes on to a fresh round when the example is answered and Next is tapped', async () => {
    const { user } = openApp('/kinds/counting')
    const choices = await screen.findByRole('grid', { name: 'Choices' })
    await user.click(within(choices).getByRole('row', { name: /^3\b/ }))
    await user.click(await screen.findByRole('button', { name: /^Next(?! question)/ }, { timeout: 4000 }))
    await waitFor(() => expect(mock.examples.at(-1)?.seed).toBe(2))
  })

  it('shows every kind when the link asks to show something that is not a choice', async () => {
    openApp('/kinds?show=nonsense')
    const table = await screen.findByRole('grid', { name: 'Kinds of round' })
    expect(within(table).getByText('Give')).toBeInTheDocument()
    expect(within(table).getByText('Counting')).toBeInTheDocument()
  })

  it('says what a kind never played and without aids shows instead of numbers', async () => {
    openApp('/kinds/counting')
    await screen.findByRole('heading', { level: 1, name: 'Counting' })
    const steps = screen.getByRole('grid', { name: 'Steps of difficulty' })
    expect(within(steps).getAllByRole('row')[1]).toHaveTextContent('–')
    expect(screen.getAllByText('Yes', { selector: 'dd' }).length).toBeGreaterThan(0)
  })

  it('publishes a draft and takes a live kind back to a draft, each with its note', async () => {
    const { user } = openApp('/kinds/give')
    await screen.findByRole('heading', { level: 1, name: 'Give' })
    await user.clear(screen.getByLabelText('Note'))
    await user.type(screen.getByLabelText('Note'), 'looks good')
    await user.click(screen.getByRole('button', { name: 'Publish' }))
    await waitFor(() => expect(mock.kinds.find(k => k.mode === 'give')).toMatchObject({ status: 'live', note: 'looks good' }))
    expect(await screen.findByRole('button', { name: 'Back to draft' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Back to draft' }))
    await waitFor(() => expect(mock.kinds.find(k => k.mode === 'give')?.status).toBe('draft'))
  })

  it('says why a kind cannot be drafted when the server refuses', async () => {
    server.use(kindRefused)
    const { user } = openApp('/kinds/counting')
    await screen.findByRole('heading', { level: 1, name: 'Counting' })
    await user.click(screen.getByRole('button', { name: 'Back to draft' }))
    expect(await screen.findByText('At least one kind must stay live: a learner would have nothing to play.')).toBeInTheDocument()
  })

  it('steps through the drafts in review mode, to the next one after this', async () => {
    mock.kinds = mock.kinds.map(k => (k.mode === 'matching' ? { ...k, status: 'draft' } : k))
    const { user, router } = openApp('/kinds/matching?review=1')
    await screen.findByRole('heading', { level: 1, name: 'Matching' })
    const nav = screen.getByRole('navigation', { name: 'Review of drafts' })
    await waitFor(() => expect(nav).toHaveTextContent('2 drafts to review'))
    await user.click(within(nav).getByRole('button', { name: 'Next draft' }))
    expect(router.state.location.pathname).toBe('/kinds/give')
    expect(await screen.findByRole('heading', { level: 1, name: 'Give' })).toBeInTheDocument()
    expect(await screen.findByText('No more drafts after this one.')).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Review of drafts' })).toHaveTextContent('2 drafts to review')
  })

  it('keeps a kind just published in the review, so publishing and moving on is one step', async () => {
    const { user } = openApp('/kinds/give?review=1')
    await screen.findByRole('heading', { level: 1, name: 'Give' })
    await user.click(screen.getByRole('button', { name: 'Publish' }))
    await waitFor(() => expect(mock.kinds.find(k => k.mode === 'give')?.status).toBe('live'))
    await waitFor(() => expect(screen.getByRole('navigation', { name: 'Review of drafts' })).toHaveTextContent('0 drafts to review'))
  })

  it('names a kind that is not one, and says when it cannot be read', async () => {
    openApp('/kinds/nonsense')
    expect(await screen.findByText('Not a kind of round')).toBeInTheDocument()
    server.use(kindLoading)
    const first = openApp('/kinds/give')
    expect(screen.queryByRole('heading', { level: 1, name: 'Give' })).toBeNull()
    first.unmount()
    server.use(kindError)
    openApp('/kinds/give')
    expect(await screen.findByRole('button', { name: /try again/i })).toBeInTheDocument()
  })
})
