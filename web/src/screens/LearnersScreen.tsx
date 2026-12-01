// The grown-up's question: "Who plays here, and how is each of them getting on?" The finding is how many
// learners there are and when one last played; each row says where the learner is on the pathway, how steady their last
// answers are, how much they played this week and how many lines their appraisal asks a grown-up to look at (the same
// summary their own screen opens with, `GET /api/v1/pathway/learners`), and opens that screen. The table reads the
// summaries after the names, so the list is never held up by them: a cell waits as an en dash. A learner is a nickname and nothing else: no age,
// birth date, year group, school or photo is asked for or kept (AGENTS.md rule 8, spec §17), and
// what comes next for them is decided by evidence of ability, never by age.
//
// Adding is a one-field form (Field action=, the view's one filled button). Each row opens that
// learner's screen; "Play as" opens Play with the learner chosen, so their rounds are recorded.
// Removing a learner deletes everything held about them and cannot be undone, so it lives on the
// learner's own screen behind a confirm, not as a quick row action here.
import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { AsyncButton, DataTable, DataView, EmptyState, Field, LoadError, format, Input, PageHeader, Skeleton, TableSkeleton, TextLink, useAsyncAction, useLoad, type Column } from 'strata-react'
import { api, keys, type LearnerRow, type Placed } from '../api'
import { steadyWords } from './AppraisalViews'

export function LearnersScreen() {
  const learners = useLoad({ queryKey: keys.learners, queryFn: api.learners })
  return (
    <DataView state={learners} isEmpty={() => false} skeleton={<LearnersSkeleton />} empty={null}>
      {rows => (
        <>
          <PageHeader title="Learners" scope="Each learner is a nickname; nothing else about them is kept" finding={{ text: finding(rows) }} />
          <AddLearner />
          {rows.length === 0 ? (
            <EmptyState title="No learners yet">Add a nickname above. Rounds played as that learner are then recorded, and their screen shows what the evidence says for each skill.</EmptyState>
          ) : (
            <LearnersTable rows={rows} />
          )}
        </>
      )}
    </DataView>
  )
}

/** Mirrors the screen: the heading and finding, the one-field form, the table. */
function LearnersSkeleton() {
  return (
    <div className="grid gap-8" aria-hidden>
      <div className="grid gap-2">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-80" />
      </div>
      <Skeleton className="h-16 w-full max-w-xl" />
      <TableSkeleton rows={3} columns={6} />
    </div>
  )
}

function finding(rows: LearnerRow[]) {
  if (rows.length === 0) return 'Nobody yet: add a learner to start recording rounds.'
  const played = rows.filter(x => x.last_played).sort((a, b) => String(b.last_played).localeCompare(String(a.last_played)))
  const who = format.count(rows.length, 'learner')
  return played.length ? `${who}; ${played[0].nickname} played last, ${format.dateTime(played[0].last_played)}.` : `${who}; no rounds recorded yet.`
}

/** The names come first and stay while the summaries are read: waiting they show en dashes, and a failed read says so
 * above the names, with Try again, rather than leaving dashes that look like nothing to report. */
function LearnersTable({ rows }: { rows: LearnerRow[] }) {
  const ids = rows.map(x => x.id)
  // A learner with nothing played has nothing to summarise but the start, which the server still answers.
  const placed = useLoad({ queryKey: keys.overlay(ids), queryFn: () => api.overlay(ids) })
  const names = <SummaryTable rows={rows} by={new Map()} />
  return (
    <DataView
      state={placed}
      isEmpty={() => false}
      skeleton={names}
      empty={null}
      error={failure => (
        <div className="grid gap-4">
          <LoadError {...failure} />
          {names}
        </div>
      )}
    >
      {read => <SummaryTable rows={rows} by={new Map(read.learners.map(p => [p.learner_id, p]))} />}
    </DataView>
  )
}

function SummaryTable({ rows, by }: { rows: LearnerRow[]; by: Map<string, Placed> }) {
  // DataTable prints an en dash for a column whose `value` is null and calls `cell` only for a learner that has one,
  // so a summary still on its way (or not readable) never reaches `show`.
  const from = (x: LearnerRow, show: (p: Placed) => string) => show(by.get(x.id)!)
  const columns: Column<LearnerRow>[] = [
    { key: 'nickname', header: 'Learner', value: x => x.nickname, cell: x => <TextLink to={`/learners/${encodeURIComponent(x.id)}`}>{x.nickname}</TextLink> },
    { key: 'band', header: 'On the pathway', value: x => by.get(x.id)?.standing.band ?? null, cell: x => from(x, p => p.standing.band_title) },
    { key: 'shown', header: 'Skills shown', numeric: true, value: x => by.get(x.id)?.standing.shown ?? null, cell: x => from(x, p => `${p.standing.shown} of ${p.standing.taught}`) },
    { key: 'steady', header: 'Lately', value: x => by.get(x.id)?.standing.steady ?? null, cell: x => from(x, p => steadyWords[p.standing.steady]) },
    { key: 'week', header: 'This week', numeric: true, value: x => by.get(x.id)?.standing.week ?? null, cell: x => from(x, p => format.count(p.standing.week, 'round')) },
    { key: 'looks', header: 'To look at', numeric: true, value: x => by.get(x.id)?.looks ?? null, cell: x => from(x, p => format.integer(p.looks)) },
    { key: 'last_played', header: 'Last played', value: x => (x.last_played ? new Date(x.last_played) : null), cell: x => format.dateTime(x.last_played), missing: 'Never' },
    { key: 'play', header: 'Play', hideHeader: true, sort: false, cell: x => <TextLink to={`/?learner=${encodeURIComponent(x.id)}`} className="type-label">Play as {x.nickname}</TextLink> },
  ]
  return <DataTable caption="Learners" columns={columns} rows={rows} rowKey={x => x.id} sortParam="sort" initialSort={{ key: 'nickname', dir: 'ascending' }} />
}

function AddLearner() {
  const queryClient = useQueryClient()
  const [nickname, setNickname] = useState('')
  const add = useAsyncAction(
    async (name: string) => {
      await api.addLearner(name)
      setNickname('')
      await queryClient.invalidateQueries({ queryKey: keys.learners })
    },
    { validate: name => (name.trim() ? undefined : { nickname: 'Type a nickname first.' }) },
  )
  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    void add.run(nickname)
  }
  return (
    <form onSubmit={onSubmit} noValidate className="max-w-xl">
      <Field
        label="Nickname"
        hint="Up to 40 characters. Use a nickname, not a full name."
        error={add.fieldErrors.nickname ?? (add.phase === 'error' ? add.error : undefined)}
        action={<AsyncButton type="submit" variant="default" phase={add.phase} labels={{ idle: 'Add learner', pending: 'Adding…', done: 'Added' }} error={add.error} />}
      >
        <Input value={nickname} maxLength={40} onChange={e => { setNickname(e.target.value); add.clearFieldError('nickname') }} />
      </Field>
    </form>
  )
}
