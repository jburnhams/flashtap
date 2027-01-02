// The shared play UI (docs/player.md, "One repo, three parts"): a round drawn and answered, the same in Flashtap and
// in the Flashtap player. It knows nothing of where rounds come from or where answers go: a round comes in, its report
// goes out through `onAnswered`, and `onNext` asks for the next one (a round source,
// ./Rounds.tsx, does that loop). What it says, it says through `useVoice` and `useTalk` (./voice.ts, ./talk.ts),
// which each player provides from its own clips and pools.
//
// Two ways to answer, by the round's mechanic (src/flashtap/mechanics.py):
// - one tap (select one, fill the missing number, quick look, listen): strata-react's `ChoiceGrid`.
//   A wrong tap says what was tapped and greys that tile out; the right one says so and offers
//   Next. A quick look counts down 3, 2, 1, shows its pictures for the round's `exposure_ms` with a bar
//   emptying under them, then hides them, so the learner says how many they saw, not how many they
//   counted; they come back (counted down and timed) after every wrong tap, and the round's `peeks`
//   allow that many looks again on a button that goes once used (the owner, 2026-11-28). The engine's
//   step sets both. Listen says a word the screen never prints. A round that is heard (Listen, Sounds, Hear and find)
//   says its prompt again when its big speaker or picture is tapped (`SayPicture`; the owner, 2026-11-28), and a
//   Sounds round just its sound (`hear`).
// - an arrangement (give a number, put in order, match, sort): strata-react's `PlaceBoard`, two
//   taps to move a picture (one tap in and out of a lone basket) or a drag, then its big Check, greyed out until
//   every picture is placed where each has a place, ready from the start where how many is the challenge. A check marks each
//   place right or "Not yet"; moving a piece in or out of a place clears its mark. A place that holds one (an
//   order's slot, a capital) takes a piece put on top of the one there and sends that one back (`limit`; the
//   owner, 2026-11-28); a basket or a group takes as many as are put in it, since too many is an answer to check.
//
// The board waits for the prompt (the owner, 2026-12-03): until it has been said it is inert, so nothing can be tapped
// or hovered over it, and once a move has ended the round a mouse over the tiles says nothing and the move's own
// words (`voice.sayAfter`) wait for any speech in progress to end rather than cut it off.
//
// With a limit on tries (Settings), running out shows the answer: taps for a one-tap round, checks
// for an arrangement. Once a round is over, Next counts down from three (Settings, `next_after`) and
// the next round comes by itself, so a young learner never has to find the button; a tap on Next goes
// at once.
//
// The screen (the owner, 2026-11-27, 2027-01-01): a round fills the window (./FitScreen.tsx, inside a `FitArea`); the
// tiles, and an arrangement's pieces and places, share the row out between them (`stretch`) and the pictures grow with the screen
// (styles/theme.css), the picture to match a step larger than the tiles' (`picture-lead`). Until a round is answered
// its tiles, or the pieces of an arrangement, pulse one at a time in a random order (`beckon`, strata-react), so a
// learner who does not know what to do sees what to press.

import { ArrowRight, Check } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useRef, useState, type CSSProperties, type FocusEvent, type ReactNode } from 'react'
import { ArrayGrid, BlockDiagram, BranchingKey, CountTable, Ruler, Thermometer, CircuitBench, DaylightModel, FoodWeb, Globe, ParticleBox, Balance, ChartBuilder, ColourMixer, Experiment, GridWorld, SinkFloat, StampGrid, BaseTenBlocks, BookScene, ANGLES_SHOWING, EqualGroups, NumberLine, Pictogram, TallyMarks, Button, ChoiceGrid, CueSign, CycleWheel, ChoiceGridSkeleton, Clock, cn, DigitalClock, FillLevel, FlatShape, FractionShape, Glimpse, Hotspots, LengthBar, Money, NumberBond, PitchLadder, Rekenrek, Solid, TenFrame, TurnArrow, isDigitalStyle, PageHeader, PlaceBoard, ReadAlong, ReadyLight, SayAgain, SayPicture, SentenceBuilder, CAPITAL_KEY, STOP_KEY, SetClock, Skeleton, StepSequencer, useCountdown, useReadAloud, useShowing, useSpeaking, type ChoiceState, type CueSignName, type ClockTime, type PlaceState } from 'strata-react'
import { PLACE_MECHANICS, type Answered, type FirstAnswer, type OnAnswered, type Option, type Round, type RoundDisplay, type TakeAwayItem, type Taps, type TileGroup } from './round'
import { Picture } from './Picture'
import { FitScreen } from './FitScreen'
import { Demonstrate, toWatch, WatchFirst } from './WatchFirst'
import { coinWidth, fitGrid, longestSharedLine, longestSharedWord, PICTURE_NAME, promptSize, sharedWordSize, tileText } from './fit'
import { Addresses, StoryPicture, SvgPicture } from './pictures'
import { useTalk } from './talk'
import { arrangedRight, feedback, isWordRun, outcome, placeFeedback, placeOutcome, placeRight, runSaid, solution, type Placement, type Turn } from './turns'
import { dropQueued, LANG, useVoice, useQueued, useSaidOnce } from './voice'

/** The longest the board waits for the prompt to be said before it takes taps anyway (ms): a stuck voice must never
 * leave a learner with a board that cannot be pressed, and a long sentence must not be a wait for nothing (4 seconds,
 * down from 20: the owner's plan of 2026-12-31, learning-research `design/flashtap-way-forward.md`, "When the board
 * opens": a child who taps through a long wait learns to tap until something happens). */
export const PROMPT_AT_MOST = 4_000
/** The longest the reading out of a round's tiles waits for the sentence before it to end (ms). */
export const SAID_AT_MOST = 20_000

/** The round's sign and short cue, and how much of its sentence this learner still needs (`cues.py`, learning-research
 * `design/flashtap-way-forward.md`, "Three layers of instruction"): Play gives the decision's. None (a round played by
 * hand, or from a journey): the whole sentence is said and then the board opens. */
export type Cue = { sign: CueSignName; label: string; say: string; known: boolean; explain: boolean }
export const ForCue = createContext<Cue | null>(null)

/** The sign beside a round's question, the same for the same aim in every round; nothing where the round has none. */
export function CueMark() {
  const cue = useContext(ForCue)
  return cue && <CueSign sign={cue.sign} label={cue.label} />
}

/** After a wrong tap, taps on the tiles are ignored for this long (ms), so a burst of taps cannot run through the tiles
 * (the same plan, "A settle after a miss"). A tap in the settle is counted as a press on a shut board. */
export const SETTLE_MS = 700
/** The settle in use (Settings, `settle_ms`); the plan's 700 ms where nothing sets it, as in the Flashtap player. */
export const Settle = createContext(SETTLE_MS)

/** Seconds Next counts down before the next round comes by itself (Settings, `next_after`); 0 waits for a tap. */
export const NextAfter = createContext(0)
/** Seconds a quick look counts down before each look (3); a story sets 0 so its screenshot holds still. */
export const LookCount = createContext(3)

/** Marks for a tile that is neither right nor wrong (a game or more rounds, src/games.tsx): whichever is tapped is picked. */
export const pickMarks = { wrong: 'Not this one', right: 'Picked', answer: 'Picked' }

/** Set by every try at a round, the ones that do not end it too: `Played` says no more of its question after one. */
const Tried = createContext({ current: false })

/**
 * Keeps one round's attempt: when it was shown, the first answer and when, and the tries. `ended`
 * reports it once; leaving the round half done (Next is not offered then, but a change of kind or
 * of page is) reports it as left, as long as there was a first answer. The report function is read
 * through a ref, so a new one on each render does not count as leaving.
 */
function useAttempt(report: OnAnswered | undefined, tracked = false) {
  const latest = useRef(report)
  useEffect(() => { latest.current = report })
  // One mutable record per round, made once when the round appears (a lazy state initialiser, not a ref read in render).
  // `taps` is how it was tapped (src/flashtap/learners/taps.py), kept only by a board that says so (`tracked`): taps on
  // the shut board, when it opened, each tap on a tile, and what pressed last. A summary, never where the pointer went.
  const [log] = useState(() => ({ presented: new Date().toISOString(), began: Date.now(), first: null as { answer: FirstAnswer; at: string; right: boolean } | null, tries: 0, sent: false, taps: { shut: 0, opened: null, taps: [], pointer: null } as Required<Taps> }))
  // Held inside the server's bounds at both ends: a device clock stepped back mid-round must not give a time before 0,
  // which would refuse the whole answer for the sake of its summary.
  const since = useCallback(() => Math.max(0, Math.min(Date.now() - log.began, LONGEST_MS)), [log])
  const ended = useCallback((outcome: Answered['outcome']) => {
    const x = log
    if (x.sent || !x.first) return
    x.sent = true
    latest.current?.({ first_answer: x.first.answer, tries: x.tries, outcome, presented_at: x.presented, answered_at: x.first.at, ...(tracked && { taps: x.taps }) }, x.first.right)
  }, [log, tracked])
  useEffect(() => () => ended('left'), [ended])
  const tried = useContext(Tried)
  const answered = (answer: FirstAnswer, right: boolean) => {
    tried.current = true
    const x = log
    x.tries += 1
    x.first ??= { answer, at: new Date().toISOString(), right }
    if ('option' in answer && x.taps.taps.length < MOST_TAPS) x.taps.taps.push({ at: since(), tile: cut(answer.option) })
  }
  /** The board began to take taps: the first time counts, since a round opens once. */
  const opened = useCallback(() => { log.taps.opened ??= since() }, [log, since])
  /** A press anywhere on the board, seen on its way down (a tile keeps its own press from bubbling): what made it.
   * Nothing after the report has gone can change what was reported. */
  const pressed = (kind: string) => {
    if (!log.sent && (kind === 'mouse' || kind === 'touch' || kind === 'pen')) log.taps.pointer = kind
  }
  /** One more press the board could not count: on it while shut, or on a tile before a quick look had shown. */
  const shut = () => { log.taps.shut = Math.min(log.taps.shut + 1, MOST_SHUT) }
  return { answered, ended, opened, pressed, shut }
}

/** The server's bounds on a tap summary (src/flashtap/learners/taps.py): one past them would refuse the whole answer. */
const LONGEST_MS = 3_600_000
const MOST_TAPS = 50
const MOST_SHUT = 1000
const LONGEST_TILE = 256
/** An id cut to the server's length by whole characters, as the server counts them: a cut by code unit could leave
 * half of one, which the server refuses. */
export const cut = (id: string) => Array.from(id).slice(0, LONGEST_TILE).join('')

/** Say it again, from the clips where they cover it: named by the words it says (a sound by its description). */
export function Say({ text, verb }: { text: string; verb: string }) {
  const voice = useVoice()
  return <SayAgain text={voice.words(text)} parts={voice.parts(text)} lang={LANG} verb={verb} />
}

/** A round, answered by a tap or by an arrangement as its mechanic says. */
type BoardProps = { round: Round; onNext: () => void; onAnswered?: OnAnswered }

/** A round's board, after the worked example where this learner has yet to watch one (`WatchFirst`). */
export function Board(props: BoardProps) {
  const who = useContext(Demonstrate)
  const [watched, setWatched] = useState(false)
  if (!watched && toWatch(who, props.round.mode, props.round.mechanic)) return <FitScreen key="watch"><WatchFirst who={who} mode={props.round.mode} mechanic={props.round.mechanic} onDone={() => setWatched(true)} /></FitScreen>
  return <FitScreen><Played {...props} /></FitScreen>
}

