// The grown-up's question: "What will be played tomorrow, and is any of it not fit to be?" The finding is how many
// rounds wait and how many of them are new (on watch: from a template that has never been live). Nothing waits for
// this page: a round is played whether or not anyone looked (docs/night-job.md). Each row opens its round exactly as
// a learner meets it, with nothing recorded (./ReviewRoundScreen.tsx), and "Not this" withdraws it and the rest of
// its template's rounds, with a note (../NotThis.tsx). Newest templates first, as the server sends them. No learner
// is named: a round made for two learners is one row.
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { DataTable, DataView, EmptyState, format, PageHeader, RowAction, Skeleton, Status, TableSkeleton, TextLink, useLoad, type Column } from 'strata-react'
import { api, keys, type MadeRow } from '../api'
import { NotThisDialog } from '../NotThis'

const nameOf = (r: MadeRow) => (r.template_id ?? r.mode).replaceAll('_', ' ')
const roundName = (r: MadeRow) => `${nameOf(r)}${r.level === null ? '' : `, step ${r.level + 1}`}`

/** Where the round is drawn alone: the same page the round review takes its screenshots of. */
export const roundLink = (r: MadeRow) => {
  const q = new URLSearchParams(r.template_id ? { template: r.template_id, version: String(r.version) } : { mode: r.mode })
  q.set('seed', String(r.seed))
  if (r.level !== null) q.set('level', String(r.level))
  return `/review/round?${q.toString()}`
}

const REVIEW: Record<string, string> = { due: 'Waiting', clean: 'Nothing found', minor: 'Minor points', major: 'Major finding' }

export function RoundsScreen() {
  const rounds = useLoad({ queryKey: keys.madeRounds, queryFn: api.madeRounds })
  return (
    <DataView
      state={rounds}
      isEmpty={r => r.length === 0}
      skeleton={<div className="grid gap-6" aria-hidden><Skeleton className="h-8 w-48" /><TableSkeleton rows={8} columns={6} /></div>}
      empty={<EmptyState title="No rounds made yet">The night job makes each learner's rounds for the next day from 3 in the morning. Add a learner on the Learners page and they are made that night.</EmptyState>}
    >
      {r => <Rounds rounds={r} />}
    </DataView>
  )
}

function Rounds({ rounds }: { rounds: MadeRow[] }) {
  const queryClient = useQueryClient()
  const [asked, setAsked] = useState<MadeRow | null>(null)
  const watched = rounds.filter(r => r.watch).length
  const columns: Column<MadeRow>[] = [
    { key: 'round', header: 'Round', value: roundName, cell: r => <TextLink to={roundLink(r)}>{roundName(r)}</TextLink> },
    { key: 'area', header: 'Area', value: r => r.area },
    {
      key: 'marks',
      header: 'Marks',
      sort: false,
      cell: r => (
        <span className="flex flex-wrap gap-2">
          {r.watch && <Status tone="info">New, on watch</Status>}
          {r.negative && <Status tone="neutral">Asks which is not</Status>}
        </span>
      ),
    },
    // A round no review was drawn for prints `missing`; DataTable calls `cell` only where there is a value.
    { key: 'review', header: 'Agent review', value: r => r.review, missing: 'Not drawn', cell: r => <Status tone={r.review === 'major' ? 'danger' : r.review === 'clean' ? 'success' : 'warning'}>{REVIEW[r.review as string]}</Status> },
    { key: 'sets', header: 'In sets', numeric: true, value: r => r.sets, cell: r => format.integer(r.sets) },
    { key: 'not', header: 'Not this', hideHeader: true, sort: false, cell: r => <RowAction label="Not this" subject={roundName(r)} onClick={() => setAsked(r)} /> },
  ]
  return (
    <div className="grid gap-6">
      <PageHeader title="Tomorrow's rounds" finding={{ text: `${format.count(rounds.length, 'round')} made and not yet played, ${format.integer(watched)} of them new and on watch. Open one to play it with nothing recorded.` }} />
      <DataTable caption="Rounds made ahead" columns={columns} rows={rounds} rowKey={r => r.made} />
      {asked && (
        <NotThisDialog
          which={{ made: asked.made }}
          name={nameOf(asked)}
          onClose={() => setAsked(null)}
          onDone={() => {
            setAsked(null)
            void queryClient.invalidateQueries({ queryKey: keys.madeRounds })
          }}
        />
      )}
    </div>
  )
}
