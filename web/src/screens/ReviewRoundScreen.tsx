// One exact round, drawn as a learner meets it and nothing else: /review/round?mode=<kind>&seed=<n>&level=<step>. The
// round review kit (src/flashtap/reviewkit.py, docs/round-review.md) takes a screenshot of this page for each sampled
// round, so a reviewer, human or model, sees the board as drawn. Nothing is recorded: Next does nothing.
import { DataView, EmptyState, useLoad, useSearchParam } from 'strata-react'
import { api, isPlayChoice, type PlayChoice } from '../api'
import { Board, PLAY_AREA, RoundSkeleton } from '../../play'
import type { Mode } from '../../play'

export function ReviewRoundScreen() {
  const [mode] = useSearchParam<PlayChoice>('mode', { default: 'next', parse: isPlayChoice })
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
          <Board key={`${r.mode}-${r.seed}`} round={r} onNext={() => undefined} />
        </div>
      )}
    </DataView>
  )
}
