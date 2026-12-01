// The grown-up's question: "What does Flashtap teach, in what order, and what does each step look like?" The finding
// is the shape: how many kinds of round, in how many bands, from where to where. The page is the pathway the engine
// follows (`GET /api/v1/pathway`, src/flashtap/engine/outline.py, read from `engine/pathway.py` and the engine's own
// "waits on" rule), so it cannot disagree with what a learner is offered. Bands are titled by what is in them, never by
// an age or a school year; a band opens once most of the one before it is shown (said under its title).
//
// Each band is a table of its kinds: what it practises, what the engine waits on before offering it, how many steps of
// difficulty it has and the held-out kind that checks the skill carries over. A row opens in place (the open rows are in
// the URL, `?open=`) to a real round of that kind, made by the server as it makes one for a learner: pick a step, play it
// as a learner would (nothing is recorded: no learner, no answer sent), and "Another one" for a fresh seed. The
// round is drawn by the shared play UI (../../play), so what the grown-up sees is what the learner sees.
import { useState } from 'react'
import { Button, DataTable, DataView, EmptyState, format, NativeSelect, PageHeader, Skeleton, TableSkeleton, useExpanded, useLoad, useSearchParam, type Column } from 'strata-react'
import { Board, RoundSkeleton } from '../../play'
import { api, keys, type Band, type Mode, type Outline, type Stop } from '../api'

export function PathwayScreen() {
  const outline = useLoad({ queryKey: keys.pathway, queryFn: api.pathway })
  return (
    <DataView state={outline} isEmpty={o => o.bands.length === 0} skeleton={<PathwaySkeleton />} empty={<EmptyState title="No pathway">The server has no kinds of round to lay out.</EmptyState>}>
      {o => <Pathway o={o} />}
    </DataView>
  )
}

/** Mirrors the screen: the heading and finding, then a band's heading over its table. */
function PathwaySkeleton() {
  return (
    <div className="grid gap-8" aria-hidden>
      <div className="grid gap-2">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-96" />
      </div>
      <Skeleton className="h-6 w-64" />
      <TableSkeleton rows={4} columns={5} />
    </div>
  )
}

function finding(o: Outline) {
  const kinds = o.bands.reduce((n, b) => n + b.stops.length, 0)
  return `${format.count(kinds, 'kind')} of round in ${format.count(o.bands.length, 'band')}, from “${o.bands[0].title}” to “${o.bands[o.bands.length - 1].title}”.`
}

function Pathway({ o }: { o: Outline }) {
  const open = useExpanded({ param: 'open' })
  return (
    <>
      <PageHeader title="Pathway" scope="Every kind of round in the order the engine opens them, with a real example of each" finding={{ text: finding(o) }} />
      {o.bands.map(b => (
        <BandView key={b.index} band={b} open={open} />
      ))}
    </>
  )
}

const list = (xs: string[]) => (xs.length ? xs.join(', ') : format.missing)

const columns: Column<Stop>[] = [
  { key: 'name', header: 'Kind', value: s => s.name, cell: s => <><span>{s.name}</span><span className="block type-caption text-muted-foreground">{s.description}</span></> },
  { key: 'title', header: 'Practises', value: s => s.title },
  { key: 'needs', header: 'Waits on', value: s => list(s.needs.map(n => n.name)), sort: false },
  { key: 'steps', header: 'Steps', numeric: true, value: s => s.steps.length, cell: s => format.integer(s.steps.length) },
  { key: 'check', header: 'Checked by', value: s => s.check_name, missing: 'None yet', sort: false },
]

/** One band: its title and how it opens, over the table of its kinds, each row opening to an example. */
function BandView({ band, open }: { band: Band; open: ReturnType<typeof useExpanded> }) {
  return (
    <section aria-labelledby={`band-${band.index}`} className="grid gap-3">
      <div>
        <h2 id={`band-${band.index}`} className="type-heading">{band.title}</h2>
        <p className="type-body-sm text-muted-foreground">{band.opens}</p>
      </div>
      <DataTable caption={band.title} columns={columns} rows={band.stops} rowKey={s => s.mode} expansion={{ ...open, rowLabel: s => `Example of ${s.name}`, detail: s => <Example stop={s} /> }} />
    </section>
  )
}

/** A real round of the kind at the chosen step. The step is in the URL (`?step.counting=2`, one per kind, so several open
 * examples keep their own and a link shows the stage being looked at); the seed is local, it is only "another one". Nothing is answered to a server: `Board` only judges taps by the round's own key, to show what a learner sees. */
function Example({ stop }: { stop: Stop }) {
  const [chosen, setChosen] = useSearchParam<string>(`step.${stop.mode}`, { default: '1' })
  const level = Math.min(Math.max(Math.trunc(Number(chosen)) || 1, 1), stop.steps.length) - 1 // a step in a link that is not one is the nearest
  const [seed, setSeed] = useState(1)
  const round = useLoad({ queryKey: keys.example(stop.mode as Mode, level, seed), queryFn: ({ signal }: { signal?: AbortSignal }) => api.example(stop.mode as Mode, level, seed, signal) })
  return (
    <div className="grid gap-4 py-2">
      <div className="flex flex-wrap items-end gap-3">
        <label className="grid gap-1 type-label">
          Step
          <NativeSelect value={String(level)} onChange={e => { setChosen(String(Number(e.target.value) + 1)); setSeed(1) }}>
            {stop.steps.map(s => <option key={s.level} value={s.level}>{`${s.level + 1} of ${stop.steps.length}: ${s.says}`}</option>)}
          </NativeSelect>
        </label>
        <Button variant="outline" onClick={() => setSeed(n => n + 1)}>Another one</Button>
      </div>
      <p className="type-caption text-muted-foreground">Played here as a learner would play it. Nothing you tap is recorded.</p>
      <DataView state={round} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={null}>
        {r => <Board key={`${r.mode}-${r.seed}-${level}`} round={r} onNext={() => setSeed(n => n + 1)} />}
      </DataView>
    </div>
  )
}
