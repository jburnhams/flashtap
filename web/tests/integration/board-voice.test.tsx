// What the exercise boards say: the question, each button and each result, from the recorded clips, and another go
// after a miss (the owner, 2027-01-01: "no voice over on buttons. voice clips missing", "It should allow retry", "the
// next button countdown cut off the round finishing speech / animation").
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'
import { act, fireEvent, waitFor } from '@testing-library/react'
import { beginShowing, useClips } from 'strata-react'
import { installFakeSpeech, renderRoutes, type FakeSpeech } from 'strata-react/testing'
import { NextAfter, TemplateBoard, type TemplateBoardProps, type TemplateRoundOut } from '../../play'
import { SaidButtons, wordsOn } from '../../play/SaidButtons'
import { linesOf, ProvideVoice } from '../../play/voice'
import { sampleCompareRound, samplePatternRound } from '../../src/mocks/templates'
import { screen } from '../utils/render'

const clips = {
  clips: Object.fromEntries(['What comes next?', 'Which has more?', 'yellow triangle', 'blue circle', 'ducks', 'fish', 'same', 'Look again.'].map(line => [line, `${line}.wav`])),
  sounds: [],
}
const wrong = { correct: false, score: 0, reason: 'wrong_item', message: 'Look again.' }
const right = { correct: true, score: 1, reason: null }

let speech: FakeSpeech
beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true }) // time still passes for what waits on the page; `later` jumps it
  speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
})
afterEach(() => {
  speech.uninstall()
  vi.useRealTimers()
})
const said = () => speech.said.map(s => s.text)
const lastClip = () => speech.said.at(-1)?.clip

function open(round: TemplateRoundOut, props: Partial<TemplateBoardProps> = {}) {
  const el = (
    <NextAfter.Provider value={1}>
      <ProvideVoice clips={clips} ready>
        <TemplateBoard round={round} onNext={() => undefined} {...props} />
      </ProvideVoice>
    </NextAfter.Provider>
  )
  return { user: userEvent.setup({ advanceTimers: ms => vi.advanceTimersByTime(ms) }), ...renderRoutes([{ index: true, element: el }]) }
}
const later = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))
const finish = () => act(async () => { speech.finish(); await vi.advanceTimersByTimeAsync(60) })