function Played({ round, onNext, onAnswered }: BoardProps) {
  const voice = useVoice()
  // The talk is read through a ref: its pools arriving mid-round must not say the prompt again (they wait for the next).
  const latestTalk = useTalk()
  const talk = useRef(latestTalk)
  useEffect(() => { talk.current = latestTalk })
  // Said once per round, when the clips list is known; `voice` changes only then, so a later re-render never repeats it.
  // The talk's opening (a hello, a new kind) is asked for then too, so it moves on only when it is said.
  // `open` is when a tap may count and `said` when the speaking is over: one moment for a round whose sentence has to
  // be heard, two for one with a short cue (`ForCue`), whose board opens under the rest of the speech. What the board
  // reads out by itself (`useReading`) waits for `said`, so it never talks over the question.
  const [open, setOpen] = useState<Round | null>(null)
  const [said, setSaid] = useState<Round | null>(null)
  const forCue = useContext(ForCue)
  const cue = useRef(forCue) // read through a ref, as the talk is: a decision read again must not say the prompt again
  useEffect(() => { cue.current = forCue })
  const hushed = useRef(false) // the learner has answered: no more of the sentence is said
  useEffect(() => {
    if (!voice.ready) return
    hushed.current = false
    let timer: ReturnType<typeof setTimeout> | undefined
    let left = false // this round or this voice has gone: a sentence of it that ends later starts no other
    const opening = talk.current.opening(round.mode)
    const hello = (line: string) => (opening ? `${opening} ${line}` : line)
    const short = cue.current?.say
    const unlock = () => setOpen(round)
    const over = () => { setOpen(round); setSaid(round) }
    // The board takes no tap until the question has been said (the owner, 2026-12-03), so the unlock must come however
    // the saying ends: at once where nothing can be said (no speech, no clip and no browser voice: `say` is false and
    // never calls back), and after `PROMPT_AT_MOST` where a voice starts but never finishes (a browser with no voices).
    if (!short) {
      if (!voice.say(hello(round.say), over)) over()
      return
    }
    // The short cue, then the whole sentence over the open board while the learner still needs it, a sentence at a
    // time: an answer drops what is left and lets the one being said end, so nothing stops in the middle of a word.
    const lines = [hello(short), ...(cue.current?.explain ? round.say.split(/(?<=[.?!])\s+/) : [])]
    const next = (i: number) => {
      if (left) return
      if (i === 1) unlock()
      const line = lines[i]
      if (line === undefined || hushed.current) return over()
      // A wrong tap's own words cut this one off and end it before the tap is known here: the next waits a turn.
      if (!voice.say(line, () => { timer = setTimeout(() => next(i + 1)) })) over()
    }
    if (cue.current?.known) unlock()
    next(0)
    return () => { left = true; clearTimeout(timer) }
  }, [round, round.say, round.mode, voice])
  // The escape runs from the round's start, not from the voice being ready: a clips request that hangs must not leave
  // the board locked for good (Greptile on #103). The reading out waits longer, or it would cut a long sentence off.
  useEffect(() => {
    const timers = [setTimeout(() => setOpen(round), PROMPT_AT_MOST), setTimeout(() => setSaid(round), SAID_AT_MOST)]
    return () => timers.forEach(clearTimeout)
  }, [round])
  // A result still queued behind other speech is not said once the learner has left (Greptile on #103).
  useEffect(() => dropQueued, [])
  const prompted = open === round
  const quiet = said === round
  return <Tried.Provider value={hushed}><Mechanic round={round} prompted={prompted} quiet={quiet} onNext={onNext} onAnswered={onAnswered} /></Tried.Provider>
}

/** The board a round's mechanic is played on. */
function Mechanic({ round, prompted, quiet, onNext, onAnswered }: BoardProps & { prompted: boolean; quiet: boolean }) {
  if (round.mechanic === 'stamp_grid') return <StampTheGrid round={round} prompted={prompted} onNext={onNext} onAnswered={onAnswered} />
  if (round.mechanic === 'step_pattern') return <StepTheRhythm round={round} prompted={prompted} onNext={onNext} onAnswered={onAnswered} />
  if (round.mechanic === 'mix_paints') return <MixThePaints round={round} prompted={prompted} onNext={onNext} onAnswered={onAnswered} />
  if (round.mechanic === 'build_chart') return <BuildTheChart round={round} prompted={prompted} onNext={onNext} onAnswered={onAnswered} />
  if (round.mechanic === 'set_clock') return <SetTheClock round={round} prompted={prompted} onNext={onNext} onAnswered={onAnswered} />
  return PLACE_MECHANICS.includes(round.mechanic) ? <Arrange round={round} prompted={prompted} quiet={quiet} onNext={onNext} onAnswered={onAnswered} /> : <Choose round={round} prompted={prompted} quiet={quiet} onNext={onNext} onAnswered={onAnswered} />
}

/**
 * Reading a round to a learner who may not read yet (0.32.0, the owner, 2026-11-29). After the prompt has been said:
 * - a run with a gap (Missing number's "4 5 ? 7 8", Missing day's names) is read a part at a time, each lit, "missing"
 *   for the gap ("read out as part of question, highlighted in turn"), and the gap then stays lit and pulsing;
 * - a round whose tiles are words or need their names (`read_aloud`: the days and months, the first-sound pictures at
 *   their first steps) reads its tiles in turn, each lit ("speaking them means reading not needed"), and a tile says
 *   its word when a mouse comes over it (`say_on_hover`: every kind, unless the name is the answer; the server decides).
 * One strata-react `useReadAloud` runs through the run and then the tiles. Hover starts only once the prompt is said,
 * so a mouse resting over the board as a round opens does not cut the prompt off. The learner's first tap, move or
 * hover ends the reading for good, and once the round is `over` a mouse passing the tiles says nothing, so what the
 * answer is said as is not talked over (the owner, 2026-12-03). A touch has no hover: a tap already says what was tapped.
 */
function useReading(round: Round, tiles: readonly { id: string; word: string }[], prompted: boolean, over = false, touched = false) {
  const voice = useVoice()
  const on = round.read_aloud
  const runKeys = round.run.map((_, i) => `${RUN_KEY}${i}`)
  const said = (key: string) =>
    key.startsWith(RUN_KEY)
      ? runSaid(round.run.slice(Number(key.slice(RUN_KEY.length))).slice(0, 1))
      : tiles.filter(t => t.id === key).map(t => t.word).join('') // the keys are the tiles'
  const read = useReadAloud({
    keys: [...runKeys, ...(on ? tiles.map(t => t.id) : [])],
    say: (key, done) => voice.say(said(key), done),
  })
  const { start, stop } = read
  // A learner who answered under the sentence has moved on: their move ends a reading that has not begun, too.
  const due = prompted && !touched
  useEffect(() => { if (due) start() }, [due, start])
  const inRun = read.reading?.startsWith(RUN_KEY) ?? false
  const hover = round.say_on_hover && prompted && !over ? (word: string) => { stop(); voice.say(word) } : undefined
  return {
    reading: inRun ? null : read.reading,
    stop,
    hover,
    run: {
      reading: inRun ? read.reading : null,
      // the gap stays lit once the run has been said, or the reading was stopped before it was
      target: prompted && !inRun ? runKeys.filter((_, i) => round.run[i] === '?')[0] : undefined,
      again: () => { stop(); voice.say(runSaid(round.run)) },
    },
  }
}
type RunReading = ReturnType<typeof useReading>['run']
const RUN_KEY = 'run:'

/** The heading with the letters its question is about marked: `u[s]ual` marks the s where "usual" is printed. */
function marked(title: string, highlight: string | null | undefined) {
  const word = highlight?.replace(/[[\]]/g, '')
  const at = word ? title.indexOf(word) : -1
  if (!highlight || !word || at < 0) return title
  const open = highlight.indexOf('[')
  const from = at + Math.max(open, 0)
  const to = open < 0 ? at + word.length : at + highlight.indexOf(']') - 1
  return <>{title.slice(0, from)}<mark className="rounded-sm bg-primary/20 text-inherit underline decoration-4 underline-offset-4">{title.slice(from, to)}</mark>{title.slice(to)}</>
}

/** The longest Next waits for a board that is still showing its answer. */
const WALK_AT_MOST = 90_000

/** A Next: while `over` is set it counts `seconds` down (a round's usual count, unless told) and goes by itself. */
export function useNextButton(over: string | null, onNext: () => void, seconds?: number) {
  // The count's end waits, on 1, for what is being said (the cheer, a letter's name and sound, the miss reveal) to
  // end: the next round's prompt would cut it off (the owner, 2026-11-29: "the delay should be greatest of countdown
  // and time to say post question speech"). A tap on Next still moves on at once.
  // So does a line still waiting its turn, and a board still walking through its answer a step at a time, with gaps
  // between the words (the owner, 2027-01-01: "the next button countdown cut off the round finishing speech /
  // animation"). A walk ends by itself however long it is (the days, the months), so it is waited for longer than a voice
  // that may never say it has ended.
  const speaking = useSpeaking()
  const queued = useQueued()
  const showing = useShowing()
  const after = useContext(NextAfter)
  const left = useCountdown(over !== null, seconds ?? after, onNext, undefined, { hold: speaking || queued || showing, holdAtMost: showing ? WALK_AT_MOST : undefined })
  // The count is drawn, not spoken or named: the button stays "Next" to a screen reader and to a test. Keyed by the
  // outcome, so it mounts, and takes focus, only once the round is over.
  return <Button key={over ?? 'playing'} variant="default" onClick={onNext} autoFocus={over !== null}>Next{left !== null && <span aria-hidden className="tabular-nums" data-countdown>{` ${left}`}</span>}</Button>
}

/** The heading every round shares: the prompt, Say it again, and once it is over what happened and Next, which counts
 * down to the next round by itself. */
function RoundHeader({ round, over, onNext, title = round.prompt }: { round: Round; over: 'right' | 'missed' | null; onNext: () => void; title?: string }) {
  const next = useNextButton(over, onNext)
  return (
    <div className="grid gap-4" data-prompt={promptSize(title)}>
      <PageHeader
        title={marked(title, round.mark)}
        actions={<><CueMark /><Say text={round.say} verb="Say again" /></>}
        // The finding's room is held from the first tap (hidden, inert), so the board does not drop when "That’s right."
        // and Next appear (the owner, 2026-11-28: "the board should stay constant, just pieces move").
        finding={{ text: over === 'missed' ? 'The answer is shown below.' : 'That’s right.', hidden: over === null, action: next }}
      />
      <p id="prompt" className="sr-only">{round.prompt}</p>
    </div>
  )
}

const marks = { wrong: 'Not this one', right: 'Right', answer: 'This one' }

