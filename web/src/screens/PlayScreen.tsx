// The one question, the child's: "What is the answer?" A round is a spoken prompt, perhaps a big
// picture, word or row of things, and an answer the server has checked is one and unmistakable
// (src/flashtap/mechanics.py). Its finding is the prompt itself.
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
// With a limit on tries (Settings), running out shows the answer: taps for a one-tap round, checks
// for an arrangement. Once a round is over, Next counts down from three (Settings, `next_after`) and
// the next round comes by itself, so a young learner never has to find the button; a tap on Next goes
// at once. With the three faces asked, the count starts once a face is tapped, so it never takes the
// faces away; untapped, Next waits. The kind of round lives in the URL (?mode=counting), so a
// grown-up can bookmark one. It is a select, not a row of toggles: thirteen names do not fit.
//
// The screen (the owner, 2026-11-27): Play fills the main region, centred with room at the sides (`PLAY_AREA`); the
// tiles, and an arrangement's pieces and places, share the row out between them (`stretch`) and the pictures grow with the screen
// (styles/theme.css), the picture to match a step larger than the tiles' (`picture-lead`). Until a round is answered
// its tiles, or the pieces of an arrangement, pulse one at a time in a random order (`beckon`, strata-react), so a
// learner who does not know what to do sees what to press.
//
// The running score (src/score.tsx; the owner, 2026-11-27, over the spec's "no streak pressure", §11,
// §17): a recorded learner's first answers right and wrong, all time, in green and red above the
// round the whole time they play. There is still no streak.
//
// Who is playing is the second select, also in the URL (?learner=<id>), so "Play as Fox" on the
// Learners screen is a link. With a learner chosen, each round is kept once it ends (or once Next or
// a change of kind leaves it half done) with its first answer, how many tries it took and how it
// ended, and sent to the server, which rebuilds the round and judges the answer itself. With nobody
// chosen nothing is kept.
//
// Offline (spec §14). Answers and faces wait on the device until the server takes them (`answers` in api.ts; the
// Layout shows how many wait, never to the child in words). Play goes on without waiting for them. When a round
// cannot be fetched, Play plays one the server made earlier and the device kept (src/reserve.ts), and says so in one
// quiet line; the answer is judged by the server when it lands, like any other. "Chosen for them" cannot ask the
// engine while the server is away (each decision follows from the answer before it), so Play keeps the learner going
// with kept rounds of the kinds the engine chose this visit, recorded as the device's choice (asked "offline") in a
// sitting of their own, and asks the engine again after each one: once it answers, the session goes on from there.
//
// "Chosen for them" (?mode=next) hands the choice to the adaptive engine (src/flashtap/engine/): Play starts a
// session for the learner and asks for each decision by number, so a reload or a retry gets the same round back. A
// decision is a round (with a line for the grown-up saying why it was chosen), an offered break (keep playing or
// stop), or the end of the session, which the server calls once its rounds or minutes are up. It needs a learner:
// what comes next is chosen from what they have shown.
//
// Engagement, light (spec §11, §12; plan PR 6). Every few rounds (Settings, Sessions) the engine offers a choice of
// two instead of a round: two big picture tiles, their names said aloud, and the learner taps one; the pick is
// theirs and is recorded, then that round is played. And every few rounds the three faces ask how it was, under the
// finished round: optional (Next works without a face), never counted as an answer, never about right or wrong. A
// tile is a picture tile like any other (strata-react's ChoiceGrid), left open: neither a pick nor a face is right
// or wrong. With the grown-up choosing the kind, the faces still come every few rounds for a learner who is recorded.
import { useQueryClient } from '@tanstack/react-query'
import { ArrowRight } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { Button, ButtonLink, cn, isRefusal, ChoiceGrid, Clock, ChoiceGridSkeleton, DigitalClock, FractionShape, isDigitalStyle, SetClock, type ClockTime, DataView, Done, EmptyState, format, Field, Glimpse, NativeSelect, PageHeader, PlaceBoard, SayAgain, SayPicture, Skeleton, useCountdown, useLoad, useSpeaking, ReadAlong, useReadAloud, useSearchParam, type ChoiceState, type Delivery, type Load, type PlaceState } from 'strata-react'
import { api, isMode, isPlayChoice, keepAttempt, keepRating, keys, MODES, newId, PLACE_MECHANICS, type AttemptIn, type Face, type LearnerRow, type Mode, type Next, type OfferOut, type Option, type PlayChoice, type Round, type SessionInfo, type Settings } from '../api'
import { LANG, useVoice } from '../voice'
import { refresh, take } from '../reserve'
import { RunningScore, ScoreRead, Scored, useTally, type Tally } from '../score'
import { arrangedRight, feedback, isWordRun, runSaid, outcome, placeFeedback, placeOutcome, placeRight, solution, type Placement, type Turn } from '../play'
// Around each round the learner hears varied lines with their name (../talk.ts): a cheer in place of "Yes!", another
// go in place of "Try again.", a hello and a word when the kind changes. With nobody playing, the fixed lines.
import { TalkProvider, useTalk } from '../talk'
// Every prompt and answer is said aloud: a learner who cannot read yet still needs the prompt. It is said from the
// recorded clips where they cover it (../voice.ts), else in the browser's UK English voice. A prompt said unasked
// waits for the clips list (`voice.ready`), so the first one is in the same voice as the rest.

