// A round source and the loop over it: one round after another, each answered on the shared board (./Board.tsx).
// Flashtap's source asks its server for a round of the kind the grown-up chose and keeps each answer for it to judge
// (src/screens/PlayScreen.tsx `Game`); the Flashtap player's asks its Worker for the next round the step rule chose
// (docs/player.md, milestone 4). The engine's sessions on Flashtap (breaks, a choice of two, the end) are Flashtap's
// own and draw the board themselves: the player's rule has no choices to offer, so a source has no `pick`.
import { useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { DataView, EmptyState, useLoad } from 'strata-react'
import { Board, RoundSkeleton } from './Board'
import type { Answered, Face, Round } from './round'

/** A round to play, with a quiet line to show under it, if any (Flashtap's: kept on this device while offline). */
export type Played = { round: Round; note?: string }

/** Where a visit's rounds come from and where their answers go. */
export type RoundSource = {
  /** Round `n` of this visit (0, 1, ...); asked once each, so a retry of a failed read asks for the same `n`. */
  next: (n: number) => Promise<Played>
  /** Keeps a round's report and returns the id it is kept under, which a face is about. Absent: nothing is kept. */
  answer?: (round: Round, a: Answered, right: boolean) => string
  /** Keeps a face for the answer kept under `id`; a rejection says it was not saved. */
  rate?: (id: string, v: Face) => Promise<unknown>
  /** Every `rateEvery`th round asks how it was (0: never). */
  rateEvery: number
}

/** One round after another from `source`. `visit` keys this visit's reads: a new one starts again from round 0. */
export function Rounds({ source, visit, onPlayed }: { source: RoundSource; visit: readonly unknown[]; onPlayed?: () => void }) {
  const [n, setN] = useState(0)
  const last = useRef('') // the last answer kept: a face is offered only after one
  const queryClient = useQueryClient()
  const round = useLoad({ queryKey: [...visit, n], queryFn: () => source.next(n), staleTime: Infinity })
  const { answer, rate } = source
  const asking = answer !== undefined && rate !== undefined && source.rateEvery > 0 && (n + 1) % source.rateEvery === 0
  const next = () => {
    // The round just played is not shown again: this visit's rounds are dropped, this one too while it is still on
    // screen, so nothing played comes back from the cache.
    queryClient.removeQueries({ queryKey: visit })
    setN(x => x + 1)
    onPlayed?.()
  }
  return (
    <DataView state={round} isEmpty={p => p.round.options.length === 0 && p.round.pieces.length === 0} skeleton={<RoundSkeleton />} empty={<EmptyState title="Nothing to play">The server sent a round with no pictures.</EmptyState>}>
      {({ round: r, note }) => (
        <div className="grid gap-4">
          <Board key={`${r.mode}-${r.seed}`} round={r} onNext={next} onAnswered={answer && ((a, right) => { last.current = answer(r, a, right) })} onRated={asking ? v => rate(last.current, v) : undefined} />
          {note && <p className="type-caption text-muted-foreground">{note}</p>}
        </div>
      )}
    </DataView>
  )
}
