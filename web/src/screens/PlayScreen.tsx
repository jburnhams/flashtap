// The one question, the child's: "What is the answer?" A round is a spoken prompt, perhaps a big
// picture, word or row of things, and an answer the server has checked is one and unmistakable
// (src/flashtap/mechanics.py). Its finding is the prompt itself.
//
// How a round is drawn and answered is the shared play UI (../../play/Board.tsx), which the Flashtap player draws too.
//
// The kind of round lives in the URL (?mode=counting), so a grown-up can bookmark one. It is a select, not a row of
// toggles: thirteen names do not fit.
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
//
// Some way into a session a longer game may be offered before a round (../games.tsx), which the learner can turn down.
import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState, type RefObject } from 'react'
import { Button, ButtonLink, ChoiceGrid, DataView, Done, EmptyState, Field, format, isRefusal, NativeSelect, PageHeader, useLoad, useSearchParam, type Delivery, type Load } from 'strata-react'
import { Board, Demonstrate, FitArea, FitScreen, ForCue, NextAfter, Settle, pickMarks, pictureNode, RoundSkeleton, Rounds, Say, TemplateBoard, type Answered, type Played, type RoundSource, type TemplateRoundOut } from '../../play'
import { answers, hearTake, playStep, activeMode, api, isLesson, isMode, isPlayChoice, keepAttempt, keepPick, keepInk, keepRating, keys, newId, PLAYABLE_MODES, type AttemptIn, type Face, type LearnerRow, type Listed, type Mode, type Next, type OfferOut, type PlayChoice, type Round, type SessionInfo, type Settings } from '../api'
import { canDraw, GameOffer } from '../games'
import { fromSame, NotThisHold } from '../NotThis'
import { useSaidOnce, useVoice } from '../voice'
import { refresh, take } from '../reserve'
import { RunningScore, ScoreRead, Scored, useTally, type Tally } from '../score'
// Around each round the learner hears varied lines with their name (../talk.ts): a cheer in place of "Yes!", another
// go in place of "Try again.", a hello and a word when the kind changes. With nobody playing, the fixed lines.
import { TalkProvider, useTalk } from '../talk'
// Every prompt and answer is said aloud: a learner who cannot read yet still needs the prompt. It is said from the
// recorded clips where they cover it (../voice.ts), else in the browser's UK English voice. A prompt said unasked
// waits for the clips list (`voice.ready`), so the first one is in the same voice as the rest.