export const modeLabels: Record<Mode, string> = {
  same_picture: 'Same animal',
  same_colour: 'Same colour',
  same_shape: 'Same shape',
  same_letter: 'Same letter',
  same_number: 'Same number',
  matching: 'Matching',
  colours: 'Colours',
  shapes: 'Shapes',
  letters: 'Letters',
  counting: 'Counting',
  missing: 'Missing number',
  quick_look: 'Quick look',
  listen: 'Listen',
  give: 'Give a number',
  order: 'Order',
  capitals: 'Capitals',
  sort_sounds: 'Sort by sound',
  sounds: 'Sounds',
  days: 'Days in order',
  missing_day: 'Missing day',
  tomorrow: 'Tomorrow',
  months: 'Months in order',
  missing_month: 'Missing month',
  hear_find: 'Hear and find',
  colour_box: 'Colour box',
  shape_box: 'Shape box',
  which_group: 'Which group',
  quick_dots: 'Quick dots',
  one_more: 'One more, one less',
  biggest: 'Biggest number',
  number_card: 'Number card',
  small_letters: 'Small letters',
  letter_box: 'Letter box',
  same_sound: 'Same first sound',
  first_sounds: 'First sounds',
  picture_twins: 'Animal twins',
  colour_twins: 'Colour twins',
  shape_twins: 'Shape twins',
  letter_twins: 'Letter twins',
  number_twins: 'Number twins',
  first_day: 'First day',
  day_after: 'Day after',
  today: 'Today',
  first_month: 'First month',
  month_after: 'Month after',
  clock_hours: 'O’clock and half past',
  clock_quarters: 'Quarter past and to',
  clock_fives: 'Five minutes',
  read_hours: 'What time: hours',
  read_quarters: 'What time: quarters',
  read_fives: 'What time: five minutes',
  set_hours: 'Set the clock: hours',
  set_quarters: 'Set the clock: quarters',
  set_fives: 'Set the clock: five minutes',
  clock_digits: 'Digital clock',
  clock_minutes: 'To the minute',
  later: 'Later',
  how_long: 'How long',
  time_facts: 'Time facts',
  day_parts: 'Parts of the day',
  day_order: 'The day in order',
  twenty_four: '24-hour clock',
  roman_clock: 'Roman numerals',
  station_hours: 'Station clock: hours',
  station_quarters: 'Station clock: quarters',
  station_fives: 'Station clock: five minutes',
  digits_for_clock: 'Clock to digits',
  read_minutes: 'What time: to the minute',
  earlier: 'Earlier',
  how_long_digits: 'How long: digital',
  facts_back: 'Time facts the other way',
  day_doing: 'What might you be doing',
  day_first: 'First in the day',
  twenty_four_words: '24-hour clock in words',
  roman_number: 'Roman numbers',
  halves: 'Find the half',
  quarters: 'Find the quarter',
  half_of: 'Half of',
  quarter_of: 'A quarter of',
  fair_share: 'Share fairly',
  name_half: 'What part: halves',
  name_quarter: 'What part: quarters',
  half_count: 'Half of: how many',
  quarter_count: 'A quarter of: how many',
  share_count: 'Fair share: how many',
  more_fewer: 'More or fewer',
  bonds_5: 'Bonds to 5',
  bonds_10: 'Bonds to 10',
  doubles: 'Doubles',
  odd_even: 'Odd or even',
  add: 'Add',
  take_away: 'Take away',
  more_or_same: 'More, fewer or the same',
  pairs_5: 'Pairs to 5',
  pairs_10: 'Pairs to 10',
  double_what: 'Double what?',
  find_even: 'Find the even number',
  add_missing: 'Missing number: add',
  take_missing: 'Missing number: take away',
  count_on: 'Count on',
  count_steps: 'Count in steps',
  number_words: 'Number words',
  next_number: 'What comes next',
  count_groups: 'Count the groups',
  word_to_number: 'Word to number',
  sound_talk: 'Sound talk',
  rhyme: 'Rhyme',
  count_sounds: 'Count the sounds',
  read_word: 'Read the word',
  tricky_words: 'Tricky words',
  robot_talk: 'Robot talk',
  odd_rhyme: 'Odd one out',
  sounds_picture: 'Sounds to picture',
  word_for_picture: 'Word for the picture',
  missing_word: 'Missing word',
  mixed: 'Mixed',
}

export function PlayScreen() {
  const settings = useLoad({ queryKey: keys.settings, queryFn: api.settings })
  const learners = useLoad({ queryKey: keys.learners, queryFn: api.learners })
  // One session per learner while this page is open: the server groups the rounds by it.
  const sessions = useRef(new Map<string, string>())
  const session = useCallback((id: string) => {
    let made = sessions.current.get(id)
    if (!made) sessions.current.set(id, (made = newId()))
    return made
  }, [])
  return (
    <DataView state={settings} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={<EmptyState title="No settings">The server sent none.</EmptyState>}>
      {s => <Choices settings={s} learners={learners} session={session} />}
    </DataView>
  )
}

/** The kind of round and who plays, both in the URL so a link or a reload keeps them; the saved kind is the default. */
function Choices({ settings, learners, session }: { settings: Settings; learners: Load<LearnerRow[]>; session: (id: string) => string }) {
  // The selects write the URL themselves (`param`); these read the same params back for the game.
  const [learner] = useSearchParam<string>('learner', { default: '' })
  // With a learner playing and the saved kind left at Mixed, the engine chooses (0.15.0): Mixed draws from every kind,
  // letters and sounds too, so a new learner met "What starts with the letter H?" in their first rounds. Mixed is
  // still there to pick, and a kind the grown-up saved is still the default.
  const fallback: PlayChoice = learner && settings.mode === 'mixed' ? 'next' : settings.mode
  const [mode] = useSearchParam<PlayChoice>('mode', { default: fallback, parse: isPlayChoice })
  const known = learners.status === 'ready' ? learners.data : []
  const playing = known.find(x => x.id === learner) ?? null
  return (
    <NextAfter.Provider value={settings.next_after}>
    <Scored learner={playing}>
    <div className={PLAY_AREA}>
      <div className="flex flex-wrap gap-4">
        <Field label="Kind of round" className="w-full max-w-xs">
          <NativeSelect param="mode" paramDefault={fallback}>
            <option value="next">Chosen for them</option>
            {MODES.map(m => <option key={m} value={m}>{modeLabels[m]}</option>)}
          </NativeSelect>
        </Field>
        <WhoPlays learners={known} recording={playing !== null} failed={learners.status === 'error'} />
        <RunningScore className="ms-auto self-end" />
      </div>
      {mode !== 'next' ? (
        <ScoreRead skeleton={<RoundSkeleton />}><Game key={`${mode}-${playing?.id ?? ''}`} mode={mode} learner={playing} session={playing ? session(playing.id) : ''} rateEvery={settings.rate_every} /></ScoreRead>
      ) : playing ? (
        <ScoreRead skeleton={<RoundSkeleton />}><Planned key={playing.id} learner={playing} /></ScoreRead>
      ) : (
        <EmptyState title="Choose who is playing">Rounds chosen for a learner come from what they have shown, so pick who is playing first, or pick a kind of round.</EmptyState>
      )}
    </div>
    </Scored>
    </NextAfter.Provider>
  )
}

/** Play's own column: the whole width the shell gives it up to a large screen's, centred, with room at the sides
 * (the owner, 2026-11-27: "grow with viewport to fill (tho with extra padding). Centre content"). Break uses it too. */
