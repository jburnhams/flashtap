// The recorded voice, as both players say a round (src/flashtap/voice.py): every sentence and phonics sound Flashtap says, made once in one UK
// voice by strata-models, or recorded by a grown-up on the Sounds screen. A sentence is cut into lines exactly as
// the server cuts it (`segments`, both tested against tests/fixtures/voice-segments.json), each line's clip is
// looked up by its text, and strata-react's `speak(parts)` plays them; when any line has no clip the browser's
// voice says the whole sentence (one voice per prompt). A sound with no clip is described ("the first sound in
// ship"), since no browser voice can say /ʃ/ on its own and its letters would give the answer away.
//
// Each player gives the rounds its clips (`ProvideVoice`: Flashtap's from `GET /api/voice`, src/voice.ts; the Flashtap
// player's from its journey). They are not drawn, so they have no DataView: until they arrive, or if they fail, the
// browser speaks, which is what the app did before there were clips. `ready` lets a screen wait for it before saying a
// round's prompt on its own, so the first prompt is not in a different voice from the rest.
import { createContext, createElement, useContext, useEffect, useMemo, useRef, useSyncExternalStore, type ReactNode } from 'react'
import { ClipsProvider, isShowing, isSpeaking, logClientEvent, speak, textOf, withBase, type SpeechPart } from 'strata-react'

/** The clips a player has: each line's clip (a path under the app's base), and how to describe each sound with none.
 * Flashtap's `GET /api/voice`; the player's journey carries the same for its own lines. */
export type Clips = { clips: Readonly<Record<string, string>>; sounds: readonly { line: string; describe: string }[] }

/** Every prompt and answer is said in UK English, the content's dialect. */
export const LANG = 'en-GB'

const SOUND = /(\/[^/\s]+\/)/
const IS_SOUND = /^\/[^/\s]+\/$/
const SENTENCE_END = /(?<=[.?!])\s+/
const EDGE = /^[\s.,;:!?]+|\s+$/g
const NUMBER_LIST = /^\d+(?:, \d+)* and \d+[.?!]$/

/** The lines of a sentence, in order: each `/IPA/` sound alone, the rest cut into sentences, a list of numbers into its numbers. */
export function segments(text: string): string[] {
  const out: string[] = []
  for (const piece of text.split(SOUND)) {
    if (IS_SOUND.test(piece)) {
      out.push(piece)
      continue
    }
    for (const sentence of piece.split(SENTENCE_END)) {
      let s = sentence.split(/\s+/).filter(Boolean).join(' ')
      if (!s.replace(EDGE, '')) continue // a lone "." left between two sounds is not a line
      s = s.replace(/^[ .,;:]+/, '')
      if (NUMBER_LIST.test(s)) out.push(...Array.from(s.matchAll(/\d+/g), m => m[0]))
      else out.push(s)
    }
  }
  return out
}

/** The clips a line is said with: its own, else a head and a tail both have (the last such space: a sentence that
 * ends in a noun is made as two clips, src/flashtap/voice.py `split`), else the line alone, for the browser. The twin
 * of `voice.parts` on the server, both walked through tests/fixtures/voice-segments.json. */
export function joined(line: string, clips: Readonly<Record<string, string>> | undefined): string[] {
  if (!clips || clips[line]) return [line]
  for (let at = line.lastIndexOf(' '); at > 0; at = line.lastIndexOf(' ', at - 1)) {
    if (clips[line.slice(0, at)] && clips[line.slice(at + 1)]) return [line.slice(0, at), line.slice(at + 1)]
  }
  return [line]
}

const loosely = (line: string) => line.toLowerCase().replace(/’/g, "'").replace(/^[\s.,;:!?]+|[\s.,;:!?…]+$/g, '')
const loose = new WeakMap<Readonly<Record<string, string>>, Map<string, string>>()

/** The line a clip was made under that says the same words: "The same" has "the same"'s, "Monday." has "Monday"'s. Only
 * for a line with no clip of its own, and never for a sound or a single letter, where the case is what is asked. */
function sameWords(line: string, clips: Readonly<Record<string, string>>): string | undefined {
  const key = loosely(line)
  if (IS_SOUND.test(line) || key.length < 2) return undefined
  let index = loose.get(clips)
  if (!index) {
    index = new Map()
    for (const made of Object.keys(clips)) if (!IS_SOUND.test(made)) { const k = loosely(made); if (!index.has(k)) index.set(k, made) }
    loose.set(clips, index)
  }
  return index.get(key)
}