describe('the voice of an exercise board', () => {
  it('asks the question as it opens, from its clip, and heads the round with it once', async () => {
    open(samplePatternRound)
    await waitFor(() => expect(said()).toEqual(['What comes next?']))
    expect(lastClip()).toContain('What comes next?.wav')
    expect(screen.getAllByRole('heading', { name: 'What comes next?' })).toHaveLength(1)
  })

  it('says each button as a mouse comes over it, never over the question, and nothing as it is pressed', async () => {
    const { user } = open(sampleCompareRound)
    await waitFor(() => expect(said()).toHaveLength(1))
    const ducks = screen.getByRole('button', { name: 'ducks' })
    fireEvent.pointerOver(ducks, { pointerType: 'mouse' })
    expect(said()).toEqual(['Which has more?'])
    await finish()
    fireEvent.pointerOver(screen.getByRole('button', { name: 'fish' }), { pointerType: 'mouse' })
    expect(said().at(-1)).toBe('fish')
    fireEvent.pointerOver(ducks, { pointerType: 'mouse' }) // one button's word may cut off another's
    expect(said().at(-1)).toBe('ducks')
    fireEvent.pointerOver(screen.getByRole('button', { name: 'Same' }), { pointerType: 'mouse' })
    expect(lastClip()).toContain('same.wav') // its clip was made as "same"
    await finish()
    const before = said().length
    await user.click(screen.getByRole('button', { name: 'Same' })) // still under the mouse: a press only chooses
    expect(said()).toHaveLength(before)
  })

  it('lets a story be told before its question, and says the board’s own instruction with it', async () => {
    open({ ...sampleCompareRound, prompt: 'How many now?', say: '', stimulus: {
      kind: 'word_problem_story', story: 'join', text: ['There are two ducks.', 'One more comes.'], scene: [], unit: 'ducks',
      instruction: 'Listen to the story, then answer.', follow_up: false, asked: [{ id: 's1', form: 'answer' }],
    } })
    await waitFor(() => expect(said()).toEqual(['There are two ducks. One more comes.']))
    await finish()
    expect(said()).toEqual(['There are two ducks. One more comes.', 'How many now? Listen to the story, then answer.'])
  })

  it('says a button to a finger, which has no mouse-over, as it is pressed', async () => {
    open(sampleCompareRound)
    await finish()
    fireEvent.pointerUp(screen.getByRole('button', { name: 'fish' }), { pointerType: 'touch' })
    expect(said().at(-1)).toBe('fish')
  })

  it('says a figure nobody picks, by what it is and not its place in the line', async () => {
    const item = (kind: string, col: number, name = '') => ({ id: kind, name, kind, row: 0, col, region: null, facing: null })
    open({ ...sampleCompareRound, prompt: 'How many are between?', say: 'How many are between?', stimulus: {
      kind: 'position_ordinal', op: 'between', layout: 'line', items: [item('duck', 0), item('fish', 1), item('person', 2, 'Ann')], prompt: 'How many are between?', instruction: '',
      answer: 'n', regions: false, multiple: false, front: null, frame: 'viewer', colours: [], hide_after_s: null,
    } })
    await finish()
    fireEvent.pointerOver(screen.getByRole('img', { name: 'fish 2' }), { pointerType: 'mouse' })
    expect(said().at(-1)).toBe('fish')
    fireEvent.pointerOver(screen.getByRole('img', { name: 'Ann' }), { pointerType: 'mouse' })
    expect(said().at(-1)).toBe('Ann')
  })

  it('says a picture tile by its name, not its place', async () => {
    open(samplePatternRound)
    await finish()
    fireEvent.pointerOver(screen.getByRole('button', { name: /^yellow triangle/ }), { pointerType: 'mouse' })
    expect(said().at(-1)).toBe('yellow triangle')
  })

  it('says what was wrong, never a code, and lets another answer be given', async () => {
    const onCheck = vi.fn().mockResolvedValueOnce({ ...wrong, message: null }).mockResolvedValueOnce(wrong).mockResolvedValue(right)
    const { user } = open({ ...sampleCompareRound, tries: 3 }, { onCheck })
    await finish()
    const answer = async (name: string) => {
      await user.click(screen.getByRole('button', { name }))
      await finish()
      await user.click(screen.getByRole('button', { name: 'Check' }))
      await finish()
    }
    await answer('ducks')
    await waitFor(() => expect(said().at(-1)).toContain('Not quite yet'))
    await finish()
    expect(said().join()).not.toContain('wrong_item')
    await user.click(screen.getByRole('button', { name: 'Check' })) // the same answer again is told again, not a try
    await finish()
    expect(onCheck).toHaveBeenCalledTimes(1)
    await answer('Same')
    await waitFor(() => expect(said().join()).toContain('Look again.'))
    await finish()
    await answer('fish')
    expect(onCheck).toHaveBeenLastCalledWith(expect.objectContaining({ side: 'b' }), 3)
    expect(await screen.findByText('That’s right.')).toBeInTheDocument()
  })

  it('never loses a result to a name: nothing is said over while one waits its turn', async () => {
    const { user } = open(sampleCompareRound, { onCheck: async () => wrong })
    await finish()
    await user.click(screen.getByRole('button', { name: 'ducks' }))
    await finish()
    fireEvent.pointerOver(screen.getByRole('button', { name: 'fish' }), { pointerType: 'mouse' }) // its name is being said
    fireEvent.click(screen.getByRole('button', { name: 'Check' }))
    await screen.findByText('Look again.')
    const before = said().length
    fireEvent.pointerOver(screen.getByRole('button', { name: 'Same' }), { pointerType: 'mouse' })
    expect(said()).toHaveLength(before)
    await finish()
    expect(said().at(-1)).toContain('Look again.')
  })

  it('goes on by itself only when the last words and the last of the showing are over', async () => {
    const onNext = vi.fn()
    const { user } = open(sampleCompareRound, { onNext, onCheck: async () => right })
    await finish()
    const shown = beginShowing()
    await user.click(screen.getByRole('button', { name: 'fish' }))
    await finish()
    await user.click(screen.getByRole('button', { name: 'Check' }))
    await screen.findByText('That’s right.')
    await finish()
    const before = said().length
    await later(1300)
    expect(onNext).not.toHaveBeenCalled()
    expect(said()).toHaveLength(before) // the cheer waits for the showing too
    act(shown)
    await waitFor(() => expect(said().length).toBeGreaterThan(before))
    await later(1300)
    expect(onNext).not.toHaveBeenCalled()
    for (let i = 0; i < 4; i++) await finish()
    await waitFor(() => expect(onNext).toHaveBeenCalledTimes(1), { timeout: 3000 })
  })
})

