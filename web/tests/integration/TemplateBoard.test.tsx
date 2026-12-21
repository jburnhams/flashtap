import { describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { renderRoutes } from 'strata-react/testing'
import { TemplateBoard, templateRoundToRound, type TemplateRoundOut } from '../../play'
import { paths, type Next } from '../../src/api'
import { samplePyramidRound, sampleScienceRound } from '../../src/mocks/templates'
import { openApp, screen, waitFor } from '../utils/render'
import { mock, server } from '../utils/server'

const mount = (el: React.ReactElement) => ({ user: userEvent.setup(), ...renderRoutes([{ index: true, element: el }]) })

describe('TemplateBoard', () => {
  it('maps option_match rounds onto Board, handles null pictures and optional fields, and respects still mode', async () => {
    const bare: TemplateRoundOut = {
      template_id: 'bare_tpl',
      template_version: 1,
      content_hash: 'h',
      snapshots: {},
      seed: 1,
      level: 0,
      choices: 2,
      scoring: 'option_match',
      interaction: 'select_one',
      skills: [{ skill: 'science.biology.plant_parts', role: 'primary' }],
      prompt: 'Pick one',
      say: 'Pick one',
      hear: '',
      done_feedback: '',
      read_aloud: true,
      say_on_hover: false,
    }
    const mapped = templateRoundToRound(bare, true)
    expect(mapped.read_aloud).toBe(false)
    expect(mapped.options).toEqual([])
    expect(mapped.pieces).toEqual([])
    expect(mapped.places).toEqual([])
    expect(mapped.answer).toBe('')
    expect(mapped.tries).toBeNull()

    const arranged = templateRoundToRound({
      ...bare,
      scoring: 'arrangement_match',
      interaction: 'give_n',
      pieces: [
        { id: 'p1', label: 'duck', word: 'duck', picture: 'noto:duck', caption: '', drawing: { kind: 'ten_frame', count: 2 } },
        { id: 'p2', label: 'ball', word: 'ball', picture: null, caption: 'b', drawing: null },
      ],
      places: [
        { id: 'b1', label: 'basket', word: 'basket', picture: 'noto:basket', takes: ['p1'], holds: 1 },
        { id: 'b2', label: 'box', word: 'box', picture: null, takes: ['p2'], holds: 1 },
      ],
    })
    expect(arranged.pieces.map(p => p.picture)).toEqual(['noto:duck', 'ball'])
    expect(arranged.places.map(p => p.picture)).toEqual(['noto:basket', 'box'])

    const answered = vi.fn()
    const { user } = mount(<TemplateBoard round={sampleScienceRound} onNext={() => undefined} onAnswered={answered} />)
    expect(await screen.findByRole('heading', { level: 1, name: sampleScienceRound.prompt })).toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: /^roots/ }))
    expect(answered).toHaveBeenCalledWith(expect.objectContaining({ first_answer: { option: 'roots' }, outcome: 'right' }), true)
  })

  it('plays a NumberPyramid verifier_check round through retry, right answer, rating, and Next', async () => {
    const onNext = vi.fn()
    const onAnswered = vi.fn()
    const onRated = vi.fn().mockResolvedValue(undefined)
    const onCheck = vi.fn()
      .mockResolvedValueOnce({ correct: false, score: 0, reason: '' })
      .mockResolvedValueOnce({ correct: true, score: 1, reason: null })
    const { user } = mount(
      <TemplateBoard
        round={samplePyramidRound}
        onNext={onNext}
        onAnswered={onAnswered}
        onRated={onRated}
        onCheck={onCheck}
      />,
    )
    expect(await screen.findByRole('heading', { level: 1, name: samplePyramidRound.prompt })).toBeInTheDocument()
    // Fill all three hidden bricks: (0,0)=7, (1,0)=3, (1,1)=9 (wrong first try)
    await user.type(screen.getByLabelText('Row 1, brick 1'), '7')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 1,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 1'), '3')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 2,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 2'), '9')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('Not quite yet. Have another try.')).toBeInTheDocument()

    // Fix brick (1,1) to 4 and submit again -> right
    await user.clear(screen.getByLabelText('Row 2, brick 2'))
    await user.type(screen.getByLabelText('Row 2, brick 2'), '4')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('That’s right.')).toBeInTheDocument()
    expect(onAnswered).toHaveBeenCalledWith(
      expect.objectContaining({ first_answer: { response: { values: [7, 3, 9] } }, tries: 2, outcome: 'right' }),
      false,
    )
    await user.click(screen.getByRole('radio', { name: 'Liked it' }))
    expect(onRated).toHaveBeenCalledWith(1)
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(onNext).toHaveBeenCalled()
  })

  it('ends as missed when tries run out, shows errors when onCheck rejects, and handles unmount mid-round', async () => {
    const onAnswered = vi.fn()
    const onCheck = vi.fn()
      .mockRejectedValueOnce(new Error('boom'))
      .mockResolvedValueOnce({ correct: false, score: 0, reason: 'Try sums again.' })
    const { user, unmount } = mount(
      <TemplateBoard
        round={{ ...samplePyramidRound, tries: 1 }}
        onNext={() => undefined}
        onAnswered={onAnswered}
        onCheck={onCheck}
      />,
    )
    await user.type(screen.getByLabelText('Row 1, brick 1'), '1')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 1,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 1'), '2')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 2,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 2'), '3')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('Could not check that answer.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('Out of tries for this one.')).toBeInTheDocument()
    expect(onAnswered).toHaveBeenCalledWith(expect.objectContaining({ tries: 1, outcome: 'missed' }), false)
    unmount()
  })

  it('reports left on unmount after a first wrong try, and handles missing onCheck and empty hidden cells', async () => {
    const onAnswered = vi.fn()
    const onCheck = vi.fn().mockResolvedValueOnce({ correct: false, score: 0, reason: null })
    const { user, unmount } = mount(
      <TemplateBoard
        round={{ ...samplePyramidRound, tries: 3, stimulus: { kind: 'number_pyramid', rows: [[null], [null, null], [2, 1, 3]], hidden: [[0, 0], [1, 0], [1, 1]] } }}
        onNext={() => undefined}
        onAnswered={onAnswered}
        onCheck={onCheck}
      />,
    )
    await user.type(screen.getByLabelText('Row 1, brick 1'), '1')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 1,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 1'), '2')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 2,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 2'), '3')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    await screen.findByText('Not quite yet. Have another try.')
    unmount()
    expect(onAnswered).toHaveBeenCalledWith(expect.objectContaining({ outcome: 'left', tries: 1 }), false)

    // Non-pyramid verifier_check fallback + omitted hidden array fallback + empty hidden list
    const fbCheck = vi.fn()
      .mockResolvedValueOnce({ correct: false, score: 0, reason: 'No.' })
      .mockResolvedValueOnce({ correct: true, score: 1, reason: null })
    const fbRated = vi.fn().mockResolvedValue(undefined)
    const fallbackRound: TemplateRoundOut = {
      ...samplePyramidRound,
      template_id: 'custom_check',
      prompt: 'Type the answer',
      tries: 2,
      stimulus: { kind: 'number_pyramid', rows: 'bad' },
    }
    const { user: u2 } = mount(<TemplateBoard round={fallbackRound} onNext={() => undefined} onCheck={fbCheck} onRated={fbRated} />)
    await u2.type(screen.getByLabelText('Answer'), 'wrong')
    await u2.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('No.')).toBeInTheDocument()
    await u2.clear(screen.getByLabelText('Answer'))
    await u2.type(screen.getByLabelText('Answer'), 'ok')
    await u2.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('That’s right.')).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'Liked it' })).toBeInTheDocument()

    // Fallback missed + missing onCheck disabled
    const noCheck = mount(<TemplateBoard round={{ ...samplePyramidRound, stimulus: { kind: 'number_pyramid', rows: [[3], [1, 2]], hidden: [] } }} onNext={() => undefined} />)
    expect(noCheck.container.querySelector('input')).toBeNull()
    noCheck.unmount()

    const missedFb = mount(<TemplateBoard round={{ ...fallbackRound, stimulus: undefined, tries: 1 }} onNext={() => undefined} onCheck={vi.fn().mockResolvedValue({ correct: false, score: 0, reason: '' })} />)
    await u2.type(missedFb.container.querySelector('input')!, 'nope')
    await u2.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('Out of tries for this one.')).toBeInTheDocument()
  })

  it('renders a decision carrying template_round in PlayScreen and records snapshots and response', async () => {
    mock.templateRounds.number_pyramid = samplePyramidRound
    const templateNext: Next = {
      id: 't'.repeat(32),
      session_id: 'e'.repeat(32),
      seq: 0,
      at: '2026-12-21T10:00:00Z',
      action: 'round',
      policy: 'utility@62',
      probability: 1,
      rounds_played: 0,
      candidates: [],
      offers: null,
      picked: null,
      rate: true,
      round: null,
      template_round: samplePyramidRound,
      skill: 'maths.number.add_sub.add_within_20',
      skill_title: 'Add within 20',
      rationale: ['practise'],
      why: 'Template practice.',
    }
    server.use(
      http.post(`*${paths.sessions}/:id/next`, ({ request }) => {
        void request
        return HttpResponse.json(templateNext)
      }),
    )
    const first = openApp(`/?mode=next&learner=${'a'.repeat(32)}`)
    expect(await screen.findByRole('heading', { level: 1, name: samplePyramidRound.prompt })).toBeInTheDocument()
    await first.user.type(screen.getByLabelText('Row 1, brick 1'), '7')
    await first.user.click(screen.getByRole('button', { name: /^Row 2, brick 1,/i }))
    await first.user.type(screen.getByLabelText('Row 2, brick 1'), '3')
    await first.user.click(screen.getByRole('button', { name: /^Row 2, brick 2,/i }))
    await first.user.type(screen.getByLabelText('Row 2, brick 2'), '4')
    await first.user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('That’s right.')).toBeInTheDocument()
    await first.user.click(screen.getByRole('radio', { name: 'Liked it' }))
    await waitFor(() => expect(mock.attempts).toHaveLength(1))
    expect(mock.attempts[0]).toMatchObject({
      mode: 'number_pyramid',
      version: 2,
      snapshots: samplePyramidRound.snapshots,
      first_answer: { response: { values: [7, 3, 4] } },
      outcome: 'right',
    })
    await first.user.click(screen.getByRole('button', { name: 'Next' }))
    first.unmount()

    // Also cover choice action carrying template_round with rate=false.
    const unratedChoice: Next = { ...templateNext, action: 'choice', rate: false, id: 'u'.repeat(32) }
    server.use(http.post(`*${paths.sessions}/:id/next`, () => HttpResponse.json(unratedChoice)))
    const second = openApp(`/?mode=next&learner=${'a'.repeat(32)}`)
    expect(await screen.findByRole('heading', { level: 1, name: samplePyramidRound.prompt })).toBeInTheDocument()
    expect(screen.queryByRole('radio', { name: 'Liked it' })).not.toBeInTheDocument()
    second.unmount()
  })
})
