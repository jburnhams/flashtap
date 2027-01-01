// One exact round, drawn as a learner meets it and nothing else:
// - legacy mode: /review/round?mode=<kind>&seed=<n>&level=<step>
// - DB template: /review/round?template=<id>&version=<v>&seed=<n>&level=<step>
// The round review kit (src/flashtap/reviewkit.py, docs/round-review.md) takes a screenshot of this page for each sampled
// round, so a reviewer, human or model, sees the board as drawn: it fills a `FitArea` as Play's does, or its tiles wrap
// as no learner ever sees them (a sixth box alone on a line). Nothing is recorded: Next does nothing. The board is
// still as to its tiles: the read-aloud that lights each tile in turn is off, or a screenshot catches one outlined and reads as a cue.
// (A run of parts, Missing number's, is still read and lit in turn: it is the round's own content.)
import { useMemo } from 'react'
import { DataView, EmptyState, useLoad, useSearchParam } from 'strata-react'
import { hearTake, playStep, api, keys, type PlayChoice } from '../api'
import { Board, FitArea, RoundSkeleton, TemplateBoard } from '../../play'
import type { Mode, Round } from '../../play'

// A review draws any kind, the held-out ones a grown-up cannot pick included (isPlayChoice would refuse them); the server refuses a name it does not know.
const anyKind = (v: string | null): v is PlayChoice => v !== null && /^[a-z0-9_]+$/.test(v)
const validId = (v: string) => /^[a-z0-9_]+$/.test(v)

// One object per round: Board keys its prompt on the round's identity, so a copy made on every render would say it again.
function StillBoard({ round }: { round: Round }) {
  const still = useMemo(() => ({ ...round, read_aloud: false }), [round])
  return <Board round={still} onNext={() => undefined} />
}

export function ReviewRoundScreen() {
  const [template] = useSearchParam<string>('template', { default: '' })
  const [version] = useSearchParam<string>('version', { default: '' })
  const [mode] = useSearchParam<PlayChoice>('mode', { default: 'next', parse: anyKind })
  const [seed] = useSearchParam<string>('seed', { default: '' })
  const [level] = useSearchParam<string>('level', { default: '' })
  const n = Number(seed)
  const step = level === '' ? null : Number(level)
  const ver = version === '' ? null : Number(version)
  const useTemplate = template !== ''
  const templateOk = useTemplate && validId(template) && seed !== '' && Number.isInteger(n) && n >= 0 && (step === null || Number.isInteger(step)) && (ver === null || (Number.isInteger(ver) && ver >= 1))
  const modeOk = !useTemplate && mode !== 'next' && seed !== '' && Number.isInteger(n) && n >= 0 && (step === null || Number.isInteger(step))
  const tplRound = useLoad({
    queryKey: keys.templateRound(template, ver, step, n),
    queryFn: ({ signal }) => api.templateRound(template, { version: ver, level: step, seed: n }, signal),
    enabled: templateOk,
  })
  const round = useLoad({
    queryKey: ['review-round', mode, seed, level],
    queryFn: ({ signal }) => api.roundAt(mode as Mode, n, step, signal),
    enabled: modeOk,
  })
  if (useTemplate) {
    if (!templateOk) return <EmptyState title="Name a round">Give a template id, a seed and optionally a version and step: ?template=number_pyramid&amp;version=1&amp;seed=7&amp;level=0.</EmptyState>
    return (
      <DataView state={tplRound} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={<EmptyState title="No round">The server made none.</EmptyState>}>
        {r => (
          <FitArea className="mx-auto max-w-7xl sm:px-6 lg:px-12" data-testid="review-round">
            <TemplateBoard
              key={`${r.template_id}-${r.template_version}-${r.level}-${r.seed}`}
              round={r}
              still
              onNext={() => undefined}
              onCheck={(response, attempt) => api.templateCheck(r.template_id, { version: r.template_version, level: r.level, seed: r.seed, response, attempt })}
              onPlay={playStep(r)}
              onHear={hearTake(r)}
            />
          </FitArea>
        )}
      </DataView>
    )
  }
  if (!modeOk) return <EmptyState title="Name a round">Give a kind, a seed and optionally a step: ?mode=counting&amp;seed=7&amp;level=0.</EmptyState>
  return (
    <DataView state={round} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={<EmptyState title="No round">The server made none.</EmptyState>}>
      {r => (
        <FitArea className="mx-auto max-w-7xl sm:px-6 lg:px-12" data-testid="review-round">
          <StillBoard key={`${r.mode}-${r.seed}`} round={r} />
        </FitArea>
      )}
    </DataView>
  )
}
