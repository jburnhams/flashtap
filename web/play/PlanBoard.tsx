// The robot's plan (`flashtap.robot_plan`): lay cards out to reach the flag, mend the one wrong card, or tap the square
// where a plan stops. The server runs every plan and answers with `frames`, where the robot is after each card; this
// draws them one at a time, and only then the verdict, so the learner sees what a plan does before being told.
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowUp, RotateCcw, RotateCw } from 'lucide-react'
import { Button, GridWorld } from 'strata-react'

export type PlanCard = 'forward' | 'left' | 'right'
type Cell = [number, number]
type Heading = 'north' | 'east' | 'south' | 'west'
export type PlanFrame = { position: Cell; facing: Heading }

/** What the server sends for the round (`stimulus.plan`). */
export type PlanStimulus = {
  variant: 'make' | 'mend' | 'predict'
  width: number
  height: number
  goal: Cell
  walls: Cell[]
  position: Cell
  facing: Heading
  cards: PlanCard[]
  limit: number
  /** What the plan to mend does as it stands. */
  frames?: PlanFrame[]
}

export const CARD_MS = 550
const CARDS = [
  { card: 'forward', icon: ArrowUp, name: 'Forward' },
  { card: 'left', icon: RotateCcw, name: 'Turn left' },
  { card: 'right', icon: RotateCw, name: 'Turn right' },
] as const
const looks = Object.fromEntries(CARDS.map(c => [c.card, c])) as Record<PlanCard, (typeof CARDS)[number]>

/** Draws a run a card at a time. `play` resolves once the last card is drawn, at once for a reader who wants no motion. */
function useRun() {
  const [run, setRun] = useState<{ frames: PlanFrame[]; at: number } | null>(null)
  const [playing, setPlaying] = useState(false)
  const gone = useRef(false)
  useEffect(() => {
    gone.current = false
    return () => { gone.current = true }
  }, [])
  const play = async (frames: PlanFrame[]) => {
    const last = frames.length - 1
    setPlaying(true)
    if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      for (let at = 0; at <= last && !gone.current; at++) {
        setRun({ frames, at })
        await new Promise(r => setTimeout(r, CARD_MS))
      }
    }
    setRun({ frames, at: last })
    setPlaying(false)
  }
  return { run, playing, play, clear: () => setRun(null) }
}

// Big enough for a small finger, and the same size wherever a card is drawn.
const FACE = 'flex size-12 sm:size-14 items-center justify-center rounded-control border-2 [&>svg]:size-7'
const PRESS = 'press cursor-pointer outline-offset-2 disabled:cursor-default'

/** The cards of a plan in order. With `onPick` each is a button, `does` what a press on it does. */
function PlanCards({ cards, active, picked, onPick, does, locked = false }: { cards: PlanCard[]; active?: number; picked?: number | null; onPick?: (i: number) => void; does?: string; locked?: boolean }) {
  return (
    <ol aria-label="The plan" className="flex min-h-14 flex-wrap items-center justify-center gap-2">
      {cards.map((card, i) => {
        const { icon: Icon, name } = looks[card]
        const box = `${FACE} ${i === active ? 'border-info bg-info-subtle ring-4 ring-info' : i === picked ? 'border-primary bg-card ring-4 ring-primary' : 'border-border bg-card'}`
        return (
          <li key={i}>
            {onPick
              ? <button type="button" className={`${box} ${PRESS}`} disabled={locked} aria-pressed={picked === undefined ? undefined : i === picked} aria-label={`Card ${i + 1}, ${name.toLowerCase()}. ${does}`} onClick={() => onPick(i)}><Icon aria-hidden /></button>
              : <span role="img" className={box} aria-label={`Card ${i + 1}, ${name.toLowerCase()}`}><Icon aria-hidden /></span>}
          </li>
        )
      })}
    </ol>
  )
}

/** The three cards to choose from. */
function Choices({ label, onChoose, locked }: { label: string; onChoose: (card: PlanCard) => void; locked: boolean }) {
  return (
    <div role="group" aria-label={label} className="flex gap-3">
      {CARDS.map(({ card, icon: Icon, name }) => (
        <button key={card} type="button" aria-label={name} disabled={locked} onClick={() => onChoose(card)} className={`${FACE} ${PRESS} border-primary bg-card text-primary disabled:opacity-60`}><Icon aria-hidden /></button>
      ))}
    </div>
  )
}