export const PLAY_AREA = 'mx-auto grid w-full max-w-7xl gap-6 sm:px-6 lg:px-12'

/** Seconds Next counts down before the next round comes by itself (Settings, `next_after`); 0 waits for a tap. */
export const NextAfter = createContext(0)
/** Seconds a quick look counts down before each look (3); a story sets 0 so its screenshot holds still. */
export const LookCount = createContext(3)

/** Who the rounds are recorded for; Nobody records nothing. A failed list still lets the child play, unrecorded. */
function WhoPlays({ learners, recording, failed }: { learners: LearnerRow[]; recording: boolean; failed: boolean }) {
  return (
    <Field label="Who is playing" className="w-full max-w-xs" hint={failed ? 'The learners could not be loaded, so these rounds are not recorded.' : recording ? undefined : 'Nobody: rounds are not recorded.'}>
      <NativeSelect param="learner" paramDefault="">
        <option value="">Nobody</option>
        {learners.map(x => <option key={x.id} value={x.id}>{x.nickname}</option>)}
      </NativeSelect>
    </Field>
  )
}

/** What a round reports once it ends: the rest of an attempt comes from the round and who is playing. */
export type Answered = Pick<AttemptIn, 'first_answer' | 'tries' | 'outcome' | 'presented_at' | 'answered_at'>

/** A round's report, with whether its first answer was right (for the running score; the server judges it again). */
type OnAnswered = (a: Answered, right: boolean) => void

/** A round to play: fresh from the server, or one the device kept for when the server cannot be reached. */
type Played = { round: Round; kept: boolean }

/** A fresh round of `mode`, topping up the kept ones; when the server cannot be reached (not when it refuses), a kept one. */
async function freshOrKept(mode: Mode): Promise<Played> {
  try {
    const round = await api.round(mode)
    void refresh(mode, round)
    return { round, kept: false }
  } catch (e) {
    const round = isRefusal(e) ? null : take(mode)
    if (round) return { round, kept: true }
    throw e
  }
}

const KEPT = 'The server can’t be reached, so this round is one kept on this device. Answers are sent when it is back.'

/** Keeps a learner’s answer to send (the shell refreshes the learners’ records whenever one is sent), and counts it on
 * the running score at once, sent or waiting: `right` is the first answer as the round's own key says, which is what
 * the server will judge from the same round. */
function keep(who: LearnerRow, attempt: Omit<AttemptIn, 'learner_id' | 'event_id'>, right: boolean, tally: Tally): { id: string; delivered: Promise<Delivery> } {
  const id = newId()
  const delivered = keepAttempt({ ...attempt, event_id: id, learner_id: who.id }, `${who.nickname}, ${modeLabels[attempt.mode]}`)
  tally(id, right)
  return { id, delivered }
}

/** Keeps a face for the answer `eventId`; a face the server refused says so under the faces. */
function rate(who: LearnerRow, eventId: string, value: Face): Promise<unknown> {
  return keepRating(eventId, value, `${who.nickname}, a face`).then(d => (d === 'refused' ? Promise.reject(new Error('refused')) : d))
}

/** What a game embedded elsewhere (the Break screen) is told: each round played (on its Next), and the engine ending
 * the sitting (a break offered or the session over), which an embedded game takes as its end instead of asking. */
export type Embedded = { onPlayed: () => void; onOver: () => void }

/** One round after another in `mode`: each Next asks the server for a new one. Every `rateEvery`th round a recorded
 * learner is asked how it was. */
export function Game({ mode, learner, session, rateEvery, embedded }: { mode: Mode; learner: LearnerRow | null; session: string; rateEvery: number; embedded?: Embedded }) {
  const [n, setN] = useState(0)
  const last = useRef('') // the last answer kept: a face is offered only after one
  // A fresh round for every visit (a change of kind or of who is playing remounts this Game): a round left
  // half done and shown again with its answers forgotten would let a retry be recorded as a new first answer.
  const [visit] = useState(newId)
  const round = useLoad({ queryKey: keys.round(mode, visit, n), queryFn: () => freshOrKept(mode), staleTime: Infinity })
  const tally = useTally()
  const record = (who: LearnerRow, r: Round, a: Answered, right: boolean) => {
    last.current = keep(who, { session_id: session, mode: r.mode, version: r.version, content: r.content, choices: r.choices, seed: r.seed, level: r.level, asked: mode, ...a }, right, tally).id
  }
  const asking = learner !== null && rateEvery > 0 && (n + 1) % rateEvery === 0
  return (
    <TalkProvider learner={learner?.id ?? null}>
    <DataView state={round} isEmpty={p => p.round.options.length === 0 && p.round.pieces.length === 0} skeleton={<RoundSkeleton />} empty={<EmptyState title="Nothing to play">The server sent a round with no pictures.</EmptyState>}>
      {({ round: r, kept }) => (
        <div className="grid gap-4">
          <Board key={`${r.mode}-${r.seed}`} round={r} onNext={() => { setN(x => x + 1); embedded?.onPlayed() }} onAnswered={learner ? (a, right) => record(learner, r, a, right) : undefined} onRated={asking && learner ? v => rate(learner, last.current, v) : undefined} />
          {kept && <p className="type-caption text-muted-foreground">{KEPT}</p>}
        </div>
      )}
    </DataView>
    </TalkProvider>
  )
}

/** A session the engine plans for `learner`: started once per visit, then one decision after another. */
export function Planned({ learner, embedded }: { learner: LearnerRow; embedded?: Embedded }) {
  const [visit] = useState(newId)
  const session = useLoad({ queryKey: keys.session(learner.id, visit), queryFn: () => api.startSession(learner.id), staleTime: Infinity })
  return (
    <TalkProvider learner={learner.id}>
      <DataView state={session} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={<EmptyState title="No session">The server started none.</EmptyState>}>
        {s => <Decisions session={s} learner={learner} embedded={embedded} />}
      </DataView>
    </TalkProvider>
  )
}

/** The engine could not be reached for a decision: Play goes on with kept rounds until it can. */
type Away = { action: 'away' }
const AWAY: Away = { action: 'away' }

/** Decision `seq`, or Away when the server cannot be reached (a refusal is still an error). */
function nextOrAway(session: string, seq: number): Promise<Next | Away> {
  return api.next(session, seq).catch((e: unknown) => {
    if (isRefusal(e)) throw e
    return AWAY
  })
}

