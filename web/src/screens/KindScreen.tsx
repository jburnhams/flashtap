// The grown-up's question about one kind: "Is this ready for a learner?" The finding is its state and how much it has
// been played. The screen plays it as a learner would (nothing is recorded: no learner, no answer sent), at any step of
// its difficulty: one button per step, each showing a round of that step, and "Next question" for another of the same.
// Under the round, everything known of it: the round's own parameters (kind, version, seed, step, choices, packs, skills),
// the kind's (how it is answered, its skills and their roles, whether it is held out) and, step by step, how often it
// has been played and how it went. Publish makes it live; Back to draft takes it away from learners again, either with
// a note on why.
//
// Review mode (`?review=1`) steps through the drafts only: "Next draft" moves to the next draft after this one in the
// list, so publishing one and moving on works whatever the list has become.
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { Button, ButtonLink, DataTable, DataView, EmptyState, Field, type HttpError, format, Input, Metric, MetricStrip, PageHeader, Skeleton, Status, TableSkeleton, TextLink, useLoad, useSearchParam, type Column } from 'strata-react'
import { Board, RoundSkeleton } from '../../play'
import { api, isMode, keys, type KindDetail, type KindStatus, type KindStep, type Mode, type Round } from '../api'

export function KindScreen() {
  const { mode = '' } = useParams()
  const kind = useLoad({ queryKey: keys.kind(mode), queryFn: () => api.kind(mode as Mode), enabled: isMode(mode) })
  if (!isMode(mode)) return <EmptyState title="Not a kind of round">{`“${mode}” is not a kind of round. `}<TextLink to="/kinds">All kinds</TextLink></EmptyState>
  return (
    <DataView state={kind} isEmpty={() => false} skeleton={<KindSkeleton />} empty={null}>
      {k => <Kind kind={k} />}
    </DataView>
  )
}

function KindSkeleton() {
  return (
    <div className="grid gap-6" aria-hidden>
      <Skeleton className="h-8 w-64" />
      <RoundSkeleton />
      <TableSkeleton rows={3} columns={6} />
    </div>
  )
}

const pct = (n: number, of: number) => (of ? format.percent(n / of) : format.missing)

const stepColumns: Column<KindStep>[] = [
  { key: 'step', header: 'Step', numeric: true, value: s => s.level, cell: s => format.integer(s.level + 1) },
  { key: 'says', header: 'What it asks', value: s => s.says },
  { key: 'choices', header: 'Choices', numeric: true, value: s => s.choices, cell: s => format.integer(s.choices) },
  { key: 'aids', header: 'Aids taken away', value: s => aids(s), sort: false },
  { key: 'played', header: 'Played', numeric: true, value: s => s.played, cell: s => format.integer(s.played) },
  { key: 'first', header: 'Right first time', numeric: true, value: s => (s.played ? s.first_right / s.played : -1), cell: s => pct(s.first_right, s.played) },
  { key: 'right', header: 'Ended right', numeric: true, value: s => s.right, cell: s => format.integer(s.right) },
  { key: 'missed', header: 'Missed', numeric: true, value: s => s.missed, cell: s => format.integer(s.missed) },
  { key: 'left', header: 'Left', numeric: true, value: s => s.left, cell: s => format.integer(s.left) },
  { key: 'tries', header: 'Tries on average', numeric: true, value: s => s.mean_tries ?? -1, cell: s => (s.mean_tries === null ? format.missing : format.decimal(s.mean_tries)) },
]

/** What a step takes away: the target only said, no tile read out, a brief look and how many looks again. */
function aids(s: KindStep): string {
  const out = [s.heard && 'heard, not shown', s.unaided && 'tiles not read out', s.exposure_ms !== null && `shown ${s.exposure_ms / 1000} s`, s.peeks > 0 && `${format.count(s.peeks, 'look')} again`].filter(Boolean)
  return out.length ? out.join(', ') : format.missing
}

