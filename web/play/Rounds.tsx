// A round source and the loop over it: one round after another, each answered on the shared board (./Board.tsx).
// Flashtap's source asks its server for a round of the kind the grown-up chose and keeps each answer for it to judge
// (src/screens/PlayScreen.tsx `Game`); the Flashtap player's asks its Worker for the next round the step rule chose
// (docs/player.md, milestone 4). The engine's sessions on Flashtap (breaks, games, the end) are Flashtap's own
// and draw the board themselves.
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { DataView, EmptyState, useLoad } from 'strata-react'
import { Board, RoundSkeleton } from './Board'
import type { Answered, Round } from './round'

/** A round to play, with a quiet line to show under it, if any (Flashtap's: kept on this device while offline). */
export type Played = { round: Round; note?: string }

/** Where a visit's rounds come from and where their answers go. */
export type RoundSource = {
  /** Round `n` of this visit (0, 1, ...); asked once each, so a retry of a failed read asks for the same `n`. */
  next: (n: number) => Promise<Played>
  /** Keeps a round's report. Absent: nothing is kept. */
  answer?: (round: Round, a: Answered, right: boolean) => void
}

/** One round after another from `source`. `visit` keys this visit's reads: a new one starts again from round 0. */
export function Rounds({ source, visit, onPlayed }: { source: RoundSource; visit: readonly unknown[]; onPlayed?: () => void }) {
  const [n, setN] = useState(0)
  const queryClient = useQueryClient()
  const round = useLoad({ queryKey: [...visit, n], queryFn: () => source.next(n), staleTime: Infinity })
  const { answer } = source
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
          <Board key={`${r.mode}-${r.seed}`} round={r} onNext={next} onAnswered={answer && ((a, right) => answer(r, a, right))} />
          {note && <p className="type-caption text-muted-foreground">{note}</p>}
        </div>
      )}
    </DataView>
  )
}