/** Decision `seq` of the session, asked for by number so a retry returns the same one; each Next asks for the one after. */
function Decisions({ session, learner, embedded }: { session: SessionInfo; learner: LearnerRow; embedded?: Embedded }) {
  const [seq, setSeq] = useState(0)
  const queryClient = useQueryClient()
  const decision = useLoad({ queryKey: keys.next(session.id, seq), queryFn: () => nextOrAway(session.id, seq), staleTime: Infinity })
  // The kinds the engine chose this visit, newest first: what Play falls back on while the server is away.
  const [chosen, setChosen] = useState<Mode[]>([])
  // The answer and face being sent, if any: the next decision is asked for only once their first try is over, so the
  // engine chooses knowing them; asked too soon, a third miss would not yet show and no break would be offered. A try
  // that found the server away does not hold Play up: the next decision then finds it away too.
  const sending = useRef<Promise<unknown>[]>([])
  const onward = () => { void Promise.allSettled(sending.current).then(() => setSeq(n => n + 1)) }
  const last = useRef('') // the last answer kept: a face is offered only after one
  const tally = useTally()
  const record = (d: Next, r: Round, a: Answered, right: boolean) => {
    const kept = keep(learner, { session_id: session.id, decision_id: d.id, mode: r.mode, version: r.version, content: r.content, choices: r.choices, seed: r.seed, level: r.level, asked: 'next', ...a }, right, tally)
    last.current = kept.id
    sending.current = [kept.delivered]
  }
  const rated = (v: Face) => {
    const p = rate(learner, last.current, v)
    sending.current = [...sending.current, p]
    return p
  }
  const back = (n: Next) => queryClient.setQueryData(keys.next(session.id, n.seq), n)
  return (
    <DataView state={decision} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={<EmptyState title="Nothing chosen">The server chose nothing.</EmptyState>}>
      {d =>
        d.action === 'away' ? (
          <AwayRounds key={seq} session={session} seq={seq} learner={learner} kinds={chosen} onBack={back} onPlayed={embedded?.onPlayed} />
        ) : (d.action === 'round' || d.action === 'choice') && d.round ? (
          <div className="grid gap-4">
            <Chosen round={d.round} onChosen={m => setChosen(k => [m, ...k.filter(x => x !== m)])} />
            <Board key={d.id} round={d.round} onNext={() => { onward(); embedded?.onPlayed() }} onAnswered={(a, right) => record(d, d.round as Round, a, right)} onRated={d.rate ? rated : undefined} />
            <p className="type-caption text-muted-foreground">Why this round: {d.why}</p>
          </div>
        ) : d.action === 'choice' && d.offers ? (
          <PickOne decision={d} offers={d.offers} onPicked={back} />
        ) : embedded && (d.action === 'break' || d.action === 'end') ? (
          <Over onOver={embedded.onOver} />
        ) : d.action === 'break' ? (
          <BreakOffer decision={d} onContinue={onward} />
        ) : (
          <SessionOver learner={learner} decision={d} />
        )
      }
    </DataView>
  )
}

/** The engine ended the sitting in an embedded game: told once, drawn by the embedding screen. */
function Over({ onOver }: { onOver: () => void }) {
  const latest = useRef(onOver)
  useEffect(() => { latest.current() }, [])
  return null
}

/** Notes a kind the engine chose and tops up the rounds kept of it, so they are there if the server goes. */
function Chosen({ round, onChosen }: { round: Round; onChosen: (m: Mode) => void }) {
  const latest = useRef(onChosen)
  useEffect(() => { latest.current = onChosen })
  useEffect(() => {
    // A transfer kind (held out of practice, so not among the kinds a grown-up picks) is never kept or played away:
    // rounds of it played offline would be practice, and their answers would pass the check the engine is making.
    if (!isMode(round.mode)) return
    latest.current(round.mode)
    void refresh(round.mode, round)
  }, [round])
  return null
}

/** The first kept round of the kinds the engine chose, newest kind first. */
function takeKept(kinds: readonly Mode[]): Round | null {
  for (const k of kinds) {
    const r = take(k)
    if (r) return r
  }
  return null
}

/**
 * While the engine cannot be reached: kept rounds of the kinds it chose this visit, answered into a sitting of their
 * own as the device's choice (asked "offline", no decision), and after each Next the engine is asked again for the
 * decision Play was waiting for. Once it answers, `onBack` puts that decision on screen and the session goes on.
 */
function AwayRounds({ session, seq, learner, kinds, onBack, onPlayed }: { session: SessionInfo; seq: number; learner: LearnerRow; kinds: readonly Mode[]; onBack: (n: Next) => void; onPlayed?: () => void }) {
  const [sitting] = useState(newId)
  const [round, setRound] = useState<Round | null>(() => takeKept(kinds))
  const [asking, setAsking] = useState(false)
  const again = () => {
    setAsking(true)
    api.next(session.id, seq).then(onBack, () => {
      setAsking(false)
      setRound(takeKept(kinds))
    })
  }
  const tally = useTally()
  const record = (r: Round, a: Answered, right: boolean) => { keep(learner, { session_id: sitting, mode: r.mode, version: r.version, content: r.content, choices: r.choices, seed: r.seed, level: r.level, asked: 'offline', ...a }, right, tally) }
  if (!round)
    return (
      <EmptyState title="No rounds kept on this device" action={<Button variant="default" onClick={again} disabled={asking}>Try the server again</Button>}>
        The server can’t be reached, and the rounds this device keeps for that have all been played. Answers already given are kept here and sent when it is back.
      </EmptyState>
    )
  return (
    <div className="grid gap-4">
      <Board key={`${round.mode}-${round.seed}`} round={round} onNext={() => { again(); onPlayed?.() }} onAnswered={(a, right) => record(round, a, right)} />
      <p className="type-caption text-muted-foreground">{KEPT}</p>
    </div>
  )
}

