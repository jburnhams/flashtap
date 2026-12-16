// The grown-up's question: "Which kinds of round can a learner be given, and which are still being reviewed?" The finding
// is the split: how many kinds are live and how many are drafts. A draft is never chosen for a learner (src/flashtap/
// kindstatus.py); it is played here, by hand, until it has been looked over and published.
//
// A table of every kind with its state, how often it has been played and how often answered right. A kind opens to its
// own review screen (./KindScreen.tsx). "Review drafts" opens the first draft in review mode, where the screen steps
// through the drafts only, one after another. The filter (`?show=draft`) is in the URL so a view can be linked.
import { useMemo } from 'react'
import { ButtonLink, DataTable, DataView, EmptyState, format, NativeSelect, PageHeader, Skeleton, Status, TableSkeleton, TextLink, useLoad, useSearchParam, type Column } from 'strata-react'
import { api, keys, type KindStatus } from '../api'

export type Show = 'all' | 'draft' | 'live'
const SHOWN: readonly Show[] = ['all', 'draft', 'live']

export function KindsScreen() {
  const kinds = useLoad({ queryKey: keys.kinds, queryFn: api.kinds })
  return (
    <DataView state={kinds} isEmpty={k => k.length === 0} skeleton={<KindsSkeleton />} empty={<EmptyState title="No kinds">The server has no kinds of round.</EmptyState>}>
      {k => <Kinds kinds={k} />}
    </DataView>
  )
}

function KindsSkeleton() {
  return (
    <div className="grid gap-6" aria-hidden>
      <div className="grid gap-2">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-96" />
      </div>
      <TableSkeleton rows={6} columns={6} />
    </div>
  )
}

const columns: Column<KindStatus>[] = [
  { key: 'name', header: 'Kind', value: k => k.name, cell: k => <TextLink to={`/kinds/${k.mode}`}>{k.name}</TextLink> },
  { key: 'status', header: 'State', value: k => k.status, cell: k => <Status tone={k.status === 'live' ? 'success' : 'warning'}>{k.status === 'live' ? 'Live' : 'Draft'}</Status> },
  { key: 'mechanic', header: 'How it is answered', value: k => k.mechanic.replaceAll('_', ' ') },
  { key: 'steps', header: 'Steps', numeric: true, value: k => k.steps, cell: k => format.integer(k.steps) },
  { key: 'played', header: 'Played', numeric: true, value: k => k.played, cell: k => format.integer(k.played) },
  { key: 'right', header: 'Right', numeric: true, value: k => k.right, cell: k => format.integer(k.right) },
  { key: 'note', header: 'Note', value: k => k.note, missing: format.missing, sort: false },
]

function Kinds({ kinds }: { kinds: KindStatus[] }) {
  const [chosen, setChosen] = useSearchParam<string>('show', { default: 'all' })
  const show: Show = SHOWN.find(s => s === chosen) ?? 'all'
  const drafts = kinds.filter(k => k.status === 'draft')
  const rows = useMemo(() => (show === 'all' ? kinds : kinds.filter(k => k.status === show)), [kinds, show])
  const first = drafts[0]
  return (
    <>
      <PageHeader
        title="Kinds"
        scope="Every kind of round, and whether a learner can be given it yet"
        finding={{ text: `${format.count(kinds.length - drafts.length, 'kind')} live, ${format.count(drafts.length, 'kind')} still drafts.` }}
        actions={first && <ButtonLink to={`/kinds/${first.mode}?review=1`}>Review drafts</ButtonLink>}
      />
      <label className="grid max-w-xs gap-1 type-label">
        Show
        <NativeSelect value={show} onChange={e => setChosen(e.target.value === 'all' ? null : e.target.value)}>
          <option value="all">All kinds</option>
          <option value="draft">Drafts</option>
          <option value="live">Live</option>
        </NativeSelect>
      </label>
      <DataTable caption="Kinds of round" columns={columns} rows={rows} rowKey={k => k.mode} />
    </>
  )
}