function Choose({ round, prompted = false, quiet = prompted, onNext, onAnswered }: { round: Round; prompted?: boolean; quiet?: boolean; onNext: () => void; onAnswered?: OnAnswered }) {
  const [turn, setTurn] = useState<Turn>({ tapped: [] })
  const [again, setAgain] = useState(0) // a quick look's pictures come back after each wrong tap while it is still playing
  // A quick look takes no answer until its pictures have shown once: a tap during the first 3-2-1 would be a guess at
  // pictures not yet seen, counted as a first answer (Codex on #64).
  const [seen, setSeen] = useState(round.exposure_ms === null)
  const attempt = useAttempt(onAnswered, true)
  const state = outcome(round, turn)
  const done = state !== 'playing'
  // A question set out in steps (`round.lead`, 0.44.0; the owner, 2026-11-30: "explain the premise in a couple of
  // steps, then reveal choices"): its steps are the heading and the choices wait, kept in their place but hidden and
  // out of reach, until the question has been said, so the learner hears what it is about before there is anything
  // to tap.
  const staged = round.lead.length > 0 && !prompted && !done
  // Every round's board waits, in its place and inert, until the prompt has been said (the owner, 2026-12-03): a tap or
  // a mouse passing over it before then would cut the prompt off, or answer a question not yet heard.
  const waiting = !prompted && !done
  const { opened } = attempt
  // Open is when a tap can count: the prompt said and, on a quick look, the pictures shown once.
  useEffect(() => { if (prompted && seen) opened() }, [prompted, seen, opened])
  // The ready light (learning-research design/flashtap-way-forward.md, "Open the board as soon as the aim is clear"):
  // red while a tap cannot count, green once it can, so waiting has something to look at and a press on the shut
  // board is answered by the light, not by nothing. `shut` is the count the light pulses on; the log keeps its own.
  const [shut, setShut] = useState(0)
  const pressShut = () => { attempt.shut(); setShut(n => n + 1) }
  // The settle after a miss shuts the board too, so the light says so for as long as it lasts: a press in it is
  // answered by a red pulse, not by a green light that took nothing (CodeRabbit on #430).
  const [settling, setSettling] = useState(false)
  const settleTimer = useRef<ReturnType<typeof setTimeout>>(undefined)
  useEffect(() => () => clearTimeout(settleTimer.current), [])

  // ChoiceGrid draws the state and refuses a second tap on a closed tile; the answer key stays here.
  const tileState = (o: Option): ChoiceState =>
    turn.tapped.includes(o.id) ? (o.correct ? 'right' : 'wrong') : o.correct && done ? 'answer' : 'open'

  const voice = useVoice()
  const talk = useTalk()
  const reading = useReading(round, round.options, quiet, done, turn.tapped.length > 0)
  const missedAt = useRef(-Infinity) // when the last wrong tap landed, for the settle after a miss
  const settle = useContext(Settle)
  const tap = (id: string) => { // only an open tile reaches here: ChoiceGrid closes tapped tiles and, once answered, every tile
    if (!seen) return pressShut() // a guess at pictures not yet seen: counted as a press on a shut board
    if (performance.now() - missedAt.current < settle) return pressShut() // a burst after a miss: not an answer
    if (!round.options.some(o => o.id === id && o.correct)) {
      missedAt.current = performance.now()
      if (settle > 0) {
        setSettling(true)
        clearTimeout(settleTimer.current)
        settleTimer.current = setTimeout(() => setSettling(false), settle)
      }
    }
    reading.stop()
    const next = { tapped: [...turn.tapped, id] }
    setTurn(next)
    const after = outcome(round, next)
    // A move that ends the round is said once whatever is being said (a word a mouse started on the tile) has ended;
    // one that does not cuts it off, as the learner has moved on (the owner, 2026-12-03).
    if (after === 'playing') voice.say(feedback(round, next, talk))
    else voice.sayAfter(feedback(round, next, talk))
    attempt.answered({ option: id }, round.options.some(o => o.id === id && o.correct))
    if (after !== 'playing') attempt.ended(after)
    else if (round.exposure_ms !== null) setAgain(n => n + 1)
  }

  const groupSize = round.options.every(x => x.group != null) ? groupBox(round.options.map(x => x.group!)) : null
  // a tile with a drawing of its own shows that: its picture string ("cone") only names it
  const drawn = round.options.some(x => x.drawing != null || x.fraction != null || x.clock != null || x.plates != null)
  const sharedWord = drawn ? 0 : longestSharedWord(round.options.map(x => x.picture))
  const sharedLine = drawn ? 0 : longestSharedLine(round.options.map(x => x.picture))
  // A round of pictures sizes its tiles and the picture to match as one, to what the screen has (theme.css `fit-board`).
  const fit = !drawn && round.options.every(x => x.group == null && tileText(x.picture) === 'picture')
  const n = round.options.length
  /** A tile come to with the keyboard says its name, as one a mouse comes over does; choosing it is still a press. */
  const sayFocused = (e: FocusEvent<HTMLElement>) => {
    const at = [...e.currentTarget.querySelectorAll('[data-choice]')].indexOf(e.target)
    if (at >= 0 && hovers() && !round.map?.regions.length && e.target.matches(':focus-visible')) reading.hover?.(round.options[at]!.word)
  }

  return (
    <section
      aria-labelledby="prompt"
      className={cn('grid gap-6', fit && 'fit-board', fit && round.show !== '' && 'fit-lead')}
      style={fit ? (fitGrid(n) as CSSProperties) : undefined}
      // A press on the shut board lands here, on the nearest thing that is not inert: counted, and nothing else.
      onPointerDownCapture={e => attempt.pressed(e.pointerType)}
      onPointerDown={() => { if (waiting) pressShut() }}
    >
      <RoundHeader round={round} over={done ? state : null} onNext={onNext} title={staged ? round.lead.join(' ') : round.prompt} />
      {(round.show || round.display || round.clock || round.fraction || round.drawing) && <Show round={done ? filled(round) : round} again={again} peeks={done ? 0 : round.peeks} onLook={() => setSeen(true)} run={done ? undefined : reading.run} onHear={reading.hover} />}
      {/* Its room is kept once the round is over, so the board does not move when the light goes. */}
      <ReadyLight open={!waiting && seen && !settling} words={{ shut: 'Wait', open: 'Go' }} presses={shut} className={cn('justify-self-center', done && 'invisible')} />
      <div className={cn(staged && 'invisible')} inert={waiting} data-staged={staged || undefined} data-waiting={waiting || undefined} onFocus={sayFocused}>
      {round.grid && <GridView grid={round.grid} />}
      {round.ladder ? (
        <PitchLadder
          label={round.ladder.title}
          tones={round.ladder.tones}
          byEar // every ladder is a listening round: a rung's height would give the answer away
          onPick={id => { if (!turn.tapped.includes(id)) tap(id) }} // a wrong sound stays pickable in the ladder: a second pick of it is not a move
          state={id => { const o = round.options.find(x => x.id === id) as Option; return turn.tapped.includes(id) ? (o.correct ? 'right' : 'wrong') : o.correct && done ? 'right' : 'open' }}
          marks={{ picked: 'Picked', right: 'Right', wrong: 'Not yet' }}
          hearLabel="Hear"
          locked={done}
          className="w-full max-w-lg justify-self-center"
        />
      ) : round.experiment ? (
        <ExperimentView round={round} picked={turn.tapped.at(-1) ?? null} onRun={tap} />
      ) : round.map?.regions.length ? (
        <MapView map={round.map} label={round.prompt} state={id => tileState(round.options.find(o => o.id === id) as Option)} marks={marks} onChoose={tap} />
      ) : (
      <>
      {round.map && <PlanView map={round.map} />}
      <ChoiceGrid
        label="Choices"
        items={round.options}
        itemKey={o => o.id}
        itemLabel={o => o.word}
        renderPicture={o => (groupSize !== null ? <GroupView group={o.group!} box={groupSize} /> : sharedWord ? <span style={{ fontSize: sharedWordSize(sharedWord) }}>{o.picture}</span> : sharedLine ? <FitLine text={o.picture} chars={sharedLine} /> : tilePicture(o, done, round.options))}
        state={tileState}
        marks={marks}
        onChoose={o => tap(o.id)}
        stretch
        fitText={round.options.some(o => tileText(o.picture) === 'wrapped')}
        beckon={seen && !waiting}
        renderCaption={round.options.some(o => o.caption) ? o => o.caption : undefined}
        onHover={reading.hover && (o => reading.hover?.(o.word))}
        // A touch screen has no hover: each tile has a speaker of its own on a step that lets tiles be heard. A mouse
        // hears a tile by coming over it and a keyboard by coming to it (`sayFocused`), so there the picture has the
        // speaker's room (the owner, 2027-01-01).
        onHear={hovers() ? undefined : reading.hover && (o => reading.hover?.(o.word))}
        reading={reading.reading}
      />
      </>
      )}
      </div>
    </section>
  )
}

/**
 * A map to tap (0.98.0, Find the country and Find the continent): the round's regions drawn as one picture, each a real
 * button named for a screen reader (the name is never drawn: it would give the answer away), by strata-react's
 * `Hotspots`. Tapping a region is choosing the option with its id, so the turn logic, tries, feedback and attempt
 * report are the tiles'. The picture is drawn from the same polygons the buttons are clipped to, so the two cannot
 * come apart, in the surface colour with a border between regions so a region is a shape, not just a colour.
 */
function MapPlaces({ map }: { map: NonNullable<Round['map']> }) {
  return (
    <>
      {map.places?.map(p => (
        <span key={p.label} {...(map.squares && { role: 'img', 'aria-label': `${p.label}, ${squareOf(p, map.squares)}` })} className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2" style={{ left: `${p.x * 100}%`, top: `${p.y * 100}%` }}>
          <Picture name={p.picture} label={p.label} className="size-12" />
        </span>
      ))}
      {map.squares && <MapRuling squares={map.squares} />}
      {map.compass && (
        <span role="img" aria-label="Compass: north is up, east is right" className="pointer-events-none absolute top-1 right-1 grid grid-cols-3 text-center type-label text-muted-foreground">
          <span className="col-start-2">N</span>
          <span className="col-start-1">W</span>
          <span aria-hidden>+</span>
          <span>E</span>
          <span className="col-start-2">S</span>
        </span>
      )}
    </>
  )
}

/** Where a thing on a plan is, as it is counted off the plan: its square's name is the answer, so that is not said. */
function squareOf({ x, y }: { x: number; y: number }, { columns, rows }: { columns: number; rows: number }) {
  return `${Math.round(x * (columns + 0.6))} across, ${Math.round(rows + 0.6 - y * (rows + 0.6))} up`
}

/** A plan's squares: ruled lines, a letter under each column and a number beside each row, in the margins the server left (`maps_cycles.py` `SQUARES_LEFT`, `SQUARES_EDGE`). */
function MapRuling({ squares: { columns, rows } }: { squares: NonNullable<NonNullable<Round['map']>['squares']> }) {
  const across = 100 / (columns + 0.6)
  const up = 100 / (rows + 0.6)
  return (
    <>
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden className="pointer-events-none absolute inset-0 h-full w-full">
        {Array.from({ length: columns * rows }, (_, i) => (
          <rect key={i} x={across * (0.5 + (i % columns))} y={up * (0.1 + Math.floor(i / columns))} width={across} height={up} className="fill-none stroke-foreground" strokeWidth={2} vectorEffect="non-scaling-stroke" />
        ))}
      </svg>
      {Array.from({ length: columns }, (_, i) => (
        <span key={`c${i}`} className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 type-title" style={{ left: `${across * (i + 1)}%`, top: `${up * (rows + 0.35)}%` }}>{'ABCDEF'[i]}</span>
      ))}
      {Array.from({ length: rows }, (_, i) => (
        <span key={`r${i}`} className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 type-title" style={{ left: `${across / 4}%`, top: `${up * (rows - 0.4 - i)}%` }}>{i + 1}</span>
      ))}
    </>
  )
}

/** A plan that is read and not tapped: its places, with the answer picked from the tiles below. */
function PlanView({ map }: { map: NonNullable<Round['map']> }) {
  return (
    <div role="group" aria-label={map.title} className="relative mx-auto mb-4 aspect-square w-full max-w-xs rounded-surface border border-border bg-muted">
      <MapPlaces map={map} />
    </div>
  )
}

/** A globe facing a dot, only to look at: strata-etch's picture, or strata-react's own globe where there is no Etch or it does not answer. */
function GlobeView({ label, lat, lon, className }: { label: string; lat: number; lon: number; className?: string }) {
  const drawn = useContext(Addresses).picture(`map:world by=continents view=globe centre=${lat},${lon} dot=true`)
  const [failed, setFailed] = useState<string | null>(null)
  return (
    <div role="img" aria-label={label} className={className}>
      {drawn && drawn !== failed ? (
        <img src={drawn} alt="" className="aspect-square w-full" onError={() => setFailed(drawn)} />
      ) : (
        // It already faces the dot, so its turning buttons are left out.
        <div inert className="[&_div:has(>button)]:hidden [&_[data-land]]:fill-success/50">
          <Globe label={label} start={{ lat, lon }} markers={[{ id: 'dot', label: '', at: [lat, lon] }]} />
        </div>
      )}
    </div>
  )
}

function MapView({ map, label, state, marks, onChoose }: { map: NonNullable<Round['map']>; label: string; state: (id: string) => ChoiceState; marks: Record<string, string>; onChoose: (id: string) => void }) {
  const picture = useContext(Addresses).picture
  const drawn = map.image ? picture(map.image) : null // strata-etch's own picture; else its regions are drawn
  return (
    <div className="mx-auto w-full" style={{ maxWidth: `min(100%, ${map.aspect * 28}rem)` }}>
      <Hotspots
        label={label}
        aspect={map.aspect}
        regions={map.regions.map(g => ({ id: g.id, label: g.label, shape: { kind: 'polygon', points: g.points } }))}
        state={state}
        marks={marks}
        onChoose={onChoose}
      >
        {drawn ? (
          <img src={drawn} alt={map.title} className="h-full w-full" />
        ) : (
          <svg viewBox="0 0 1 1" preserveAspectRatio="none" role="img" aria-label={map.title}>
            {map.regions.map(g => (
              <polygon key={g.id} points={g.points.map(([x, y]) => `${x},${y}`).join(' ')} className="fill-muted stroke-border" strokeWidth={2} vectorEffect="non-scaling-stroke" />
            ))}
          </svg>
        )}
        <MapPlaces map={map} />
      </Hotspots>
    </div>
  )
}

/**
 * A tile's picture: its clock where it has one (Find the clock, 0.33.0), drawn by strata-react's Clock to fill the
 * tile in the round's face, hidden from a screen reader as the tile is already named with the time; else the picture
 * itself. Once the round is over an analogue tile shows its digits under it (0.34.0, the owner: "showing digital times
 * beside the clocks"), so every clock answered is also seen written; not before, where the digits would read the
 * clock for the learner.
 */
function tilePicture(o: Option, over: boolean, among: readonly Option[]) {
  if (o.fraction) return <span aria-hidden className="block w-full"><FractionView fraction={o.fraction} /></span>
  if (o.drawing) return <span aria-hidden className="block w-full"><DrawingView drawing={o.drawing} among={among.flatMap(other => other.drawing ?? [])} /></span>
  if (o.plates) return <ShareView plates={o.plates} />
  if (!o.clock) return pictureNode(o.picture)
  return <span aria-hidden className="block w-full"><ClockView clock={o.clock} digits={over || o.clock.digits} /></span>
}

/**
 * A picture name (`noto:cat`, from the server's picture catalogue) drawn by strata-react's Picture; any other text (an
 * emoji not yet switched, a numeral, a word) is drawn as it is. The tile is already named by its word, so the drawing
 * is hidden from a screen reader.
 */
// `tile-picture` fills the room its tile has (src/styles/theme.css).
export const PICTURE = 'tile-picture mx-auto h-full w-full object-contain'

