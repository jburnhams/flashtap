// Flashtap's talk: each learner's pools as the server writes them (`GET /api/v1/learners/{id}/talk`, src/flashtap/
// talk.py), read once a visit. Going round them, and what is said with none, is the shared play UI's (../play/talk.ts).
import { useQueryClient } from '@tanstack/react-query'
import { createElement, useEffect, type ReactNode } from 'react'
import { useLoad } from 'strata-react'
import { ProvideTalk } from '../play/talk'
import { api, keys } from './api'

export { useTalk } from '../play/talk'

/** Reads `learner`'s pools once a visit and gives the rounds under it `useTalk()`. With no learner, the fixed lines. */
export function TalkProvider({ learner, children }: { learner: string | null; children: ReactNode }) {
  if (learner === null) return children
  return createElement(Pools, { learner, children })
}

function Pools({ learner, children }: { learner: string; children: ReactNode }) {
  // The clips list is kept for the session (voice.ts), but a learner added since it was read has had their name lines
  // made by a later build: each visit reads it again, so their clips are used without a reload.
  const queryClient = useQueryClient()
  useEffect(() => { void queryClient.invalidateQueries({ queryKey: keys.voice }) }, [queryClient])
  const load = useLoad({ queryKey: keys.talk(learner), queryFn: () => api.talk(learner), staleTime: Infinity })
  return createElement(ProvideTalk, { learner, pools: load.status === 'ready' ? load.data : undefined, children })
}
