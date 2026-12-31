// The Learner screen's two teacher tabs, one read between them (`GET /api/v1/learners/{id}/appraisal`,
// src/flashtap/engine/appraisal.py): **Appraisal** answers "How is this learner doing, and what should I look at?" and
// **Recent** answers "What have they actually done lately?".
//
// Appraisal opens with where they stand (the pathway band the engine would offer from, skills shown, how steady the
// last answers are, rounds this week) and then the worded lines in the order a grown-up asks: what is strong, what they
// are working on, what to look at (a suspected mix-up, a skill they keep missing), what to watch (slower than their own
// earlier answers, right in practice but not in the second form) and what is open to them next. Every line says what
// it rests on and never labels the learner: "not seen yet" is not "not mastered", a mix-up is a hypothesis, and speed is
// a thing to watch, not a mark (spec §10, §13). A line with a kind of round links to the Pathway page's example of it,
// so a grown-up can try the very round the line is about.
//
// Recent lists the days played and the latest rounds, newest first, with the step each was played at and how long the
// first answer took; a struck-out round is shown struck, as the evidence list does.
import { DataView, DataTable, EmptyState, format, Metric, MetricStrip, Skeleton, Status, TableSkeleton, TextLink, useLoad, type Column, type Tone } from 'strata-react'
import { api, keys, type Appraisal, type AppraisalItem, type Seen } from '../api'

/** The one read both tabs share (the same query key, so the second tab to open answers from the cache). */
function useAppraisal(id: string) {
  return useLoad({ queryKey: keys.appraisal(id), queryFn: () => api.appraisal(id) })
}

const groups: { tone: AppraisalItem['tone']; title: string; note: string }[] = [
  { tone: 'strength', title: 'Strengths', note: 'Independent or beyond, on their own answers.' },
  { tone: 'working', title: 'Working on', note: 'Seen, and not yet steady.' },
  { tone: 'gap', title: 'To look at', note: 'Hypotheses from the evidence, not conclusions.' },
  { tone: 'watch', title: 'To watch', note: 'Worth noticing; none of these changes what they know.' },
  { tone: 'next', title: 'Open to them next', note: 'What the engine can offer now.' },
]

export const steadyWords: Record<Appraisal['standing']['steady'], string> = { steady: 'steady', slowing: 'slowing', struggling: 'finding it hard' }

export function AppraisalSkeleton() {
  return (
    <div className="grid gap-4" aria-hidden>
      <Skeleton className="h-20 w-full" />
      <Skeleton className="h-6 w-48" />
      <Skeleton className="h-16 w-full" />
    </div>
  )
}

export function AppraisalView({ id, name }: { id: string; name: string }) {
  const read = useAppraisal(id)
  return (
    <DataView state={read} isEmpty={() => false} skeleton={<AppraisalSkeleton />} empty={null}>
      {a => (
        <div className="grid gap-6">
          <MetricStrip label={`${name} on the pathway`}>
            <Metric label="On the pathway" value={a.standing.band_title} note={`band ${a.standing.band + 1}`} />
            <Metric label="Skills shown" value={`${a.standing.shown} of ${a.standing.taught}`} note="rated known on their own answers" />
            <Metric label="Lately" value={steadyWords[a.standing.steady]} note={a.standing.recent_of ? `${a.standing.recent_right} of the last ${a.standing.recent_of} right first time` : 'no rounds yet'} />
            <Metric label="This week" value={format.count(a.standing.week, 'round')} note="in the last seven days" />
          </MetricStrip>
          {groups.map(g => {
            const rows = a.items.filter(i => i.tone === g.tone)
            return rows.length === 0 ? null : (
              <section key={g.tone} aria-labelledby={`appraisal-${g.tone}`} className="grid gap-2">
                <div>
                  <h2 id={`appraisal-${g.tone}`} className="type-heading">{g.title}</h2>
                  <p className="type-body-sm text-muted-foreground">{g.note}</p>
                </div>
                <ul className="grid gap-3">
                  {rows.map(i => (
                    <li key={`${i.skill}-${i.title}-${i.text}`} className="grid gap-0.5">
                      <span className="type-label">{i.title}</span>
                      <span className="type-body-sm">{i.text}</span>
                      {i.mode && <TextLink to={`/pathway?open=${i.mode}`} className="type-caption">{`See an example of ${i.mode.replaceAll('_', ' ')}`}</TextLink>}
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}
        </div>
      )}
    </DataView>
  )
}

const answer = (r: Seen) => (r.struck ? 'Struck out' : r.right ? 'Right' : 'Missed')

const roundColumns: Column<Seen>[] = [
  { key: 'at', header: 'When', value: r => new Date(r.at), cell: r => format.dateTime(r.at) },
  { key: 'name', header: 'Kind', value: r => r.name },
  { key: 'level', header: 'Step', numeric: true, sort: false, cell: r => (r.level === null ? format.missing : format.integer(r.level + 1)) },
  { key: 'right', header: 'First answer', value: answer, cell: r => <Status tone={(r.struck ? 'neutral' : r.right ? 'success' : 'warning') satisfies Tone}>{answer(r)}</Status> },
  { key: 'seconds', header: 'Time', numeric: true, value: r => r.seconds, cell: r => `${format.decimal(r.seconds)} s` },
]

const dayColumns: Column<Appraisal['days'][number]>[] = [
  { key: 'date', header: 'Day', value: d => new Date(d.date), cell: d => format.day(`${d.date}T12:00:00Z`) },
  { key: 'rounds', header: 'Rounds', numeric: true, value: d => d.rounds, cell: d => format.integer(d.rounds) },
  { key: 'right', header: 'Right first time', numeric: true, value: d => d.right, cell: d => `${format.integer(d.right)} of ${format.integer(d.rounds)}` },  // A fact about the sitting, not the learner: how many of that day's sittings were tapped in a hurry.
  { key: 'rushed', header: 'Rushed sittings', numeric: true, value: d => d.rushed, cell: d => format.integer(d.rushed) },
]

export function RecentView({ id, name }: { id: string; name: string }) {
  const read = useAppraisal(id)
  return (
    <DataView
      state={read}
      isEmpty={a => a.recent.length === 0}
      skeleton={<TableSkeleton rows={5} columns={5} />}
      empty={<EmptyState title="No rounds yet">{`Rounds ${name} plays are listed here, newest first, with the step each was played at.`}</EmptyState>}
    >
      {a => (
        <div className="grid gap-6">
          <section aria-labelledby="recent-days" className="grid gap-2">
            <h2 id="recent-days" className="type-heading">Days played</h2>
            <p className="type-body-sm text-muted-foreground">The last two weeks.</p>
            {a.days.length === 0 ? <p className="type-body-sm text-muted-foreground">Nothing in the last two weeks.</p> : <DataTable caption="Days played" columns={dayColumns} rows={a.days} rowKey={d => d.date} />}
          </section>
          <section aria-labelledby="recent-rounds" className="grid gap-2">
            <h2 id="recent-rounds" className="type-heading">Latest rounds</h2>
            <DataTable caption="Latest rounds" columns={roundColumns} rows={a.recent} rowKey={r => r.event_id} />
          </section>
        </div>
      )}
    </DataView>
  )
}
