// The robot's plan (`flashtap.robot_plan`): the cards, the run the server sends back, and the verdict after it.
import { afterEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'
import { renderRoutes } from 'strata-react/testing'
import { TemplateBoard, type TemplateRoundOut } from '../../play'
import type { TemplateCheckResult } from '../../play/TemplateBoard'
import type { PlanFrame, PlanStimulus } from '../../play/PlanBoard'
import { samplePyramidRound } from '../../src/mocks/templates'
import { screen, waitFor, within } from '../utils/render'

const start: PlanFrame = { position: [0, 2], facing: 'north' }
const up: PlanFrame = { position: [0, 1], facing: 'north' }
const turned: PlanFrame = { position: [0, 1], facing: 'east' }
const plan: PlanStimulus = { variant: 'make', width: 3, height: 3, goal: [1, 1], walls: [[2, 2]], ...start, cards: [], limit: 4 }
const miss = (more: Partial<TemplateCheckResult>): TemplateCheckResult => ({ correct: false, score: 0, reason: 'off_course', message: 'Not there.', ...more })
const right = (frames: PlanFrame[]): TemplateCheckResult => ({ correct: true, score: 1, reason: null, message: null, frames })

type Check = (response: Record<string, unknown>, attempt: number) => Promise<TemplateCheckResult>
const mount = (over: Partial<PlanStimulus>, onCheck?: Check, onAnswered = vi.fn()) => {
  const round: TemplateRoundOut = { ...samplePyramidRound, interaction: 'sequence', tries: null, stimulus: { plan: { ...plan, ...over } } }
  const el = <TemplateBoard round={round} onNext={() => undefined} onCheck={onCheck} onAnswered={onAnswered} />
  return { user: userEvent.setup(), onAnswered, ...renderRoutes([{ index: true, element: el }]) }
}
const press = (name: string | RegExp) => screen.getByRole('button', { name })
const robot = () => screen.getByRole('img', { name: /The robot is at/ })
const cards = () => within(screen.getByRole('list', { name: 'The plan' }))

afterEach(() => vi.restoreAllMocks())
const still = () => vi.spyOn(window, 'matchMedia').mockImplementation(q => ({ matches: q.includes('reduce'), media: q, addEventListener: () => undefined, removeEventListener: () => undefined }) as unknown as MediaQueryList)

describe('PlanBoard', () => {
  it('makes a plan, draws its run before the verdict, and starts again on a change', async () => {
    const check = vi.fn<Check>()
      .mockResolvedValueOnce(miss({ frames: [start, up] }))
      .mockResolvedValueOnce(right([start, up, turned, { position: [1, 1], facing: 'east' }]))
    const { user, onAnswered } = mount({}, check)
    expect(press('Go')).toBeDisabled()
    await user.click(press('Forward'))
    await user.click(press('Go'))
    expect(check).toHaveBeenCalledWith({ program: ['forward'] }, 1)
    expect(screen.queryByText('Not there.')).toBeNull() // the run comes first
    expect(await screen.findByText('Not there.', {}, { timeout: 4000 })).toBeInTheDocument()
    expect(robot()).toHaveAccessibleName(/column 1, row 2/)

    await user.click(press(/Card 1, forward. Take it out/))
    expect(screen.queryByText('Not there.')).toBeNull()
    expect(robot()).toHaveAccessibleName(/column 1, row 3/)
    for (const card of ['Forward', 'Turn right', 'Forward', 'Turn left']) await user.click(press(card))
    expect(press('Forward')).toBeDisabled() // the plan is full
    await user.click(press(/Card 4/))
    await user.click(press('Go'))
    await waitFor(() => expect(onAnswered).toHaveBeenCalled(), { timeout: 5000 })
    expect(check).toHaveBeenLastCalledWith({ program: ['forward', 'right', 'forward'] }, 2)
    expect(onAnswered.mock.calls[0]![0]).toMatchObject({ tries: 2, outcome: 'right', first_answer: { response: { program: ['forward'] } } })
    expect(screen.queryByRole('button', { name: 'Go' })).toBeNull()
  })

  it('mends a plan: watch it, pick a card and change it', async () => {
    still()
    const check = vi.fn<Check>().mockResolvedValue(right([start, up]))
    const { user } = mount({ variant: 'mend', cards: ['left', 'forward'], frames: [start, { ...start, facing: 'west' }], limit: 2 }, check)
    await user.click(press('Watch the plan'))
    await waitFor(() => expect(robot()).toHaveAccessibleName(/facing west/))
    expect(check).not.toHaveBeenCalled()
    // The same card put back is still the plan as it was.
    await user.click(press(/Card 1, turn left. Change it/))
    await user.click(within(screen.getByRole('group', { name: 'Change card 1 to' })).getByRole('button', { name: 'Turn left' }))
    expect(press('Watch the plan')).toBeInTheDocument()
    await user.click(press(/Card 1, turn left. Change it/))
    await user.click(within(screen.getByRole('group', { name: 'Change card 1 to' })).getByRole('button', { name: 'Forward' }))
    expect(cards().getAllByRole('button', { name: /forward/ })).toHaveLength(2)
    expect(screen.queryByRole('button', { name: 'Watch the plan' })).toBeNull() // it is another plan now
    await user.click(press('Go'))
    await waitFor(() => expect(check).toHaveBeenCalledWith({ program: ['forward', 'forward'] }, 1))
  })

  it('predicts a square, and draws the run only when the server sends it', async () => {
    still()
    const check = vi.fn<Check>().mockResolvedValueOnce(miss({ message: 'Very close.' })).mockResolvedValueOnce(right([start, up]))
    const { user } = mount({ variant: 'predict', cards: ['forward'] }, check)
    expect(press('Check')).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Column 3, row 3' })).toBeNull() // a wall
    await user.click(press('Column 2, row 2'))
    await user.click(press('Check'))
    expect(await screen.findByText('Very close.')).toBeInTheDocument()
    expect(robot()).toHaveAccessibleName(/column 1, row 3/)
    await user.click(press('Column 1, row 2'))
    await user.click(press('Check'))
    await waitFor(() => expect(check).toHaveBeenLastCalledWith({ cell: [0, 1] }, 2))
    await waitFor(() => expect(robot()).toHaveAccessibleName(/column 1, row 2/))
    expect(cards().getByRole('img', { name: 'Card 1, forward' })).toBeInTheDocument()
  })

  it('keeps the answer of a learner who leaves during the run', async () => {
    const { user, onAnswered, unmount } = mount({}, vi.fn<Check>().mockResolvedValue(miss({ frames: [start, up] })))
    await user.click(press('Forward'))
    await user.click(press('Go'))
    unmount()
    await waitFor(() => expect(onAnswered).toHaveBeenCalledWith(expect.objectContaining({ outcome: 'left', tries: 1 }), false), { timeout: 3000 })
  })

  it('cannot be marked without a server', async () => {
    const { user } = mount({})
    await user.click(press('Forward'))
    expect(press('Go')).toBeDisabled()
  })
})