/** A choice of two: the learner taps the one they want to play next; the server keeps the pick, then it is played. */
function PickOne({ decision, offers, onPicked }: { decision: Next; offers: OfferOut[]; onPicked: (n: Next) => void }) {
  const [failed, setFailed] = useState(false)
  const voice = useVoice()
  const talk = useTalk()
  const [asked] = useState(() => talk.pick()) // one line per offer, kept across re-renders
  const question = `${asked} ${offers.map(o => o.title).join(' or ')}?`
  useEffect(() => { if (voice.ready) voice.say(question) }, [question, voice])
  const choose = (o: OfferOut) => {
    setFailed(false)
    api.pick(decision.session_id, decision.seq, offers.indexOf(o)).then(onPicked, () => setFailed(true))
  }
  return (
    <section aria-labelledby="pick" className="grid gap-6">
      <PageHeader title="Which one next?" actions={<Say text={question} verb="Say again" />} />
      <p id="pick" className="sr-only">{question}</p>
      <ChoiceGrid label="Which one next?" items={offers} itemKey={o => o.mode} itemLabel={o => o.title} renderPicture={o => o.picture} state={() => 'open'} marks={pickMarks} onChoose={choose} size="lg" stretch />
      {failed && <p role="status" className="type-caption text-muted-foreground">That pick did not reach the server: tap one again.</p>}
      <p className="type-caption text-muted-foreground">Why two: {decision.why} {offers.map(o => `${o.title}: ${o.why}`).join(' ')}</p>
    </section>
  )
}

const pickMarks = { wrong: 'Not this one', right: 'Picked', answer: 'Picked' }

const FACES: { value: Face; picture: string; word: string }[] = [
  { value: 1, picture: '\u{1F600}', word: 'Liked it' },
  { value: 0, picture: '\u{1F610}', word: 'It was all right' },
  { value: -1, picture: '\u{1F641}', word: 'Did not like it' },
]

/** The three faces after a round. Optional: Next stays the filled button, and a face can be left untapped. */
function HowWasIt({ onRated }: { onRated: (v: Face) => Promise<unknown> }) {
  const [said, setSaid] = useState<'no' | 'sent' | 'failed'>('no')
  const rate = (v: Face) => {
    setSaid('sent')
    onRated(v).catch(() => setSaid('failed'))
  }
  if (said === 'sent') return <p role="status" className="type-body text-muted-foreground">Thank you.</p>
  return (
    <section aria-labelledby="how" className="grid gap-3">
      <div className="flex items-center gap-2">
        <h2 id="how" className="type-heading">How was that one?</h2>
        <Say text="How was that one?" verb="Say" />
      </div>
      <ChoiceGrid label="How was that one?" items={FACES} itemKey={f => String(f.value)} itemLabel={f => f.word} renderPicture={f => f.picture} state={() => 'open'} marks={pickMarks} onChoose={f => rate(f.value)} stretch />
      {said === 'failed' && <p role="status" className="type-caption text-muted-foreground">That face was not saved.</p>}
    </section>
  )
}

/** An offered break: keeping on is the filled button (a break is offered, never forced), stopping ends the session here. */
function BreakOffer({ decision, onContinue }: { decision: Next; onContinue: () => void }) {
  const [stopped, setStopped] = useState(false)
  const voice = useVoice()
  const talk = useTalk()
  const [offer] = useState(() => talk.break())
  useEffect(() => { if (voice.ready) voice.say(offer) }, [offer, voice])
  if (stopped) return <Done title={`Played ${format.count(decision.rounds_played, 'round')}`} next="Come back later: the next session picks up from these rounds." />
  return (
    <PageHeader
      title="Time for a break?"
      finding={{ text: decision.why, action: <Button variant="default" onClick={onContinue} autoFocus>Keep playing</Button> }}
      actions={<Button onClick={() => setStopped(true)}>Stop for now</Button>}
    />
  )
}

/** The session's end, at its rounds or minutes: what was played and that the next one starts afresh. */
function SessionOver({ learner, decision }: { learner: LearnerRow; decision: Next }) {
  return (
    <Done
      title={`Played ${format.count(decision.rounds_played, 'round')}`}
      next={`${decision.why} The next session picks up from these rounds.`}
      actions={<ButtonLink to={`/learners/${learner.id}`}>See what {learner.nickname} has shown</ButtonLink>}
    />
  )
}

/**
 * Keeps one round's attempt: when it was shown, the first answer and when, and the tries. `ended`
 * reports it once; leaving the round half done (Next is not offered then, but a change of kind or
 * of page is) reports it as left, as long as there was a first answer. The report function is read
 * through a ref, so a new one on each render does not count as leaving.
 */
function useAttempt(report: OnAnswered | undefined) {
  const latest = useRef(report)
  useEffect(() => { latest.current = report })
  // One mutable record per round, made once when the round appears (a lazy state initialiser, not a ref read in render).
  const [log] = useState(() => ({ presented: new Date().toISOString(), first: null as { answer: AttemptIn['first_answer']; at: string; right: boolean } | null, tries: 0, sent: false }))
  const ended = useCallback((outcome: AttemptIn['outcome']) => {
    const x = log
    if (x.sent || !x.first) return
    x.sent = true
    latest.current?.({ first_answer: x.first.answer, tries: x.tries, outcome, presented_at: x.presented, answered_at: x.first.at }, x.first.right)
  }, [log])
  useEffect(() => () => ended('left'), [ended])
  const answered = (answer: AttemptIn['first_answer'], right: boolean) => {
    const x = log
    x.tries += 1
    x.first ??= { answer, at: new Date().toISOString(), right }
  }
  return { answered, ended }
}

/** A face sent through `onRated`, noted so Next can count down once one is tapped. */
function useRated(onRated: ((v: Face) => Promise<unknown>) | undefined) {
  const [done, setDone] = useState(false)
  const rate = onRated && ((v: Face) => {
    setDone(true)
    return onRated(v)
  })
  return { done, rate }
}

/** Say it again, from the clips where they cover it: named by the words it says (a sound by its description). */
function Say({ text, verb }: { text: string; verb: string }) {
  const voice = useVoice()
  return <SayAgain text={voice.words(text)} parts={voice.parts(text)} lang={LANG} verb={verb} />
}

