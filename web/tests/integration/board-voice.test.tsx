// What the exercise boards say: the question, each button and each result, from the recorded clips, and another go
// after a miss (the owner, 2027-01-01: "no voice over on buttons. voice clips missing", "It should allow retry", "the
// next button countdown cut off the round finishing speech / animation").
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'
import { act, fireEvent, waitFor } from '@testing-library/react'
import { beginShowing } from 'strata-react'
import { installFakeSpeech, renderRoutes, type FakeSpeech } from 'strata-react/testing'
import { NextAfter, TemplateBoard, type TemplateBoardProps, type TemplateRoundOut } from '../../play'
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
beforeEach(() => { speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }]) })
afterEach(() => speech.uninstall())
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
  return { user: userEvent.setup(), ...renderRoutes([{ index: true, element: el }]) }
}
const finish = () => act(async () => { speech.finish(); await new Promise(r => setTimeout(r, 60)) })

describe('the voice of an exercise board', () => {
  it('asks the question as it opens, from its clip, and heads the round with it once', async () => {
    open(samplePatternRound)
    await waitFor(() => expect(said()).toEqual(['What comes next?']))
    expect(lastClip()).toContain('What comes next?.wav')
    expect(screen.getAllByText('What comes next?').filter(el => !el.classList.contains('sr-only'))).toHaveLength(1)
  })

  it('says each button as a mouse comes over it and as it is pressed, but never over the question', async () => {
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
    await user.click(screen.getByRole('button', { name: 'Same' }))
    expect(lastClip()).toContain('same.wav') // its clip was made as "same"
  })

  it('says a picture tile by its name, not its place', async () => {
    const { user } = open(samplePatternRound)
    await finish()
    await user.click(screen.getByRole('button', { name: /^yellow triangle/ }))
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
    await act(() => new Promise(r => setTimeout(r, 1300)))
    expect(onNext).not.toHaveBeenCalled()
    expect(said()).toHaveLength(before) // the cheer waits for the showing too
    act(shown)
    await waitFor(() => expect(said().length).toBeGreaterThan(before))
    await act(() => new Promise(r => setTimeout(r, 1300)))
    expect(onNext).not.toHaveBeenCalled()
    for (let i = 0; i < 4; i++) await finish()
    await waitFor(() => expect(onNext).toHaveBeenCalledTimes(1), { timeout: 3000 })
  })
})

describe('a line looked up in the clips', () => {
  it('finds the same words in another case or with other punctuation, but never for a letter or a sound', () => {
    const have = { 'the same': 'a', 'Monday': 'b', 'b': 'c', '/b/': 'd' }
    expect(linesOf('The same.', have)).toEqual(['the same'])
    expect(linesOf('Monday.', have)).toEqual(['Monday'])
    expect(linesOf('B', have)).toEqual(['B'])
    expect(linesOf('/B/', have)).toEqual(['/B/'])
    expect(linesOf('Tuesday', have)).toEqual(['Tuesday'])
  })
})
