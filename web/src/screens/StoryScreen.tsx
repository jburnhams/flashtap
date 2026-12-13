// The grown-up's question: "Which attempt at this story do we use, and is it good enough?" The finding is the pick: what
// is in use, what scored best, and whether those differ. Every attempt is kept (a draft, each model edit, each hand change)
// and listed with its total; a row opens to read the story, its questions and keys, the scores by category and what the
// checks found. Three things are done here: "Use this one" sets the pick (a person's pick wins over the best-scoring
// one), "Judge again" has the judge read an attempt again (a hand change is judged on demand), and "More attempts" queues
// a fresh run from the stored brief. Setting the story's status is a select, and "Clear my pick" hands the choice back to the best attempt. Suggest an edit (a few words to the editor model, which makes it as a new attempt) is here too. Not yet: editing by hand, comparing two
// attempts and previewing rounds (docs/stories.md, "The Stories screen").
import { useQueryClient } from '@tanstack/react-query'
import { useParams } from 'react-router'
import { AsyncButton, DataTable, DataView, EmptyState, Field, format, Meter, NativeSelect, PageHeader, Skeleton, Status, TableSkeleton, TextLink, useAsyncAction, useExpanded, useLoad, type Column } from 'strata-react'
import { api, keys, type CandidateOut, type StoryDetail } from '../api'
import { scoreWords, storyStatus } from './StoriesScreen'
import { SuggestEdit } from './SuggestEdit'

export function StoryScreen() {
  const { id = '' } = useParams()
  const story = useLoad({ queryKey: keys.story(id), queryFn: () => api.story(id) })
  return (
    <DataView state={story} isEmpty={() => false} skeleton={<StorySkeleton />} empty={null}>
      {s => <Story story={s} />}
    </DataView>
  )
}

function StorySkeleton() {
  return (
    <div className="grid gap-8" aria-hidden>
      <div className="grid gap-2">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-80" />
      </div>
      <Skeleton className="h-10 w-full max-w-xl" />
      <TableSkeleton rows={3} columns={5} />
    </div>
  )
}

/** The attempt in use: a person's pick, else the machine's best. Both are attempt ids, as the server sends them. */
export const inUse = (s: StoryDetail) => s.chosen ?? s.auto

/** An attempt's total, worded; an attempt always has one once its code checks have run, which is before it is stored. */
const totalOf = (s: StoryDetail, id: number | null) => {
  const found = s.candidate_list.find(c => c.id === id)
  // The list and the pick are read together, but a rerun between two reads could leave an id the list lacks: show a dash, not a crash.
  return found ? scoreWords(found.score!.total) : format.missing
}

function finding(s: StoryDetail) {
  const using = inUse(s)
  if (using === null) return s.candidates === 0 ? 'No attempt yet: the run is queued or has failed.' : `${format.count(s.candidates, 'attempt')}, but none can be used automatically yet: pick one.`
  const now = `attempt ${using} (${totalOf(s, using)})`
  if (s.chosen === null) return `Nobody has picked, so the best is in use: ${now}.`
  return s.needs_review ? `You picked ${now}; the best is attempt ${s.best} (${totalOf(s, s.best)}).` : `You picked ${now}, the best of ${format.count(s.candidates, 'attempt')}.`
}

function Story({ story }: { story: StoryDetail }) {
  const queryClient = useQueryClient()
  const refresh = () => Promise.all([queryClient.invalidateQueries({ queryKey: keys.story(story.id) }), queryClient.invalidateQueries({ queryKey: keys.stories })])
  const open = useExpanded({ param: 'open' })
  const current = inUse(story)
  const more = useAsyncAction(async () => { await api.moreAttempts(story.id, 3); await refresh() })
  const clear = useAsyncAction(async () => { await api.chooseCandidate(story.id, null); await refresh() })
  const reload = useAsyncAction(refresh)
  const status = useAsyncAction(async (next: string) => { await api.setStoryStatus(story.id, next); await refresh() })
  const columns: Column<CandidateOut>[] = [
    { key: 'id', header: 'Attempt', numeric: true, value: c => c.id, cell: c => `#${c.id}` },
    { key: 'source', header: 'Made by', value: c => c.source, cell: c => sourceWords[c.source] },
    { key: 'round', header: 'Edit round', numeric: true, value: c => c.round, cell: c => format.integer(c.round) },
    { key: 'parent', header: 'From', numeric: true, value: c => c.parent, cell: c => `#${c.parent}` },
    { key: 'total', header: 'Score', numeric: true, value: c => c.score!.total, cell: c => scoreWords(c.score!.total) },
    { key: 'mark', header: 'Marks', sort: false, cell: c => <Marks c={c} current={current} best={story.best} /> },
  ]
  return (
    <>
      <PageHeader
        title={story.title}
        scope={`Band: ${story.band}`}
        finding={{ text: finding(story) }}
        actions={
          <div className="flex flex-wrap gap-3">
            <AsyncButton variant="outline" phase={more.phase} labels={{ idle: 'More attempts', pending: 'Queueing…', done: 'Queued' }} error={more.error} onPress={() => void more.run()} />
            {/* A run takes a while after it is queued, so the list this loaded is not the end of it: read again when asked. */}
            <AsyncButton variant="outline" phase={reload.phase} labels={{ idle: 'Refresh', pending: 'Reading…', done: 'Refreshed' }} error={reload.error} onPress={() => void reload.run()} />
          </div>
        }
      />
      <div className="flex flex-wrap items-end gap-4">
        <Field label="Status" error={status.phase === 'error' ? status.error : undefined} hint="Retired stories are no longer voiced or used.">
          <NativeSelect value={story.status} onChange={e => void status.run(e.target.value)}>
            {/* "Edit requested" is set by asking for an edit, never by hand: nothing would end it. It shows only while it is the story's status. */}
            {Object.entries(storyStatus).filter(([value]) => value !== 'review' || story.status === 'review').map(([value, s]) => <option key={value} value={value}>{s.word}</option>)}
          </NativeSelect>
        </Field>
        {story.chosen !== null && <AsyncButton variant="outline" phase={clear.phase} labels={{ idle: 'Clear my pick', pending: 'Clearing…', done: 'Cleared' }} error={clear.error} onPress={() => void clear.run()} />}
        <TextLink to="/stories">All stories</TextLink>
      </div>
      <SuggestEdit id={story.id} status={story.status} />
      {story.candidates === 0 ? (
        <EmptyState title="No attempts yet">The run for this story has not produced a candidate. More attempts queues another.</EmptyState>
      ) : (
        <DataTable
          caption="Attempts"
          columns={columns}
          rows={story.candidate_list}
          rowKey={c => String(c.id)}
          sortParam="sort"
          initialSort={{ key: 'total', dir: 'descending' }}
          expansion={{ ...open, rowLabel: c => `Read attempt ${c.id}`, detail: c => <Attempt story={story} c={c} current={current} onChange={refresh} /> }}
        />
      )}
    </>
  )
}