export const listedLabels: Record<Listed, string> = {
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
  onset_rime: 'Two bits',
  blend_continuous: 'Blend the sounds',
  robot_blend: 'Robot blend',
  robot_end: 'Robot ending',
  beats_picture: 'Beats to picture',
  find_number: 'Find the number',
  match_number: 'Match the number',
  frames_and_numbers: 'Frames and numbers',
  how_many_more: 'How many more',
  frame_for_number: 'Frame for this number',
  frame_needs: 'Frame that needs more',
  odd_start: 'Odd one out by start',
  oo_sound: 'Long or short oo',
  same_start: 'Same start',
  same_oo: 'Same oo',
  read_er: 'Read the er word',
  er_word_for_picture: 'Er word for the picture',
  th_sound: 'Breathy or voiced th',
  same_th: 'Same th',
  story_answer: 'Hear a story and answer',
  story_heard: 'Heard in the story',
  story_first: 'Which came first',
  story_who: 'Who did it',
  story_truefalse: 'True or false story',
  story_gap: 'Fill the story gap',
  story_fix: 'Fix the story',
  story_clue: 'Which sentence said it',
  story_ordinal: 'Second or third',
  story_feelings: 'How do they feel',
  story_notin: 'Not in the story',
  story_next: 'What happens next',
  story_problem_fix: 'What did they do about it',
  story_change: 'Then and now',
  story_sum: 'How many altogether',
  story_difference: 'How many more',
  find_country: 'Find the country',
  find_continent: 'Find the continent',
  which_country: 'Which is a country',
  which_continent: 'Which is a continent',
  seasons_ring: 'Seasons in a ring',
  life_ring: 'Life cycles',
  make_tally: 'Make a tally',
  make_pictogram: 'Make a pictogram',
  steer_robot: 'Steer the robot',
  robot_commands: 'Commands to the star',
  robot_ends: 'Where does the robot end up',
  robot_where: 'Where does the robot stop',
  make_mirror: 'Make it match',
  mirror_side: "The mirror's side",
  mix_colours: 'Mix two paints',
  mix_makes: 'What do they make',
  predict_float: 'Will it float',
  which_floats: 'Which one floats',
  tap_beat: 'Tap the beat',
  which_steady: 'Which is steady',
  hear_higher: 'Which sound is higher',
  which_higher: 'Which is higher, in words',
  hear_louder: 'Which sound is louder',
  which_louder: 'Which is louder, in words',
  copy_rhythm: 'Copy the rhythm',
  which_rhythm: 'Which rhythm',
  season_after: 'Which season comes next',
  stage_after: 'Which stage comes next',
  story_count: 'How many in the story',
  story_order: 'Story in order',
  story_route: 'Where the story went',
  story_scene: 'Where things were',
  story_compare: 'More in the story',
  story_cause: 'Cause and effect',
  hear_number: 'Hear a number',
  robot_change: 'Robot change',
  robot_capital: 'Robot capital',
  double_count: 'Double letters to sounds',
  robot_bits: 'Robot bits',
  which_word: 'Which word',
  sound_position: 'Last and middle sound',
  beats: 'Beats',
  change_sound: 'Change a sound',
  capital_sound: 'Capital sound',
  letter_name: 'Letter name',
  next_letter: 'Next letter',
  robot_letter_name: 'Robot letter name',
  robot_alphabet: 'Robot alphabet',
  double_letters: 'Double letters',
  digraph_sounds: 'Digraph sounds',
  long_vowel_sounds: 'Long vowel sounds',
  r_vowel_sounds: 'ar or ur sounds',
  diphthong_sounds: 'ow and oi sounds',
  centring_sounds: 'ear air ure sounds',
  word_with_letters: 'Letters in a word',
  two_sounds_letters: 'Two sounds, one letter',
  robot_digraph: 'Robot digraph',
  robot_vowel_letters: 'Robot vowel letters',
  robot_r_letters: 'Robot ar or ur',
  robot_diphthong: 'Robot ow and oi',
  robot_centring: 'Robot ear air ure',
  robot_word_with: 'Robot letters in a word',
  robot_two_sounds: 'Robot two sounds',
  same_different: 'Same or different',
  rhyme: 'Rhyme',
  count_sounds: 'Count the sounds',
  read_word: 'Read the word',
  tricky_words: 'Tricky words',
  robot_talk: 'Robot talk',
  odd_rhyme: 'Odd one out',
  sounds_picture: 'Sounds to picture',
  word_for_picture: 'Word for the picture',
  missing_word: 'Missing word',
  longer: 'Longer and taller',
  heavier: 'Heavier',
  fuller: 'Full and empty',
  find_coin: 'Find the coin',
  worth_more: 'Worth more',
  shapes_3d: '3-D shapes',
  turns: 'Turns',
  how_many_cubes: 'How many cubes',
  which_balance: 'Which balance',
  how_full: 'How full',
  name_coin: 'Name the coin',
  more_pence: 'More pence',
  name_shape_3d: 'Name the shape',
  name_turn: 'Name the turn',
  ten_frame: 'Ten frame: how many',
  rekenrek: 'Rekenrek: how many',
  number_bond: 'Number bond: the missing part',
  next_to: 'Next to',
  left_right: 'Left and right',
  hop: 'Hops along a row',
  name_place: 'Say where it is',
  true_sentence: 'Which is true',
  hop_back: 'Where did it start',
  tally_count: 'Count the tally',
  pictogram_most: 'Which has the most',
  pictogram_read: 'Read the pictogram',
  tens_ones: 'Tens and ones',
  number_line: 'Number line',
  groups_of: 'Groups of',
  blocks_for_number: 'Blocks for a number',
  line_for_number: 'Line for a number',
  groups_sum: 'Add the groups',
  pictogram_count: 'How many pictures',
  tally_for_number: 'Tally for a number',
  sign: 'Which sign',
  which_true: 'Which is true',
  sum_gap: 'Missing in a sum',
  ten_more: 'Ten more, ten less',
  sign_words: 'Sign from words',
  make_balance: 'Make it balance',
  gap_filled: 'Fill the gap',
  ten_apart: 'Ten apart',
  count_none: 'How many, even none',
  two_parts: 'Two parts',
  five_and: 'Five and some more',
  same_number_group: 'Same number',
  empty_frame: 'Find the empty one',
  which_bond: 'Which bond',
  five_frame: 'Which frame',
  same_or_more: 'Same, or more',
  what_next: 'What comes next',
  pay_exactly: 'Pay exactly',
  missing_in_pattern: 'Missing in a pattern',
  coins_total: 'How much are the coins',
  opposite_of: 'Opposite of',
  opposite_heard: 'Opposite from the word',
  order_sizes: 'Put in order by length',
  read_cluster: 'Read a cluster word',
  cluster_word_for_picture: 'Cluster word for the picture',
  count_cluster_sounds: 'Count the cluster sounds',
  cluster_sounds_picture: 'Cluster sounds to picture',
  read_long_word: 'Read a long word',
  long_word_for_picture: 'Long word for the picture',
  spell_word: 'Spell the word',
  spelled_right: 'Spelled right',
  book_parts: 'Parts of a book',
  robot_book: 'Robot book',
  sort_in_two: 'Sort in two',
  next_longer: 'Next longer',
  long_or_short: 'Long or short',
  mixed: 'Mixed',
}

