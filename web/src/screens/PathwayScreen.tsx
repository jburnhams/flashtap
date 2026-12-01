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
//
// Learners are laid over it: tick any number of them (`?learners=` holds their ids, so a view can be linked) and each
// gets a column in every band, saying how its skill stands for them (the Learner screen's own words) and the step they
// play it at, and a band's heading says who has reached it. "Reached" is the engine's own test (`pathway.reached`: the
// furthest band whose band before is two thirds shown), so it says what the engine would offer them next.
import { useMemo, useState } from 'react'
import { Button, Checkbox, DataTable, DataView, EmptyState, format, NativeSelect, PageHeader, Skeleton, Status, TableSkeleton, useExpanded, useLoad, useSearchParam, type Column, type Load } from 'strata-react'
import { Board, RoundSkeleton } from '../../play'
import { api, keys, type Band, type LearnerRow, type Mode, type Outline, type Placed, type Stop } from '../api'
import { stateWords } from './LearnerScreen'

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
  const [chosen, setChosen] = useSearchParam<string>('learners', { default: '' })
  const ids = chosen ? chosen.split(',') : []
  const learners = useLoad({ queryKey: keys.learners, queryFn: api.learners })
  const placed = useLoad({ queryKey: keys.overlay(ids), queryFn: () => (ids.length ? api.overlay(ids) : Promise.resolve({ learners: [] })) }) // nobody chosen: nothing to ask
  const who: Placed[] = placed.status === 'ready' ? placed.data.learners : []
  const toggle = (id: string, on: boolean) => setChosen((on ? [...ids, id] : ids.filter(x => x !== id)).join(',') || null)
  return (
    <>
      <PageHeader title="Pathway" scope="Every kind of round in the order the engine opens them, with a real example of each" finding={{ text: finding(o) }} />
      <Picker learners={learners} ids={ids} toggle={toggle} />
      {placed.status === 'loading' && ids.length > 0 && <Skeleton className="h-6 w-64" />}
      {placed.status === 'error' && (
        <div role="alert" className="flex flex-wrap items-center gap-3 type-body-sm text-danger">
          {`Where they are could not be read: ${placed.message}`}
          <Button variant="outline" onClick={placed.retry}>Try again</Button>
        </div>
      )}
      {o.bands.map(b => (
        <BandView key={b.index} band={b} open={open} who={who} />
      ))}
    </>
  )
}

/** Who to lay over the pathway: one checkbox each, nothing chosen by default. Its own read, so it says when it is loading,
 * when it failed (with Try again) and when there is genuinely nobody yet. */
function Picker({ learners, ids, toggle }: { learners: Load<LearnerRow[]>; ids: string[]; toggle: (id: string, on: boolean) => void }) {
  return (
    <DataView state={learners} isEmpty={rows => rows.length === 0} skeleton={<Skeleton className="h-10 w-64" />} empty={<p className="type-body-sm text-muted-foreground">Add a learner to see where they are on the pathway.</p>}>
      {rows => (
        <fieldset className="grid gap-2">
          <legend className="type-label">Show where learners are</legend>
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            {rows.map(l => (
              <Checkbox key={l.id} label={l.nickname} checked={ids.includes(l.id)} onCheckedChange={on => toggle(l.id, on)} />
            ))}
          </div>
        </fieldset>
      )}
    </DataView>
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

/** One learner's column: how the kind's skill stands for them, and the step they play it at once they have played it. */
function learnerColumn(p: Placed): Column<Stop> {
  const standing = (s: Stop) => p.marks.find(m => m.skill === s.skill)?.state ?? 'unobserved'
  return {
    key: `learner-${p.learner_id}`,
    header: p.nickname,
    sort: false,
    cell: s => {
      const step = p.steps[s.mode]
      return (
        <>
          <Status tone={stateWords[standing(s)].tone}>{stateWords[standing(s)].word}</Status>
          {step !== undefined && <span className="block type-caption text-muted-foreground">{`step ${step + 1} of ${s.steps.length}`}</span>}
        </>
      )
    },
  }
}

/** One band: its title, how it opens and who has reached it, over the table of its kinds, each row opening to an example. */
function BandView({ band, open, who }: { band: Band; open: ReturnType<typeof useExpanded>; who: Placed[] }) {
  const here = who.filter(p => p.band === band.index).map(p => p.nickname)
  const shown = useMemo(() => [...columns, ...who.map(learnerColumn)], [who])
  return (
    <section aria-labelledby={`band-${band.index}`} className="grid gap-3">
      <div>
        <h2 id={`band-${band.index}`} className="type-heading">{band.title}</h2>
        <p className="type-body-sm text-muted-foreground">{band.opens}</p>
        {here.length > 0 && <p className="type-body-sm">{`${list(here)}: this far on the pathway.`}</p>}
      </div>
      <DataTable caption={band.title} columns={shown} rows={band.stops} rowKey={s => s.mode} expansion={{ ...open, rowLabel: s => `Example of ${s.name}`, detail: s => <Example stop={s} /> }} />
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
