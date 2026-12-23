import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import { api, paths } from '../../src/api'
import { kindError, kindLoading, kindRefused, kindsEmpty, kindsError, kindsLoading } from '../../src/mocks/handlers'
import { samplePyramidRound, samplePyramidVersions, sampleScienceRound, sampleScienceVersions, sampleTemplates, sampleTrialQueue, sampleVerifyFail, sampleVerifyPass } from '../../src/mocks/templates'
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
    openApp('/kinds/nonsense!')
    expect(await screen.findByText('Not a kind of round')).toBeInTheDocument()
    server.use(kindLoading)
    const first = openApp('/kinds/give')
    expect(screen.queryByRole('heading', { level: 1, name: 'Give' })).toBeNull()
    first.unmount()
    server.use(kindError)
    openApp('/kinds/give')
    expect(await screen.findByRole('button', { name: /try again/i })).toBeInTheDocument()
  })

  it('lists DB-only templates alongside legacy kinds and filters them with Show', async () => {
    mock.templates = [
      ...sampleTemplates,
      { id: 'old_tpl', status: 'retired', live_version: null, latest_version: 1, trial_version: null, trial_meta: null, note: 'done', updated_at: '2026-12-01T00:00:00Z' },
    ]
    const { user } = openApp('/kinds')
    const table = await screen.findByRole('grid', { name: 'DB templates' })
    expect(within(table).getByText('number_pyramid')).toBeInTheDocument()
    expect(within(table).getByText('science_plant_parts')).toBeInTheDocument()
    expect(within(table).getByText('Retired')).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Show'), 'draft')
    expect(within(screen.getByRole('grid', { name: 'DB templates' })).getByText('number_pyramid')).toBeInTheDocument()
    expect(within(screen.getByRole('grid', { name: 'DB templates' })).queryByText('science_plant_parts')).not.toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Show'), 'live')
    expect(within(screen.getByRole('grid', { name: 'DB templates' })).getByText('science_plant_parts')).toBeInTheDocument()
    expect(within(screen.getByRole('grid', { name: 'DB templates' })).queryByText('number_pyramid')).not.toBeInTheDocument()
  })

  it('keeps legacy kinds visible when /api/v1/templates fails', async () => {
    server.use(http.get(`*${paths.templates}`, () => HttpResponse.json({ detail: 'down' }, { status: 503 })))
    openApp('/kinds')
    expect(await screen.findByRole('grid', { name: 'Kinds of round' })).toBeInTheDocument()
    expect(screen.queryByRole('grid', { name: 'DB templates' })).not.toBeInTheDocument()
  })

  it('reviews a DB-only template with revisions, verify-gated publish, back to draft, and retire', async () => {
    mock.templates = structuredClone(sampleTemplates)
    mock.templateVersions = { number_pyramid: structuredClone(samplePyramidVersions), science_plant_parts: structuredClone(sampleScienceVersions) }
    mock.templateRounds = { number_pyramid: samplePyramidRound, science_plant_parts: sampleScienceRound }
    mock.templateVerify = { number_pyramid: sampleVerifyFail }

    const { user } = openApp('/kinds/number_pyramid?step=abc')
    expect(await screen.findByRole('heading', { level: 1, name: 'Number pyramid' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Publish v2' })).toBeDisabled()
    expect(await screen.findByText('Warnings')).toBeInTheDocument()
    expect(screen.getByText('0 errors, 1 warning')).toBeInTheDocument()
    expect(screen.getByText('run run-42')).toBeInTheDocument()

    // Step switch and Next question
    const steps = screen.getByRole('group', { name: 'Step of difficulty' })
    await user.click(within(steps).getByRole('button', { name: 'Step 2' }))
    await user.click(within(steps).getByRole('button', { name: 'Next question' }))

    // Answer the preview pyramid and advance via Next
    await user.type(await screen.findByLabelText('Row 1, brick 1'), '7')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 1,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 1'), '3')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 2,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 2'), '4')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    await user.click(await screen.findByRole('button', { name: 'Next' }))

    // Select revision v1 (1 step only) resets step selection, then switch back to v2 (2 steps)
    const revisions = screen.getByRole('list', { name: 'Revisions' })
    await user.click(within(revisions).getByRole('button', { name: /^v1/ }))
    await waitFor(() => expect(within(steps).queryByRole('button', { name: 'Step 2' })).not.toBeInTheDocument())
    expect(screen.getByText(/Step 1 of 1: Three rows up to 10/)).toBeInTheDocument()
    await user.click(within(revisions).getByRole('button', { name: /^v2/ }))
    await waitFor(() => expect(within(steps).getByRole('button', { name: 'Step 2' })).toBeInTheDocument())

    // Verify fails -> Publish stays disabled and error list is shown
    await user.click(screen.getByRole('button', { name: 'Verify' }))
    expect(await screen.findByText('Fix verification errors before publishing this revision.')).toBeInTheDocument()
    expect(screen.getByText(/missing_audio/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Publish v2' })).toBeDisabled()

    // Verify passes -> Publish opens confirmation dialog and succeeds
    mock.templateVerify.number_pyramid = sampleVerifyPass
    await user.click(screen.getByRole('button', { name: 'Verify' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Publish v2' })).toBeEnabled())
    await user.clear(screen.getByLabelText('Review note'))
    await user.type(screen.getByLabelText('Review note'), 'checked by human')
    await user.click(screen.getByRole('button', { name: 'Publish v2' }))
    const dialog = await screen.findByRole('alertdialog')
    await user.click(within(dialog).getByRole('button', { name: 'Publish v2' }))
    await waitFor(() => expect(mock.templates.find(t => t.id === 'number_pyramid')).toMatchObject({ status: 'live', live_version: 2, note: 'checked by human' }))

    // Back to draft with a fresh status note and a quick reason for strata-agent, then Retire: the reason is not carried over
    await user.selectOptions(screen.getByLabelText('Reason'), 'Too hard')
    await user.type(await screen.findByLabelText('Status note'), 'needs tweaking')
    await user.click(screen.getByRole('button', { name: 'Back to draft' }))
    await waitFor(() => expect(mock.templates.find(t => t.id === 'number_pyramid')).toMatchObject({ status: 'draft', note: 'needs tweaking' }))
    await user.click(screen.getByRole('button', { name: 'Retire' }))
    await waitFor(() => expect(mock.templates.find(t => t.id === 'number_pyramid')?.status).toBe('retired'))
    expect(mock.templateReasons).toEqual(['', 'too_hard', ''])
    expect(screen.queryByLabelText('Reason')).not.toBeInTheDocument()
  })

  it('handles template verify/publish/status errors and specs without title or step labels', async () => {
    mock.templates = [{ id: 'bare_db', status: 'draft', live_version: null, latest_version: 1, trial_version: null, trial_meta: null, note: '', updated_at: '2026-12-20T00:00:00Z' }]
    mock.templateVersions = {
      bare_db: [{
        template_id: 'bare_db',
        version: 1,
        content_hash: 'abcdef1234567890',
        author: 'human',
        author_run_id: null,
        created_at: '2026-12-20T00:00:00Z',
        review_summary: { ok: false, mode: 'draft', errors: 1, warnings: 0 },
        spec: { id: 'bare_db', steps: ['raw'] },
      }],
    }
    mock.templateRounds = { bare_db: { ...sampleScienceRound, template_id: 'bare_db', template_version: 1 } }
    server.use(
      http.post(`*${paths.templates}/bare_db/versions/1/verify`, () => HttpResponse.json({ detail: 'verify boom' }, { status: 500 })),
      http.post(`*${paths.templates}/bare_db/status`, () => HttpResponse.json({ detail: 'status boom' }, { status: 500 })),
    )
    const first = openApp('/kinds/bare_db')
    expect(await screen.findByRole('heading', { level: 1, name: 'bare_db' })).toBeInTheDocument()
    expect(await screen.findByText('Failed')).toBeInTheDocument()
    expect(screen.getByText('1 error, 0 warnings')).toBeInTheDocument()
    await first.user.click(screen.getByRole('button', { name: 'Verify' }))
    expect(await screen.findByText('verify boom')).toBeInTheDocument()
    await first.user.click(screen.getByRole('button', { name: 'Retire' }))
    expect(await screen.findByText('status boom')).toBeInTheDocument()
    first.unmount()

    // Non-array steps fallback + publish failure
    mock.templateVersions.bare_db[0]!.spec = { id: 'bare_db' }
    server.use(
      http.post(`*${paths.templates}/bare_db/versions/1/verify`, () => HttpResponse.json({ ...sampleVerifyPass, template_id: 'bare_db', content_hash: 'abcdef1234567890' })),
      http.post(`*${paths.templates}/bare_db/publish`, () => HttpResponse.json({ detail: 'publish boom' }, { status: 500 })),
    )
    const second = openApp('/kinds/bare_db')
    await screen.findByRole('heading', { level: 1, name: 'bare_db' })
    await second.user.click(screen.getByRole('button', { name: 'Verify' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Publish v1' })).toBeEnabled())
    await second.user.click(screen.getByRole('button', { name: 'Publish v1' }))
    const dialog = await screen.findByRole('alertdialog')
    await second.user.click(within(dialog).getByRole('button', { name: 'Publish v1' }))
    expect(await screen.findAllByText('publish boom')).not.toHaveLength(0)
    second.unmount()
  })

  it('syncs legacy KindScreen publish/draft toggles with matching round_templates rows and gates Publish on verify', async () => {
    mock.templates = [{ id: 'give', status: 'draft', live_version: null, latest_version: 1, trial_version: null, trial_meta: null, note: '', updated_at: '2026-12-20T00:00:00Z' }]
    mock.templateVersions = {
      give: [{
        template_id: 'give',
        version: 1,
        content_hash: 'fedcba0987654321',
        author: 'migration',
        author_run_id: null,
        created_at: '2026-12-20T00:00:00Z',
        review_summary: { ok: true, mode: 'draft', errors: 0, warnings: 0 },
        spec: { id: 'give', steps: [{ label: 'numbers to 5' }] },
      }],
    }
    const { user } = openApp('/kinds/give')
    expect(await screen.findByRole('heading', { level: 1, name: 'Give' })).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Verify v1 for publish' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Publish' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Verify v1 for publish' }))
    expect(await screen.findByRole('region', { name: 'Publish verification report' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Publish' })).toBeEnabled()
    await user.click(screen.getByRole('button', { name: 'Publish' }))
    await waitFor(() => {
      expect(mock.templates.find(t => t.id === 'give')?.status).toBe('live')
      expect(mock.kinds.find(k => k.mode === 'give')?.status).toBe('live')
    })
    await user.click(await screen.findByRole('button', { name: 'Back to draft' }))
    await waitFor(() => {
      expect(mock.templates.find(t => t.id === 'give')?.status).toBe('draft')
      expect(mock.kinds.find(k => k.mode === 'give')?.status).toBe('draft')
    })
  })

  it('asks for a quick reason on a kind strata-agent drafted, and sends it with the change', async () => {
    mock.kinds = mock.kinds.map(k => (k.mode === 'give' ? { ...k, status: 'live' } : k))
    mock.templates = [{ id: 'give', status: 'live', live_version: 1, latest_version: 1, trial_version: null, trial_meta: null, note: '', updated_at: '2026-12-20T00:00:00Z' }]
    mock.templateVersions = { give: [{ ...sampleScienceVersions[0]!, template_id: 'give', author: 'strata-agent', author_run_id: '42' }] }
    const { user } = openApp('/kinds/give')
    await user.selectOptions(await screen.findByLabelText('Reason'), 'Unclear or confusing')
    await user.click(screen.getByRole('button', { name: 'Back to draft' }))
    await waitFor(() => expect(mock.templateReasons).toEqual(['unclear']))
    await waitFor(() => expect(screen.getByLabelText('Reason')).toHaveValue(''))
  })

  it('blocks legacy status changes and offers Retry when /api/v1/templates fails', async () => {
    server.use(http.get(`*${paths.templates}`, () => HttpResponse.json({ detail: 'down' }, { status: 503 })))
    const { user } = openApp('/kinds/give')
    expect(await screen.findByRole('heading', { level: 1, name: 'Give' })).toBeInTheDocument()
    expect(await screen.findByText('Could not check whether this kind has a matching DB template.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Publish' })).toBeDisabled()
    server.resetHandlers()
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Publish' })).toBeEnabled())
  })

  it('resets verification state when navigating between two templates with the same latest_version', async () => {
    mock.templates = [
      { id: 'tpl_a', status: 'draft', live_version: null, latest_version: 1, trial_version: null, trial_meta: null, note: '', updated_at: '2026-12-20T00:00:00Z' },
      { id: 'tpl_b', status: 'draft', live_version: null, latest_version: 1, trial_version: null, trial_meta: null, note: '', updated_at: '2026-12-20T00:00:00Z' },
    ]
    mock.templateVersions = {
      tpl_a: [{ ...sampleScienceVersions[0]!, template_id: 'tpl_a' }],
      tpl_b: [{ ...sampleScienceVersions[0]!, template_id: 'tpl_b', review_summary: { ok: true, mode: 'draft' } }],
    }
    mock.templateRounds = {
      tpl_a: { ...sampleScienceRound, template_id: 'tpl_a', template_version: 1 },
      tpl_b: { ...sampleScienceRound, template_id: 'tpl_b', template_version: 1 },
    }
    mock.templateVerify = { tpl_a: { ...sampleVerifyPass, template_id: 'tpl_a', content_hash: sampleScienceVersions[0]!.content_hash } }
    const { user, router } = openApp('/kinds/tpl_a')
    expect(await screen.findByRole('button', { name: 'Verify' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Verify' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Publish v1' })).toBeEnabled())
    await router.navigate('/kinds/tpl_b')
    await waitFor(() => expect(screen.getByRole('button', { name: 'Publish v1' })).toBeDisabled())
    expect(await screen.findByText('Passed')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Verification report' })).not.toBeInTheDocument()
  })

  it('renders a trial template natively in KindScreen with canary status and trial version', async () => {
    mock.templates = [
      {
        id: 'trial_tpl',
        status: 'trial',
        live_version: null,
        latest_version: 1,
        trial_version: 1,
        trial_meta: { stage: 'calibration', t1_pass: 1, t1_miss: 0 },
        note: 'calibrating',
        updated_at: '2026-12-22T00:00:00Z',
      },
    ]
    mock.templateVersions = {
      trial_tpl: [{ ...sampleScienceVersions[0]!, template_id: 'trial_tpl' }],
    }
    mock.templateRounds = {
      trial_tpl: { ...sampleScienceRound, template_id: 'trial_tpl', template_version: 1 },
    }
    openApp('/kinds/trial_tpl')
    expect(await screen.findByRole('heading', { level: 1, name: 'Plant parts' })).toBeInTheDocument()
    expect(await screen.findByText(/trial: latest v1, never published, trial v1\./)).toBeInTheDocument()
    expect(screen.getAllByText('Trial').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText(/T1 calibration/).length).toBeGreaterThanOrEqual(1)
    expect(screen.getByRole('button', { name: 'Verify' })).toBeInTheDocument()
  })

  it('renders TemplateTrialQueue on /kinds, supports Show=trial, and handles Promote/Quarantine/Rollback', async () => {
    mock.templateTrials = structuredClone(sampleTrialQueue)
    mock.templateTrials.queued.push({
      id: 'matching',
      title: 'Matching',
      version: 2,
      band: 'B0',
      is_live_refinement: true,
      skill_served: true,
      queue_reason: 'live_refinement:B0',
      review_provenance: 'verified_clean',
    })
    mock.templates = [
      { id: 'number_pyramid', status: 'trial', live_version: null, latest_version: 2, trial_version: 1, trial_meta: { stage: 'calibration' }, note: 't1', updated_at: '2026-12-22T00:00:00Z' },
      { id: 'live_canary', status: 'live', live_version: 1, latest_version: 2, trial_version: 2, trial_meta: null, note: 'canary', updated_at: '2026-12-22T00:00:00Z' },
      { id: 'science_plant_parts', status: 'live', live_version: 1, latest_version: 1, trial_version: null, trial_meta: null, note: 'live', updated_at: '2026-12-18T09:00:00Z' },
    ]
    const { user } = openApp('/kinds')
    expect(await screen.findByRole('heading', { name: 'Canary trial queue' })).toBeInTheDocument()
    expect(screen.getByText('3 / 4')).toBeInTheDocument()
    expect(screen.getAllByText('Verified clean').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('Reviewed with findings')).toBeInTheDocument()
    expect(await screen.findByText('science_plant_parts')).toBeInTheDocument()
    expect(screen.getByText('Trial v2')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Show'), 'trial')
    const dbTable = await screen.findByRole('grid', { name: 'DB templates' })
    expect(within(dbTable).getByText('number_pyramid')).toBeInTheDocument()
    expect(within(dbTable).getByText('live_canary')).toBeInTheDocument()
    expect(within(dbTable).queryByText('science_plant_parts')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Rollback Set the clock: quarters to v1' }))
    await waitFor(() => expect(mock.templateTrials.active.find(a => a.id === 'set_quarters')?.live_version).toBe(1))

    // Rejected queue action still triggers refresh of trials/templates/kinds
    let trialFetches = 0
    server.use(
      http.get(`*${paths.templates}/trials`, () => {
        trialFetches += 1
        return HttpResponse.json(mock.templateTrials)
      }),
      http.post(`*${paths.templates}/matching/trial/promote`, () => HttpResponse.json({ detail: 'stale' }, { status: 409 })),
    )
    const before = trialFetches
    await user.click(screen.getByRole('button', { name: 'Promote Matching v2' }))
    await waitFor(() => expect(trialFetches).toBeGreaterThan(before))
    server.resetHandlers()

    await user.click(screen.getByRole('button', { name: 'Promote Matching v2' }))
    await waitFor(() => expect(mock.templateTrials.active.find(a => a.id === 'matching')).toBeUndefined())

    await user.click(screen.getByRole('button', { name: 'Quarantine Number pyramid v1' }))
    await waitFor(() => expect(mock.templateTrials.active.find(a => a.id === 'number_pyramid')).toBeUndefined())

    // Optional-arg defaults omit expected_version / version / expected_live_version from the JSON body
    const sent: Record<string, unknown>[] = []
    mock.templateTrials = structuredClone(sampleTrialQueue)
    server.use(
      http.post(`*${paths.templates}/matching/trial/promote`, async ({ request }) => {
        sent.push((await request.json()) as Record<string, unknown>)
        return HttpResponse.json({ template: mock.templates[0], report: sampleVerifyPass })
      }),
      http.post(`*${paths.templates}/number_pyramid/trial/quarantine`, async ({ request }) => {
        sent.push((await request.json()) as Record<string, unknown>)
        return HttpResponse.json(mock.templates[0])
      }),
      http.post(`*${paths.templates}/set_quarters/rollback`, async ({ request }) => {
        sent.push((await request.json()) as Record<string, unknown>)
        return HttpResponse.json({ template: mock.templates[0], report: sampleVerifyPass })
      }),
    )
    await api.promoteTemplateTrial('matching')
    await api.quarantineTemplateTrial('number_pyramid', 'manual')
    await api.rollbackTemplateLive('set_quarters')
    expect(sent).toEqual([
      { note: '', verdict_reason: '' },
      { reason: 'manual', note: '', verdict_reason: '' },
      { note: '', verdict_reason: '' },
    ])
  })

  it('keeps legacy kinds usable and shows retry when /api/v1/templates/trials fails', async () => {
    server.use(http.get(`*${paths.templates}/trials`, () => HttpResponse.json({ detail: 'down' }, { status: 503 })))
    const { user } = openApp('/kinds')
    expect(await screen.findByRole('heading', { level: 1, name: 'Kinds' })).toBeInTheDocument()
    expect(screen.getByRole('grid', { name: 'Kinds of round' })).toBeInTheDocument()
    const retry = await screen.findByRole('button', { name: /try again/i })
    server.resetHandlers()
    mock.templateTrials = structuredClone(sampleTrialQueue)
    await user.click(retry)
    expect(await screen.findByRole('heading', { name: 'Canary trial queue' })).toBeInTheDocument()
  })

  it('supports starting, promoting, quarantining, and rolling back a trial on KindScreen and legacy Kind', async () => {
    mock.templates = [
      {
        id: 'number_pyramid',
        status: 'draft',
        live_version: null,
        latest_version: 2,
        trial_version: null,
        trial_meta: null,
        note: 'draft',
        updated_at: '2026-12-22T00:00:00Z',
      },
      {
        id: 'give',
        status: 'live',
        live_version: 2,
        latest_version: 2,
        trial_version: null,
        trial_meta: { prior_live_version: 1 },
        note: 'live',
        updated_at: '2026-12-22T00:00:00Z',
      },
    ]
    mock.templateVersions = {
      number_pyramid: structuredClone(samplePyramidVersions),
      give: [
        {
          template_id: 'give',
          version: 2,
          content_hash: '2222222222222222',
          author: 'strata-agent',
          author_run_id: null,
          created_at: '2026-12-22T00:00:00Z',
          review_summary: {
            ok: true,
            verify_errors: 0,
            verify_warnings: 0,
            render_defects: 0,
            review_findings: 0,
            sanity_ok: true,
            model_families: ['anthropic', 'google'],
          },
          spec: { id: 'give', steps: [{ label: 'numbers to 5' }] },
        },
        {
          template_id: 'give',
          version: 1,
          content_hash: '1111111111111111',
          author: 'migration',
          author_run_id: null,
          created_at: '2026-12-20T00:00:00Z',
          review_summary: null,
          spec: { id: 'give', steps: [{ label: 'numbers to 5' }] },
        },
      ],
    }
    mock.templateRounds = { number_pyramid: samplePyramidRound }
    mock.templateVerify = { number_pyramid: sampleVerifyPass }

    const first = openApp('/kinds/number_pyramid')
    await first.user.click(await screen.findByRole('button', { name: 'Start trial v2' }))
    await waitFor(() => expect(mock.templates.find(t => t.id === 'number_pyramid')).toMatchObject({ status: 'trial', trial_version: 2 }))
    await first.user.click(await screen.findByRole('button', { name: 'Promote trial v2' }))
    await waitFor(() => expect(mock.templates.find(t => t.id === 'number_pyramid')).toMatchObject({ status: 'live', live_version: 2, trial_version: null }))
    const revList = screen.getByRole('list', { name: 'Revisions' })
    await first.user.click(within(revList).getByRole('button', { name: /^v1/ }))
    await first.user.click(await screen.findByRole('button', { name: 'Start trial v1' }))
    await waitFor(() => expect(mock.templates.find(t => t.id === 'number_pyramid')?.trial_version).toBe(1))
    await first.user.click(await screen.findByRole('button', { name: 'Quarantine trial' }))
    await waitFor(() => expect(mock.templates.find(t => t.id === 'number_pyramid')?.trial_version).toBeNull())
    first.unmount()

    // TemplateKind provenance stays bound to the selected revision (null v1 is NOT masked by verified_clean live v2)
    mock.templates = mock.templates.map(t =>
      t.id === 'number_pyramid'
        ? { ...t, status: 'live', live_version: 2, trial_version: null, trial_meta: { prior_live_version: 1 } }
        : t,
    )
    mock.templateVersions.number_pyramid = [
      {
        ...samplePyramidVersions[0]!,
        version: 2,
        review_summary: {
          ok: true,
          verify_errors: 0,
          verify_warnings: 0,
          render_defects: 0,
          review_findings: 0,
          sanity_ok: true,
          model_families: ['anthropic', 'google'],
        },
      },
      { ...samplePyramidVersions[1]!, version: 1, review_summary: null },
    ]
    const rollbackView = openApp('/kinds/number_pyramid')
    expect(await screen.findByText('Verified clean')).toBeInTheDocument()
    const rbRevs = await screen.findByRole('list', { name: 'Revisions' })
    await rollbackView.user.click(within(rbRevs).getByRole('button', { name: /^v1/ }))
    await waitFor(() => expect(screen.queryByText('Verified clean')).not.toBeInTheDocument())
    await rollbackView.user.click(await screen.findByRole('button', { name: 'Rollback to v1' }))
    await waitFor(() => expect(mock.templates.find(t => t.id === 'number_pyramid')?.live_version).toBe(1))
    rollbackView.unmount()

    mock.kinds = mock.kinds.map(k => (k.mode === 'give' ? { ...k, status: 'live' } : k))
    server.use(http.post(`*${paths.templates}/give/rollback`, () => HttpResponse.json({ detail: 'rollback boom' }, { status: 500 })))
    const second = openApp('/kinds/give')
    expect(await screen.findByText('Verified clean')).toBeInTheDocument()
    await second.user.click(screen.getByRole('button', { name: 'Rollback to v1' }))
    expect(await screen.findByText('rollback boom')).toBeInTheDocument()
    server.resetHandlers()
    await second.user.click(screen.getByRole('button', { name: 'Rollback to v1' }))
    await waitFor(() => expect(mock.templates.find(t => t.id === 'give')?.live_version).toBe(1))
    second.unmount()
  })
})