/** A round, answered by a tap or by an arrangement as its mechanic says. */
export function Board({ round, onNext, onAnswered, onRated }: { round: Round; onNext: () => void; onAnswered?: OnAnswered; onRated?: (v: Face) => Promise<unknown> }) {
  const queryClient = useQueryClient()
  const voice = useVoice()
  // The talk is read through a ref: its pools arriving mid-round must not say the prompt again (they wait for the next).
  const latestTalk = useTalk()
  const talk = useRef(latestTalk)
  useEffect(() => { talk.current = latestTalk })
  // Said once per round, when the clips list is known; `voice` changes only then, so a later re-render never repeats it.
  // The talk's opening (a hello, a new kind) is asked for then too, so it moves on only when it is said.
  // Once it has been said (or cut off by a tap), a round whose tiles are words reads them in turn (`useTileReading`).
  const [prompted, setPrompted] = useState<Round | null>(null)
  useEffect(() => {
    if (!voice.ready) return
    const opening = talk.current.opening(round.mode)
    voice.say(opening ? `${opening} ${round.say}` : round.say, () => setPrompted(round))
  }, [round, round.say, round.mode, voice])
  const next = () => {
    // The round just played is not shown again: drop every round, this one too while it is still on
    // screen, so coming back to this kind of round (a new Game, counting from 0) asks the server afresh.
    queryClient.removeQueries({ queryKey: ['round'] })
    onNext()
  }
  const said = prompted === round
  if (round.mechanic === 'set_clock') return <SetTheClock round={round} onNext={next} onAnswered={onAnswered} onRated={onRated} />
  return PLACE_MECHANICS.includes(round.mechanic) ? <Arrange round={round} prompted={said} onNext={next} onAnswered={onAnswered} onRated={onRated} /> : <Choose round={round} prompted={said} onNext={next} onAnswered={onAnswered} onRated={onRated} />
}

/**
 * Reading a round to a learner who may not read yet (0.32.0, the owner, 2026-11-29). After the prompt has been said:
 * - a run with a gap (Missing number's "4 5 ? 7 8", Missing day's names) is read a part at a time, each lit, "missing"
 *   for the gap ("read out as part of question, highlighted in turn"), and the gap then stays lit and pulsing;
 * - a round whose tiles are words or need their names (`read_aloud`: the days and months, the first-sound pictures at
 *   their first steps) reads its tiles in turn, each lit ("speaking them means reading not needed"), and a tile says
 *   its word when a mouse comes over it (`say_on_hover`, which the first-sound pictures keep at every step).
 * One strata-react `useReadAloud` runs through the run and then the tiles. Hover starts only once the prompt is said,
 * so a mouse resting over the board as a round opens does not cut the prompt off. The learner's first tap, move or
 * hover ends the reading for good. A touch has no hover: a tap already says what was tapped.
 */
