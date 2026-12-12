// The grown-up's question: "Which candidate should the rounds use for this story?" (docs/stories.md, "A story").
// The finding names the one in use (the person's pick, else the machine's) and its score. Every candidate is kept and
// listed with its score, source and round; a row opens in place (?open=) to read it with numbered sentences, its
// questions with keys and the issues found. "Use this one" is a person's pick, sent at once and undone by picking
// another or clearing it; the status and more attempts are single actions. Editing by hand, comparing two candidates,
// the round preview and the weights are not built yet (docs/stories.md).
import { useQueryClient } from '@tanstack/react-query'
import { AsyncButton, Button, DataTable, DataView, EmptyState, format, NativeSelect, PageHeader, RowAction, Skeleton, Status, TableSkeleton, TextLink, useAsyncAction, useExpanded, useLoad, type Column } from 'strata-react'
import { useParams } from 'react-router'
import { api, keys, type CandidateOut, type StoryDetail } from '../api'

const STATUSES = ['draft', 'review', 'approved', 'retired']
const ATTEMPTS = 2

/** The sentences of a story's paragraphs, numbered as the judge and the audio number them. */
export const sentences = (paragraphs: string[]) => paragraphs.flatMap(p => p.match(/[^.!?]+[.!?]+/g)?.map(t => t.trim()) ?? [p])

export function StoryScreen() {
  const { id = '' } = useParams()
  const story = useLoad({ queryKey: keys.story(id), queryFn: () => api.story(id) })
  return (
    <DataView
      state={story}
      isEmpty={() => false}
      skeleton={<><Skeleton className="h-10 w-80" /><TableSkeleton rows={3} columns={4} /></>}
      empty={<EmptyState title="No story">There is no story with this id.</EmptyState>}
    >
      {s => <Story s={s} />}
    </DataView>
  )
}

function Story({ s }: { s: StoryDetail }) {
  const queryClient = useQueryClient()
  const title = String(s.spec.title ?? s.id)
  const used = s.candidate_list.find(c => c.id === (s.chosen ?? s.auto))
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ['stories'] })
  }
  const choose = useAsyncAction((candidate: number | null) => api.chooseCandidate(s.id, candidate).then(refresh))
  const status = useAsyncAction((value: string) => api.setStoryStatus(s.id, value).then(refresh))
  const more = useAsyncAction(() => api.moreAttempts(s.id, ATTEMPTS).then(refresh))
  const open = useExpanded({ param: 'open' })
  const columns: Column<CandidateOut>[] = [
    { key: 'round', header: 'Round', value: c => c.round, cell: c => `${c.source}, round ${c.round}` },
    { key: 'total', header: 'Score', value: c => c.score?.total ?? null, numeric: true, cell: c => (c.score ? format.share(c.score.total) : format.missing) },
    { key: 'judged', header: 'Judged', value: c => (c.score?.judged_ok ? 1 : 0), cell: c => (c.score?.judged_ok ? 'Yes' : 'Code checks only') },
    { key: 'issues', header: 'Issues', value: c => c.score?.issues.length ?? 0, numeric: true, cell: c => format.integer(c.score?.issues.length ?? 0) },
    { key: 'pick', header: 'Pick', hideHeader: true, sort: false, cell: c => (c.id === s.chosen ? format.missing : <RowAction label="Use this one" subject={`candidate ${c.id}`} onClick={() => void choose.run(c.id)} />) },
    { key: 'use', header: 'In use', value: c => (c.id === used?.id ? 0 : 1), cell: c => (c.id === used?.id ? <Status tone="success">{s.chosen === c.id ? 'Your pick' : 'Machine’s pick'}</Status> : format.missing) },
  ]
  return (
    <>
      <PageHeader
        title={title}
        scope={`Story in the ${s.band || 'unplaced'} band: every candidate kept`}
        finding={{ text: used ? `Rounds use ${s.chosen === used.id ? 'your pick' : 'the machine’s pick'}, scored ${format.share(used.score?.total ?? 0)}.` : 'No candidate yet: a run is still writing, or none has finished.' }}
        actions={<TextLink to="/stories">All stories</TextLink>}
      />
      <div className="flex flex-wrap items-end gap-4">
        <label className="grid gap-1 type-label">
          Status
          <NativeSelect value={s.status} onChange={e => void status.run(e.target.value)}>
            {STATUSES.map(v => <option key={v} value={v}>{v}</option>)}
          </NativeSelect>
        </label>
        <AsyncButton phase={more.phase} onClick={() => void more.run()} labels={{ idle: `More attempts (${ATTEMPTS})`, pending: 'Queuing…', done: 'Queued' }} error={more.error} />
        {s.chosen !== null && <Button variant="outline" onClick={() => void choose.run(null)}>Clear my pick</Button>}
      </div>
      {(choose.error || status.error) && <p role="alert" className="type-body text-danger">{choose.error ?? status.error}</p>}
      <DataTable
        caption="Candidates"
        columns={columns}
        rows={s.candidate_list}
        rowKey={c => String(c.id)}
        sortParam="sort"
        initialSort={{ key: 'total', dir: 'descending' }}
        expansion={{ ...open, rowLabel: c => `Read candidate ${c.id}`, detail: c => <Reading c={c} /> }}
      />
    </>
  )
}

function Reading({ c }: { c: CandidateOut }) {
  const story = c.story as { paragraphs?: string[]; questions?: { id: string; prompt: string; choices: string[]; key: string }[] }
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div className="grid content-start gap-1">
        <h3 className="type-label">Story</h3>
        <ol className="grid list-none gap-1 p-0 type-body">
          {sentences(story.paragraphs ?? []).map((t, i) => <li key={i}><span className="text-muted-foreground">{i + 1}. </span>{t}</li>)}
        </ol>
      </div>
      <div className="grid content-start gap-3">
        <div className="grid gap-1">
          <h3 className="type-label">Questions</h3>
          {(story.questions ?? []).map(q => (
            <p key={q.id} className="type-body-sm">{q.prompt} <span className="text-muted-foreground">{q.choices.map(x => (x === q.key ? `${x} (key)` : x)).join(' · ')}</span></p>
          ))}
        </div>
        <div className="grid gap-1">
          <h3 className="type-label">Issues</h3>
          {c.score?.issues.length ? (
            <ul className="grid gap-1 type-body-sm">
              {(c.score.issues as { where?: string; severity?: string; detail?: string }[]).map((i, n) => <li key={n}><Status tone={i.severity === 'blocker' ? 'danger' : 'neutral'}>{i.severity ?? 'issue'}</Status> {i.where}: {i.detail}</li>)}
            </ul>
          ) : (
            <p className="type-body-sm text-muted-foreground">None found.</p>
          )}
        </div>
      </div>
    </div>
  )
}
