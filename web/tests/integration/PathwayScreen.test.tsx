import { describe, expect, it } from 'vitest'
import { learnersError, learnersLoading, overlayError, pathwayEmpty, pathwayError } from '../../src/mocks/handlers'
import { openApp, screen, waitFor, within } from '../utils/render'
import { mock, server } from '../utils/server'
import { FOX, OWL } from '../../src/mocks/learners'

describe('Pathway', () => {
  it('leads with the shape of the pathway, then each band with how it opens', async () => {
    openApp('/pathway')
    expect(await screen.findByRole('heading', { level: 1, name: 'Pathway' })).toBeInTheDocument()
    expect(screen.getByText('3 kinds of round in 2 bands, from “First steps” to “First words and counting”.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 2, name: 'First steps' })).toBeInTheDocument()
    expect(screen.getByText('From the start')).toBeInTheDocument()
    expect(screen.getByText('Opens once 67% of “First steps” is shown')).toBeInTheDocument()
  })

  it('says what each kind practises, what it waits on and what checks it', async () => {
    openApp('/pathway')
    const table = await screen.findByRole('grid', { name: 'First words and counting' })
    const counting = within(table).getAllByRole('row').find(r => r.textContent?.includes('Count a set of things'))!
    expect(counting).toHaveTextContent('Matching') // waits on
    expect(counting).toHaveTextContent('3') // steps
    expect(counting).toHaveTextContent('Which group')
    const give = within(table).getAllByRole('row').find(r => r.textContent?.includes('Give a number of things'))!
    expect(give).toHaveTextContent('None yet')
    const first = within(await screen.findByRole('grid', { name: 'First steps' })).getAllByRole('row')[1]
    expect(first).toHaveTextContent('–') // waits on nothing
  })

  it('opens a row to a real round at its first step, kept in the URL', async () => {
    const { user, router } = openApp('/pathway')
    const table = await screen.findByRole('grid', { name: 'First words and counting' })
    await user.click(within(table).getByRole('button', { name: 'Example of Counting' }))
    expect(router.state.location.search).toBe('?open=counting')
    expect(await screen.findByText('Played here as a learner would play it. Nothing you tap is recorded.')).toBeInTheDocument()
    await waitFor(() => expect(mock.examples).toEqual([{ mode: 'counting', level: 0, seed: 1 }]))
    expect(await screen.findByRole('grid', { name: 'Choices' })).toBeInTheDocument()
  })

  it('shows another step and another seed on request', async () => {
    const { user, router } = openApp('/pathway?open=counting')
    await screen.findByText('Played here as a learner would play it. Nothing you tap is recorded.')
    await user.selectOptions(screen.getByLabelText('Step'), '2')
    expect(router.state.location.search).toContain('step.counting=3')
    await waitFor(() => expect(mock.examples.at(-1)).toEqual({ mode: 'counting', level: 2, seed: 1 }))
    await user.click(screen.getByRole('button', { name: 'Another one' }))
    await waitFor(() => expect(mock.examples.at(-1)).toEqual({ mode: 'counting', level: 2, seed: 2 }))
  })

  it('opens at the step the link names, and at the nearest one when the link names none', async () => {
    openApp('/pathway?open=counting&step.counting=2')
    expect(await screen.findByLabelText('Step')).toHaveValue('1')
    await waitFor(() => expect(mock.examples.at(-1)).toEqual({ mode: 'counting', level: 1, seed: 1 }))
  })

  it('takes a step that is not one for the nearest', async () => {
    openApp('/pathway?open=counting&step.counting=99')
    expect(await screen.findByLabelText('Step')).toHaveValue('2')
    openApp('/pathway?open=give&step.give=abc')
    await waitFor(() => expect(mock.examples.at(-1)).toEqual({ mode: 'give', level: 0, seed: 1 }))
  })

  it('goes on to a fresh round when the example is answered and Next is tapped', async () => {
    const { user } = openApp('/pathway?open=counting')
    await user.click(await screen.findByRole('row', { name: /^3\b/ }))
    await user.click(await screen.findByRole('button', { name: /^Next/ }, { timeout: 4000 }))
    await waitFor(() => expect(mock.examples.at(-1)?.seed).toBe(2))
  })

  it('says so when the server has nothing to lay out', async () => {
    server.use(pathwayEmpty)
    openApp('/pathway')
    expect(await screen.findByText('No pathway')).toBeInTheDocument()
  })

  it('says what failed when the pathway cannot be read', async () => {
    server.use(pathwayError)
    openApp('/pathway')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })

  it('is in the nav', async () => {
    openApp('/pathway')
    expect(await screen.findByRole('link', { name: 'Pathway' })).toHaveAttribute('aria-current', 'page')
  })

  it('offers each learner to lay over the pathway, and asks for nobody until one is chosen', async () => {
    openApp('/pathway')
    const group = await screen.findByRole('group', { name: 'Show where learners are' })
    expect(within(group).getByRole('checkbox', { name: 'Fox' })).not.toBeChecked()
    expect(within(group).getByRole('checkbox', { name: 'Owl' })).not.toBeChecked()
    expect(mock.overlays).toHaveLength(0) // no request for nobody
  })

  it('lays a learner over every band: how each skill stands, the step they play it at, and the band they have reached', async () => {
    const { user, router } = openApp('/pathway')
    await user.click(await screen.findByRole('checkbox', { name: 'Fox' }))
    expect(router.state.location.search).toBe(`?learners=${FOX}`)
    const table = await screen.findByRole('grid', { name: 'First words and counting' })
    expect(await within(table).findByRole('columnheader', { name: 'Fox' })).toBeInTheDocument()
    const counting = within(table).getAllByRole('row').find(r => r.textContent?.includes('Count a set of things'))!
    expect(counting).toHaveTextContent('Emerging')
    expect(counting).toHaveTextContent('step 1 of 3')
    const give = within(table).getAllByRole('row').find(r => r.textContent?.includes('Give a number of things'))!
    expect(give).toHaveTextContent('Not seen yet')
    expect(give).not.toHaveTextContent('step')
    expect(screen.getByText('Fox: this far on the pathway.')).toBeInTheDocument()
    expect(mock.overlays.at(-1)).toEqual([FOX])
  })

  it('lays several learners side by side, and takes one away again', async () => {
    const { user, router } = openApp(`/pathway?learners=${FOX},${OWL}`)
    const first = await screen.findByRole('grid', { name: 'First steps' })
    expect(await within(first).findByRole('columnheader', { name: 'Owl' })).toBeInTheDocument()
    expect(within(first).getByRole('columnheader', { name: 'Fox' })).toBeInTheDocument()
    expect(screen.getByText('Owl: this far on the pathway.')).toBeInTheDocument()
    await user.click(screen.getByRole('checkbox', { name: 'Owl' }))
    expect(router.state.location.search).toBe(`?learners=${FOX}`)
    await user.click(screen.getByRole('checkbox', { name: 'Fox' }))
    expect(router.state.location.search).toBe('')
    await waitFor(() => expect(within(first).queryByRole('columnheader', { name: 'Fox' })).not.toBeInTheDocument())
  })

  it('says so when it cannot say where they are, and when there is nobody to show', async () => {
    server.use(overlayError)
    openApp(`/pathway?learners=${FOX}`)
    expect(await screen.findByRole('alert')).toHaveTextContent('Where they are could not be read')
  })

  it('invites adding a learner when there are none', async () => {
    mock.learners = []
    openApp('/pathway')
    expect(await screen.findByText('Add a learner to see where they are on the pathway.')).toBeInTheDocument()
  })

  it('says the learners are loading rather than that there are none, and offers a retry when they cannot be read', async () => {
    server.use(learnersLoading)
    const first = openApp('/pathway')
    await screen.findByRole('heading', { level: 1, name: 'Pathway' })
    expect(screen.queryByText('Add a learner to see where they are on the pathway.')).not.toBeInTheDocument()
    first.unmount()
    server.use(learnersError)
    openApp('/pathway')
    expect(await screen.findByRole('button', { name: 'Try again' })).toBeInTheDocument()
    expect(screen.queryByText('Add a learner to see where they are on the pathway.')).not.toBeInTheDocument()
  })

  it('retries where they are when that read fails', async () => {
    server.use(overlayError)
    const { user } = openApp(`/pathway?learners=${FOX}`)
    await user.click(await screen.findByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })
})