const lessonLabels: Record<string, string> = { detail: 'Which did the lesson say', truefalse: 'True or false lesson', gap: 'Fill the lesson gap', new: 'A new example' }
/** A kind's name: the lesson kinds are one for each lesson skill, so they are named for their sort (lesson_<sort>_<skill>). */
export const modeLabel = (m: Mode | string): string => (isLesson(m as Mode) ? (lessonLabels[m.split('_')[1] as string] ?? m) : listedLabels[m as Listed] ?? m)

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
  const saved = activeMode(settings.mode)
  const fallback: PlayChoice = learner && saved === 'mixed' ? 'next' : saved
  const [mode] = useSearchParam<PlayChoice>('mode', { default: fallback, parse: isPlayChoice })
  const known = learners.status === 'ready' ? learners.data : []
  const playing = known.find(x => x.id === learner) ?? null
  return (
    <NextAfter.Provider value={settings.next_after}>
    <Settle.Provider value={settings.settle_ms}>
    <Scored learner={playing}>
    <FitArea>
      {/* One short row, so the round has the screen (the owner, 2027-01-01): each choice says what it is, and is named for a
        screen reader. */}
      <div className="flex flex-wrap items-center gap-3">
          <NativeSelect aria-label="Kind of round" className="max-w-56 min-w-32 flex-1" param="mode" paramDefault={fallback}>
            <option value="next">Chosen for them</option>
            {PLAYABLE_MODES.map(m => <option key={m} value={m}>{modeLabel(m)}</option>)}
          </NativeSelect>
        <WhoPlays learners={known} failed={learners.status === 'error'} />
        <RunningScore className="ms-auto" />
      </div>
      {mode !== 'next' ? (
        <ScoreRead skeleton={<RoundSkeleton />}><Game key={`${mode}-${playing?.id ?? ''}`} mode={mode} learner={playing} session={playing ? session(playing.id) : ''} rateEvery={settings.rate_every} /></ScoreRead>
      ) : playing ? (
        <ScoreRead skeleton={<RoundSkeleton />}><Planned key={playing.id} learner={playing} /></ScoreRead>
      ) : (
        <EmptyState title="Choose who is playing">Rounds chosen for a learner come from what they have shown, so pick who is playing first, or pick a kind of round.</EmptyState>
      )}
    </FitArea>
    </Scored>
    </Settle.Provider>
    </NextAfter.Provider>
  )
}