/** A button over every square the robot could stop on, laid on the drawn grid (whose picture has a margin of 2 in 40ths of a square). */
function Squares({ plan, picked, onPick, locked }: { plan: PlanStimulus; picked: Cell | null; onPick: (c: Cell) => void; locked: boolean }) {
  const inset = (n: number) => `${(2 / (n * 40 + 4)) * 100}%`
  return (
    <div
      role="group"
      aria-label="Squares"
      className="absolute grid"
      style={{ left: inset(plan.width), right: inset(plan.width), top: inset(plan.height), bottom: inset(plan.height), gridTemplateColumns: `repeat(${plan.width}, 1fr)`, gridTemplateRows: `repeat(${plan.height}, 1fr)` }}
    >
      {Array.from({ length: plan.width * plan.height }, (_, i) => {
        const [x, y] = [i % plan.width, Math.floor(i / plan.width)]
        if (plan.walls.some(w => w[0] === x && w[1] === y)) return <span key={i} />
        const on = picked?.[0] === x && picked[1] === y
        return <button key={i} type="button" disabled={locked} aria-pressed={on} aria-label={`Column ${x + 1}, row ${y + 1}`} onClick={() => onPick([x, y])} className={`cursor-pointer rounded-control outline-offset-2 disabled:cursor-default ${on ? 'border-4 border-info' : 'hover:bg-info-subtle/40'}`} />
      })}
    </div>
  )
}

export type PlanBoardProps = {
  plan: PlanStimulus
  /** The round is over. */
  done: boolean
  /** An answer is being marked. */
  busy: boolean
  /** Marks an answer. `play` draws the run the server sent; the verdict waits for it. */
  onCheck?: (response: Record<string, unknown>, play: (frames: PlanFrame[]) => Promise<void>) => void
  /** The learner changed the answer, so what was said about the last one no longer holds. */
  onEdit: () => void
}

export function PlanBoard({ plan, done, busy, onCheck, onEdit }: PlanBoardProps) {
  const [cards, setCards] = useState(plan.cards)
  const [slot, setSlot] = useState<number | null>(null)
  const [cell, setCell] = useState<Cell | null>(null)
  const { run, playing, play, clear } = useRun()
  const locked = done || busy || playing
  const now = run?.frames[run.at] ?? plan
  // The card lit is the one that brought the robot here.
  const active = playing && run && run.at > 0 ? run.at - 1 : undefined
  const edit = (change: () => void) => {
    change()
    clear()
    onEdit()
  }
  const world = (
    <GridWorld
      width={plan.width}
      height={plan.height}
      position={now.position}
      facing={now.facing}
      goal={plan.goal}
      walls={plan.walls}
      path={run?.frames.slice(0, run.at + 1).map(f => f.position)}
      className="w-64 max-w-full sm:w-72 [&_svg]:w-full"
    />
  )
  const parts: Record<PlanStimulus['variant'], ReactNode> = {
    make: (
      <>
        {world}
        <div className="grid w-full max-w-lg justify-items-center rounded-overlay border-2 border-dashed border-border p-3">
          <PlanCards cards={cards} active={active} onPick={i => edit(() => setCards(cards.filter((_, k) => k !== i)))} does="Take it out" locked={locked} />
        </div>
        {!done && <Choices label="Cards to add" locked={locked || cards.length >= plan.limit} onChoose={card => edit(() => setCards([...cards, card]))} />}
      </>
    ),
    mend: (
      <>
        {world}
        <PlanCards cards={cards} active={active} picked={slot} onPick={setSlot} does="Change it" locked={locked} />
        {slot !== null && !done && <Choices label={`Change card ${slot + 1} to`} locked={locked} onChoose={card => edit(() => { setCards(cards.map((c, i) => (i === slot ? card : c))); setSlot(null) })} />}
      </>
    ),
    predict: (
      <>
        <div className="relative">
          {world}
          <Squares plan={plan} picked={cell} locked={locked} onPick={c => edit(() => setCell(c))} />
        </div>
        <PlanCards cards={cards} active={active} />
      </>
    ),
  }
  const response = plan.variant === 'predict' ? { cell } : { program: cards }
  const ready = plan.variant === 'predict' ? cell !== null : cards.length > 0
  return (
    <div className="grid justify-items-center gap-5">
      {parts[plan.variant]}
      {!done && (
        <div className="flex flex-wrap justify-center gap-3">
          {plan.frames && cards.every((card, i) => card === plan.cards[i]) && <Button variant="outline" disabled={locked} onClick={() => void play(plan.frames!)}>Watch the plan</Button>}
          <Button variant="default" disabled={!ready || locked || !onCheck} onClick={() => onCheck!(response, play)}>{plan.variant === 'predict' ? 'Check' : 'Go'}</Button>
        </div>
      )}
    </div>
  )
}
