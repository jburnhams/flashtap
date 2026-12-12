// The grown-up's question: "Which stories are ready to use, and which need me?" (docs/stories.md, "The Stories screen").
// The finding is how many stories need a decision: no pick yet, or the pick is not the best-scored candidate. The status
// filter is kept in the URL (?status=), as are a table's sort and open rows. A story's own page is /stories/:id.
import { DataTable, DataView, EmptyState, format, NativeSelect, PageHeader, Status, TableSkeleton, TextLink, useLoad, useSearchParam, type Column } from 'strata-react'
import { api, keys, type StoryRow } from '../api'

const STATUS_WORDS = [
  { value: '', label: 'Any status' },
  { value: 'draft', label: 'Draft' },
  { value: 'review', label: 'In review' },
  { value: 'approved', label: 'Approved' },
  { value: 'retired', label: 'Retired' },
]

const columns: Column<StoryRow>[] = [
  { key: 'title', header: 'Story', value: s => s.title, cell: s => <TextLink to={`/stories/${s.id}`}>{s.title}</TextLink> },
  { key: 'band', header: 'Band', value: s => s.band },
  { key: 'status', header: 'Status', value: s => s.status, cell: s => <Status tone={s.status === 'approved' ? 'success' : 'neutral'}>{s.status}</Status> },
  { key: 'candidates', header: 'Candidates', value: s => s.candidates, numeric: true, cell: s => format.integer(s.candidates) },
  { key: 'review', header: 'Needs me', value: s => (s.needs_review ? 0 : 1), cell: s => (s.needs_review ? <Status tone="warning">{s.chosen === null ? 'Pick one' : 'Pick differs from best'}</Status> : format.missing) },
]

const finding = (rows: StoryRow[] | null) => {
  if (!rows) return 'Reading the stories…'
  const n = rows.filter(s => s.needs_review).length
  return n ? `${format.count(n, 'story', 'stories')} need a pick.` : 'Every story has the pick you want.'
}

export function StoriesScreen() {
  const [status] = useSearchParam('status', { default: '' })
  const stories = useLoad({ queryKey: keys.stories(status), queryFn: () => api.stories(status) })
  return (
    <>
      <PageHeader
        title="Stories"
        scope="Read-aloud stories written by the models, every candidate kept"
        finding={{ text: finding(stories.status === 'ready' ? stories.data : null) }}
      />
      <label className="flex items-center gap-2 type-label">
        Status
        <NativeSelect param="status" paramDefault="">
          {STATUS_WORDS.map(w => <option key={w.value} value={w.value}>{w.label}</option>)}
        </NativeSelect>
      </label>
      <DataView
        state={stories}
        isEmpty={rows => rows.length === 0}
        skeleton={<TableSkeleton rows={4} columns={5} />}
        empty={<EmptyState title="No stories yet">Write one with flashtap stories write, or ask for one from the API. Each run keeps every candidate here.</EmptyState>}
      >
        {rows => <DataTable caption="Stories" columns={columns} rows={rows} rowKey={s => s.id} sortParam="sort" initialSort={{ key: 'review', dir: 'ascending' }} />}
      </DataView>
    </>
  )
}