/** One line of text at the size a line of `chars` letters fits its tile. A block: inline, it sat on the line of the tile's
 * own far larger type, low in the tile. */
function FitLine({ text, chars }: { text: string; chars: number }) {
  return <span className="fit-line block text-center" style={{ '--chars': chars } as CSSProperties}>{text}</span>
}

/**
 * What a tile's picture string is drawn as (`tileText`): a catalogue picture, a number sentence on one line (0.58.0, the owner:
 * "specify one line and auto size to fit"), a story's answer (text, sized by ChoiceGrid's `fitText`), or the text as it is. A number sentence's size is
 * CSS that reads the tile (ChoiceGrid's tile is a size container) and `--chars`: no measuring in script, so it renders the same twice.
 */
export function pictureNode(picture: string, className = PICTURE) {
  const kind = tileText(picture)
  if (kind === 'sentence') return <FitLine text={picture} chars={picture.length} />
  // A story's answer (`wrapped`) is words, not a numeral: it is drawn as text and ChoiceGrid's `fitText` sizes it (below).
  if (kind === 'plain' || kind === 'wrapped') return picture
  return <Picture name={picture} label="" className={className} />
}

/**
 * A Share fairly tile (0.35.0): each plate's share on a round plate of its own, the plates filling the tile, so a
 * learner compares the plates at a glance. Drawn as one wrapping row of pictures with bars between, the shares ran into
 * each other; drawn as thin upright boxes (0.35.0 to 0.43.0), the boxes were small in the tile, did not look like
 * plates and the sharing was not clear (the owner, 2026-11-30: "ideally plates be circular or square not thin
 * rectangle"). So the plates are circles, two across, a third centred below and four as two rows of two, and a plate's things sit in
 * a small grid in the middle of it, as they would be set out on a plate.
 */
// A plate's things sized by the plate, not by type or a transform: each thing is a cell of a grid (`minmax(0, 1fr)`
// columns, so a picture's own 128px size cannot widen them) and its picture fills the cell's width, so it can never be
// larger than its share of the plate (a scale() left pictures at full icon size and a type step does not size an <img>;
// the owner, 2026-12-06: pictures overflowed the plates). The grid is as wide as a square that fits inside the circle
// for its rows. The columns are by count too: one thing alone, two to four in pairs, five or more in threes.
const GROW: Record<number, string> = {
  0: 'grid-cols-1 w-1/2',
  1: 'grid-cols-1 w-3/5',
  2: 'grid-cols-2 w-5/6',
  3: 'grid-cols-2 w-2/3',
  4: 'grid-cols-2 w-2/3',
  5: 'grid-cols-3 w-3/4',
}
const PLATE_PICTURE = 'block h-auto w-full object-contain'

function ShareView({ plates }: { plates: string[][] }) {
  return (
    // Sized by the tile (a container) in steps, as the tile's picture slot is only as wide as what is in it.
    <span aria-hidden className="grid w-36 grid-cols-2 justify-items-center gap-1 @3xs:w-56 @3xs:gap-2 @xs:w-72">
      {plates.map((things, i) => (
        <span key={i} className={cn('grid aspect-square w-full place-content-center rounded-pill border-2 border-border bg-muted p-1', plates.length === 3 && i === 2 && 'col-span-2 w-1/2')}>
          <span className={cn('grid place-items-center gap-0.5', GROW[Math.min(things.length, 5)])}>
            {things.map((thing, j) => <span key={j} className="w-full">{pictureNode(thing, PLATE_PICTURE)}</span>)}
          </span>
        </span>
      ))}
    </span>
  )
}

/** How many, even none: one plate of things, or an empty plate. */
function PlateView({ items }: { items: string[] }) {
  return (
    <div aria-hidden className="flex aspect-square w-56 max-w-full items-center justify-center justify-self-center rounded-pill border-2 border-border bg-muted p-1">
      <div className={cn('grid place-items-center gap-0.5', GROW[items.length])}>
        {items.map((thing, i) => <span key={i} className="w-full">{pictureNode(thing, PLATE_PICTURE)}</span>)}
      </div>
    </div>
  )
}

/** Where each thing sits in a group laid out `cols` cells wide: packed side by side, or spread with a cell between. */
function groupCells(n: number, spread: boolean, cols: number): { x: number; y: number }[] {
  const pitch = spread ? 2 : 1
  const across = Math.max(1, Math.floor((cols - 1) / pitch) + 1)
  return Array.from({ length: n }, (_, i) => ({ x: (i % across) * pitch, y: Math.floor(i / across) * pitch }))
}

/**
 * The square every group of a round is drawn in, in cells of one thing (the owner, 2026-11-30: "it should work out the
 * biggest each item can be and still fit all in the biggest group then size others to match"). Every width is tried and
 * the one whose tallest group makes the smallest square wins; every tile draws in that square, so a thing is the same
 * size in each and the groups are compared by how many, never by how big. A spread group takes its extra room within
 * the same square, so the trap (fewer things taking more room) still shows.
 */
function groupBox(groups: TileGroup[]): number {
  const most = Math.max(1, ...groups.map(g => (g.spread ? 2 * g.items.length - 1 : g.items.length)))
  let best = most
  for (let cols = 1; cols <= most; cols++) {
    const extent = (g: TileGroup) => {
      const cells = groupCells(g.items.length, Boolean(g.spread), cols)
      return Math.max(0, ...cells.map(c => Math.max(c.x, c.y))) + 1
    }
    best = Math.min(best, Math.max(cols, ...groups.map(extent)))
  }
  return best
}

/**
 * A More or fewer tile (0.36.0; sized to its round, 0.44.0): its group drawn in the round's square (`groupBox`), each
 * thing one cell, packed tight or spread a cell apart and centred, filling the tile. At one fixed type size the things
 * were small in every tile, as a tile had to hold the biggest group at that size; now the biggest group fills its tile
 * and the others keep the same size.
 */
function GroupView({ group, box }: { group: TileGroup; box: number }) {
  const cells = groupCells(group.items.length, Boolean(group.spread), box)
  const width = Math.max(...cells.map(c => c.x)) + 1
  const height = Math.max(...cells.map(c => c.y)) + 1
  // centred in the square: the group's own extent, offset by half the room left over
  const dx = (box - width) / 2
  const dy = (box - height) / 2
  return (
    <svg aria-hidden viewBox={`0 0 ${box} ${box}`} className="aspect-square w-36 @3xs:w-56 @xs:w-72">
      {group.items.map((thing, i) => {
        // each thing is a picture name (0.56.0): its icon file, the same one `Picture` draws
        return <SvgPicture key={i} name={thing} x={cells[i]!.x + dx + 0.05} y={cells[i]!.y + dy + 0.05} />
      })}
    </svg>
  )
}

/**
 * Things on one line while they fit, and otherwise in even lines: four groups are two and two, never three and one alone
 * (the owner, 2027-01-01). Each half goes to a line of its own only when the two do not fit, as strata-react's
 * `BalancedRow` does. `whole` is the most that are not halved: three groups, or five things, as five are seen at a glance.
 * `FitScreen` reads `data-pictures` to keep one from being left alone in a part that still wraps.
 */
function Evenly({ children, gap, whole }: { children: ReactNode[]; gap: string; whole: 3 | 5 }) {
  const row = cn('inline-flex max-w-full flex-wrap items-center justify-center', gap)
  if (children.length <= whole) return <span data-pictures className={row}>{children}</span>
  const half = Math.ceil(children.length / 2)
  return (
    <span data-halves className={row}>
      <Evenly gap={gap} whole={whole}>{children.slice(0, half)}</Evenly>
      <Evenly gap={gap} whole={whole}>{children.slice(half)}</Evenly>
    </span>
  )
}

/**
 * A Take away round's pictures (0.36.0): every one there was, those taken away faded under a cross, so the learner sees
 * how many there were, how many went and how many are left. Crosses in place of the pictures taken away hid how many
 * there had been, and the sum asks for it first.
 */
function TakeAwayView({ items }: { items: TakeAwayItem[] }) {
  return (
    <div aria-hidden className="type-picture picture-lead flex justify-center justify-self-center">
      <Evenly gap="gap-x-3" whole={5}>{items.map((item, i) =>
        item.gone ? (
          <span key={i} className="relative">
            <span className="opacity-40">{pictureNode(item.picture)}</span>
            {/* thin lines, not a cross picture: that one hid the thing it crossed out */}
            <svg viewBox="0 0 10 10" className="absolute inset-0 h-full w-full stroke-danger" strokeWidth={0.4} strokeLinecap="round">
              <path d="M1 1 9 9M9 1 1 9" />
            </svg>
          </span>
        ) : (
          <span key={i}>{pictureNode(item.picture)}</span>
        ),
      )}</Evenly>
    </div>
  )
}

const SPEAKER = 'noto:speaker-high-volume'
const SLOT = 'noto:white-circle' // an empty place for a thing that is not there (calculation.py `SLOT`)

/** Whether what the learner points with can come over a tile without pressing it: a mouse, not a finger. */
const hovers = () => typeof window.matchMedia === 'function' && window.matchMedia('(hover: hover)').matches

/** A round's `show` as pictures: names are drawn with `Picture` one line tall, anything else is text as it was (0.56.0). */
function ShownMap({ name }: { name: string }) {
  const src = useContext(Addresses).picture(name)
  // Never the name: it says the answer. Without the picture library there is nothing to show but that.
  if (!src) return <p role="status" className="type-body justify-self-center text-muted-foreground">The map could not be shown.</p>
  return <img src={src} alt="Map with one place coloured in" className="max-h-[45vh] w-auto max-w-full justify-self-center rounded-control" />
}

function showNode(show: string) {
  // A listening story's picture (`story:<id>`, flashtap.storypictures), large where the speaker would be.
  if (show.startsWith('story:')) return <StoryPicture id={show.slice(6)} fallback={SPEAKER} />
  // An em space sets groups apart (the pairs of an odd or even set, the two halves of a double); each group stays whole.
  if (!PICTURE_NAME.test(show.split(/[ \u2003]/)[0]!)) return show
  // A run of em spaces is one separator.
  const groups = show.split(/\u2003+/).map(group => group.split(' ').filter(Boolean))
  return (
    <Evenly gap="gap-x-10" whole={3}>
      {groups.map((group, g) => (group.every(token => PICTURE_NAME.test(token))
        ? <Evenly key={g} gap="gap-x-3" whole={5}>{group.map((token, i) => <Picture key={i} name={token} label="" className="size-[1em]" />)}</Evenly>
        : (
            <span key={g} data-pictures className="inline-flex max-w-full flex-wrap items-center justify-center gap-x-3">
              {group.map((token, i) => (PICTURE_NAME.test(token)
                ? <Picture key={i} name={token} label="" className="size-[1em]" />
                : <span key={i} data-sign>{token}</span>))}
            </span>
          )))}
    </Evenly>
  )
}

/**
 * A pattern with its gap: one sequence, so it is always one line, its pictures shrunk to fit the width. Wrapped, it read
 * as two rows of a grid and an item at the break was easy to miss (the owner, 2026-12-23).
 */
function SequenceRow({ items }: { items: string[] }) {
  return (
    <div aria-hidden className="type-picture picture-lead w-full min-w-0" style={{ containerType: 'inline-size' }}>
      {/* each item is 1em and each gap 0.15em, so this size is the largest at which they all fit */}
      <div className="flex items-center justify-center" style={{ fontSize: `min(1em, calc(100cqi / ${items.length * 1.15}))`, gap: '0.15em' }}>
        {items.map((token, i) => (PICTURE_NAME.test(token)
          ? <Picture key={i} name={token} label="" className="size-[1em] shrink-0" />
          : <span key={i} className="leading-none">{token}</span>))}
      </div>
    </div>
  )
}

/**
 * More, fewer or the same (0.36.0): each kind of thing in a row of its own, one above the other and lined up from the
 * left, so the learner can match them one to one. On one line, the second kind wrapped under the first and the two
 * ran together.
 */
function RowsView({ rows }: { rows: string[][] }) {
  // A row never wraps (its last item on a line of its own looks part of the next row): all rows shrink together to fit.
  const longest = Math.max(...rows.map((row) => row.length))
  return (
    <div aria-hidden className="w-full min-w-0 type-title sm:type-picture" style={{ containerType: 'inline-size' }}>
      {/* each item is 1em and each gap 0.15em, so this size is the largest at which the longest row fits */}
      <div className="mx-auto grid w-fit gap-2" style={{ fontSize: `min(1em, calc(100cqi / ${longest * 1.15}))` }}>
        {rows.map((row, i) => (
          <div key={i} className="flex flex-nowrap items-center" style={{ gap: '0.15em' }}>
            {row.map((g, j) => <span key={j} className="leading-none">{pictureNode(g, 'size-[1em] shrink-0')}</span>)}
          </div>
        ))}
      </div>
    </div>
  )
}

