import { Addresses } from '../../play/pictures'
import { addresses } from '../../src/pictures'
import { act, StrictMode, useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { installFakeSpeech, renderRoutes } from 'strata-react/testing'
import { ProvideVoice } from '../../play/voice'
import { NextAfter, TemplateBoard, templateRoundToRound, type TemplateRoundOut } from '../../play'
import { answers, hearTake, keepInk, MAX_INK_CHARS, paths, playStep, type Next } from '../../src/api'
import { samplePyramidRound, sampleScienceRound } from '../../src/mocks/templates'
import { HOLD_MS } from '../../src/NotThis'
import game from '../utils/game-round.json'
import { fireEvent } from '@testing-library/react'
import { openApp, screen, waitFor, within } from '../utils/render'
import { mock, server } from '../utils/server'

const mount = (el: React.ReactElement) => ({ user: userEvent.setup(), ...renderRoutes([{ index: true, element: el }]) })

describe('TemplateBoard', () => {
  it('draws what a template puts above its tiles and on each of them', () => {
    const ruler = (length: number) => ({ kind: 'ruler' as const, length, start: 0, ruler: 10, look: 'ribbon' as const })
    const round: TemplateRoundOut = {
      ...sampleScienceRound,
      stimulus: { drawing: { kind: 'jumps', low: 0, high: 10, jumps: [{ start: 2, end: 5, label: '+3' }], label_every: 1 } },
      options: sampleScienceRound.options!.map((o, i) => ({ ...o, picture: null, drawing: ruler(i + 2) })),
    }
    expect(templateRoundToRound(round).options.map(o => o.drawing)).toEqual(round.options!.map((_, i) => ruler(i + 2)))
    mount(<TemplateBoard round={round} onNext={() => undefined} onAnswered={() => undefined} />)
    expect(within(screen.getByRole('img', { name: 'Jumps on a number line' })).getByText('+3')).toBeInTheDocument()
    expect(within(screen.getByRole('grid', { name: 'Choices' })).queryAllByText(sampleScienceRound.options![0]!.label)).toHaveLength(0)
    const drawn = within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('img', { name: 'A 10 centimetre ruler', hidden: true })
    expect(new Set(drawn.map(svg => svg.innerHTML)).size).toBe(round.options!.length) // a ribbon of its own length on each
  })

  it('maps option_match rounds onto Board, handles null pictures and optional fields, and respects still mode', async () => {
    const bare: TemplateRoundOut = {
      template_id: 'bare_tpl',
      template_version: 1,
      candidate_key: 'bare_tpl',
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
    expect(arranged.places.map(p => p.picture)).toEqual(['noto:basket', ''])

    // a one-to-one counting round shows each item
    const counted = templateRoundToRound({ ...bare, pictures: ['noto:carrot'], stimulus: { kind: 'one_to_one_tags', count: 3 } })
    expect(counted.show).toBe('noto:carrot noto:carrot noto:carrot')

    const answered = vi.fn()
    const { user } = mount(<TemplateBoard round={sampleScienceRound} onNext={() => undefined} onAnswered={answered} />)
    expect(await screen.findByRole('heading', { level: 1, name: sampleScienceRound.prompt })).toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: /^roots/ }))
    expect(answered).toHaveBeenCalledWith(expect.objectContaining({ first_answer: { option: 'roots' }, outcome: 'right' }), true)
  })

  it('draws the array of a template round from its stimulus, and says its rows without the total', async () => {
    const round = {
      ...sampleScienceRound, scoring: 'option_match', interaction: 'select_one', prompt: 'How many dots are there?',
      stimulus: { mechanic: 'select_one', drawing: { kind: 'array', rows: 4, columns: 6 } },
      options: [{ id: 'n24', label: '24', picture: null }, { id: 'n10', label: '10', picture: null }],
    } as unknown as TemplateRoundOut
    mount(<TemplateBoard round={round} onNext={() => undefined} />)
    expect(await screen.findByRole('img', { name: '4 rows with 6 dots in each' })).toBeInTheDocument()
  })

  it('draws the particles of a template round from its stimulus', async () => {
    const round = {
      ...sampleScienceRound, scoring: 'option_match', interaction: 'select_one', prompt: 'Is this a solid, a liquid or a gas?',
      stimulus: { mechanic: 'select_one', drawing: { kind: 'particles', spacing: 'apart', arrangement: 'jumbled', motion: 'fly' } },
      options: [{ id: 'gas', label: 'gas', picture: null }, { id: 'solid', label: 'solid', picture: null }],
    } as unknown as TemplateRoundOut
    mount(<TemplateBoard round={round} onNext={() => undefined} />)
    expect(await screen.findByRole('img', { name: /^Particles in a box: .*fly about$/ })).toBeInTheDocument()
  })

  it('draws the food web of a template round and names it by its arrows', async () => {
    const round = {
      ...sampleScienceRound, scoring: 'option_match', interaction: 'select_one', prompt: 'Which one eats the grass?',
      stimulus: { mechanic: 'select_one', drawing: { kind: 'food_web', organisms: ['grass', 'rabbit', 'fox'], arrows: [['grass', 'rabbit'], ['rabbit', 'fox']] } },
      options: [{ id: 'rabbit', label: 'rabbit', picture: null }, { id: 'fox', label: 'fox', picture: null }],
    } as unknown as TemplateRoundOut
    mount(<TemplateBoard round={round} onNext={() => undefined} />)
    expect(await screen.findByRole('img', { name: 'Food web: rabbit eats grass, fox eats rabbit' })).toBeInTheDocument()
  })

  it('draws the Earth of a template round, asking nothing of its own', async () => {
    const round = {
      ...sampleScienceRound, scoring: 'option_match', interaction: 'select_one', prompt: 'Which half of the Earth has the longer day?',
      stimulus: { mechanic: 'select_one', drawing: { kind: 'daylight', position: 270 } },
      options: [{ id: 'north', label: 'The north half', picture: null }, { id: 'south', label: 'The south half', picture: null }],
    } as unknown as TemplateRoundOut
    mount(<TemplateBoard round={round} onNext={() => undefined} />)
    expect(await screen.findByRole('img', { name: 'The Earth going round a lamp' })).toBeInTheDocument()
    expect(screen.queryByRole('radio')).not.toBeInTheDocument()
  })

  it('asks strata-etch for the globe where there is one', async () => {
    const round = {
      ...sampleScienceRound, scoring: 'option_match', interaction: 'select_one', prompt: 'Which continent is the dot on?',
      stimulus: { mechanic: 'select_one', drawing: { kind: 'globe', lat: 10, lon: 20 } },
      options: [{ id: 'Africa', label: 'Africa', picture: null }, { id: 'Asia', label: 'Asia', picture: null }],
    } as unknown as TemplateRoundOut
    mount(
      <Addresses.Provider value={addresses({ url: '/etch/', pictures: {} })}>
        <TemplateBoard round={round} onNext={() => undefined} />
      </Addresses.Provider>,
    )
    const globe = await screen.findByRole('img', { name: 'A dot on a globe' })
    const asked = new URL(globe.querySelector('img')!.getAttribute('src')!, 'http://x').searchParams.get('name')
    expect(asked).toBe('map:world by=continents view=globe centre=10,20 dot=true')
    // A picture that fails to load leaves the round a globe to look at.
    fireEvent.error(globe.querySelector('img')!)
    expect(globe.querySelector('[data-marker="dot"]')).not.toBeNull()
  })

  it('draws the globe of a template round facing its dot, with nothing to turn', async () => {
    const round = {
      ...sampleScienceRound, scoring: 'option_match', interaction: 'select_one', prompt: 'Which continent is the dot on?',
      stimulus: { mechanic: 'select_one', drawing: { kind: 'globe', lat: 10, lon: 20 } },
      options: [{ id: 'Africa', label: 'Africa', picture: null }, { id: 'Asia', label: 'Asia', picture: null }],
    } as unknown as TemplateRoundOut
    mount(<TemplateBoard round={round} onNext={() => undefined} />)
    expect(await screen.findByRole('img', { name: 'A dot on a globe' })).toBeInTheDocument()
    // Facing the dot puts it in the middle of the face, and the turning buttons' row is hidden by the wrapper.
    expect(document.querySelector('[data-marker="dot"]')).toHaveAttribute('transform', 'translate(0.0 0.0)')
    expect(screen.getByRole('button', { name: 'Turn left', hidden: true }).closest('[inert]')).toHaveClass('[&_div:has(>button)]:hidden')
  })

  it.each([
    [true, [['cell.a', 'switch.a']], 'A circuit: switch on, 1 wire'],
    [false, [['cell.a', 'switch.a'], ['switch.b', 'lamp.a']], 'A circuit: switch off, 2 wires'],
  ])('draws the circuit of a template round without saying whether it lights (switch %s)', async (on, wires, name) => {
    const round = {
      ...sampleScienceRound, scoring: 'option_match', interaction: 'select_one', prompt: 'Will the lamp light?',
      stimulus: { mechanic: 'select_one', drawing: { kind: 'circuit', on, wires } },
      options: [{ id: 'yes', label: 'yes', picture: null }, { id: 'no', label: 'no', picture: null }],
    } as unknown as TemplateRoundOut
    mount(<TemplateBoard round={round} onNext={() => undefined} />)
    expect(await screen.findByRole('img', { name })).toBeInTheDocument()
    expect(document.querySelector('[data-part="lamp"]')).not.toBeNull()
    expect(document.querySelector('[data-lit]')).toBeNull()
  })

  it('draws the key of a template round to read, with nothing to change', async () => {
    const round = {
      ...sampleScienceRound, scoring: 'option_match', interaction: 'select_one', prompt: 'It has legs. Which animal is it?',
      stimulus: { mechanic: 'select_one', drawing: { kind: 'key', key: { ask: 'Does it have legs?', yes: { name: 'bee' }, no: { ask: 'Does it have a shell?', yes: { name: 'snail' }, no: { name: 'worm' } } } } },
      options: [{ id: 'bee', label: 'bee', picture: null }, { id: 'worm', label: 'worm', picture: null }],
    } as unknown as TemplateRoundOut
    mount(<TemplateBoard round={round} onNext={() => undefined} />)
    expect(await screen.findByText('Does it have legs?')).toBeInTheDocument()
    const branch = (path: string) => document.querySelector(`[data-branch="${path}"]`)
    expect(branch('y')).toHaveTextContent(/^bee$/)
    expect(branch('n')).toHaveTextContent('Does it have a shell?')
    expect(branch('ny')).toHaveTextContent(/^snail$/)
    expect(branch('nn')).toHaveTextContent(/^worm$/)
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
  })

  it('gives a tally to read its tiles to pick from, not a box to type in', async () => {
    const tile = (id: string, correct: boolean) => ({ id, label: id, word: id, correct, feedback: id })
    const round = {
      ...sampleScienceRound,
      scoring: 'verifier_check',
      interaction: 'select_one',
      stimulus: { display: { kind: 'tally', count: 3 } },
      options: [tile('more', false), tile('same', true)],
      answer: 'same',
    } as unknown as TemplateRoundOut
    const answered = vi.fn()
    const { user } = mount(<TemplateBoard round={round} onNext={() => undefined} onAnswered={answered} />)
    await user.click(await screen.findByRole('row', { name: /^same/ }))
    expect(answered).toHaveBeenCalledWith(expect.objectContaining({ first_answer: { option: 'same' } }), true)
    expect(screen.queryByRole('textbox')).toBeNull()
  })

  it.each([['u[s]ual', /^s$/], ['usual', /^usual$/]])('marks %s in the heading of a question about it', async (highlight, marked) => {
    const prompt = 'What sound is the s in usual?'
    mount(<TemplateBoard round={{ ...sampleScienceRound, prompt, say: prompt, stimulus: { mark: highlight } }} onNext={() => undefined} />)
    const heading = await screen.findByRole('heading', { level: 1, name: prompt })
    expect(heading.querySelector('mark')).toHaveTextContent(marked)
  })

  it('draws tiles that have a drawing, though their picture names differ in length', async () => {
    const tile = (id: string) => ({ ...sampleScienceRound.options![0], id, label: `a ${id}`, word: `a ${id}`, picture: id, correct: id === 'cone', feedback: '', drawing: { kind: 'solid' as const, shape: id as 'cone' } })
    mount(<TemplateBoard round={{ ...sampleScienceRound, prompt: 'Find the cone.', say: 'Find the cone.', stimulus: {}, options: ['cylinder', 'pyramid', 'cone'].map(tile) }} onNext={() => undefined} />)
    const cone = await screen.findByRole('row', { name: /cone/ })
    expect(cone.querySelector('svg')).not.toBeNull()
    expect(cone).not.toHaveTextContent('cone')
  })

  it('takes another press as the next try where a press is the answer, though the miss has not cleared yet', async () => {
    const onCheck = vi.fn()
      .mockResolvedValueOnce({ correct: false, score: 0, reason: '' })
      .mockResolvedValueOnce({ correct: true, score: 1, reason: null })
    const [dog, cat] = ['dog', 'cat'].map(token => ({ token }))
    const stimulus = { kind: 'pattern_continue', mode: 'objects', input: 'choose', instruction: 'What comes next?', rows: [{ shown: [dog, cat, dog], ask: 1 }], bank: [dog, cat] }
    const round = { ...samplePyramidRound, prompt: 'What comes next?', say: 'What comes next?', stimulus } as unknown as TemplateRoundOut
    const { user } = mount(<TemplateBoard round={round} onNext={() => undefined} onCheck={onCheck} />)
    const choice = (name: string) => within(screen.getByRole('group', { name: 'Choices' })).getByRole('button', { name })
    await screen.findByRole('heading', { level: 1, name: 'What comes next?' })
    await user.click(choice('dog'))
    expect(await screen.findByText('Not quite yet. Have another try.')).toBeInTheDocument()
    // The same thing again is no new try; another is.
    await user.click(choice('dog'))
    expect(onCheck).toHaveBeenCalledTimes(1)
    await user.click(choice('cat'))
    expect(await screen.findByText('That’s right.')).toBeInTheDocument()
    expect(onCheck.mock.calls.map(([response]) => response)).toEqual([{ rows: [['dog']] }, { rows: [['cat']] }])
  })

  it('plays a NumberPyramid verifier_check round through retry, right answer and Next', async () => {
    const onNext = vi.fn()
    const onAnswered = vi.fn()
    const onCheck = vi.fn()
      .mockResolvedValueOnce({ correct: false, score: 0, reason: '' })
      .mockResolvedValueOnce({ correct: true, score: 1, reason: null })
    const { user } = mount(
      <StrictMode>
        <TemplateBoard
          round={samplePyramidRound}
          onNext={onNext}
          onAnswered={onAnswered}
          onCheck={onCheck}
        />
      </StrictMode>,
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
    await user.click(await screen.findByRole('button', { name: /^Next/ }))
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
    expect(screen.queryByText(/try again/i)).not.toBeInTheDocument()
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
    const fallbackRound: TemplateRoundOut = {
      ...samplePyramidRound,
      template_id: 'custom_check',
      prompt: 'Type the answer',
      tries: 2,
      stimulus: { kind: 'number_pyramid', rows: 'bad' },
    }
    const fbNext = vi.fn()
    const { user: u2, unmount: closeFallback } = mount(<TemplateBoard round={fallbackRound} onNext={fbNext} onCheck={fbCheck} />)
    await u2.type(screen.getByLabelText('Answer'), 'wrong')
    await u2.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('No.')).toBeInTheDocument()
    await u2.clear(screen.getByLabelText('Answer'))
    await u2.type(screen.getByLabelText('Answer'), 'ok')
    await u2.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('That’s right.')).toBeInTheDocument()
    await u2.click(await screen.findByRole('button', { name: /^Next/ }))
    expect(fbNext).toHaveBeenCalledTimes(1)
    closeFallback()

    // Fallback missed + missing onCheck disabled
    const noCheck = mount(<TemplateBoard round={{ ...samplePyramidRound, stimulus: { kind: 'number_pyramid', rows: [[3], [1, 2]], hidden: [] } }} onNext={() => undefined} />)
    expect(noCheck.container.querySelector('input')).toBeNull()
    noCheck.unmount()

    const missedFb = mount(<TemplateBoard round={{ ...fallbackRound, stimulus: undefined, tries: 1 }} onNext={() => undefined} onCheck={vi.fn().mockResolvedValue({ correct: false, score: 0, reason: '' })} />)
    await u2.type(missedFb.container.querySelector('input')!, 'nope')
    await u2.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('Out of tries for this one.')).toBeInTheDocument()
  })

  it('offers a grown-up Not this on a template round made ahead, named by its template', async () => {
    const made = {
      id: 'm'.repeat(32), session_id: 'e'.repeat(32), seq: 0, at: '2026-12-21T10:00:00Z', action: 'round', policy: 'picker@3', probability: 1,
      rounds_played: 0, candidates: [], offers: null, picked: null, rate: false, round: null, template_round: { ...samplePyramidRound, candidate_key: '' },
      skill: 'maths.number.add_sub.add_within_20', skill_title: 'Add within 20', rationale: ['made_ahead'], why: 'Made for today.',
    }
    server.use(http.post(`*${paths.sessions}/:id/next`, () => HttpResponse.json(made)))
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { unmount, user } = openApp(`/?mode=next&learner=${'a'.repeat(32)}`, { user: { advanceTimers: vi.advanceTimersByTime } })
    try {
      expect(await screen.findByRole('heading', { level: 1, name: samplePyramidRound.prompt })).toBeInTheDocument()
      const corner = screen.getByRole('button', { name: 'For a grown-up: hold to withdraw this round' })
      await user.pointer({ keys: '[MouseLeft>]', target: corner })
      vi.advanceTimersByTime(HOLD_MS + 50)
      expect(await screen.findByRole('dialog', { name: 'Not this round?' })).toHaveTextContent(/number pyramid: its rounds not yet played/)
      await user.pointer({ keys: '[/MouseLeft]' })
    } finally {
      vi.useRealTimers()
    }
    unmount()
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
      rate: false,
      round: null,
      template_round: { ...samplePyramidRound, candidate_key: '' },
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
    await first.user.click(await screen.findByRole('button', { name: /^Next/ }))
    await waitFor(() => expect(mock.attempts).toHaveLength(1))
    expect(mock.attempts[0]).toMatchObject({
      mode: 'number_pyramid',
      version: 2,
      snapshots: samplePyramidRound.snapshots,
      first_answer: { response: { values: [7, 3, 4] } },
      outcome: 'right',
    })
    first.unmount()

    // A dynamic candidate key is the kind the answer is logged under.
    const dynamicRound: TemplateRoundOut = { ...samplePyramidRound, candidate_key: 'number_pyramid:maths.number.add_sub.add_within_20' }
    const dynamic: Next = { ...templateNext, id: 'u'.repeat(32), template_round: dynamicRound }
    server.use(http.post(`*${paths.sessions}/:id/next`, () => HttpResponse.json(dynamic)))
    const second = openApp(`/?mode=next&learner=${'a'.repeat(32)}`)
    expect(await screen.findByRole('heading', { level: 1, name: samplePyramidRound.prompt })).toBeInTheDocument()
    await second.user.type(screen.getByLabelText('Row 1, brick 1'), '7')
    await second.user.click(screen.getByRole('button', { name: /^Row 2, brick 1,/i }))
    await second.user.type(screen.getByLabelText('Row 2, brick 1'), '3')
    await second.user.click(screen.getByRole('button', { name: /^Row 2, brick 2,/i }))
    await second.user.type(screen.getByLabelText('Row 2, brick 2'), '4')
    await second.user.click(screen.getByRole('button', { name: 'Check' }))
    await waitFor(() => expect(mock.attempts.length).toBe(2))
    expect(mock.attempts[1]!.mode).toBe('number_pyramid:maths.number.add_sub.add_within_20')
    second.unmount()
  })

  it('sends the pen recording of a drawn sheet after its answer', async () => {
    const stimulus = {
      kind: 'pen_canvas',
      scene: { size: [1000, 700], objects: [], regions: [] },
      tools: ['pen'],
      inks: ['black'],
      instruction: 'Draw a line.',
      tasks: [],
    }
    const sheet: Next = {
      id: 'p'.repeat(32),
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
      rate: false,
      round: null,
      template_round: { ...samplePyramidRound, candidate_key: 'sheet', prompt: 'Draw a line', stimulus },
      skill: 'maths.number.add_sub.add_within_20',
      skill_title: 'Add within 20',
      rationale: ['practise'],
      why: 'Template practice.',
    }
    let drawn: unknown = null
    server.use(
      http.post(`*${paths.sessions}/:id/next`, () => HttpResponse.json(sheet)),
      http.post('*/api/v1/templates/:id/check', () => HttpResponse.json({ correct: true, score: 1 })),
      http.put(`*${paths.attempts}/:id/ink`, async ({ request }) => {
        drawn = await request.json()
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const app = openApp(`/?mode=next&learner=${'a'.repeat(32)}`)
    const sheetImage = await screen.findByRole('img', { name: /^Draw a line/ })
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue(DOMRect.fromRect({ width: 1000, height: 700 }))
    for (const [type, x] of [['pointerdown', 100], ['pointermove', 300], ['pointerup', 300]] as const)
      fireEvent(sheetImage, new PointerEvent(type, { bubbles: true, pointerId: 1, pointerType: 'mouse', button: type === 'pointermove' ? -1 : 0, buttons: type === 'pointerup' ? 0 : 1, clientX: x, clientY: 200 }))
    await app.user.click(screen.getByRole('button', { name: /done|check/i }))
    await waitFor(() => expect(drawn).toMatchObject({ format: 'strata.ink', version: 1 }))
    expect(mock.attempts).toHaveLength(1)
    expect(mock.attempts[0]).not.toHaveProperty('ink')
  })

  it('does not keep an empty or an outsized recording', () => {
    const before = answers.snapshot().waiting
    const ink = { format: 'strata.ink', version: 1, sheet: { width: 1, height: 1 }, device: { dpr: 1, unitsPerPx: 1 }, startedAt: 0, events: [] } as const
    keepInk('e'.repeat(32), { ...ink, events: [] }, 'x')
    keepInk('e'.repeat(32), { ...ink, events: [{ seq: 1, t: 0, type: 'stamp', kind: 'x'.repeat(MAX_INK_CHARS), place: [0, 0] }] }, 'x')
    expect(answers.snapshot().waiting).toBe(before)
  })

  it('maps visual stimulus fields, freezes edits while checking, captures answered_at early, and records left on unmount', async () => {
    const stimMapped = templateRoundToRound({
      ...sampleScienceRound,
      stimulus: {
        show: 'override-show',
        clock: { hours: 3, minutes: 0, face: 'teaching', numbers: 'all', minute_numbers: false, digits: false, step: 30 },
        run: ['1', '?', '3'],
        exposure_ms: 1500,
        peeks: 2,
      },
    })
    expect(stimMapped.show).toBe('override-show')
    expect(stimMapped.clock?.hours).toBe(3)
    expect(stimMapped.run).toEqual(['1', '?', '3'])
    expect(stimMapped.exposure_ms).toBe(1500)
    expect(stimMapped.peeks).toBe(2)

    const bareStim = templateRoundToRound({ ...sampleScienceRound, stimulus: undefined })
    expect(bareStim.run).toEqual([])
    expect(bareStim.exposure_ms).toBeNull()
    expect(bareStim.peeks).toBe(0)

    let resolveCheck!: (v: { correct: boolean; score: number; reason: string | null }) => void
    const pending = new Promise<{ correct: boolean; score: number; reason: string | null }>(r => { resolveCheck = r })
    const onAnswered = vi.fn()
    const { user, unmount } = mount(
      <StrictMode>
        <TemplateBoard
          round={{ ...samplePyramidRound, tries: 3 }}
          onNext={() => undefined}
          onAnswered={onAnswered}
          onCheck={() => pending}
        />
      </StrictMode>,
    )
    await user.type(screen.getByLabelText('Row 1, brick 1'), '1')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 1,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 1'), '2')
    await user.click(screen.getByRole('button', { name: /^Row 2, brick 2,/i }))
    await user.type(screen.getByLabelText('Row 2, brick 2'), '3')
    const beforeSubmit = Date.now()
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled()
    expect(screen.queryByLabelText('Row 2, brick 2')).toBeNull()
    await new Promise(r => setTimeout(r, 20))
    const beforeResolve = Date.now()
    unmount()
    resolveCheck({ correct: false, score: 0, reason: null })
    await waitFor(() => expect(onAnswered).toHaveBeenCalledTimes(1))
    const [payload] = onAnswered.mock.calls[0]!
    expect(payload.outcome).toBe('left')
    const answeredMs = Date.parse(payload.answered_at)
    expect(answeredMs).toBeGreaterThanOrEqual(beforeSubmit - 10)
    expect(answeredMs).toBeLessThan(beforeResolve)
  })

  it('renders interactive verifier_check widgets for set_clock, build_chart, stamp_grid, step_pattern, and mix_paints', async () => {
    const ok = vi.fn().mockResolvedValue({ correct: true, score: 1, reason: null })
    const base: TemplateRoundOut = { ...samplePyramidRound, tries: 2 }

    // set_clock (teaching + digits + railway)
    const c1 = mount(<TemplateBoard round={{ ...base, interaction: 'set_clock', stimulus: { clock: { hours: 3, minutes: 0, face: 'teaching', numbers: 'all', minute_numbers: false, digits: true, step: 30 } } }} onNext={() => undefined} onCheck={ok} />)
    await c1.user.click(screen.getByRole('button', { name: 'Check' }))
    await waitFor(() => expect(ok).toHaveBeenCalledWith({ hours: 3, minutes: 0 }, 1))
    c1.unmount()

    const c2 = mount(<TemplateBoard round={{ ...base, interaction: 'set_clock', stimulus: { clock: { hours: 15, minutes: 0, face: 'railway', numbers: 'all', minute_numbers: false, digits: false, step: 30 } } }} onNext={() => undefined} onCheck={ok} />)
    await c2.user.click(screen.getByRole('button', { name: 'Check' }))
    c2.unmount()

    // build_chart (pictogram renders renderPicture; leave category B untouched to hit 0 default)
    const ch = mount(<TemplateBoard round={{ ...base, interaction: 'build_chart', stimulus: { chart: { title: 'Chart', look: 'pictogram', max: 3, categories: [{ id: 'a', label: 'A', picture: 'noto:cow' }, { id: 'b', label: 'B', picture: 'noto:pig' }] } } }} onNext={() => undefined} onCheck={ok} />)
    await ch.user.click(screen.getByRole('button', { name: 'Add one A' }))
    await ch.user.click(screen.getByRole('button', { name: 'Check' }))
    await waitFor(() => expect(ok).toHaveBeenCalledWith({ counts: [1, 0] }, 1))
    ch.unmount()

    // stamp_grid (with mirror + target)
    const sg = mount(<TemplateBoard round={{ ...base, interaction: 'stamp_grid', stimulus: { stamps: { title: 'Grid', rows: 2, columns: 2, stamp: 'noto:star', label: 'star', mirror: 'vertical', start: ['#.', '..'], target: ['.#', '..'] } } }} onNext={() => undefined} onCheck={ok} />)
    await sg.user.click(screen.getAllByRole('gridcell')[1]!)
    await sg.user.click(screen.getByRole('button', { name: 'Check' }))
    await waitFor(() => expect(ok).toHaveBeenCalledWith(expect.objectContaining({ grid: expect.any(Array) }), expect.any(Number)))
    sg.unmount()

    // stamp_grid (no mirror, no target)
    const sg2 = mount(<TemplateBoard round={{ ...base, interaction: 'stamp_grid', stimulus: { stamps: { title: 'Grid', rows: 2, columns: 2, stamp: 'noto:star', label: 'star', mirror: null, start: ['..', '..'], target: [] } } }} onNext={() => undefined} onCheck={ok} />)
    sg2.unmount()

    // step_pattern (click before and after done)
    const sq = mount(<TemplateBoard round={{ ...base, interaction: 'step_pattern', stimulus: { sequencer: { title: 'Beats', rows: [{ id: 'd', label: 'Drum', pitch: 220 }], steps: 2, target: ['#.' ] } } }} onNext={() => undefined} onCheck={ok} />)
    const beat1 = screen.getByRole('button', { name: /Drum.*beat 1/i })
    await sq.user.click(beat1)
    await sq.user.click(screen.getByRole('button', { name: 'Check' }))
    await waitFor(() => expect(ok).toHaveBeenCalledWith({ pattern: '#.' }, 1))
    await sq.user.click(beat1) // no-op when done
    sq.unmount()

    // mix_paints (toggle paint on/off, pick 2, ignore 3rd, submit, click after done)
    const mx = mount(<TemplateBoard round={{ ...base, interaction: 'mix_paints', stimulus: { mixer: { title: 'Mix', paints: [{ id: 'r', label: 'Red', css: '#f00' }, { id: 'b', label: 'Blue', css: '#00f' }, { id: 'y', label: 'Yellow', css: '#ff0' }] } } }} onNext={() => undefined} onCheck={ok} />)
    const red = screen.getByRole('button', { name: /Red/ })
    const blue = screen.getByRole('button', { name: /Blue/ })
    const yellow = screen.getByRole('button', { name: /Yellow/ })
    await mx.user.click(red)
    await mx.user.click(red) // deselect
    await mx.user.click(red)
    await mx.user.click(blue)
    await mx.user.click(yellow) // ignored when 2 already picked
    await mx.user.click(screen.getByRole('button', { name: 'Check' }))
    await waitFor(() => expect(ok).toHaveBeenCalledWith({ paints: ['r', 'b'] }, 1))
    await mx.user.click(red) // no-op when done
    mx.unmount()
  })

  it('dispatches all built-in Wave 1 MEP maths stimulus kinds through ExerciseBoard and guards malformed payloads', () => {
    const ok = vi.fn().mockResolvedValue({ correct: true, score: 1, reason: null })
    const valid: { stim: Record<string, unknown>; check: (view: ReturnType<typeof mount>) => void }[] = [
      { stim: { kind: 'bar_model', whole: 10, parts: [4, null] }, check: v => expect(v.getByLabelText('Missing part')).toBeInTheDocument() },
      { stim: { kind: 'column_addition', terms: [12, 34], width: 2 }, check: v => expect(v.getByRole('button', { name: 'Carry O, blank' })).toBeInTheDocument() },
      { stim: { kind: 'comparison_signs', values: [3, 5] }, check: v => expect(v.getByRole('radio', { name: 'less than' })).toBeInTheDocument() },
      { stim: { kind: 'fact_family', numbers: [2, 3, 5] }, check: v => expect(v.getByRole('button', { name: 'Use two' })).toBeInTheDocument() },
      { stim: { kind: 'fraction_shading', cells: 4, numerator: 1, denominator: 4 }, check: v => expect(v.getAllByRole('button', { name: /cell|part|square/i }).length).toBeGreaterThanOrEqual(4) },
      { stim: { kind: 'missing_equation', left: 3, op: '+', right: null, result: 7 }, check: v => expect(v.getByLabelText('Missing number')).toBeInTheDocument() },
      { stim: { kind: 'number_sequence', terms: [2, 4, null], hidden_indices: [2] }, check: v => expect(v.getByLabelText('Term 3')).toBeInTheDocument() },
      { stim: { kind: 'operation_chain', nodes: [2, null], operations: [['+', 3]], hidden_indices: [1] }, check: v => expect(v.getByLabelText('Box 2')).toBeInTheDocument() },
    ]
    for (const { stim, check } of valid) {
      const view = mount(<TemplateBoard round={{ ...samplePyramidRound, level: null, stimulus: stim }} onNext={() => undefined} onCheck={ok} />)
      expect(view.queryByLabelText('Answer')).toBeNull()
      expect(view.container.querySelector(`[data-stimulus-kind="${String(stim.kind)}"]`)).not.toBeNull()
      check(view)
      view.unmount()
    }
    const invalid: Record<string, unknown>[] = [
      { kind: 'bar_model' },
      { kind: 'column_addition' },
      { kind: 'comparison_signs' },
      { kind: 'fact_family' },
      { kind: 'fraction_shading' },
      { kind: 'missing_equation' },
      { kind: 'number_sequence', terms: [] },
      { kind: 'number_sequence', hidden_indices: [] },
      { kind: 'operation_chain', nodes: [] },
      { kind: 'operation_chain', operations: [] },
    ]
    for (const stim of invalid) {
      const view = mount(<TemplateBoard round={{ ...samplePyramidRound, stimulus: stim }} onNext={() => undefined} onCheck={ok} />)
      expect(view.getByLabelText('Answer')).toBeInTheDocument()
      view.unmount()
    }
  })

  it('draws a picture board and shows what the server says about a miss, counting the checks', async () => {
    const onCheck = vi.fn().mockResolvedValue({
      correct: false, score: 0, reason: 'wrong_value', message: 'Count both sides again.',
      item_statuses: ['wrong', null], item_messages: ['Count both sides again.', null], highlight: [], demo: null, act_out: null,
    })
    const round: TemplateRoundOut = { ...samplePyramidRound, tries: 3, stimulus: { kind: 'sequence_rule', mode: 'terms', display: 'list', sequences: [{ shown: [1, 2, 3, 4], ask: 2 }], instruction: 'What comes next?' } }
    const { user, container } = mount(<TemplateBoard round={round} onNext={() => undefined} onCheck={onCheck} />)
    expect(container.querySelector('[data-stimulus-kind="sequence_rule"]')).not.toBeNull()
    expect(screen.queryByLabelText('Answer')).toBeNull()
    await user.type(screen.getByLabelText('Term 1 value'), '9')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    await waitFor(() => expect(onCheck).toHaveBeenCalledWith(expect.anything(), 1))
    expect((await screen.findAllByText(/Count both sides again/)).length).toBeGreaterThan(0)
  })

  it('plays a game a step at a time through onPlay, and says when a step fails', async () => {
    const onPlay = vi.fn().mockRejectedValueOnce(new Error('away')).mockResolvedValue({ view: game.drawn })
    const round = game.round as unknown as TemplateRoundOut
    const { user } = mount(<TemplateBoard round={round} onNext={() => undefined} onPlay={onPlay} />)
    const die = await screen.findByRole('button', { name: /throw/i })
    await user.click(die)
    expect(await screen.findByText('Could not make that move. Try again.')).toBeInTheDocument()
    await user.click(die)
    await waitFor(() => expect(screen.queryByText('Could not make that move. Try again.')).not.toBeInTheDocument())
    expect(onPlay).toHaveBeenLastCalledWith(game.round.stimulus.view.events, expect.objectContaining({ type: 'draw' }))
  })

  it('does not count an unmarked answer as a try or a miss', async () => {
    const onAnswered = vi.fn()
    const onCheck = vi.fn()
      .mockResolvedValueOnce({ correct: false, score: 0, reason: 'review' })
      .mockResolvedValueOnce({ correct: false, score: 0, reason: 'answered' })
    const round: TemplateRoundOut = { ...(game.round as unknown as TemplateRoundOut), stimulus: {}, prompt: 'Tell me why' }
    const onNext = vi.fn()
    const { user } = mount(<TemplateBoard round={round} onNext={onNext} onAnswered={onAnswered} onCheck={onCheck} />)
    await user.type(await screen.findByLabelText('Answer'), 'because')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('Have another go.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Skip this one' }))
    expect(onNext).toHaveBeenCalledTimes(1)
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('Thank you. This one is not marked.')).toBeInTheDocument()
    expect(onAnswered).not.toHaveBeenCalled()
  })


  it('counts down to the next round once a checked answer is in', async () => {
    const onNext = vi.fn()
    const { user } = mount(
      <NextAfter.Provider value={1}>
        <TemplateBoard round={{ ...(game.round as unknown as TemplateRoundOut), stimulus: {} }} onNext={onNext} onCheck={async () => ({ correct: true, score: 1, reason: null })} />
      </NextAfter.Provider>,
    )
    await user.type(await screen.findByLabelText('Answer'), 'four')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByText('That’s right.')).toBeInTheDocument()
    expect(document.querySelector('[data-countdown]')).toHaveTextContent('1')
    await waitFor(() => expect(onNext).toHaveBeenCalledTimes(1), { timeout: 4000 })
  })

  it('sends a game step to the play route', async () => {
    let sent: unknown = null
    server.use(http.post('*/api/v1/templates/:id/play', async ({ request }) => {
      sent = await request.json()
      return HttpResponse.json({ view: game.drawn })
    }))
    const round = game.round as unknown as TemplateRoundOut
    await expect(playStep(round)([], { type: 'draw' })).resolves.toEqual({ view: game.drawn })
    expect(sent).toMatchObject({ seed: round.seed, events: [], action: { type: 'draw' } })
  })


  it('makes one step at a time', async () => {
    const onPlay = vi.fn(() => new Promise<{ view: Record<string, unknown> }>(() => undefined))
    const { user } = mount(<TemplateBoard round={game.round as unknown as TemplateRoundOut} onNext={() => undefined} onPlay={onPlay} />)
    const die = await screen.findByRole('button', { name: /throw/i })
    await user.click(die)
    await user.click(die)
    expect(onPlay).toHaveBeenCalledTimes(1)
  })

})

describe('hearTake', () => {
  const round = { template_id: 'spoken', template_version: 1, level: 0, seed: 3 }

  it('gives the words of a take, null when it could not be heard, and throws when refused', async () => {
    await expect(hearTake(round)({ wav: new Blob(['take']) })).resolves.toEqual({ text: 'four', confidence: 0.9 })
    await expect(hearTake({ ...round, level: null })({ wav: new Blob([]) })).resolves.toBeNull()
    await expect(hearTake({ ...round, template_id: 'gone' })({ wav: new Blob(['take']) })).rejects.toThrow('HTTP 404')
  })
})