/** The lines `text` is said as, each the line its clip is kept under where it has one. */
export function linesOf(text: string, clips: Readonly<Record<string, string>> | undefined): string[] {
  return segments(text).flatMap(line => {
    const own = joined(line, clips)
    return own.length > 1 || !clips || clips[line] ? own : [sameWords(line, clips) ?? line]
  })
}

/** The parts strata-react's `speak` plays: each line with its clip (through the app's base), a sound with no clip described. */
export function partsOf(text: string, voice: Clips | undefined): SpeechPart[] {
  const lines = linesOf(text, voice?.clips)
  // A sound said again at once ("/b/ /b/ /b/") is played again from its clips, but when any line has no clip the
  // browser says the whole sentence, and there it is described only once: a description three times over is a
  // mouthful, not a repetition.
  const browser = lines.some(line => !voice?.clips[line])
  return lines.flatMap((line, i) => {
    const clip = voice?.clips[line]
    if (browser && i > 0 && IS_SOUND.test(line) && lines[i - 1] === line) return []
    // a sound's description is a sentence of its own, so the browser pauses after it as it does after a sentence
    const words = IS_SOUND.test(line) ? `${voice?.sounds.find(s => s.line === line)?.describe ?? 'a sound'}.` : line
    return [{ text: words, clip: clip ? withBase(clip) : null }]
  })
}

/** Tells the site's error collector of each line of `text` that has no recorded clip. Nothing while there is no
 * clips list (not arrived, or failed: that request is logged already). */
function reportMissing(text: string, voice: Clips | undefined, seen?: Set<string>, onMissing?: () => void): void {
  if (!voice) return
  for (const line of linesOf(text, voice.clips)) {
    if (voice.clips[line]) continue
    onMissing?.() // each time: the one who reads the list again decides how often
    if (seen?.has(line)) continue
    seen?.add(line)
    logClientEvent('error', `No voice clip: ${line}`)
  }
}

/** A sentence as it is printed: a `/IPA/` sound is where it is heard ("the first sound in ship"), never the symbol,
 * which a young reader cannot read. The voice still says the sound itself. */