/**
 * Position and direction (0.55.0): the pictures in one row, never wrapped, since a row that wraps has no left and
 * right to tell; the row is seen from the front.
 */
function PictureRow({ items }: { items: string[] }) {
  return (
    <div className="flex flex-nowrap justify-center gap-3 justify-self-center type-title">
      {items.map((picture, i) => <span key={i}>{pictureNode(picture)}</span>)}
    </div>
  )
}

/** Columns for a group in Count the groups: a pair side by side, five in a row, ten as two rows of five (a ten frame). */
const GROUP_COLUMNS: Record<number, string> = { 2: 'grid-cols-2', 5: 'grid-cols-5', 10: 'grid-cols-5' }

/**
 * Count the groups (0.37.0): each group of 2, 5 or 10 in a box of its own, ten as two rows of five, so the learner sees
 * the groups to count in steps and not one long row of things to count in ones.
 */
function GroupsView({ groups }: { groups: string[][] }) {
  // A size of their own: left to fill their box, pairs grew until their boxes stacked up and ran off the screen.
  // Five in a row, and many pairs, are small enough to fit a phone.
  const size = groups.flat().length <= 12 && groups.every(things => things.length <= 3) ? 'size-[3em]' : 'size-[2em]'
  // An empty group keeps the room the biggest one takes, so its box is the same size with nothing in it.
  const most = Math.max(...groups.map(things => things.length))
  return (
    <div aria-hidden className="flex justify-center justify-self-center type-title">
      <Evenly gap="gap-3" whole={3}>{groups.map((things, i) => (
        <div key={i} data-group={things.length} className={cn('grid gap-1 rounded-surface border border-border p-2', GROUP_COLUMNS[things.length || most])}>
          {things.map((thing, j) => <span key={j} className="leading-none">{pictureNode(thing, size)}</span>)}
          {things.length === 0 && Array.from({ length: most }, (_, j) => <span key={j} className={size} />)}
        </div>
      ))}</Evenly>
    </div>
  )
}

/**
 * Things to count where the server placed them: the line, array, circle or scatter is part of the question. The picture
 * is as wide as the round and each thing the share of it the server gives (flashtap.laidout): room for the most there can
 * be, so they are large, and one size whatever the count (the owner, 2027-01-01). `cqi` and not a percentage, since a
 * quick look (`Glimpse`) is only as wide as what is in it.
 */
function Arranged({ display }: { display: Extract<RoundDisplay, { kind: 'arranged' }> }) {
  // A round made before 0.163.0 gives no size: its points are for small things in a square, which is kept small.
  const { points, dots, aspect = 1, size = 0.125 } = display
  const width = aspect === 1 ? 'min(100cqi, 24rem)' : '100cqi'
  return (
    <div className="relative mx-auto type-title" style={{ width, aspectRatio: aspect }} data-arranged role={dots ? 'img' : undefined} aria-label={dots ? 'Some dots' : undefined} aria-hidden={!dots || undefined}>
      {display.items.map((item, i) => (
        // No bigger than the thing itself: a layer the size of the picture, moved, would count in the width `FitScreen`
        // measures, and the round would be drawn smaller for it.
        <span key={i} className="pointer-events-none absolute flex aspect-square -translate-1/2 items-center justify-center" style={{ left: `${points[i]![0] * 100}%`, top: `${points[i]![1] * 100}%`, width: `${size * 100}%` }}>
          {dots ? <span className="size-full rounded-pill bg-primary" /> : pictureNode(item, 'size-full object-contain')}
        </span>
      ))}
    </div>
  )
}

/** Typed round display payload, replacing hardcoded `round.mode` branches and magic string separators. */
function DisplayView({ display }: { display: Exclude<RoundDisplay, { kind: 'arranged' }> }) {
  switch (display.kind) {
    case 'take_away': return <TakeAwayView items={display.items} />
    case 'rows': return <RowsView rows={display.rows} />
    case 'picture_row': return <PictureRow items={display.items} />
    case 'plate': return <PlateView items={display.items} />
    case 'groups': return <GroupsView groups={display.groups} />
    case 'sentence': return <div className="type-title justify-self-center text-center py-6" aria-hidden>{display.text}</div>
  }
}

type RoundFraction = NonNullable<Round['fraction']>
type RoundDrawing = NonNullable<Round['drawing']>

/** What a big drawing is called for a screen reader (0.44.0): what it is, never what it shows, which is the answer. */
const DRAWN: Record<RoundDrawing['kind'], string> = {
  money: 'A coin or note',
  coins: 'Some coins',
  solid: 'A 3-D shape',
  fill: 'A glass of water',
  balance: 'A balance',
  length: 'Some cubes',
  turn: 'An arrow and a turn',
  ten_frame: 'Counters on a ten frame',
  rekenrek: 'Beads on a rekenrek',
  bond: 'A number bond with a part missing',
  tally: 'Tally marks',
  pictogram: 'A pictogram',
  base_ten: 'Blocks of tens and ones',
  number_line: 'A number line with a dot on it',
  groups: 'Equal groups of dots',
  array: 'Dots in rows and columns',
  food_web: 'Food web',
  particles: 'Particles in a box',
  daylight: 'The Earth going round a lamp',
  globe: 'A dot on a globe',
  circuit: 'A circuit',
  key: 'A key of yes and no questions',
  book: 'A book with a part highlighted',
  jumps: 'Jumps on a number line',
  ruler: 'Something on a ruler',
  thermometer: 'A thermometer',
  blocks: 'A block diagram',
  table: 'A table',
  parts: 'A shape',
  shape: 'A shape',
}

/** A shape shown by itself, by what can be seen of it: enough to match it by, without the name a round may ask for. */
const SHAPE_SEEN: Record<Extract<RoundDrawing, { kind: 'shape' }>['shape'], string> = {
  circle: 'A round shape',
  ellipse: 'A round shape, longer one way',
  semicircle: 'A shape with one straight side and one curved side',
  square: 'A shape with 4 equal sides and square corners',
  rectangle: 'A shape with 4 sides and square corners, longer one way',
  triangle: 'A shape with 3 sides',
  right_triangle: 'A shape with 3 sides and one square corner',
  rhombus: 'A shape with 4 equal sides, leaning',
  parallelogram: 'A shape with 4 sides, opposite sides equal, leaning',
  trapezium: 'A shape with 4 sides, two of them parallel',
  kite: 'A shape with 4 sides, two short and two long',
  regular: 'equal sides',
  star: 'points',
}

/** What a screen reader hears of a drawing shown above the answers: what it is, never what it shows. */
function drawnAs(drawing: RoundDrawing) {
  if (drawing.kind !== 'shape') return DRAWN[drawing.kind]
  const seen = SHAPE_SEEN[drawing.shape]
  return drawing.shape === 'regular' || drawing.shape === 'star' ? `A shape with ${drawing.sides} ${seen}` : seen
}

const CIRCUIT_PARTS = [
  { id: 'cell', kind: 'cell' as const, label: 'Cell', x: 0.5, y: 0.2 },
  { id: 'switch', kind: 'switch' as const, label: 'Switch', x: 0.25, y: 0.68 },
  { id: 'lamp', kind: 'lamp' as const, label: 'Lamp', x: 0.75, y: 0.68 },
]

const SHOWN_WIDTH: Record<RoundDrawing['kind'], string> = {
  money: 'w-48', coins: 'w-96', solid: 'w-48', fill: 'w-48', turn: 'w-48', balance: 'w-80', length: 'w-96', ten_frame: 'w-80', rekenrek: 'w-96', bond: 'w-80',
  tally: 'w-80', pictogram: 'w-96', base_ten: 'w-80 max-h-52', number_line: 'w-96', groups: 'w-96', array: 'w-80', food_web: 'w-96 max-w-full', particles: 'w-80', daylight: 'w-96 max-w-full', globe: 'w-80 max-w-full', circuit: 'w-96 max-w-full', key: 'w-96 max-w-full', book: 'w-96',
  jumps: 'w-96', ruler: 'w-96', thermometer: 'w-44', blocks: 'w-80', table: 'w-80', parts: 'w-48', shape: 'w-48',
}

/**
 * strata-react's Balance draws what it is given in a pan as text (an emoji or a short word), so a catalogue picture name
 * (`noto:elephant`) came out as the name itself. The pans are left empty and each picture is laid over its pan, at the
 * spot the Balance puts its text (its 200-unit square: the pivot at (100, 62), arms of 60 tipped 14 degrees).
 */
const BALANCE_TILT = 14
const BALANCE_ARM = 60
const BALANCE_PIVOT = [100, 62] as const
export function PicturedBalance({ left, right, down, label, className }: { left: string; right: string; down: 'left' | 'right' | 'level'; label?: string; className?: string }) {
  const named = PICTURE_NAME.test(left) && PICTURE_NAME.test(right)
  if (!named) return <Balance left={left} right={right} down={down} label={label} className={className} />
  const a = ((down === 'left' ? -1 : down === 'right' ? 1 : 0) * BALANCE_TILT * Math.PI) / 180
  const pan = (side: -1 | 1) => ({
    x: BALANCE_PIVOT[0] + side * BALANCE_ARM * Math.cos(a),
    y: BALANCE_PIVOT[1] + side * BALANCE_ARM * Math.sin(a) + 36, // where Balance puts the text
  })
  const at = (side: -1 | 1, name: string) => {
    const { x, y } = pan(side)
    return (
      // Its own layer: sized in shares of the balance it lands on a fraction of a pixel, where a picture was drawn a
      // shade differently from one load to the next (two screenshots of the balance round kept changing).
      <span key={side} aria-hidden className="absolute will-change-transform" style={{ left: `${((x - 17) / 200) * 100}%`, top: `${((y - 17) / 200) * 100}%`, width: '17%', height: '17%' }}>
        <Picture name={name} label="" className="h-full w-full object-contain" />
      </span>
    )
  }
  return (
    <span className={cn('relative block aspect-square w-full', className)}>
      <Balance left="" right="" down={down} label={label ?? 'A balance'} className="w-full" />
      {at(-1, left)}
      {at(1, right)}
    </span>
  )
}

/** An array on a tile at the scale of the largest beside it, in a square: sized by its own rows and columns, each tile
 * was a different height and its dots another size. `flex`, not the grid's own `inline-flex`: that sits on a line of text,
 * whose space below made the tile with the most rows taller than the rest. The numbers are strata-react's `ArrayGrid` (dots 14 apart, 10 across). */
function ArrayTile({ rows, columns, among }: { rows: number; columns: number; among: readonly RoundDrawing[] }) {
  const across = (n: number) => n * 14 + 4
  const most = Math.max(...among.flatMap(d => (d.kind === 'array' ? [d.rows, d.columns] : [])))
  return (
    <span className="grid aspect-square w-full place-items-center">
      <span className="block [&>div]:flex [&>div]:w-full [&_svg]:!w-full" style={{ width: `${(across(columns) / across(most)) * 100}%` }}>
        <ArrayGrid rows={rows} columns={columns} />
      </span>
    </span>
  )
}

/** A chart's rows as strata-react takes them: no picture is left out, not null. */
const named = (rows: { label: string; value: number; picture?: string | null }[]) => rows.map(({ picture, ...row }) => (picture ? { ...row, picture } : row))

/**
 * A measure, a coin or note, a 3-D shape or a turn (0.44.0, the server's `kinds/measures.py`), each drawn by its
 * strata-react component: on a tile, filling it, or as the big picture.
 */