function useReading(round: Round, tiles: readonly { id: string; word: string }[], prompted: boolean) {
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
  useEffect(() => { if (prompted) start() }, [prompted, start])
  const inRun = read.reading?.startsWith(RUN_KEY) ?? false
  const hover = round.say_on_hover && prompted ? (word: string) => { stop(); voice.say(word) } : undefined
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

/** The heading every round shares: the prompt, Say it again, and once it is over what happened and Next, which counts
 * down to the next round by itself while `onward` (the faces, when asked, hold it until one is tapped). */
function RoundHeader({ round, over, onNext, onward = true }: { round: Round; over: 'right' | 'missed' | null; onNext: () => void; onward?: boolean }) {
  // The count's end waits, on 1, for what is being said (the cheer, a letter's name and sound, the miss reveal) to
  // end: the next round's prompt would cut it off (the owner, 2026-11-29: "the delay should be greatest of countdown
  // and time to say post question speech"). A tap on Next still moves on at once.
  const speaking = useSpeaking()
  const left = useCountdown(over !== null && onward, useContext(NextAfter), onNext, undefined, { hold: speaking })
  return (
    <>
      <PageHeader
        title={round.prompt}
        actions={<Say text={round.say} verb="Say again" />}
        // The count is drawn, not spoken or named: the button stays "Next" to a screen reader and to a test.
        // The finding's room is held from the first tap (hidden, inert), so the board does not drop when "That’s right."
        // and Next appear (the owner, 2026-11-28: "the board should stay constant, just pieces move"). Next is keyed
        // by the outcome, so it mounts, and takes focus, only once the round is over.
        finding={{ text: over === 'missed' ? 'The answer is shown below.' : 'That’s right.', hidden: over === null, action: <Button key={over ?? 'playing'} variant="default" onClick={onNext} autoFocus={over !== null}>Next{left !== null && <span aria-hidden className="tabular-nums" data-countdown>{` ${left}`}</span>}</Button> }}
      />
      <p id="prompt" className="sr-only">{round.prompt}</p>
    </>
  )
}

const marks = { wrong: 'Not this one', right: 'Right', answer: 'This one' }

function Choose({ round, prompted = false, onNext, onAnswered, onRated }: { round: Round; prompted?: boolean; onNext: () => void; onAnswered?: OnAnswered; onRated?: (v: Face) => Promise<unknown> }) {
  const [turn, setTurn] = useState<Turn>({ tapped: [] })
  const [again, setAgain] = useState(0) // a quick look's pictures come back after each wrong tap while it is still playing
  // A quick look takes no answer until its pictures have shown once: a tap during the first 3-2-1 would be a guess at
  // pictures not yet seen, counted as a first answer (Codex on #64).
  const [seen, setSeen] = useState(round.exposure_ms === null)
  const attempt = useAttempt(onAnswered)
  const rated = useRated(onRated)
  const state = outcome(round, turn)
  const done = state !== 'playing'

  // ChoiceGrid draws the state and refuses a second tap on a closed tile; the answer key stays here.
  const tileState = (o: Option): ChoiceState =>
    turn.tapped.includes(o.id) ? (o.correct ? 'right' : 'wrong') : o.correct && done ? 'answer' : 'open'

  const voice = useVoice()
  const talk = useTalk()
  const reading = useReading(round, round.options, prompted)
  const tap = (id: string) => { // only an open tile reaches here: ChoiceGrid closes tapped tiles and, once answered, every tile
    if (!seen) return
    reading.stop()
    const next = { tapped: [...turn.tapped, id] }
    setTurn(next)
    voice.say(feedback(round, next, talk))
    attempt.answered({ option: id }, round.options.some(o => o.id === id && o.correct))
    const after = outcome(round, next)
    if (after !== 'playing') attempt.ended(after)
    else if (round.exposure_ms !== null) setAgain(n => n + 1)
  }

  return (
    <section aria-labelledby="prompt" className="grid gap-6">
      <RoundHeader round={round} over={done ? state : null} onNext={onNext} onward={!rated.rate || rated.done} />
      {(round.show || round.clock || round.fraction) && <Show round={round} again={again} peeks={done ? 0 : round.peeks} onLook={() => setSeen(true)} run={done ? undefined : reading.run} />}
      <ChoiceGrid
        label="Choices"
        items={round.options}
        itemKey={o => o.id}
        itemLabel={o => o.word}
        renderPicture={o => (round.mode === 'more_fewer' ? <GroupView picture={o.picture} /> : tilePicture(o, done))}
        state={tileState}
        marks={marks}
        onChoose={o => tap(o.id)}
        stretch
        beckon={seen}
        renderCaption={round.options.some(o => o.caption) ? o => o.caption : undefined}
        onHover={reading.hover && (o => reading.hover?.(o.word))}
        reading={reading.reading}
      />
      {done && rated.rate && <HowWasIt onRated={rated.rate} />}
    </section>
  )
}

/**
 * A tile's picture: its clock where it has one (Find the clock, 0.33.0), drawn by strata-react's Clock to fill the
 * tile in the round's face, hidden from a screen reader as the tile is already named with the time; else the picture
 * itself. Once the round is over an analogue tile shows its digits under it (0.34.0, the owner: "showing digital times
 * beside the clocks"), so every clock answered is also seen written; not before, where the digits would read the
 * clock for the learner.
 */
function tilePicture(o: Option, over = false) {
  if (o.fraction) return <span aria-hidden className="block w-full"><FractionView fraction={o.fraction} /></span>
  if (o.picture.includes(SHARE_GAP)) return <ShareView picture={o.picture} />
  if (!o.clock) return o.picture
  return <span aria-hidden className="block w-full"><ClockView clock={o.clock} digits={over || o.clock.digits} /></span>
}

/** Between two plates' shares in a Share fairly tile's picture (`GAP` in the server's `kinds/fractions.py`). */
const SHARE_GAP = ' | '

/**
 * A Share fairly tile (0.35.0): each plate's share in a box of its own, side by side, so a learner compares the plates
 * at a glance. Drawn as one wrapping row of pictures with bars between, the shares ran into each other and a plate's
 * things wrapped onto the next line under another plate's. A title-sized picture, not the tile's, so four plates of
 * three fit a phone's tile; the plates spread out where the tile is wider (the tile is a container).
 */
function ShareView({ picture }: { picture: string }) {
  return (
    <span aria-hidden className="flex items-stretch justify-center gap-2 @xs:gap-3">
      {picture.split(SHARE_GAP).map((share, i) => (
        <span key={i} className="flex flex-col items-center justify-center gap-1 rounded-surface border border-border px-2 py-3 type-title @xs:px-4 @xs:py-4">
          {share.split(' ').map((thing, j) => <span key={j}>{thing}</span>)}
        </span>
      ))}
    </span>
  )
}

/** What spreads a More or fewer group out (`WIDE * 2` in the server's `kinds/calculation.py`: two em spaces). */
const SPREAD = '\u2003\u2003'

/**
 * A More or fewer tile (0.36.0): its group as rows of title-sized pictures, packed tight or spread wide. At the tile's
 * own picture size each picture wrapped onto a line of its own, so a spread-out group was only a column like any other
 * and the trap (fewer things taking more room) was gone; title-sized, a bunched group of seven keeps to a line or two
 * and the spread one runs longer. Pictures are cut by grapheme, as one emoji can be more than one code point.
 */
function GroupView({ picture }: { picture: string }) {
  const spread = picture.includes(SPREAD)
  const things = spread ? picture.split(SPREAD) : [...new Intl.Segmenter().segment(picture)].map(g => g.segment)
  return (
    <span aria-hidden className={cn('flex flex-wrap items-center justify-center type-title', spread ? 'gap-x-8 gap-y-2' : 'gap-0')}>
      {things.map((thing, i) => <span key={i}>{thing}</span>)}
    </span>
  )
}

/** Before a picture in a Take away round: that one is taken away (`GONE` in the server's `kinds/calculation.py`). */
const GONE = '\u274C'

/**
 * A Take away round's pictures (0.36.0): every one there was, those taken away faded under a cross, so the learner sees
 * how many there were, how many went and how many are left. Crosses in place of the pictures taken away hid how many
 * there had been, and the sum asks for it first.
 */
function TakeAwayView({ show }: { show: string }) {
  return (
    <div aria-hidden className="type-picture picture-lead flex flex-wrap justify-center justify-self-center gap-x-3">
      {show.split(' ').map((thing, i) =>
        thing.startsWith(GONE) ? (
          <span key={i} className="relative">
            <span className="opacity-40">{thing.slice(GONE.length)}</span>
            <span className="absolute inset-0 text-center">{GONE}</span>
          </span>
        ) : (
          <span key={i}>{thing}</span>
        ),
      )}
    </div>
  )
}

/** Between the two kinds of thing in a More, fewer or the same picture (`WIDE * 3` in `kinds/calculation.py`). */
const KINDS_GAP = '\u2003\u2003\u2003'

/**
 * More, fewer or the same (0.36.0): each kind of thing in a row of its own, one above the other and lined up from the
 * left, so the learner can match them one to one. On one line, the second kind wrapped under the first and the two
 * ran together.
 */
function RowsView({ show }: { show: string }) {
  return (
    <div aria-hidden className="grid justify-self-center gap-2 type-title sm:type-picture">
      {show.split(KINDS_GAP).map((row, i) => (
        <div key={i} className="flex flex-wrap">
          {[...new Intl.Segmenter().segment(row)].map((g, j) => <span key={j}>{g.segment}</span>)}
        </div>
      ))}
    </div>
  )
}

/** Columns for a group in Count the groups: a pair side by side, five in a row, ten as two rows of five (a ten frame). */
const GROUP_COLUMNS: Record<number, string> = { 2: 'grid-cols-2', 5: 'grid-cols-5', 10: 'grid-cols-5' }

/**
 * Count the groups (0.37.0): each group of 2, 5 or 10 in a box of its own, ten as two rows of five, so the learner sees
 * the groups to count in steps and not one long row of things to count in ones. Groups are `SHARE_GAP` apart, as a
 * Share fairly tile's plates are (`GROUP_GAP` in the server's `kinds/counting.py`).
 */
function GroupsView({ show }: { show: string }) {
  return (
    <div aria-hidden className="flex flex-wrap justify-center justify-self-center gap-3 type-title">
      {show.split(SHARE_GAP).map((group, i) => {
        const things = group.split(' ')
        return (
          <div key={i} className={cn('grid gap-1 rounded-surface border border-border p-2', GROUP_COLUMNS[things.length])}>
            {things.map((thing, j) => <span key={j}>{thing}</span>)}
          </div>
        )
      })}
    </div>
  )
}

type RoundFraction = NonNullable<Round['fraction']>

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
function SetTheClock({ round, onNext, onAnswered, onRated }: { round: Round; onNext: () => void; onAnswered?: OnAnswered; onRated?: (v: Face) => Promise<unknown> }) {
  const clock = round.clock as RoundClock // a set clock round always has its clock (mechanics.check)
  const [time, setTime] = useState<ClockTime>({ hours: twelve(clock.hours), minutes: clock.minutes })
  const [turn, setTurn] = useState<Turn>({ tapped: [] })
  const attempt = useAttempt(onAnswered)
  const rated = useRated(onRated)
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
    voice.say(feedback(round, next, talk))
    attempt.answered({ option: showing.id }, showing.correct)
    const after = outcome(round, next)
    if (after === 'missed') { // the hands go to the answer, and its digits show under them
      const colon = right.picture.indexOf(':')
      setTime({ hours: Number(right.picture.slice(0, colon)), minutes: Number(right.picture.slice(colon + 1)) })
    }
    if (after !== 'playing') attempt.ended(after)
  }
  return (
    <section aria-labelledby="prompt" className="grid gap-6">
      <RoundHeader round={round} over={done ? state : null} onNext={onNext} onward={!rated.rate || rated.done} />
      <div className="grid justify-items-center gap-4">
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
      {done && rated.rate && <HowWasIt onRated={rated.rate} />}
    </section>
  )
}

