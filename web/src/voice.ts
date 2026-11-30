// Flashtap's voice: the clips list the server keeps (`GET /api/voice`, src/flashtap/voice.py), read once for the
// whole app and kept for the session (`staleTime: Infinity`), refreshed when a recording is kept. The voice itself,
// how a sentence is cut into lines and said from them, is the shared play UI's (../play/voice.ts).
import { createElement, type ReactNode } from 'react'
import { useLoad } from 'strata-react'
import { ProvideVoice } from '../play/voice'
import { api, keys } from './api'

export { LANG, useVoice } from '../play/voice'

/** Reads the clips list once and gives every screen under it `useVoice()`. */
export function VoiceProvider({ children }: { children: ReactNode }) {
  const load = useLoad({ queryKey: keys.voice, queryFn: api.voice, staleTime: Infinity })
  return createElement(ProvideVoice, { clips: load.status === 'ready' ? load.data : undefined, ready: load.status !== 'loading', children })
}