export function DrawingView({ drawing, label, className, among = [drawing], onHear }: { drawing: RoundDrawing; label?: string; className?: string; among?: readonly RoundDrawing[]; onHear?: (name: string) => void }) {
  const from = useContext(Addresses)
  const artOf = (name: string) => from.picture(name) ?? undefined
  switch (drawing.kind) {
    case 'money':
      return <Money pence={drawing.pence} toScale={drawing.to_scale} label={label} className={className} />
    case 'coins':
      // Each coin to scale beside the others, in a row that wraps; on a tile (no label) they share its width.
      return (
        <span role="img" aria-label={label ?? 'Some coins'} className={cn('flex flex-wrap items-center justify-center gap-1', className)}>
          {drawing.pence.map((p, i) => <Money key={i} pence={p} toScale label="" className={cn('min-w-8', coinWidth(label ? 0 : Math.max(...among.map(d => (d.kind === 'coins' ? d.pence.length : 0)))))} />)}
        </span>
      )
    case 'solid':
      return <Solid shape={drawing.shape} label={label} className={className} />
    case 'fill':
      return <FillLevel level={drawing.level} label={label} className={className} />
    case 'balance':
      return <PicturedBalance left={drawing.left} right={drawing.right} down={drawing.down} label={label} className={className} />
    case 'length':
      return <LengthBar length={drawing.length} max={drawing.max} look={drawing.look} upright={drawing.upright} label={label} className={className} />
    case 'turn': {
      const turn = drawing.quarters ? { quarters: drawing.quarters as 1 | 2 | 3 | 4, clockwise: drawing.clockwise } : undefined
      return <TurnArrow facing={drawing.facing} turn={turn} label={label} className={className} />
    }
    case 'ten_frame':
      return <TenFrame count={drawing.count} label={label} className={className} />
    case 'rekenrek':
      return <Rekenrek count={drawing.count} label={label} className={className} />
    case 'bond':
      // A missing part is a `null` (the server's `BondDrawing.parts`), the empty box the learner fills in.
      return <NumberBond whole={drawing.whole} parts={[drawing.parts[0], drawing.parts[1]]} label={label} className={className} />
    case 'tally':
      return <TallyMarks count={drawing.count} label={label} className={className} />
    case 'pictogram':
      return <Pictogram rows={drawing.rows} each={drawing.each} label={label} className={className} />
    case 'base_ten':
      // Tiles (no label) share one scale, so a small number looks small beside a big one, not the same picture
      // zoomed to fit (strata-react 2.3.8 `room`); the big picture fits itself.
      return <BaseTenBlocks tens={drawing.tens} ones={drawing.ones} room={label ? undefined : { tens: 9, ones: 9 }} label={label} className={className} />
    case 'number_line':
      // The dot is the mark; a numeral sits under every `label_every`th tick, so the line is read, not guessed.
      return <NumberLine min={drawing.low} max={drawing.high} marks={[{ value: drawing.mark }]} labelEvery={drawing.label_every} label={label} className={className} />
    case 'jumps':
      return <NumberLine min={drawing.low} max={drawing.high} labelEvery={drawing.label_every} jumps={drawing.jumps.map(j => ({ from: j.start, to: j.end, label: j.label || undefined }))} label={label} className={className} />
    case 'ruler':
      return <Ruler length={drawing.ruler} divisions={1} thing={{ length: drawing.length, start: drawing.start, look: drawing.look }} label={label} className={className} />
    case 'thermometer':
      return <Thermometer value={drawing.value} min={drawing.low} max={drawing.high} step={drawing.step} labelEvery={drawing.label_every} label={label} className={className} />
    case 'blocks':
      return <BlockDiagram rows={named(drawing.rows)} art={artOf} onHear={onHear} axis={drawing.axis} label={label} className={className} />
    case 'table':
      return <CountTable rows={named(drawing.rows)} art={artOf} onHear={onHear} headings={[drawing.headings[0], drawing.headings[1]]} label={label} className={className} />
    case 'parts':
      return <FractionView fraction={drawing} label={label} className={className} />
    case 'shape':
      // Its own size in the tile, so a small square beside a big one is small: the tile would otherwise be filled by both.
      return (
        <span className={cn('grid aspect-square w-full place-items-center', className)}>
          <span className="block" style={{ width: `${drawing.size}%` }}>
            <FlatShape shape={drawing.shape} sides={drawing.sides} ratio={drawing.ratio ?? undefined} rotate={drawing.rotate} label={label} />
          </span>
        </span>
      )
    case 'groups':
      return <EqualGroups groups={drawing.groups} perGroup={drawing.per_group} label={label} className={className} />
    case 'particles':
      return <ParticleBox settings={{ spacing: drawing.spacing, arrangement: drawing.arrangement, motion: drawing.motion }} label={label} className={className} />
    case 'daylight':
      // Only to look at: no places, so the board asks nothing of its own.
      return (
        <div role="img" aria-label={label as string} className={className}>
          <div inert>
            <DaylightModel label={label as string} position={drawing.position} places={[]} predictions={{}} />
          </div>
        </div>
      )
    case 'globe':
      return <GlobeView label={label as string} lat={drawing.lat} lon={drawing.lon} className={className} />
    case 'circuit':
      // Only to look at, and named by its wires: which lamp shines is the question, so it is not passed.
      return (
        <div role="img" aria-label={`${label}: switch ${drawing.on ? 'on' : 'off'}, ${drawing.wires.length} ${drawing.wires.length === 1 ? 'wire' : 'wires'}`} className={className}>
          {/* The bench's own switch button spells out "on" or "off", which answers the round: the drawing shows it. */}
          <div inert className="[&_section>.flex-wrap]:hidden">
            <CircuitBench label={label as string} parts={CIRCUIT_PARTS} wires={drawing.wires.map(([a, b]) => [a, b])} closed={drawing.on ? ['switch'] : []} />
          </div>
        </div>
      )
    case 'key':
      // Read only: no features or names to pick from, so each question and name is drawn as its own words.
      return <BranchingKey label={label as string} features={[]} names={[]} specimens={[]} value={drawing.key} className={className} />
    case 'food_web':
      // Only to look at (`inert`, as the book is): the picture is named by its arrows, which is all it shows.
      return (
        <div role="img" aria-label={`${label}: ${drawing.arrows.map(([food, eater]) => `${eater} eats ${food}`).join(', ')}`} className={className}>
          <div inert>
            <FoodWeb label={label as string} organisms={drawing.organisms.map(o => ({ id: o, label: o }))} arrows={drawing.arrows.map(([food, eater]) => [food, eater])} />
          </div>
        </div>
      )
    case 'array':
      if (!label) return <ArrayTile rows={drawing.rows} columns={drawing.columns} among={among} />
      return <ArrayGrid rows={drawing.rows} columns={drawing.columns} label={label && `${drawing.rows} rows with ${drawing.columns} dots in each`} className={cn('items-center', className)} />
    case 'book':
      // Only to look at: its parts are buttons for a round that taps them (strata-react 2.4.3 `BookScene`), here the
      // answer is a tile, so the scene is `inert` and out of the Tab path.
      // `inert` takes its subtree out of the accessibility tree, so the description sits on a wrapper outside it. The
      // way-of-reading step rings nothing (an empty highlight), which BookScene would reject as a missing part.
      return (
        <div role="img" aria-label={label} className={className}>
          <div inert>
            <BookScene label={label as string} view={drawing.view} text={drawing.text} grain={drawing.grain} highlight={drawing.highlight || undefined} angle={drawing.angle || ANGLES_SHOWING[drawing.highlight as 'front']?.[0]} onChoose={() => undefined} />
          </div>
        </div>
      )
  }
}

/** A shape cut into parts with some shaded (Find the half, 0.35.0), drawn by strata-react's `FractionShape`. */
function FractionView({ fraction, label, className }: { fraction: RoundFraction; label?: string; className?: string }) {
  return <FractionShape shape={fraction.shape} parts={fraction.parts} shaded={fraction.shaded} cut={fraction.cut} label={label} className={className} />
}

type RoundClock = NonNullable<Round['clock']>

/**
 * One of the round's clocks as the server describes it (0.34.0): strata-react's `Clock` in its face, analogue or
 * digital, with the digits under an analogue one when `digits` asks. The server's `numbers` (the teaching clock's
 * cue: every number, the quarters, none) is passed only to the teaching face: a railway or a Roman clock keeps the
 * numerals of its own kind.
 */
function ClockView({ clock, label, digits = clock.digits, className }: { clock: RoundClock; label?: string; digits?: boolean; className?: string }) {
  const digital = isDigitalStyle(clock.face)
  const face = (
    <Clock
      face={clock.face}
      hours={clock.hours}
      minutes={clock.minutes}
      numbers={clock.face === 'teaching' ? clock.numbers : undefined}
      minuteNumbers={clock.minute_numbers || undefined}
      hour12={clock.hour12}
      period={clock.period}
      label={label}
      className="w-full"
    />
  )
  if (digital || !digits) return <div className={className}>{face}</div>
  return (
    <div className={`grid gap-2 ${className ?? ''}`}>
      {face}
      <DigitalClock face="plain" hours={clock.hours} minutes={clock.minutes} hour12={clock.hour12} period={clock.period} className="w-1/2 justify-self-center" />
    </div>
  )
}

/** The hours a set clock shows, 1 to 12, as strata-react's `SetClock` takes them. */
const twelve = (h: number) => ((h + 11) % 12) + 1
/** A time as the server names a set clock's options: "3:05". */
const setPicture = (t: ClockTime) => `${t.hours}:${String(t.minutes).padStart(2, '0')}`

/**
 * Set the clock (0.34.0, the owner: "do Drawing the hands"): the hands of strata-react's `SetClock` are dragged,
 * pressed or keyed to the time asked, then Check. The server sends every time the minute hand can stop at as an
 * option (its `step`), so a check is judged as a tap on the option the clock now shows: the traps (hands swapped, past
 * for to, the hour next to it) and the misconceptions read the same as on a Find the clock round. Check is greyed
 * until the hands move after a wrong check, so the same wrong time is never counted twice. Once over the clock shows
 * the answer (the hands set right, when missed) with its digits under it.
 */
function SetTheClock({ round, prompted = false, onNext, onAnswered }: { round: Round; prompted?: boolean; onNext: () => void; onAnswered?: OnAnswered }) {
  const clock = round.clock as RoundClock // a set clock round always has its clock (mechanics.check)
  const [time, setTime] = useState<ClockTime>({ hours: twelve(clock.hours), minutes: clock.minutes })
  const [turn, setTurn] = useState<Turn>({ tapped: [] })
  const attempt = useAttempt(onAnswered)
  const voice = useVoice()
  const talk = useTalk()
  const state = outcome(round, turn)
  const done = state !== 'playing'
  // The server sends an option for every stop on the minute hand's grid (mechanics.check), and SetClock stops only
  // there, so the time shown always has one; and a set clock round has one right option.
  const showing = round.options.find(o => o.picture === setPicture(time)) as Option
  const right = round.options.find(o => o.correct) as Option
  const checked = turn.tapped.at(-1) === showing.id
  const check = () => {
    const next = { tapped: [...turn.tapped, showing.id] }
    setTurn(next)
    const after = outcome(round, next)
    if (after === 'playing') voice.say(feedback(round, next, talk))
    else voice.sayAfter(feedback(round, next, talk))
    attempt.answered({ option: showing.id }, showing.correct)
    if (after === 'missed') { // the hands go to the answer, and its digits show under them
      const colon = right.picture.indexOf(':')
      setTime({ hours: Number(right.picture.slice(0, colon)), minutes: Number(right.picture.slice(colon + 1)) })
    }
    if (after !== 'playing') attempt.ended(after)
  }
  return (
    <section aria-labelledby="prompt" className="grid gap-6">
      <RoundHeader round={round} over={done ? state : null} onNext={onNext} />
      <div className="grid justify-items-center gap-4" inert={!prompted && !done} data-waiting={!prompted && !done || undefined}>
        <SetClock
          value={time}
          onChange={setTime}
          step={clock.step as number} // a set clock round always says where its minute hand stops (mechanics.check)
          face={clock.face === 'railway' ? 'railway' : 'teaching'}
          numbers={clock.face === 'teaching' ? clock.numbers : undefined}
          minuteNumbers={clock.minute_numbers}
          isDisabled={done}
          className="w-64"
        />
        {(clock.digits || done) && <DigitalClock face="plain" hours={time.hours} minutes={time.minutes} className="w-32" />}
        {!done && <Button variant="default" onClick={check} disabled={checked}>Check</Button>}
      </div>
    </section>
  )
}

type RoundChart = NonNullable<Round['chart']>

/**
 * A chart the learner builds (0.100.0: Make a tally, Make a pictogram), strata-react's `ChartBuilder`: a row for each
 * category with its own add and take-away buttons. Judged as a set clock is: the server sends an option for every set
 * of counts the chart can hold (mechanics.check), its id the counts in row order, so Check sends the option whose id is
 * what the chart shows; a miss shows the right counts, and the chart stops.
 */