function Kind({ kind }: { kind: KindDetail }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [review] = useSearchParam<string>('review', { default: '' })
  const [chosen, setChosen] = useSearchParam<string>('step', { default: '1' })
  const level = Math.min(Math.max(Math.trunc(Number(chosen)) || 1, 1), kind.steps.length) - 1 // a step in a link that is not one is the nearest
  const [seed, setSeed] = useState(1)
  const [note, setNote] = useState(kind.note)
  const round = useLoad({ queryKey: keys.example(kind.mode, level, seed), queryFn: ({ signal }: { signal?: AbortSignal }) => api.example(kind.mode, level, seed, signal) })
  const kinds = useLoad({ queryKey: keys.kinds, queryFn: api.kinds })
  const live = kind.status === 'live'
  const [refusal, setRefusal] = useState<string | undefined>()
  const [pending, setPending] = useState(false)
  const run = async () => {
    setPending(true)
    setRefusal(undefined)
    try {
      await api.setKinds([kind.mode], live ? 'draft' : 'live', note)
      await Promise.all([queryClient.invalidateQueries({ queryKey: keys.kind(kind.mode) }), queryClient.invalidateQueries({ queryKey: keys.kinds })])
    } catch (e) {
      setRefusal((e as HttpError).reason)
    } finally {
      setPending(false)
    }
  }
  const change = { error: refusal, pending, run }
  const all: KindStatus[] = kinds.status === 'ready' ? kinds.data : []
  const drafts = all.filter(k => k.status === 'draft' || k.mode === kind.mode)
  const after = all.slice(all.findIndex(k => k.mode === kind.mode) + 1).find(k => k.status === 'draft')
  const place = drafts.findIndex(k => k.mode === kind.mode)
  return (
    <>
      <PageHeader
        title={kind.name}
        scope={kind.description}
        finding={{ text: `${live ? 'Live' : 'Draft'}: ${kind.played ? `played ${format.count(kind.played, 'time')} by ${format.count(kind.learners, 'learner')}` : 'never played by a learner'}.` }}
        actions={
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Note" error={change.error}>
              <Input value={note} maxLength={200} onChange={e => setNote(e.target.value)} />
            </Field>
            <Button disabled={change.pending} onClick={() => void change.run()}>{live ? 'Back to draft' : 'Publish'}</Button>
          </div>
        }
      />
      {review && (
        <nav aria-label="Review of drafts" className="flex flex-wrap items-center gap-3 type-body-sm">
          <span>{`Draft ${place + 1} of ${drafts.length}`}</span>
          {after ? <Button variant="outline" onClick={() => void navigate(`/kinds/${after.mode}?review=1`)}>Next draft</Button> : <span className="text-muted-foreground">No more drafts after this one.</span>}
          <TextLink to="/kinds?show=draft">All drafts</TextLink>
        </nav>
      )}
      {!live && <p role="status" className="type-body-sm text-warning">Draft: learners are never given this kind until it is published.</p>}
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Step of difficulty">
        {kind.steps.map(s => (
          <Button key={s.level} variant={s.level === level ? 'default' : 'outline'} aria-pressed={s.level === level} onClick={() => { setChosen(String(s.level + 1)); setSeed(1) }}>{`Step ${s.level + 1}`}</Button>
        ))}
        <Button variant="outline" onClick={() => setSeed(n => n + 1)}>Next question</Button>
      </div>
      <p className="type-caption text-muted-foreground">{`Step ${level + 1} of ${kind.steps.length}: ${kind.steps[level].says}. Played here as a learner would play it. Nothing you tap is recorded.`}</p>
      <DataView state={round} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={null}>
        {r => (
          <div className="grid gap-4">
            <Board key={`${r.mode}-${r.seed}-${level}`} round={r} onNext={() => setSeed(n => n + 1)} />
            <RoundFacts round={r} />
          </div>
        )}
      </DataView>
      <section aria-labelledby="kind-about" className="grid gap-3">
        <h2 id="kind-about" className="type-heading">About this kind</h2>
        <MetricStrip label="Play history">
          <Metric label="Played" value={format.integer(kind.played)} />
          <Metric label="Learners" value={format.integer(kind.learners)} />
          <Metric label="Chosen by the engine" value={format.integer(kind.by_engine)} />
          <Metric label="Chosen by hand" value={format.integer(kind.by_hand)} />
        </MetricStrip>
        <dl className="grid gap-x-6 gap-y-1 type-body-sm sm:grid-cols-[max-content_1fr]">
          <Fact name="How it is answered" value={kind.mechanic.replaceAll('_', ' ')} />
          <Fact name="Version" value={String(kind.version)} />
          <Fact name="Skills" value={kind.skills.map(s => `${s.skill} (${s.role})`).join(', ')} />
          <Fact name="Held out" value={kind.held_out ? 'Yes: only checks that a skill carries over' : 'No'} />
          <Fact name="Most choices" value={String(kind.most_choices)} />
          <Fact name="Words read aloud" value={kind.read_aloud ? 'Yes' : 'No'} />
          <Fact name="Said on hover" value={kind.hover ? 'Yes' : 'No'} />
          <Fact name="Cues by step" value={kind.has_cue ? 'Yes' : 'No'} />
          <Fact name="First played" value={kind.first_played ? format.date(kind.first_played) : format.missing} />
          <Fact name="Last played" value={kind.last_played ? format.date(kind.last_played) : format.missing} />
          <Fact name="State" value={kind.changed_at ? `${live ? 'Live' : 'Draft'} since ${format.date(kind.changed_at)}` : live ? 'Live' : 'Draft'} />
        </dl>
      </section>
      <section aria-labelledby="kind-steps" className="grid gap-3">
        <h2 id="kind-steps" className="type-heading">How each step has gone</h2>
        <DataTable caption="Steps of difficulty" columns={stepColumns} rows={kind.steps} rowKey={s => String(s.level)} />
      </section>
      <ButtonLink to="/kinds" variant="outline">All kinds</ButtonLink>
    </>
  )
}

function Fact({ name, value }: { name: string; value: string }) {
  return (
    <>
      <dt className="text-muted-foreground">{name}</dt>
      <dd>{value}</dd>
    </>
  )
}

/** The round on screen, as its own parameters: what rebuilds it exactly, and what it is credited to. */
function RoundFacts({ round }: { round: Round }) {
  const packs = Object.entries(round.content).map(([p, v]) => `${p}@${v}`).join(', ')
  return (
    <details className="type-body-sm">
      <summary className="cursor-pointer type-label">This round’s parameters</summary>
      <dl className="mt-2 grid gap-x-6 gap-y-1 sm:grid-cols-[max-content_1fr]">
        <Fact name="Kind" value={`${round.mode} version ${round.version}`} />
        <Fact name="Seed" value={String(round.seed)} />
        <Fact name="Step" value={String(Number(round.level) + 1)} />
        <Fact name="Choices" value={String(round.choices)} />
        <Fact name="Answered by" value={round.mechanic.replaceAll('_', ' ')} />
        <Fact name="Skills" value={round.skills.map(s => `${s.skill} (${s.role})`).join(', ')} />
        <Fact name="Packs" value={packs} />
        <Fact name="Said" value={round.say} />
      </dl>
    </details>
  )
}
