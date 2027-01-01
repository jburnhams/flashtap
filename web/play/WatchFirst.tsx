// "Watch first" (learning-research flashtap-changes S1): a small worked example that moves by itself before a learner's
// first round of a kind on this device, then hands over. Only for a kind whose instructions are not enough to say what
// to do, which should be very rare (the owner, 2026-12-30): it is named in `NEEDS_DEMO`, which is empty. The example
// is made here, never from the round about to be played, so it gives no answer away.
import { createContext, useEffect, useState } from 'react'
import { Button, PageHeader, PlaceBoard } from 'strata-react'
import { Picture } from './Picture'
import type { Mechanic } from './round'
import { useSaidOnce } from './voice'
import { PICTURE } from './Board'

/** Whether boards under it show a demonstration first, and for whom (a learner's id or name); empty: none. */
export const Demonstrate = createContext('')

type Thing = { id: string; picture: string; word: string }
type Example = { say: string; pieces: Thing[]; places: (Thing & { takes: string })[] }

const duck = (id: string): Thing => ({ id, picture: 'noto:duck', word: 'duck' })
const cow = (id: string): Thing => ({ id, picture: 'noto:cow', word: 'cow' })
const basket = (takes: string): Example['places'][number] => ({ id: 'basket', picture: 'noto:basket', word: 'the basket', takes })

// Each place's `takes` is the ids it is given in the demonstration, space separated, moved in the order of the pieces.
export const EXAMPLES: Partial<Record<Mechanic, Example>> = {
  give_n: { say: 'Watch. Tap a picture, then tap where it goes.', pieces: [duck('a'), duck('b'), duck('c')], places: [basket('a b')] },
  sequence: {
    say: 'Watch. Put them in order, the first one first.',
    pieces: [{ id: 'b', picture: '2', word: 'two' }, { id: 'a', picture: '1', word: 'one' }],
    places: [{ id: 'first', picture: '', word: 'first', takes: 'a' }, { id: 'second', picture: '', word: 'second', takes: 'b' }],
  },
  match_pairs: {
    say: 'Watch. Put each picture with its partner.',
    pieces: [duck('a'), cow('b')],
    places: [{ ...cow('cows'), takes: 'b' }, { ...duck('ducks'), takes: 'a' }],
  },
  sort: {
    say: 'Watch. Put each picture where it belongs.',
    pieces: [duck('a'), cow('b'), duck('c')],
    places: [{ ...duck('ducks'), takes: 'a c' }, { ...cow('cows'), takes: 'b' }],
  },
}

export const STEP_MS = 1500

/** The kinds shown an example first: none. Add one only where the round's own instructions cannot say what to do. */
export const NEEDS_DEMO = new Set<string>()

/* v8 ignore next -- the example board is locked and inert: nothing can move, so this is never called */
const inert = () => undefined
const key = (who: string, mode: string) => `flashtap.watched.${who}.${mode}`

/** Whether `who` has yet to watch an example for the kind `mode` here (the example is its `mechanic`'s). A device that cannot remember never shows one twice over. */
export function toWatch(who: string, mode: string, mechanic: Mechanic) {
  if (!who || !NEEDS_DEMO.has(mode) || !EXAMPLES[mechanic]) return false
  try {
    return window.localStorage.getItem(key(who, mode)) === null
  } catch {
    return false
  }
}

function watched(who: string, mode: string) {
  try {
    window.localStorage.setItem(key(who, mode), '1')
  } catch {
    // nothing to remember it in: `toWatch` shows none there
  }
}

/** `stepMs`: how long between moves; a screenshot holds the board still with a long one. */
export function WatchFirst({ who, mechanic, mode = mechanic, stepMs = STEP_MS, onDone }: { who: string; mode?: string; mechanic: Mechanic; stepMs?: number; onDone: () => void }) {
  const example = EXAMPLES[mechanic] as Example
  const moves = example.pieces.flatMap(p => {
    const place = example.places.find(x => x.takes.split(' ').includes(p.id))
    return place ? [[p.id, place.id] as const] : []
  })
  const [made, setMade] = useState(0)
  useSaidOnce(example.say, v => { v.say(example.say) })
  useEffect(() => {
    if (made >= moves.length) return
    const timer = setTimeout(() => setMade(n => n + 1), stepMs)
    return () => clearTimeout(timer)
  }, [made, moves.length, stepMs])
  const done = () => {
    watched(who, mode)
    onDone()
  }
  const picture = (t: Thing) => (t.picture.includes(':') ? <Picture name={t.picture} label="" className={PICTURE} /> : t.picture)
  return (
    <section aria-label="Watch first" className="grid gap-6">
      <PageHeader title="Watch first" actions={<Button variant="default" onClick={done}>My turn</Button>} />
      <div inert>
        <PlaceBoard
          label="Example"
          pieces={example.pieces}
          pieceKey={p => p.id}
          pieceLabel={p => p.word}
          renderPiece={picture}
          places={example.places}
          placeKey={p => p.id}
          placeLabel={p => p.word}
          renderPlace={example.places.some(p => p.picture) ? picture : undefined}
          placement={Object.fromEntries(moves.slice(0, made))}
          onMove={inert}
          pileLabel="Example pictures"
          marks={{ held: 'Picked up', right: 'Right', wrong: 'Not yet' }}
          locked
          stretch
        />
      </div>
    </section>
  )
}