function BuildTheChart({ round, prompted = false, onNext, onAnswered }: { round: Round; prompted?: boolean; onNext: () => void; onAnswered?: OnAnswered }) {
  const chart = round.chart as RoundChart // a build-chart round always has its chart (mechanics.check)
  const [counts, setCounts] = useState<Record<string, number>>({})
  const [turn, setTurn] = useState<Turn>({ tapped: [] })
  const attempt = useAttempt(onAnswered)
  const voice = useVoice()
  const talk = useTalk()
  const state = outcome(round, turn)
  const done = state !== 'playing'
  const pictures = Object.fromEntries(chart.categories.map(c => [c.id, c.picture]))
  const showing = round.options.find(o => o.id === chart.categories.map(c => counts[c.id] ?? 0).join(',')) as Option // an option for every set of counts
  const right = round.options.find(o => o.correct) as Option
  const checked = turn.tapped.at(-1) === showing.id
  const check = () => {
    const next = { tapped: [...turn.tapped, showing.id] }
    setTurn(next)
    const after = outcome(round, next)
    if (after === 'playing') voice.say(feedback(round, next, talk))
    else voice.sayAfter(feedback(round, next, talk))
    attempt.answered({ option: showing.id }, showing.correct)
    if (after === 'missed') setCounts(Object.fromEntries(chart.categories.map((c, i) => [c.id, Number(right.id.split(',')[i])]))) // the chart shows the answer
    if (after !== 'playing') attempt.ended(after)
  }
  return (
    <section aria-labelledby="prompt" className="grid gap-6">
      <RoundHeader round={round} over={done ? state : null} onNext={onNext} />
      <div className="grid justify-items-center gap-4" inert={!prompted && !done} data-waiting={!prompted && !done || undefined}>
        <ChartBuilder
          label={chart.title}
          categories={chart.categories.map(({ id, label }) => ({ id, label }))}
          counts={counts}
          onChange={setCounts}
          kind={chart.look}
          renderPicture={c => <Picture name={pictures[c.id]} label="" className="size-7" />}
          max={chart.max}
          locked={done}
          className="w-full max-w-lg"
        />
        {!done && <Button variant="default" onClick={check} disabled={checked}>Check</Button>}
      </div>
    </section>
  )
}

/** The robot's grid (0.101.0: Steer the robot, Where does the robot end up), strata-react's `GridWorld`, above the tiles it is read for. */
function GridView({ grid }: { grid: NonNullable<Round['grid']> }) {
  return <GridWorld width={grid.width} height={grid.height} position={grid.position} facing={grid.facing} goal={grid.goal} walls={grid.walls} pits={grid.pits} className="w-64 justify-self-center" />
}

/**
 * A thing to drop in a tank (0.101.0: Will it float), strata-react's `Experiment`: predict, run it, see. The round's two
 * options are the two things it can do, so the prediction is the option chosen and Run it sends it (Choose's own `tap`,
 * so tries, feedback and the attempt are the turn logic's). One run ends the round (a two-tile round allows one try), and
 * the tank then shows what the thing did.
 */
function ExperimentView({ round, picked, onRun }: { round: Round; picked: string | null; onRun: (id: string) => void }) {
  const exp = round.experiment as NonNullable<Round['experiment']> // an experiment round always has its experiment (mechanics.check)
  const [prediction, setPrediction] = useState<string | null>(null)
  const ran = picked !== null
  const run = () => onRun(prediction as string) // Run it is disabled until a prediction is made
  // Run it is drawn as every other round's Check: the same big green button with a tick each side (strata-react's
  // Experiment has only its small own, so that one is hidden and this one sits under it).
  return (
    <div className="grid w-full max-w-lg justify-self-center gap-4">
      <Experiment
        label={exp.title}
        question={round.prompt}
        options={round.options.map(o => ({ key: o.id, label: o.word }))}
        prediction={picked ?? prediction}
        onPredict={setPrediction}
        onRun={run} // strata-react's own Run it is hidden below, but it is still the library's way to run
        ran={ran}
        outcome={ran ? round.answer : undefined}
        resultText={ran ? `The ${exp.label} ${round.answer}.` : undefined}
        words={{ run: 'Run it', right: 'Right', notYet: 'Not yet' }}
        scene={shown => <SinkFloat label={exp.title} ran={shown} items={[{ key: exp.thing, label: exp.label, floats: round.answer === 'floats', draw: <Picture name={exp.thing} label="" className="size-10" /> }]} />}
        className="w-full [&>button.self-start]:hidden"
      />
      {!ran && (
        <div className="grid justify-items-center">
          <Button variant="default" size="lg" onClick={run} disabled={prediction === null}>
            <Check aria-hidden strokeWidth={3} />
            Run it
            <Check aria-hidden strokeWidth={3} />
          </Button>
        </div>
      )}
    </div>
  )
}

type RoundStamps = NonNullable<Round['stamps']>

/** A stamp grid's rows as the board keeps them: the stamp's id for `#`, null for an empty cell. */
const cellsOf = (rows: readonly string[], stamp: string) => rows.map(row => [...row].map(c => (c === '#' ? stamp : null)))
/** The cells as an option's id: `#` for a stamp, `.` for empty, a row to each "/". */
const gridId = (cells: readonly (readonly (string | null)[])[]) => cells.map(row => row.map(c => (c ? '#' : '.')).join('')).join('/')

/**
 * A picture the learner stamps (0.101.0: Make it match), strata-react's `StampGrid`. Judged as a set clock is: the server
 * sends an option for every grid the board can reach, its id the grid, so Check sends the option whose id is what the grid
 * shows. A change that would leave the reachable grids (the half a finish-the-picture round gives, changed) is refused, so
 * the grid is always an option; a miss shows the right grid, and the board stops.
 */
function StampTheGrid({ round, prompted = false, onNext, onAnswered }: { round: Round; prompted?: boolean; onNext: () => void; onAnswered?: OnAnswered }) {
  const stamps = round.stamps as RoundStamps // a stamp-grid round always has its stamps (mechanics.check)
  const [cells, setCells] = useState(() => cellsOf(stamps.start, stamps.stamp))
  const [turn, setTurn] = useState<Turn>({ tapped: [] })
  const attempt = useAttempt(onAnswered)
  const voice = useVoice()
  const talk = useTalk()
  const state = outcome(round, turn)
  const done = state !== 'playing'
  const showing = round.options.find(o => o.id === gridId(cells)) as Option // an option for every grid the board reaches
  const right = round.options.find(o => o.correct) as Option
  const checked = turn.tapped.at(-1) === showing.id
  const change = (next: readonly (readonly (string | null)[])[]) => {
    if (round.options.some(o => o.id === gridId(next))) setCells(next.map(row => [...row]))
  }
  const check = () => {
    const next = { tapped: [...turn.tapped, showing.id] }
    setTurn(next)
    const after = outcome(round, next)
    if (after === 'playing') voice.say(feedback(round, next, talk))
    else voice.sayAfter(feedback(round, next, talk))
    attempt.answered({ option: showing.id }, showing.correct)
    if (after === 'missed') setCells(cellsOf(right.id.split('/'), stamps.stamp)) // the board shows the answer
    if (after !== 'playing') attempt.ended(after)
  }
  return (
    <section aria-labelledby="prompt" className="grid gap-6">
      <RoundHeader round={round} over={done ? state : null} onNext={onNext} />
      <div className="grid justify-items-center gap-4" inert={!prompted && !done} data-waiting={!prompted && !done || undefined}>
        <StampGrid
          label={stamps.title}
          cells={cells}
          onChange={change}
          stamps={[{ id: stamps.stamp, label: stamps.label, render: <Picture name={stamps.stamp} label="" className="size-7" /> }]}
          mirror={stamps.mirror ?? undefined}
          target={stamps.target.length ? cellsOf(stamps.target, stamps.stamp) : undefined}
          locked={done}
          className="w-full max-w-lg"
        />
        {!done && <Button variant="default" onClick={check} disabled={checked}>Check</Button>}
      </div>
    </section>
  )
}

/**
 * Paints to mix (0.101.0: Mix two paints), strata-react's `ColourMixer`: two paints picked, their ids sorted and joined by
 * "+" the option chosen, so the pair is judged as any pick is. What the pair makes is shown only once the round is over:
 * before, the mixer would let a learner try pairs until one made the colour asked for, and the answer would tell nothing.
 */
function MixThePaints({ round, prompted = false, onNext, onAnswered }: { round: Round; prompted?: boolean; onNext: () => void; onAnswered?: OnAnswered }) {
  const mixer = round.mixer as NonNullable<Round['mixer']> // a mix-paints round always has its mixer (mechanics.check)
  const [chosen, setChosen] = useState<string[]>([])
  const [turn, setTurn] = useState<Turn>({ tapped: [] })
  const attempt = useAttempt(onAnswered)
  const voice = useVoice()
  const talk = useTalk()
  const state = outcome(round, turn)
  const done = state !== 'playing'
  const showing = round.options.find(o => o.id === [...chosen].sort().join('+')) // none until two paints are chosen
  const right = round.options.find(o => o.correct) as Option
  const pick = (key: string) => setChosen(now => (now.includes(key) ? now.filter(k => k !== key) : now.length < 2 ? [...now, key] : now))
  const check = () => {
    const pair = showing as Option // Check is disabled until two paints are chosen
    const next = { tapped: [...turn.tapped, pair.id] }
    setTurn(next)
    const after = outcome(round, next)
    if (after === 'playing') voice.say(feedback(round, next, talk))
    else voice.sayAfter(feedback(round, next, talk))
    attempt.answered({ option: pair.id }, pair.correct)
    if (after === 'missed') setChosen(right.id.split('+')) // the mixer shows the pair that makes it
    if (after !== 'playing') attempt.ended(after)
  }
  const checked = showing !== undefined && turn.tapped.at(-1) === showing.id
  return (
    <section aria-labelledby="prompt" className="grid gap-6">
      <RoundHeader round={round} over={done ? state : null} onNext={onNext} />
      <div className="grid justify-items-center gap-4" inert={!prompted && !done} data-waiting={!prompted && !done || undefined}>
        <ColourMixer
          label={mixer.title}
          paints={mixer.paints.map(p => ({ key: p.id, label: p.label, css: p.css }))}
          mixes={done ? mixer.mixes.map(m => ({ a: m.a, b: m.b, result: { key: m.result.id, label: m.result.label, css: m.result.css } })) : []}
          first={chosen[0] ?? null}
          second={chosen[1] ?? null}
          onPick={done ? () => undefined : pick}
          noMix="Press Check to see what they make."
          className="w-full max-w-lg"
        />
        {!done && <Button variant="default" onClick={check} disabled={showing === undefined || checked}>Check</Button>}
      </div>
    </section>
  )
}

/** A step in a sequencer's rows, `#` a beat, as the board keeps it. */
const beatsOf = (rows: readonly string[]) => rows.map(row => [...row].map(c => c === '#'))
/** The steps as an option's id: `#` for a beat, `.` for a rest, a row to each "/". */
const patternId = (steps: readonly (readonly boolean[])[]) => steps.map(row => row.map(on => (on ? '#' : '.')).join('')).join('/')

/**
 * A row of beats to switch on (0.102.0: Copy the rhythm), strata-react's `StepSequencer`. Judged as a stamp grid is: every
 * pattern the board can make is an option whose id is the pattern, so Check sends the one on the screen; a miss shows the
 * right pattern. A step makes its sound as it is switched on, so the learner hears what they made.
 */
function StepTheRhythm({ round, prompted = false, onNext, onAnswered }: { round: Round; prompted?: boolean; onNext: () => void; onAnswered?: OnAnswered }) {
  const sequencer = round.sequencer as NonNullable<Round['sequencer']> // a step-pattern round always has its sequencer (mechanics.check)
  const [steps, setSteps] = useState(() => sequencer.target.map(() => Array.from({ length: sequencer.steps }, () => false)))
  const [turn, setTurn] = useState<Turn>({ tapped: [] })
  const attempt = useAttempt(onAnswered)
  const voice = useVoice()
  const talk = useTalk()
  const state = outcome(round, turn)
  const done = state !== 'playing'
  const showing = round.options.find(o => o.id === patternId(steps)) as Option // an option for every pattern the board makes
  const checked = turn.tapped.at(-1) === showing.id
  const check = () => {
    const next = { tapped: [...turn.tapped, showing.id] }
    setTurn(next)
    const after = outcome(round, next)
    if (after === 'playing') voice.say(feedback(round, next, talk))
    else voice.sayAfter(feedback(round, next, talk))
    attempt.answered({ option: showing.id }, showing.correct)
    if (after === 'missed') setSteps(beatsOf(sequencer.target)) // the board shows the answer
    if (after !== 'playing') attempt.ended(after)
  }
  return (
    <section aria-labelledby="prompt" className="grid gap-6">
      <RoundHeader round={round} over={done ? state : null} onNext={onNext} />
      <div className="grid justify-items-center gap-4" inert={!prompted && !done} data-waiting={!prompted && !done || undefined}>
        <StepSequencer label={sequencer.title} rows={sequencer.rows} steps={steps} onChange={done ? () => undefined : setSteps} className="w-full max-w-lg" />
        {!done && <Button variant="default" onClick={check} disabled={checked}>Check</Button>}
      </div>
    </section>
  )
}

/** The empty places in a row of pictures (`noto:white-circle`), filled with the picture they are beside: only where there are
 * as many as the answer says, so that a circle drawn for any other reason stays one. */
