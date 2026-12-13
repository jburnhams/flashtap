// The grown-up's question: "Is this story good enough to use, yes or no?" One story at a time: the first (by title) draft,
// shown as it would be read, with Approve and Reject. A story's status is the only thing
// // changed here: Approve makes it `approved`, Reject makes it `retired` (no longer voiced or used; it can be put back from
// the story's own page). After either, the list is read again and the screen shows the next story waiting, or goes back to
// the Stories list when none is left, so there is no page of state to keep: the server's statuses are the queue. A story
// with an edit asked for is `review` ("Edit requested"), not a draft, so the queue skips it until the edit is made.
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Navigate } from 'react-router'
import { AsyncButton, DataView, EmptyState, format, PageHeader, Skeleton, TextLink, useAsyncAction, useLoad } from 'strata-react'
import { api, keys, type StoryDetail } from '../api'
import { needsDecision, scoreWords } from './StoriesScreen'
import { SuggestEdit } from './SuggestEdit'
import { inUse, StoryReading, type Text } from './StoryScreen'

export function StoryReviewScreen() {
  const stories = useLoad({ queryKey: keys.stories, queryFn: api.stories })
  return (
    <DataView state={stories} isEmpty={() => false} skeleton={<ReviewSkeleton />} empty={null}>
      {rows => {
        const waiting = rows.filter(needsDecision).sort((a, b) => a.title.localeCompare(b.title))
        // Nothing left to decide (or nothing to begin with): the list is where a grown-up goes next.
        return waiting.length === 0 ? <Navigate to="/stories" replace /> : <Reviewing id={waiting[0].id} left={waiting.length} />
      }}
    </DataView>
  )
}

function ReviewSkeleton() {
  return (
    <div className="grid gap-8" aria-hidden>
      <div className="grid gap-2">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-80" />
      </div>
      <Skeleton className="h-48 w-full max-w-xl" />
    </div>
  )
}

function Reviewing({ id, left }: { id: string; left: number }) {
  const story = useLoad({ queryKey: keys.story(id), queryFn: () => api.story(id) })
  return (
    <DataView state={story} isEmpty={() => false} skeleton={<ReviewSkeleton />} empty={null}>
      {s => <Review key={s.id} story={s} left={left} />}
    </DataView>
  )
}

function Review({ story, left }: { story: StoryDetail; left: number }) {
  const queryClient = useQueryClient()
  const decide = (status: 'approved' | 'retired') => async () => {
    await api.setStoryStatus(story.id, status)
    // The list is the queue: reading it again moves this screen on to the next story, or back to the list when it is empty.
    await Promise.all([queryClient.invalidateQueries({ queryKey: keys.story(story.id) }), queryClient.invalidateQueries({ queryKey: keys.stories })])
  }
  // A story gets one decision at a time: while either is being written the other is off (two writes could land in either order).
  // One action each, so pressing one never shows the other's words.
  const approve = useAsyncAction(decide('approved'))
  const reject = useAsyncAction(decide('retired'))
  const [asking, setAsking] = useState(false) // an edit is being asked for: nothing else is decided meanwhile
  const busy = asking || approve.phase === 'pending' || reject.phase === 'pending'
  const using = inUse(story)
  const attempt = story.candidate_list.find(c => c.id === using)
  return (
    <>
      <PageHeader
        title={story.title}
        scope={`Band: ${story.band}`}
        finding={{ text: `${format.count(left, 'story', 'stories')} to decide, including this one.${attempt ? ` Attempt ${attempt.id} is in use, scoring ${scoreWords(attempt.score!.total)}.` : ''}` }}
        actions={
          <div className="flex flex-wrap gap-3">
            <AsyncButton variant="outline" phase={reject.phase} labels={{ idle: 'Reject', pending: 'Rejecting…', done: 'Rejected' }} error={reject.error} disabled={busy} onPress={() => void reject.run()} />
            <AsyncButton variant="default" phase={approve.phase} labels={{ idle: 'Approve', pending: 'Approving…', done: 'Approved' }} error={approve.error} disabled={!attempt || busy} onPress={() => void approve.run()} />
          </div>
        }
      />
      {attempt ? (
        <StoryReading text={attempt.story as Text} />
      ) : (
        <EmptyState title="No attempt to read">This story has produced nothing yet, so it can be rejected but not approved. Its page can queue more attempts.</EmptyState>
      )}
      <SuggestEdit id={story.id} status={story.status} locked={approve.phase === 'pending' || reject.phase === 'pending'} onBusy={setAsking} />
      <div className="flex gap-4">
        <TextLink to={`/stories/${encodeURIComponent(story.id)}`}>All attempts</TextLink>
        <TextLink to="/stories">All stories</TextLink>
      </div>
    </>
  )
}