const sourceWords: Record<string, string> = { draft: 'First draft', edit: 'Model edit', manual: 'Hand change', rejected: 'Rejected edit' }

function Marks({ c, current, best }: { c: CandidateOut; current: number | null; best: number | null }) {
  return (
    <span className="flex flex-wrap gap-1">
      {c.id === current && <Status tone="success">In use</Status>}
      {c.id === best && <Status tone="info">Best</Status>}
      {!c.score!.judged_ok && <Status tone="warning">Not judged</Status>}
    </span>
  )
}

/** What the server keeps of a story (strata_python.stories): validated on the way in, so the shape is relied on here. */
export type Text = { title: string; paragraphs: string[]; questions: { id: string; prompt: string; choices?: string[]; key: string }[] }

/** A story's text and its questions with the keys, as a grown-up reads them (also the review page's body). */
export function StoryReading({ text: { title, paragraphs, questions } }: { text: Text }) {
  return (
    <div className="grid content-start gap-4">
      <h3 className="type-heading">{title}</h3>
      <ol className="grid list-decimal gap-1 pl-6 type-body">{paragraphs.map(p => <li key={p}>{p}</li>)}</ol>
      {questions.map(q => (
        <div key={q.id} className="grid gap-1">
          <p className="type-label">{q.prompt}</p>
          <ul className="pl-6">{(q.choices ?? []).map(choice => <li key={choice} className="list-disc">{choice === q.key ? `${choice} (the answer)` : choice}</li>)}</ul>
          {q.key.includes('>') && <p className="type-caption text-muted-foreground">Right order: {q.key.split('>').join(', then ')}</p>}
        </div>
      ))}
    </div>
  )
}

/** One attempt, read: its text and questions, the scores by category, what the checks found, and the actions. */
function Attempt({ story, c, current, onChange }: { story: StoryDetail; c: CandidateOut; current: number | null; onChange: () => Promise<unknown> }) {
  const choose = useAsyncAction(async () => { await api.chooseCandidate(story.id, c.id); await onChange() })
  const judge = useAsyncAction(async () => { await api.judgeAgain(story.id, c.id); await onChange() })
  const score = c.score!
  const marks = [...Object.entries(score.computed).map(([k, v]) => ['Checked', k, v] as const), ...Object.entries(score.judged).map(([k, v]) => ['Judged', k, v] as const)].flatMap(([kind, key, v]) => (v === null ? [] : [{ label: `${kind}: ${key.replaceAll('_', ' ')}`, v }]))
  return (
    <div className="grid gap-6 py-2 md:grid-cols-2">
      <StoryReading text={c.story as Text} />
      <div className="grid content-start gap-4">
        <p className="type-body">Score {scoreWords(score.total)} under weights {score.weights}.</p>
        <div className="grid gap-2">{marks.map(m => <Meter key={m.label} label={m.label} value={m.v} valueText={scoreWords(m.v)} thresholds={[{ at: 0.5, tone: 'warning', label: 'Low' }]} worseWhen="lower" />)}</div>
        <ul className="pl-6 type-caption text-muted-foreground">{score.issues.map((issue, i) => <li key={i} className="list-disc">{`${String(issue.where)}: ${String(issue.note)} (${String(issue.type)}, ${String(issue.severity)})`}</li>)}</ul>
        <div className="flex flex-wrap gap-3">
          <AsyncButton variant="outline" phase={choose.phase} labels={{ idle: 'Use this one', pending: 'Choosing…', done: 'In use' }} error={choose.error} disabled={c.id === current} onPress={() => void choose.run()} />
          <AsyncButton variant="outline" phase={judge.phase} labels={{ idle: 'Judge again', pending: 'Judging…', done: 'Judged' }} error={judge.error} onPress={() => void judge.run()} />
        </div>
      </div>
    </div>
  )
}
