// One exact round, drawn as a learner meets it and nothing else: /review/round?mode=<kind>&seed=<n>&level=<step>. The
// round review kit (src/flashtap/reviewkit.py, docs/round-review.md) takes a screenshot of this page for each sampled
// round, so a reviewer, human or model, sees the board as drawn. Nothing is recorded: Next does nothing. The board is
// still as to its tiles: the read-aloud that lights each tile in turn is off, or a screenshot catches one outlined and reads as a cue.
// (A run of parts, Missing number's, is still read and lit in turn: it is the round's own content.)
import { useMemo } from 'react'
import { DataView, EmptyState, useLoad, useSearchParam } from 'strata-react'
import { api, type PlayChoice } from '../api'
import { Board, PLAY_AREA, RoundSkeleton } from '../../play'
import type { Mode, Round } from '../../play'

// A review draws any kind, the held-out ones a grown-up cannot pick included (isPlayChoice would refuse them); the server refuses a name it does not know.
// The generated Mode type has no runtime list of the names, so a well-formed name is the check; the server answers an unknown one.
const anyKind = (v: string | null): v is PlayChoice => v !== null && /^[a-z0-9_]+$/.test(v)

// One object per round: Board keys its prompt on the round's identity, so a copy made on every render would say it again.
function StillBoard({ round }: { round: Round }) {
  const still = useMemo(() => ({ ...round, read_aloud: false }), [round])
  return <Board round={still} onNext={() => undefined} />
}

export function ReviewRoundScreen() {
  const [mode] = useSearchParam<PlayChoice>('mode', { default: 'next', parse: anyKind })
  const [seed] = useSearchParam<string>('seed', { default: '' })
  const [level] = useSearchParam<string>('level', { default: '' })
  const n = Number(seed)
  const step = level === '' ? null : Number(level)
  const ok = mode !== 'next' && seed !== '' && Number.isInteger(n) && n >= 0 && (step === null || Number.isInteger(step))
  const round = useLoad({ queryKey: ['review-round', mode, seed, level], queryFn: ({ signal }) => api.roundAt(mode as Mode, n, step, signal), enabled: ok })
  if (!ok) return <EmptyState title="Name a round">Give a kind, a seed and optionally a step: ?mode=counting&amp;seed=7&amp;level=0.</EmptyState>
  return (
    <DataView state={round} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={<EmptyState title="No round">The server made none.</EmptyState>}>
      {r => (
        <div className={PLAY_AREA} data-testid="review-round">
          <StillBoard key={`${r.mode}-${r.seed}`} round={r} />
        </div>
      )}
    </DataView>
  )
}
