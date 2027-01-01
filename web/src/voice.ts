// Flashtap's voice: the clips list the server keeps (`GET /api/voice`, src/flashtap/voice.py), read once for the
// whole app and kept (`staleTime: Infinity`), read again when a recording is kept, or when a line has no clip: clips are
// made all day, and a page left open since the morning said the new ones in the browser's voice (2027-01-01). The voice itself,
// how a sentence is cut into lines and said from them, is the shared play UI's (../play/voice.ts).
import { useQueryClient } from '@tanstack/react-query'
import { createElement, useCallback, useRef, type ReactNode } from 'react'
import { useLoad } from 'strata-react'
import { ProvideVoice } from '../play/voice'
import { api, keys } from './api'

export { LANG, useSaidOnce, useVoice } from '../play/voice'

/** The list is long, and a line may have no clip for good, so it is read again no more often than this. */
const READ_AGAIN_MS = 10 * 60_000

/** Reads the clips list once and gives every screen under it `useVoice()`. */
export function VoiceProvider({ children }: { children: ReactNode }) {
  const load = useLoad({ queryKey: keys.voice, queryFn: api.voice, staleTime: Infinity })
  const queryClient = useQueryClient()
  const read = useRef(0)
  const onMissing = useCallback(() => {
    const at = queryClient.getQueryState(keys.voice)!.dataUpdatedAt // a line is only missing from a list that was read
    if (Date.now() - Math.max(at, read.current) < READ_AGAIN_MS) return
    read.current = Date.now()
    void queryClient.invalidateQueries({ queryKey: keys.voice })
  }, [queryClient])
  return createElement(ProvideVoice, { onMissing, clips: load.status === 'ready' ? load.data : undefined, ready: load.status !== 'loading', children })
}