export function printed(text: string, voice: Clips | undefined): string {
  return text.replace(/\/[^/\s]+\//g, line => voice?.sounds.find(s => s.line === line)?.describe ?? line) // "1/2/3" is no sound
}

export type Voice = {
  /** The clips list has arrived, or failed (then the browser speaks): a screen waits for this before speaking unasked. */
  ready: boolean
  parts: (text: string) => SpeechPart[]
  /** Says it now, from the clips when every line has one, else with the browser's voice; `onEnd` once it has been said or was cut off. */
  say: (text: string, onEnd?: () => void) => boolean
  /** Says it once whatever is being said now has ended, never cutting it off or talking over it (a round's result, after a
   * word a hovering mouse started). Returns a cancel; a later `say` or `sayAfter` also drops it, as it would be stale. */
  sayAfter: (text: string, onEnd?: () => void) => () => void
  /** The words a sentence is said as, for a button's name: a sound is its description, not /ʃ/. */
  words: (text: string) => string
  /** The sentence to put on screen (`printed`). */
  printed: (text: string) => string
}

/** How often a queued line looks for the speech before it to have ended: strata-react's `speak` has no hook for that,
 * only `isSpeaking`, and a gap of this long before a cheer is not heard. */
const QUEUE_POLL_MS = 40
/** The queued line that is waiting, so a newer line (the next round's prompt) drops it rather than saying it late. */
let waiting: { cancel: () => void } | undefined
const watchers = new Set<() => void>()
const waits = (next: typeof waiting) => {
  waiting = next
  for (const w of watchers) w()
}

/** Whether a line is waiting to be said, for a handler; `useQueued` is for what is drawn. */
export const isQueued = () => waiting !== undefined

/** Whether a line is still to be said (`sayAfter`): what moves on by itself waits for it, as for one being said. */
export function useQueued(): boolean {
  return useSyncExternalStore(on => { watchers.add(on); return () => { watchers.delete(on) } }, () => waiting !== undefined)
}

function queued(say: () => void): () => void {
  waiting?.cancel()
  let timer: ReturnType<typeof setTimeout> | undefined
  const me = {
    cancel: () => {
      clearTimeout(timer)
      if (waiting === me) waits(undefined)
    },
  }
  waits(me)
  const look = () => {
    // A board walking through its answer says a word a step, with gaps between: the line waits for the whole walk.
    if (isSpeaking() || isShowing()) {
      timer = setTimeout(look, QUEUE_POLL_MS)
      return
    }
    // Said before it stops waiting, so nothing that waits for both sees a gap between the two.
    say()
    if (waiting === me) waits(undefined)
  }
  look()
  return me.cancel
}

/** Drops the line still waiting, if any: the screen it belonged to has gone. */
export function dropQueued(): void {
  waiting?.cancel()
}

/** A line said now, which drops any queued line first. */
function now(say: () => boolean): boolean {
  waiting?.cancel()
  return say()
}

const fallback: Voice = {
  ready: true,
  parts: text => partsOf(text, undefined),
  say: (text, onEnd) => now(() => speak(partsOf(text, undefined), { lang: LANG, onEnd })),
  sayAfter: (text, onEnd) => queued(() => { if (!speak(partsOf(text, undefined), { lang: LANG, onEnd })) onEnd?.() }),
  words: text => textOf(partsOf(text, undefined)),
  printed: text => printed(text, undefined),
}

const VoiceContext = createContext<Voice>(fallback)

let lists = 0
const waitForIt = () => new Promise<Record<string, string>>(() => undefined)

/** Gives every round under it the voice over `clips`; `ready` once they have arrived, or failed (then the browser
 * speaks). strata-react's own boards say their words (days walked, things counted) through its `ClipsProvider`, so that
 * is given the same clips, found the same way: without it those words were the browser's, in another voice.
 * `onMissing` hears of each line with no clip, so a list read long ago can be read again. */
export function ProvideVoice({ clips, ready, onMissing, children }: { clips: Clips | undefined; ready: boolean; onMissing?: () => void; children: ReactNode }) {
  const missing = useRef(onMissing)
  useEffect(() => { missing.current = onMissing })
  const voice = useMemo<Voice>(() => {
    const drawn = new Set<string>() // a hear button asks for its parts on every draw: once is enough
    const wanting = () => missing.current?.()
    const said = (text: string, onEnd?: () => void) => {
      reportMissing(text, clips, undefined, wanting)
      return speak(partsOf(text, clips), { lang: LANG, onEnd })
    }
    return {
      ready,
      parts: text => {
        reportMissing(text, clips, drawn, wanting)
        return partsOf(text, clips)
      },
      say: (text, onEnd) => now(() => said(text, onEnd)),
      sayAfter: (text, onEnd) => queued(() => { if (!said(text, onEnd)) onEnd?.() }),
      words: text => textOf(partsOf(text, clips)),
      printed: text => printed(text, clips),
    }
  }, [clips, ready])
  const boards = useMemo(() => {
    const told = new Set<string>()
    return {
      queryKey: ['voice for boards', ready ? ++lists : 'waiting'],
      load: ready ? () => Promise.resolve({ ...clips?.clips }) : waitForIt,
      lang: LANG,
      split: (text: string) => {
        reportMissing(text, clips, told, () => missing.current?.())
        return linesOf(text, clips?.clips)
      },
      describe: (line: string) => (IS_SOUND.test(line) ? `${clips?.sounds.find(s => s.line === line)?.describe ?? 'a sound'}.` : undefined),
    }
  }, [clips, ready])
  return createElement(VoiceContext.Provider, { value: voice }, createElement(ClipsProvider, { ...boards, children }))
}

/** Says something once the clips are known, and again only for a new `key`: a clips list read again (`onMissing`) is a
 * new voice, which must not say a prompt a second time. */
export function useSaidOnce(key: unknown, say: (voice: Voice) => void): void {
  const voice = useVoice()
  const latest = useRef({ voice, say })
  useEffect(() => { latest.current = { voice, say } })
  const { ready } = voice
  useEffect(() => { if (ready) latest.current.say(latest.current.voice) }, [ready, key])
}

/** The app's voice: `const voice = useVoice(); voice.say(round.say)`. Outside a ProvideVoice it is the browser's alone. */
export function useVoice(): Voice {
  return useContext(VoiceContext)
}