/**
 * The big picture, word or row above the answer, centred and a step larger than the tiles' pictures. A quick look
 * (`exposure_ms`) is a strata-react `Glimpse`: 3, 2, 1, then the pictures for the round's time with a bar emptying under
 * them, then gone with their room kept so the tiles do not jump; back again (counted down and timed) whenever `again`
 * changes, after a wrong tap, and `peeks` times on its Look again button, which goes once used.
 */
function Show({ round, again = 0, peeks = 0, onLook, run }: { round: Round; again?: number; peeks?: number; onLook?: () => void; run?: RunReading }) {
  const voice = useVoice()
  const count = useContext(LookCount)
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
  if (round.mechanic === 'audio_respond') {
    // A round that is heard (a sound on its own, a word): a child taps the big speaker or picture to hear it again,
    // not the small button by the title (the owner, 2026-11-28), so the picture is strata-react's SayPicture. A Sounds
    // round says just its sound (`hear`), as often as it is tapped; the others say their prompt again.
    const text = round.hear || round.say
    const picture = <div className="type-picture picture-lead break-words text-center" aria-hidden>{round.show}</div>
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
  if (round.mode === 'take_away' && round.show) return <TakeAwayView show={round.show} />
  if (round.mode === 'more_or_same') return <RowsView show={round.show} />
  if (round.mode === 'count_groups') return <GroupsView show={round.show} />
  // A sentence to read (Missing word, 0.40.0) at the size of a title: at a picture's size six words fill a phone
  if (round.mode === 'missing_word') return <div className="type-title justify-self-center text-center py-6" aria-hidden>{round.show}</div>
  const picture = <div className="type-picture picture-lead justify-self-center break-words text-center" aria-hidden>{round.show}</div>
  if (round.exposure_ms === null) return picture
  return <Glimpse ms={round.exposure_ms} count={count} again={again} peeks={peeks} gone="The pictures have gone." onLook={onLook}>{picture}</Glimpse>
}

const placeMarks = { held: 'Picked up', right: 'Right', wrong: 'Not yet' }

function Arrange({ round, prompted = false, onNext, onAnswered, onRated }: { round: Round; prompted?: boolean; onNext: () => void; onAnswered?: OnAnswered; onRated?: (v: Face) => Promise<unknown> }) {
  const [placement, setPlacement] = useState<Placement>({})
  const attempt = useAttempt(onAnswered)
  const rated = useRated(onRated)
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

  const reading = useReading(round, round.pieces, prompted)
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
    voice.say(placeFeedback(round, placement, n, talk))
    attempt.answered({ placement: Object.fromEntries(Object.entries(placement).filter((e): e is [string, string] => e[1] !== undefined)) }, arrangedRight(round, placement))
    const after = placeOutcome(round, n, arrangedRight(round, placement))
    if (after !== 'playing') attempt.ended(after)
  }

  // A round where every piece has a place (match each, put in order, sort them all) has a set number of answers, so
  // its Check is greyed out until the pile is empty; where some pieces stay out (give a number, pick out the ones
  // that belong) how many to place is the challenge, so it is ready from the start (the owner, 2026-11-28).
  const everyPiece = round.places.reduce((n, p) => n + p.holds, 0) === round.pieces.length
  return (
    <section aria-labelledby="prompt" className="grid gap-6">
      <RoundHeader round={round} over={done ? state : null} onNext={onNext} onward={!rated.rate || rated.done} />
      {round.show && <Show round={round} />}
      <PlaceBoard
        label="Pictures and places"
        pieces={round.pieces}
        pieceKey={p => p.id}
        pieceLabel={p => p.word}
        renderPiece={p => p.picture}
        places={round.places}
        placeKey={p => p.id}
        placeLabel={p => p.word}
        renderPlace={round.places.some(p => p.picture) ? p => p.picture : undefined}
        placement={shown}
        onMove={move}
        pileLabel="Pictures to place"
        placeState={placeState}
        marks={placeMarks}
        locked={done}
        stretch
        beckon
        limit={p => (round.mechanic === 'sequence' || round.mechanic === 'match_pairs' ? p.holds : Infinity)}
        check={{ label: 'Check', onCheck: check, untilPlaced: everyPiece }}
        renderCaption={round.pieces.some(p => p.caption) ? p => p.caption : undefined}
        onHover={reading.hover && (p => reading.hover?.(p.word))}
        // a place drawn as a word ("second") is said; one drawn as a letter is not, since a letter's name is not its sound
        onHoverPlace={reading.hover && !round.places.some(p => p.picture) ? p => reading.hover?.(p.word) : undefined}
        reading={reading.reading}
      />
      {done && rated.rate && <HowWasIt onRated={rated.rate} />}
    </section>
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