/** Who the rounds are recorded for; Nobody records nothing. A failed list still lets the child play, unrecorded. */
function WhoPlays({ learners, failed }: { learners: LearnerRow[]; failed: boolean }) {
  return (
    <>
      <NativeSelect aria-label="Who is playing" className="max-w-56 min-w-32 flex-1" param="learner" paramDefault="">
        <option value="">Nobody (not recorded)</option>
        {learners.map(x => <option key={x.id} value={x.id}>{x.nickname}</option>)}
      </NativeSelect>
      {failed && <p className="type-caption text-muted-foreground">The learners could not be loaded, so these rounds are not recorded.</p>}
    </>
  )
}


/** A fresh round of `mode`, topping up the kept ones; when the server cannot be reached (not when it refuses), a kept one. */
async function freshOrKept(mode: Mode): Promise<Played> {
  try {
    const round = await api.round(mode)
    void refresh(mode, round)
    return { round }
  } catch (e) {
    const round = isRefusal(e) ? null : take(mode)
    if (round) return { round, note: KEPT }
    throw e
  }
}

const KEPT = 'The server can’t be reached, so this round is one kept on this device. Answers are sent when it is back.'

/** Keeps a learner’s answer to send (the shell refreshes the learners’ records whenever one is sent), and counts it on
 * the running score at once, sent or waiting: `right` is the first answer as the round's own key says, which is what
 * the server will judge from the same round. */