describe('a line looked up in the clips', () => {
  it('finds the same words in another case or with other punctuation, but never for a letter or a sound', () => {
    const have = { 'the same': 'a', 'the same.': 'e', 'Monday': 'b', 'b': 'c', '/b/': 'd' }
    expect(linesOf('The same!', have)).toEqual(['the same']) // the first made of two alike
    expect(linesOf('Monday.', have)).toEqual(['Monday'])
    expect(linesOf('B', have)).toEqual(['B'])
    expect(linesOf('/B/', have)).toEqual(['/B/'])
    expect(linesOf('Tuesday', have)).toEqual(['Tuesday'])
  })

  it('a round with a number to type is answered with the mouse alone, and its number line says its numbers', async () => {
    const onCheck = vi.fn(async () => right)
    const stimulus = { kind: 'missing_equation', left: 3, op: '+', right: null, result: 7 }
    const { user } = open({ ...samplePatternRound, prompt: 'What is missing?', say: 'What is missing?', stimulus }, { onCheck })
    await finish()
    const four = screen.getByRole('button', { name: '4' })
    fireEvent.pointerOver(four, { pointerType: 'mouse' })
    expect(said().at(-1)).toBe('4')
    await finish()
    await user.click(four)
    await user.click(screen.getByRole('button', { name: 'Check' }))
    await waitFor(() => expect(onCheck).toHaveBeenCalled())
    expect(onCheck.mock.calls[0]).toEqual(expect.arrayContaining([expect.objectContaining({ value: 4 })]))
  })
})

describe('what a button is called', () => {
  const named = (html: string) => {
    const el = document.createElement('div')
    el.innerHTML = html
    return wordsOn(el.firstElementChild!)
  }
  it('is what is printed on it, else its picture, and nothing for a place or one that speaks for itself', () => {
    expect(named('<button>  twenty <b>four</b></button>')).toBe('twenty four')
    expect(named('<button aria-label="Hear it again">Hear</button>')).toBe('')
    expect(named('<button><img alt="a duck"></button>')).toBe('a duck')
    expect(named('<button><svg role="img" aria-label="duck 2"></svg></button>')).toBe('duck')
    expect(named('<button aria-label="Row 1, space 3, empty"></button>')).toBe('')
    expect(named('<button aria-label="wrong"></button>')).toBe('')
    expect(named('<button></button>')).toBe('')
  })

  it('is not said for a button that cannot be pressed, nor as a finger passes over', async () => {
    renderRoutes([{ index: true, element: <ProvideVoice clips={clips} ready><SaidButtons on><button disabled>ducks</button><button>fish</button></SaidButtons></ProvideVoice> }])
    fireEvent.pointerOver(screen.getByRole('button', { name: 'ducks' }), { pointerType: 'mouse' })
    fireEvent.pointerOver(screen.getByRole('button', { name: 'fish' }), { pointerType: 'touch' }) // a finger passing over, scrolling
    expect(said()).toEqual([])
  })
})

describe('the words a board says itself', () => {
  it('are said from the same clips, and a sound with no clip is described', async () => {
    function Board() {
      const { say } = useClips()
      return <><button onClick={() => say('/b/')}>one</button><button onClick={() => say('/k/')}>two</button></>
    }
    const sounds = [{ line: '/b/', describe: 'the first sound in bus' }] as never
    renderRoutes([{ index: true, element: <ProvideVoice clips={{ clips: {}, sounds }} ready><Board /></ProvideVoice> }])
    fireEvent.click(screen.getByRole('button', { name: 'one' }))
    expect(said().at(-1)).toBe('the first sound in bus.')
    fireEvent.click(screen.getByRole('button', { name: 'two' }))
    expect(said().at(-1)).toBe('a sound.')
  })
})