function slotsFilled(items: string[], answer: number): string[] {
  const thing = items.find(x => x !== SLOT && PICTURE_NAME.test(x))
  return thing && items.filter(x => x === SLOT).length === answer ? items.map(x => (x === SLOT ? thing : x)) : items
}

/** A bond once its round is over: the right number in the empty box, or the things in the empty places, so the learner sees
 * the whole fact. */
function filled(round: Round): Round {
  const right = Number(round.options.find(o => o.correct)!.word)
  if (round.display?.kind === 'picture_row') return { ...round, display: { ...round.display, items: slotsFilled(round.display.items, right) } }
  if (round.show.includes(` ${SLOT}`)) return { ...round, show: slotsFilled(round.show.split(' '), right).join(' ') }
  if (round.drawing?.kind !== 'bond') return round
  return { ...round, drawing: { ...round.drawing, parts: round.drawing.parts.map(p => p ?? right) } }
}

/**
 * The big picture, word or row above the answer, centred and a step larger than the tiles' pictures. A quick look
 * (`exposure_ms`) is a strata-react `Glimpse`: 3, 2, 1, then the pictures for the round's time with a bar emptying under
 * them, then gone with their room kept so the tiles do not jump; back again (counted down and timed) whenever `again`
 * changes, after a wrong tap, and `peeks` times on its Look again button, which goes once used.
 */
function Show({ round, again = 0, peeks = 0, onLook, run, onHear }: { round: Round; again?: number; peeks?: number; onLook?: () => void; run?: RunReading; onHear?: (name: string) => void }) {
  const voice = useVoice()
  const count = useContext(LookCount)
  // A coin, shape, glass, balance, length or arrow to read (0.44.0), named only by what it is, as reading it is the answer.
  // A balance's pans hold pictures, and a row of cubes sits on a frame of ten, so both are drawn wider than a coin, a
  // shape, a glass or an arrow, which fill their square.
  // A bond filled in once its round is over says its numbers itself.
  const whole = round.drawing?.kind === 'bond' && !round.drawing.parts.includes(null) && round.drawing.whole !== null
  if (round.drawing) return <DrawingView drawing={round.drawing} onHear={onHear} label={whole ? undefined : drawnAs(round.drawing)} className={cn('justify-self-center', SHOWN_WIDTH[round.drawing.kind])} />
  // What part is shaded (0.35.0): the shape to read, named only "A shape", as its fraction in words is the answer.
  if (round.fraction) return <FractionView fraction={round.fraction} label="A shape" className="w-48 justify-self-center" />
  if (round.clock) {
    // What time (0.33.0): the clock to read, named only "A clock", as its time in words is the answer. How long (0.34.0)
    // shows the clock it ends at beside it ("A clock" and "A later clock"), an arrow between.
    if (round.until) {
      return (
        <div className="flex items-center justify-center gap-4">
          <ClockView clock={round.clock} label="A clock" className="w-44" />
          <ArrowRight aria-hidden className="size-8 shrink-0 text-muted-foreground" />
          <ClockView clock={round.until} label="A later clock" className="w-44" />
        </div>
      )
    }
    return <ClockView clock={round.clock} label="A clock" className={isDigitalStyle(round.clock.face) ? 'w-64 justify-self-center' : 'w-56 justify-self-center'} />
  }
  // A speaker where the picture was: a step that only says the word (rounds.Level `heard`) is heard like the audio kinds.
  if (round.mechanic === 'audio_respond' || round.show === SPEAKER) {
    // A round that is heard (a sound on its own, a word): a child taps the big speaker or picture to hear it again,
    // not the small button by the title (the owner, 2026-11-28), so the picture is strata-react's SayPicture. A Sounds
    // round says just its sound (`hear`), as often as it is tapped; the others say their prompt again.
    const text = round.hear || round.say
    const picture = <div className="type-picture picture-lead break-words text-center" aria-hidden>{showNode(round.show)}</div>
    return <SayPicture text={voice.words(text)} parts={voice.parts(text)} lang={LANG} verb="Hear" className="justify-self-center px-6">{picture}</SayPicture>
  }
  if (round.run.length) {
    // A run with a gap, read a part at a time (`useReading`): strata-react's ReadAlong lights the part being said and
    // then leaves the gap lit and pulsing until the round is answered; a tap on it hears the run again. A run of words
    // (Missing day's "?, Monday, Tuesday") at the picture step would fill the screen three lines deep, so it is a title.
    return (
      <ReadAlong
        parts={round.run.map((text, i) => ({ key: `${RUN_KEY}${i}`, text }))}
        reading={run?.reading}
        target={run?.target}
        onPress={run?.again}
        label={runSaid(round.run)}
        className={`${isWordRun(round.show) ? 'type-title' : 'type-picture picture-lead'} justify-self-center`}
      />
    )
  }
  // Things to count stay a picture, so that a quick look hides them as it does any other.
  if (round.display && round.display.kind !== 'arranged') return <DisplayView display={round.display} />
  // A map with one place coloured in, to be named (`hotspot_map`'s `name`): Etch's picture, never its name as text.
  if (round.show.startsWith('map:')) return <ShownMap name={round.show} />
  const row = round.show.split(' ').filter(Boolean)
  if (row.includes('?') && PICTURE_NAME.test(row[0]!)) return <SequenceRow items={row} />
  const picture = round.display?.kind === 'arranged'
    ? <Arranged display={round.display} />
    : <div className="type-picture picture-lead justify-self-center break-words text-center" aria-hidden>{showNode(round.show)}</div>
  const seen = round.exposure_ms === null ? picture
    : <Glimpse ms={round.exposure_ms} count={count} again={again} peeks={peeks} gone="The pictures have gone." onLook={onLook}>{picture}</Glimpse>
  return round.display?.kind === 'arranged' ? <div className="w-full min-w-0" style={{ containerType: 'inline-size' }}>{seen}</div> : seen
}

const placeMarks = { held: 'Picked up', right: 'Right', wrong: 'Not yet' }

function Arrange({ round, prompted = false, quiet = prompted, onNext, onAnswered }: { round: Round; prompted?: boolean; quiet?: boolean; onNext: () => void; onAnswered?: OnAnswered }) {
  const [placement, setPlacement] = useState<Placement>({})
  const attempt = useAttempt(onAnswered)
  const [checks, setChecks] = useState(0)
  // The arrangement at the last check: a place keeps its mark until what is in it changes.
  const [checked, setChecked] = useState<Placement | null>(null)
  const right = checked !== null && arrangedRight(round, checked)
  const state = placeOutcome(round, checks, right)
  const done = state !== 'playing'
  const shown = state === 'missed' ? solution(round) : placement

  const sameSince = (place: string) => {
    if (checked === null) return false
    const keys = new Set([...Object.keys(placement), ...Object.keys(checked)])
    return [...keys].every(k => (placement[k] === place) === (checked[k] === place))
  }
  const placeState = (p: Round['places'][number]): PlaceState =>
    state === 'missed' || !sameSince(p.id) ? 'open' : placeRight(p, placement) ? 'right' : 'wrong'

  const touched = checks > 0 || Object.values(placement).some(Boolean)
  const reading = useReading(round, round.pieces, quiet, done, touched)
  const move = (piece: string, place: string | null) => {
    reading.stop()
    setPlacement(m => ({ ...m, [piece]: place ?? undefined }))
  }

  const voice = useVoice()
  const talk = useTalk()
  const check = () => {
    const n = checks + 1
    setChecks(n)
    setChecked(placement)
    const after = placeOutcome(round, n, arrangedRight(round, placement))
    if (after === 'playing') voice.say(placeFeedback(round, placement, n, talk))
    else voice.sayAfter(placeFeedback(round, placement, n, talk))
    attempt.answered({ placement: Object.fromEntries(Object.entries(placement).filter((e): e is [string, string] => e[1] !== undefined)) }, arrangedRight(round, placement))
    if (after !== 'playing') attempt.ended(after)
  }

  // A round where every piece has a place (match each, put in order, sort them all) has a set number of answers, so
  // its Check is greyed out until the pile is empty; where some pieces stay out (give a number, pick out the ones
  // that belong) how many to place is the challenge, so it is ready from the start (the owner, 2026-11-28).
  const everyPiece = round.places.reduce((n, p) => n + p.holds, 0) === round.pieces.length
  return (
    <section aria-labelledby="prompt" className="grid gap-6">
      <RoundHeader round={round} over={done ? state : null} onNext={onNext} />
      {round.show && <Show round={round} />}
      <div inert={!prompted && !done} data-waiting={!prompted && !done || undefined}>
      {round.builder ? (
        <SentenceBuilder
          label="Words and their places"
          tiles={round.pieces.filter(p => p.id !== CAPITAL_KEY && p.id !== STOP_KEY).map(p => ({ key: p.id, text: p.word }))}
          capital={round.builder.capital}
          stop={round.builder.stop}
          placement={shown}
          onMove={move}
          onSayWord={t => voice.say(t.say ?? t.text)}
          slotState={i => placeState(round.places[i]!)}
          marks={placeMarks}
          locked={done}
          check={done ? undefined : { label: 'Check', onCheck: check }}
        />
      ) : round.ring ? (
        <RingBoard round={round} placement={shown} onMove={move} placeState={placeState} locked={done} onCheck={check} />
      ) : (
      <PlaceBoard
        label="Pictures and places"
        pieces={round.pieces}
        pieceKey={p => p.id}
        pieceLabel={p => p.word}
        renderPiece={p => (p.drawing ? <DrawingView drawing={p.drawing} /> : pictureNode(p.picture))}
        drawings={round.pieces.some(p => p.drawing)}
        places={round.places}
        placeKey={p => p.id}
        placeLabel={p => p.word}
        basket={round.places.length === 1 && round.places[0]!.picture === 'noto:basket'}
        renderPlace={round.places.some(p => p.picture) ? p => pictureNode(p.picture) : undefined}
        placement={shown}
        onMove={move}
        pileLabel="Pictures to place"
        placeState={placeState}
        marks={placeMarks}
        locked={done}
        stretch
        beckon={prompted}
        limit={p => (round.mechanic === 'sequence' || round.mechanic === 'match_pairs' ? p.holds : Infinity)}
        check={{ label: 'Check', onCheck: check, untilPlaced: everyPiece }}
        renderCaption={round.pieces.some(p => p.caption) ? p => p.caption : undefined}
        onHover={reading.hover && (p => reading.hover?.(p.word))}
        // a place drawn as a word ("second") is said; one drawn as a letter is not, since a letter's name is not its sound
        onHoverPlace={reading.hover && !round.places.some(p => p.picture) ? p => reading.hover?.(p.word) : undefined}
        reading={reading.reading}
      />
      )}
      </div>
    </section>
  )
}

/** A ring card's name, in the caption size, which fits the wheel's small card (a cycle's cards are words, not pictures). */
const cardWord = (word: string) => <span className="type-caption text-center">{word}</span>

/** A cycle (seasons, a life) drawn as strata-react's `CycleWheel`: the first card is fixed at the top, the rest go in the
 * slots after it. The round is judged as an ordinary sequence, so a slot is the place at its index after the anchor. */
function RingBoard({ round, placement, onMove, placeState, locked, onCheck }: { round: Round; placement: Placement; onMove: (piece: string, place: string | null) => void; placeState: (p: Round['places'][number]) => PlaceState; locked: boolean; onCheck: () => void }) {
  const ring = round.ring as NonNullable<Round['ring']>
  const slots = Object.fromEntries(round.pieces.map(p => [p.id, 1 + round.places.findIndex(x => x.id === placement[p.id]) || undefined])) // -1 (in the pile) is slot 0, the anchor's: no slot
  const placed = round.pieces.every(p => placement[p.id] !== undefined)
  return (
    <div className="grid gap-4">
      <CycleWheel
        label={round.prompt}
        pieces={round.pieces}
        pieceKey={p => p.id}
        pieceLabel={p => p.word}
        renderPiece={p => cardWord(p.word)}
        slots={ring.slots}
        anchor={{ label: ring.anchor, render: cardWord(ring.anchor) }}
        placement={slots}
        onMove={(piece, slot) => onMove(piece, slot === null ? null : round.places[slot - 1].id)}
        slotState={slot => placeState(round.places[slot - 1])} // the anchor's slot 0 is never asked
        marks={placeMarks}
        pileLabel={ring.title}
        locked={locked}
      />
      {!locked && <Button variant="default" onClick={onCheck} disabled={!placed}>Check</Button>}
    </div>
  )
}

/** Mirrors a round: the heading, the big picture and four tiles. */
export function RoundSkeleton() {
  return (
    <div className="grid gap-6" aria-hidden>
      <Skeleton className="h-8 w-64" />
      <Skeleton className="h-20 w-40" />
      <ChoiceGridSkeleton count={4} stretch />
    </div>
  )
}