function keep(who: LearnerRow, attempt: Omit<AttemptIn, 'learner_id' | 'event_id'>, right: boolean, tally: Tally, after?: string): { id: string; delivered: Promise<Delivery> } {
  const id = newId()
  const delivered = keepAttempt({ ...attempt, event_id: id, learner_id: who.id }, `${who.nickname}, ${modeLabel(attempt.mode)}`, after)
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

/** One round after another in `mode` (the shared play UI's `Rounds`): each Next asks the server for a new one, and a
 * recorded learner's answers are kept for it to judge. Every `rateEvery`th round a recorded learner is asked how it was. */
export function Game({ mode, learner, session, rateEvery, embedded }: { mode: Mode; learner: LearnerRow | null; session: string; rateEvery: number; embedded?: Embedded }) {
  // A fresh round for every visit (a change of kind or of who is playing remounts this Game): a round left
  // half done and shown again with its answers forgotten would let a retry be recorded as a new first answer.
  const [visit] = useState(newId)
  const tally = useTally()
  const source: RoundSource = {
    next: () => freshOrKept(mode),
    answer: learner ? (r, a, right) => keep(learner, { session_id: session, mode: r.mode, version: r.version, content: r.content, choices: r.choices, seed: r.seed, level: r.level, asked: mode, ...a }, right, tally).id : undefined,
    rate: learner ? (id, v) => rate(learner, id, v) : undefined,
    rateEvery,
  }
  return (
    <TalkProvider learner={learner?.id ?? null}>
      <Rounds source={source} visit={keys.round(mode, visit)} onPlayed={embedded?.onPlayed} />
    </TalkProvider>
  )
}

// Which answer each decision got lately, until the outbox sends it: kept beside the outbox so a reload still knows,
// and in memory too for a device that will not store it.
const ANSWERED = 'flashtap-answered'
let answeredMemory: [decision: string, event: string][] = []

function answeredHere(): typeof answeredMemory {
  let stored: typeof answeredMemory = []
  try {
    const read = JSON.parse(localStorage.getItem(ANSWERED) ?? '[]') as unknown[]
    // Only whole pairs: storage can hold what this page never wrote. One that is not a list at all throws here too.
    stored = read.filter(Array.isArray).filter(p => p.length === 2 && p.every(x => typeof x === 'string')) as typeof answeredMemory
  } catch {
    // A list that cannot be read is passed over for the one in memory.
  }
  return [...new Map([...stored, ...answeredMemory])]
}

function keepAnswered(list: typeof answeredMemory): void {
  answeredMemory = list.slice(-20)
  try {
    localStorage.setItem(ANSWERED, JSON.stringify(answeredMemory))
  } catch {
    // No storage: the list lasts as long as the page, as the outbox then does.
  }
}

function sent(decision: string, event: string): void {
  keepAnswered([...answeredHere(), [decision, event]])
}

answers.onSent(item => keepAnswered(answeredHere().filter(([, event]) => event !== item.id)))

/** Whether `decision`'s own answer is still to be sent: one the server takes or refuses is not, whatever else (a face,
 * a drawing, another learner's answer) is still waiting. */
function unsent(decision: string): boolean {
  const { waiting, refused } = answers.snapshot()
  const event = new Map(answeredHere()).get(decision)
  return waiting > 0 && event !== undefined && !refused.some(r => r.id === event)
}

/** Gives the answers waiting one more go, for no longer than Play waits. */
const trySending = () => Promise.race([answers.flush(), new Promise<void>(resolve => { setTimeout(resolve, REPLY_AT_MOST) })])

/** A session the engine plans for `learner`: started once per visit, then one decision after another. */
export function Planned({ learner, embedded }: { learner: LearnerRow; embedded?: Embedded }) {
  const [visit, setVisit] = useState(newId)
  const queryClient = useQueryClient()
  // The server may hand back the round held from before (a refresh, or one made ahead): it is put where its decision
  // would be fetched, so it is on screen with this one request.
  const start = async () => {
    // Answers still waiting go first, so the server does not hand back a round that has been answered here.
    await trySending()
    let s = await api.startSession(learner.id)
    // Handed back a round whose answer is still on its way: try again to send it, then ask again.
    const held = s.resume
    if (held && unsent(held.next.id)) {
      await trySending()
      // Still not taken: kept rounds meanwhile, as when the server is away, rather than the answered one again.
      if (unsent(held.next.id)) {
        queryClient.setQueryData(keys.next(s.id, held.seq + 1), AWAY)
        // A template round has no kind that is kept: the mode is absent, the wait is not.
        return { ...s, waiting: { decision: held.next.id, mode: held.next.round?.mode } }
      }
      s = await api.startSession(learner.id)
    }
    if (s.resume) queryClient.setQueryData(keys.next(s.id, s.resume.seq), s.resume.next)
    return s
  }
  const session = useLoad({ queryKey: keys.session(learner.id, visit), queryFn: start, staleTime: Infinity })
  return (
    <TalkProvider learner={learner.id}>
      <DataView state={session} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={<EmptyState title="No session">The server started none.</EmptyState>}>
        {s => (
          <Demonstrate.Provider value={learner.id}>
            <Decisions key={s.id} session={s} learner={learner} embedded={embedded} onOld={() => setVisit(newId())} />
          </Demonstrate.Provider>
        )}
      </DataView>
    </TalkProvider>
  )
}

/** A session as started, saying so when the round it handed back waits on an answer still to be sent. */
type Waiting = SessionInfo & { waiting?: { decision: string; mode?: Mode } }

/** The engine could not be reached for a decision: Play goes on with kept rounds until it can. */
type Away = { action: 'away' }
const AWAY: Away = { action: 'away' }

/** Decision `seq`, or Away when the server cannot be reached (a refusal is still an error). */
function nextOrAway(session: string, seq: number, games: boolean): Promise<Next | Away> {
  return api.next(session, seq, games).catch((e: unknown) => {
    if (isRefusal(e)) throw e
    return AWAY
  })
}

/** Gives a pick still on the device one more go. False while it is unsent: the server refuses a pick once the next
 * decision has been asked for, and the answer with it, so that decision is not to be asked for yet. */
async function pickSent(decision: string | null): Promise<boolean> {
  if (!decision || !unsent(decision)) return true
  await trySending()
  return !unsent(decision)
}

/** The longest Next waits for the server to take an answer before moving on: it stays queued on the device either way. */
const REPLY_AT_MOST = 2000

/** Decision `seq` of the session, asked for by number so a retry returns the same one; each Next asks for the one after. */
function Decisions({ session, learner, embedded, onOld }: { session: Waiting; learner: LearnerRow; embedded?: Embedded; onOld: () => void }) {
  const [seq, setSeq] = useState((session.resume?.seq ?? 0) + (session.waiting ? 1 : 0))
  const queryClient = useQueryClient()
  // A game may go before a round, on a device that can draw one. Not inside another app: a sitting there is a few rounds.
  const [games] = useState(() => (embedded ? Promise.resolve(false) : canDraw()))
  // The pick from each choice of two, by its decision: its answer is sent after it, and no later decision is asked for
  // while it is unsent. `picked` is the latest decision picked from.
  const picks = useRef(new Map<string, { id: string; seq: number }>())
  const picked = useRef<string | null>(null)
  const decision = useLoad({ queryKey: keys.next(session.id, seq), queryFn: async () => ((await pickSent(picked.current)) ? nextOrAway(session.id, seq, await games) : AWAY), staleTime: Infinity })
  // A pick the server refuses (the choice was answered elsewhere), on its first try or a later one, puts the server's own
  // decision back on screen; what answers that is not to wait on the refused pick.
  useEffect(() => answers.subscribe(() => {
    const refused = new Set(answers.snapshot().refused.map(r => r.id))
    for (const [d, p] of picks.current) {
      if (!refused.has(p.id)) continue
      picks.current.delete(d)
      void queryClient.invalidateQueries({ queryKey: keys.next(session.id, p.seq) })
    }
  }), [queryClient, session.id])
  // The kinds the engine chose this visit, newest first: what Play falls back on while the server is away.
  const [chosen, setChosen] = useState<Mode[]>(session.waiting?.mode ? [session.waiting.mode] : [])
  // The answer and face being sent, if any: the next decision is asked for only once their first try is over, so the
  // engine chooses knowing them; asked too soon, a third miss would not yet show and no break would be offered. A try
  // that found the server away does not hold Play up: the next decision then finds it away too. Nor does one whose
  // reply is slow to come: a request has no time limit of its own, and Next sat on "1" for 18 seconds on one.
  const sending = useRef<Promise<unknown>[]>([])
  // One step for each decision: the count running out and a tap, or two taps, while the reply is still out would
  // otherwise step twice and skip a round nobody saw.
  const leaving = useRef(-1)
  const onward = (by = 1) => {
    if (leaving.current === seq) return false
    leaving.current = seq
    const waited = new Promise(resolve => { setTimeout(resolve, REPLY_AT_MOST) })
    // Waited on once: a later step (Keep playing on a break) must not wait on the same reply again.
    const held = sending.current
    sending.current = []
    void Promise.race([Promise.allSettled(held), waited]).then(() => setSeq(seq + by))
    return true
  }
  // After a grown-up's "Not this": on, and past a round of the same template already fetched for after this one.
  // Keyed by its decision: a dialog left open when Play moves on closes, and cannot withdraw the round after.
  const notThis = (d: Next, name: string) => <NotThisHold key={d.id} decision={d.id} name={name} onDone={() => void past(d)} />
  // The decision after this one may be on its way (`ahead`): its reply is waited for, however long it takes (the
  // screen would only be waiting on the same reply a step later), so a round chosen before the withdrawal is seen
  // here and stepped past, not shown when it lands. A fetch that fails keeps nothing, and the next is asked afresh.
  const fetching = useRef<Promise<unknown>>(Promise.resolve())
  const past = async (d: Next) => {
    await fetching.current
    onward(fromSame(queryClient.getQueryData<Next>(keys.next(session.id, seq + 1)), d) ? 2 : 1)
  }
  const last = useRef('') // the last answer kept: a face is offered only after one
  const tally = useTally()
  // Once the server has the answer, the decision after it is asked for while the learner looks at how they did, so
  // Next has it already. One that fails leaves nothing kept, and Next asks again.
  const ahead = (delivered: Promise<Delivery>) => {
    fetching.current = delivered.then(d => {
      if (d === 'sent') return queryClient.prefetchQuery({ queryKey: keys.next(session.id, seq + 1), queryFn: async () => api.next(session.id, seq + 1, await games), staleTime: Infinity, retry: false })
    })
  }
  const back = (n: Next) => queryClient.setQueryData(keys.next(session.id, n.seq), n)
  // The picked round is shown at once from the offer, which carries it, and the pick is sent behind it.
  const pick = (d: Next, offers: OfferOut[], offer: number) => {
    const o = offers[offer] as OfferOut // the tapped one of those shown
    const id = newId()
    picks.current.set(d.id, { id, seq: d.seq })
    picked.current = d.id
    sending.current = [keepPick(session.id, d.seq, offer, id, `${learner.nickname}, a pick`)]
    sent(d.id, id)
    back({ ...d, picked: offer, round: o.round, template_round: o.template_round, skill: o.skill, skill_title: o.skill_title, why: `${d.why} ${o.why}` })
  }
  const record = (d: Next, r: Round, a: Answered, right: boolean) => {
    const kept = keep(learner, { session_id: session.id, decision_id: d.id, mode: r.mode, version: r.version, content: r.content, choices: r.choices, seed: r.seed, level: r.level, asked: 'next', ...a }, right, tally, picks.current.get(d.id)?.id)
    last.current = kept.id
    sending.current = [kept.delivered]
    sent(d.id, kept.id)
    ahead(kept.delivered)
  }
  const recordTemplate = (d: Next, r: TemplateRoundOut, a: Answered, right: boolean) => {
    const attemptMode = r.candidate_key || r.template_id
    const { ink, ...report } = a
    const kept = keep(learner, { session_id: session.id, decision_id: d.id, mode: attemptMode, version: r.template_version, content: {}, snapshots: r.snapshots, choices: r.choices, seed: r.seed, level: r.level, asked: 'next', ...report }, right, tally, picks.current.get(d.id)?.id)
    if (ink) keepInk(kept.id, ink, `${learner.nickname}, a drawing`)
    last.current = kept.id
    sending.current = [kept.delivered]
    sent(d.id, kept.id)
    ahead(kept.delivered)
  }
  const rated = (v: Face) => {
    const p = rate(learner, last.current, v)
    sending.current = [...sending.current, p]
    return p
  }
  const next = () => { if (onward()) embedded?.onPlayed() }
  return (
    <DataView state={decision} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={<EmptyState title="Nothing chosen">The server chose nothing.</EmptyState>}>
      {d =>
        // A held round from a session whose time was already up: that session ends after it, and a new one starts
        // without saying so. Reached through the old session, so with the server away Play still goes on.
        d.action === 'end' && session.resume?.last && seq > session.resume.seq ? (
          <Over onOver={onOld} />
        ) : d.action === 'away' ? (
          <AwayRounds key={seq} session={session} picked={picked} seq={seq} learner={learner} kinds={chosen} onBack={back} onPlayed={embedded?.onPlayed} />
        ) : d.game ? (
          <GameOffer key={d.game.id} game={d.game} onDone={() => back({ ...d, game: null })} />
        ) : (d.action === 'round' || d.action === 'choice') && d.round ? (
          <div className="grid gap-4">
            <Chosen round={d.round} onChosen={m => setChosen(k => [m, ...k.filter(x => x !== m)])} />
            <ForCue.Provider value={d.cue ?? null}>
              <Board key={`${d.id}-${d.picked}`} round={d.round} onNext={next} onAnswered={(a, right) => record(d, d.round as Round, a, right)} onRated={d.rate ? rated : undefined} />
            </ForCue.Provider>
            <div className="flex items-start justify-between gap-4">
              <p className="type-caption text-muted-foreground">Why this round: {d.why}</p>
              {d.rationale.includes('made_ahead') && notThis(d, modeLabel(d.round.mode))}
            </div>
          </div>
        ) : (d.action === 'round' || d.action === 'choice') && d.template_round ? (
          <div className="grid gap-4">
            <ForCue.Provider value={d.cue ?? null}>
              <TemplateBoard
                key={`${d.id}-${d.picked}`}
                round={d.template_round}
                onCheck={(response, attempt) => api.templateCheck(d.template_round!.template_id, { version: d.template_round!.template_version, level: d.template_round!.level, seed: d.template_round!.seed, response, attempt })}
                onPlay={playStep(d.template_round!)}
                onHear={hearTake(d.template_round!)}
                onNext={next}
                onAnswered={(a, right) => recordTemplate(d, d.template_round!, a, right)}
                onRated={d.rate ? rated : undefined}
              />
            </ForCue.Provider>
            <div className="flex items-start justify-between gap-4">
              <p className="type-caption text-muted-foreground">Why this round: {d.why}</p>
              {d.rationale.includes('made_ahead') && notThis(d, d.template_round.template_id.replaceAll("_", " "))}
            </div>
          </div>
        ) : d.action === 'choice' && d.offers ? (
          <PickOne decision={d} offers={d.offers} onPick={offer => pick(d, d.offers as OfferOut[], offer)} />
        ) : embedded && (d.action === 'break' || d.action === 'end') ? (
          <Over onOver={embedded.onOver} />
        ) : d.action === 'break' ? (
          <BreakOffer decision={d} onContinue={() => onward()} />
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
function AwayRounds({ session, picked, seq, learner, kinds, onBack, onPlayed }: { session: Waiting; picked: RefObject<string | null>; seq: number; learner: LearnerRow; kinds: readonly Mode[]; onBack: (n: Next) => void; onPlayed?: () => void }) {
  const [sitting] = useState(newId)
  const [round, setRound] = useState<Round | null>(() => takeKept(kinds))
  const [asking, setAsking] = useState(false)
  // While the held round's answer is unsent the server is not asked: an old session would end, and each new one
  // would hand the answered round back and count it as another reload.
  const ask = async () => {
    if (session.waiting) {
      await trySending()
      if (unsent(session.waiting.decision)) throw new Error('unsent')
    }
    if (!(await pickSent(picked.current))) throw new Error('unsent')
    return api.next(session.id, seq)
  }
  const again = () => {
    setAsking(true)
    ask().then(onBack, () => {
      setRound(takeKept(kinds))
    }).finally(() => setAsking(false))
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

/** A choice of two: the learner taps the one they want to play next, and it is played at once. */
function PickOne({ decision, offers, onPick }: { decision: Next; offers: OfferOut[]; onPick: (offer: number) => void }) {
  const voice = useVoice()
  const talk = useTalk()
  const [asked] = useState(() => talk.pick()) // one line per offer, kept across re-renders
  const question = `${asked} ${offers.map(o => o.title).join(' or ')}?`
  useSaidOnce(question, v => { v.say(question) })
  return (
    <FitScreen>
    <section aria-labelledby="pick" className="grid gap-6">
      <PageHeader title="Which one next?" actions={<Say text={question} verb="Say again" />} />
      <p id="pick" className="sr-only">{question}</p>
      <ChoiceGrid label="Which one next?" items={offers} itemKey={o => o.mode} itemLabel={o => o.title} renderPicture={o => pictureNode(o.picture)} state={() => 'open'} marks={pickMarks} onChoose={o => onPick(offers.indexOf(o))} size="lg" stretch />
      <p className="type-caption text-muted-foreground">Why two: {decision.why} {offers.map(o => `${o.title}: ${o.why}`).join(' ')}</p>
    </section>
    </FitScreen>
  )
}


/** An offered break: keeping on is the filled button (a break is offered, never forced), stopping ends the session here. */
function BreakOffer({ decision, onContinue }: { decision: Next; onContinue: () => void }) {
  const [stopped, setStopped] = useState(false)
  const voice = useVoice()
  const talk = useTalk()
  const [offer] = useState(() => talk.break())
  useSaidOnce(offer, v => { v.say(offer) })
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
