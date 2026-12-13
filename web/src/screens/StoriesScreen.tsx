// The grown-up's question: "Which stories are ready to use, and which need a look from me?" The finding is how many stories
// have no pick of a person's or a pick that is not the best-scoring attempt (`needs_review`); each row says where a
// story stands and opens that story's page (src/screens/StoryScreen.tsx), where its candidates are read and chosen.
// Stories name no learner and no age: a band is a place on the pathway. Showing only some stories is `?show=` in the URL
// so a link keeps the filter; the whole list is read once and filtered here, since a grown-up's stories are dozens, not thousands. A row's scores are not in the list (only which attempt is in use), so they wait for the story's own page.
// The Review button opens the first story waiting for a yes or a no (src/screens/StoryReviewScreen.tsx).
import { ButtonLink, DataTable, DataView, EmptyState, Field, format, NativeSelect, PageHeader, Skeleton, Status, TableSkeleton, TextLink, useLoad, useSearchParam, type Column, type Tone } from 'strata-react'
import { api, keys, type StoryRow } from '../api'

/** The status words a story goes through, and the tone each is drawn in. */
export const storyStatus: Record<string, { word: string; tone: Tone }> = {
  draft: { word: 'Draft', tone: 'neutral' },
  review: { word: 'Edit requested', tone: 'info' }, // an edit asked for and not made yet: Review skips it
  approved: { word: 'Approved', tone: 'success' },
  retired: { word: 'Retired', tone: 'warning' },
}

const SHOWS = [
  { value: 'all', label: 'All stories' },
  { value: 'needs_review', label: 'Needing a look' },
  { value: 'draft', label: 'Drafts' },
  { value: 'review', label: 'Edit requested' },
  { value: 'approved', label: 'Approved' },
  { value: 'retired', label: 'Retired' },
]

/** A score between 0 and 1 as the judge and the code checks give it: two digits, so 0.88 and 0.8 are told apart. */
export const scoreWords = (x: number) => format.significant(x, 2)

/** A story still waiting for a yes or a no: a draft (not approved, not retired, and not waiting on an edit someone asked for). */
export const needsDecision = (r: Pick<StoryRow, 'status'>) => r.status === 'draft'

export function StoriesScreen() {
  const stories = useLoad({ queryKey: keys.stories, queryFn: api.stories })
  return (
    <DataView state={stories} isEmpty={() => false} skeleton={<StoriesSkeleton />} empty={null}>
      {rows => (
        <>
          <PageHeader title="Stories" scope="Short read-aloud stories, each with every attempt kept" finding={{ text: finding(rows) }} actions={rows.some(needsDecision) ? <ButtonLink to="/stories/review" variant="default">Review</ButtonLink> : undefined} />
          {rows.length === 0 ? (
            <EmptyState title="No stories yet">Stories are written from a brief: `flashtap stories write` on the server starts one, and it appears here with every attempt scored.</EmptyState>
          ) : (
            <StoriesTable rows={rows} />
          )}
        </>
      )}
    </DataView>
  )
}

/** Mirrors the screen: the heading and finding, the filter, the table. */
function StoriesSkeleton() {
  return (
    <div className="grid gap-8" aria-hidden>
      <div className="grid gap-2">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-4 w-80" />
      </div>
      <Skeleton className="h-10 w-48" />
      <TableSkeleton rows={4} columns={6} />
    </div>
  )
}

function finding(rows: StoryRow[]) {
  const look = rows.filter(r => r.needs_review).length
  const approved = rows.filter(r => r.status === 'approved').length
  return `${format.count(rows.length, 'story', 'stories')}: ${look} to look at, ${approved} approved.`
}

/** Whose pick is in use: a person's, else the machine's best (`auto`), else none yet. */
const pick = (x: StoryRow) => (x.chosen !== null ? `Yours: attempt ${x.chosen}` : x.auto !== null ? `Best so far: attempt ${x.auto}` : format.missing)

const columns: Column<StoryRow>[] = [
  { key: 'title', header: 'Story', value: x => x.title, cell: x => <TextLink to={`/stories/${encodeURIComponent(x.id)}`}>{x.title}</TextLink> },
  { key: 'band', header: 'Band', value: x => x.band, cell: x => x.band },
  { key: 'status', header: 'Status', value: x => x.status, cell: x => <Status tone={storyStatus[x.status].tone}>{storyStatus[x.status].word}</Status> },
  { key: 'pick', header: 'In use', value: pick, cell: pick },
  { key: 'candidates', header: 'Attempts', numeric: true, value: x => x.candidates, cell: x => format.integer(x.candidates) },
  { key: 'look', header: 'Needs a look', value: x => (x.needs_review ? 1 : 0), cell: x => (x.needs_review ? <Status tone="warning">Needs a look</Status> : 'No') },
]

function StoriesTable({ rows }: { rows: StoryRow[] }) {
  const [show] = useSearchParam<string>('show', { default: 'all' })
  const shown = rows.filter(r => (show === 'needs_review' ? r.needs_review : show === 'all' || r.status === show))
  return (
    <div className="grid gap-4">
      <div className="max-w-xs">
        <Field label="Show">
          <NativeSelect param="show" paramDefault="all">
            {SHOWS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
          </NativeSelect>
        </Field>
      </div>
      {shown.length === 0 ? (
        <EmptyState title="None of these">No story matches this filter. Choose All stories to see the rest.</EmptyState>
      ) : (
        <DataTable caption="Stories" columns={columns} rows={shown} rowKey={x => x.id} sortParam="sort" initialSort={{ key: 'title', dir: 'ascending' }} />
      )}
    </div>
  )
}
