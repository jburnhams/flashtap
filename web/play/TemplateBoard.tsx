// Shared renderer for DB-backed `TemplateRoundOut` payloads (`option_match`, `arrangement_match`, and `verifier_check`).
// `option_match` and `arrangement_match` map directly onto `Board`; `verifier_check` dispatches to the matching
// interactive strata-react widget and grades responses via `onCheck` (POST /api/v1/templates/{id}/check).
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { BUILT_IN_STIMULUS_KINDS, Button, ChartBuilder, ColourMixer, DigitalClock, ExerciseBoard, Field, Input, MEP_BOARD_KINDS, PageHeader, SetClock, StampGrid, StepSequencer, type ClockTime, type ExerciseStimulus, type ExerciseVerdict, type GameAction, type GameView, type GuessAction, TypingPad, createInkRecorder, largestNumber, useClips, type InkRecorder } from 'strata-react'
import { Picture } from './Picture'
import { Board, CueMark, Say, useFaces, useNextButton } from './Board'
import { PlanBoard, type PlanFrame, type PlanStimulus } from './PlanBoard'
import { FitScreen } from './FitScreen'
import { SaidButtons } from './SaidButtons'
import { useTalk } from './talk'
import { dropQueued, useSaidOnce, useVoice } from './voice'
import type { Answered, Face, OnAnswered, Round, TemplateRoundOut } from './round'

export type TemplateCheckResult = {
  correct: boolean
  score: number
  reason?: string | null
  // What a `strata.maths` board shows beside the verdict (`flashtap.templates.feedback`).
  message?: string | null
  item_statuses?: (string | null)[] | null
  item_messages?: (string | null)[] | null
  highlight?: string[]
  demo?: unknown
  act_out?: unknown
  // A robot's run, to draw before the verdict (`flashtap.robot_plan`).
  frames?: PlanFrame[] | null
}

/** A reason that is words for the learner, not a code ("wrong_item"). */
const sentence = (reason: string | null | undefined) => (reason && !/^[a-z0-9_-]+$/.test(reason) ? reason : '')

// No verdict either way: an open question, or a judge that could not be asked. It is not a try and not a miss.
const UNMARKED = new Set(['answered', 'review'])

const boardVerdict = (result: TemplateCheckResult, feedback: string): ExerciseVerdict => ({
  correct: result.correct,
  score: result.score,
  reason: result.reason,
  feedback,
  item_statuses: result.item_statuses?.map(s => (s === 'correct' || s === 'wrong' ? s : undefined)),
  item_messages: result.item_messages?.map(m => m ?? undefined),
  highlight: result.highlight,
  demo: result.demo ?? undefined,
  act_out: result.act_out ?? undefined,
})

export type TemplateBoardProps = {
  round: TemplateRoundOut
  onNext: () => void
  onAnswered?: OnAnswered
  onRated?: (v: Face) => Promise<unknown>
  /** `attempt` counts this round's checks from 1: a second miss is shown more than a first. */
  onCheck?: (response: Record<string, unknown>, attempt: number) => Promise<TemplateCheckResult>
  /** Steps a `game_engine` round (POST /api/v1/templates/{id}/play). Without it the game's board cannot be played. */
  onPlay?: (events: GameView['events'], action: GameAction | GuessAction) => Promise<{ view: Record<string, unknown> }>
  /** Turns a spoken take into words (POST /api/v1/templates/{id}/hear). Without it a grown-up confirms instead. */
  onHear?: (recording: { wav: Blob }) => Promise<{ text: string; confidence: number } | null>
  still?: boolean
}

const stimObj = (r: TemplateRoundOut): Record<string, unknown> => r.stimulus ?? {}
const stimField = <T,>(stim: Record<string, unknown>, key: string): T | null => (key in stim ? (stim[key] as T) : null)

const BOARD_KINDS = new Set<string>([...BUILT_IN_STIMULUS_KINDS, ...MEP_BOARD_KINDS])

function asExerciseStimulus(stimulus: Record<string, unknown> | undefined): ExerciseStimulus | null {
  if (!stimulus || typeof stimulus.kind !== 'string' || !BOARD_KINDS.has(stimulus.kind)) return null
  if (stimulus.kind === 'number_pyramid' && (!Array.isArray(stimulus.rows) || !Array.isArray(stimulus.hidden))) return null
  if (stimulus.kind === 'bar_model' && !Array.isArray(stimulus.parts)) return null
  if (stimulus.kind === 'column_addition' && !Array.isArray(stimulus.terms)) return null
  if (stimulus.kind === 'comparison_signs' && !Array.isArray(stimulus.values)) return null
  if (stimulus.kind === 'fact_family' && !Array.isArray(stimulus.numbers)) return null
  if (stimulus.kind === 'fraction_shading' && typeof stimulus.cells !== 'number') return null
  if (stimulus.kind === 'missing_equation' && typeof stimulus.op !== 'string') return null
  if (stimulus.kind === 'number_sequence' && (!Array.isArray(stimulus.terms) || !Array.isArray(stimulus.hidden_indices))) return null
  if (stimulus.kind === 'operation_chain' && (!Array.isArray(stimulus.nodes) || !Array.isArray(stimulus.operations))) return null
  return stimulus as ExerciseStimulus
}

/** Map a DB-backed `TemplateRoundOut` into `Round` so `option_match` and `arrangement_match` reuse `Board`. */
export function templateRoundToRound(r: TemplateRoundOut, still = false): Round {
  const stim = stimObj(r)
  // A round about counting shows every item, not the one picture it is made of.
  const show = stim.kind === 'one_to_one_tags' && typeof stim.count === 'number'
    ? Array<string>(stim.count).fill(String(r.pictures?.[0])).join(' ')
    : typeof stim.show === 'string' ? stim.show : (r.pictures ?? []).join(' ')
  return {
    mode: r.template_id as Round['mode'],
    version: r.template_version,
    content: {},
    choices: r.choices,
    seed: r.seed,
    level: r.level,
    mechanic: r.interaction as Round['mechanic'],
    skills: r.skills,
    prompt: r.prompt,
    say: r.say,
    lead: r.lead ?? [],
    hear: r.hear,
    show,
    mark: stimField<string>(stim, 'mark') ?? undefined,
    display: stimField<Round['display']>(stim, 'display'),
    clock: stimField<Round['clock']>(stim, 'clock'),
    until: stimField<Round['until']>(stim, 'until'),
    fraction: stimField<Round['fraction']>(stim, 'fraction'),
    drawing: stimField<Round['drawing']>(stim, 'drawing'),
    map: stimField<Round['map']>(stim, 'map'),
    ring: stimField<Round['ring']>(stim, 'ring'),
    builder: stimField<Round['builder']>(stim, 'builder'),
    chart: stimField<Round['chart']>(stim, 'chart'),
    grid: stimField<Round['grid']>(stim, 'grid'),
    stamps: stimField<Round['stamps']>(stim, 'stamps'),
    mixer: stimField<Round['mixer']>(stim, 'mixer'),
    experiment: stimField<Round['experiment']>(stim, 'experiment'),
    ladder: stimField<Round['ladder']>(stim, 'ladder'),
    sequencer: stimField<Round['sequencer']>(stim, 'sequencer'),
    run: stimField<string[]>(stim, 'run') ?? [],
    exposure_ms: stimField<number>(stim, 'exposure_ms'),
    peeks: stimField<number>(stim, 'peeks') ?? 0,
    options: (r.options ?? []).map(o => ({
      id: o.id,
      picture: o.picture ?? o.label,
      word: o.word,
      correct: o.correct,
      feedback: o.feedback,
      distractor: o.distractor ?? '',
      reveal: o.reveal ?? '',
      caption: o.caption,
      clock: (o.clock as Round['clock']) ?? null,
      fraction: (o.fraction as Round['fraction']) ?? null,
      drawing: (o.drawing as Round['drawing']) ?? null,
      group: stimField<Record<string, Round['options'][number]['group']>>(stim, 'option_groups')?.[o.id] ?? null,
      plates: stimField<Record<string, string[][]>>(stim, 'option_plates')?.[o.id] ?? null,
    })),
    answer: r.answer ?? '',
    pieces: (r.pieces ?? []).map(p => ({
      id: p.id,
      picture: p.picture ?? p.label,
      word: p.word,
      caption: p.caption,
      drawing: (p.drawing as Round['drawing']) ?? null,
    })),
    places: (r.places ?? []).map(p => ({
      id: p.id,
      picture: p.picture ?? '', // a place with none is drawn as its word, at a word's size
      word: p.word,
      takes: p.takes,
      holds: p.holds,
    })),
    done_feedback: r.done_feedback,
    miss: stimField<string>(stim, 'miss') ?? '',
    tries: r.tries ?? null,
    read_aloud: still ? false : r.read_aloud,
    say_on_hover: r.say_on_hover,
  }
}

function useVerifierTurn(round: TemplateRoundOut, onAnswered: OnAnswered | undefined, recorder?: InkRecorder) {
  const latest = useRef(onAnswered)
  useEffect(() => { latest.current = onAnswered })
  const leftRef = useRef(false)
  const [log] = useState(() => ({
    presented: new Date().toISOString(),
    first: null as { response: Record<string, unknown>; at: string; right: boolean } | null,
    tries: 0,
    sent: false,
  }))
  const [over, setOver] = useState<'right' | 'missed' | 'noted' | null>(null)
  const [checking, setChecking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)
  const [verdict, setVerdict] = useState<ExerciseVerdict | null>(null)
  const [stuck, setStuck] = useState(false)
  // Each result as it comes, the same words twice included: a new object is a new thing to say.
  const [said, setSaid] = useState<{ text: string } | null>(null)
  const tell = (text: string) => { setFeedback(text); setSaid({ text }) }

  const ended = useCallback((outcome: Answered['outcome']) => {
    if (log.sent || !log.first) return
    log.sent = true
    latest.current?.(
      { first_answer: { response: log.first.response }, tries: log.tries, outcome, presented_at: log.presented, answered_at: log.first.at, ...(recorder && { ink: recorder.take() }) },
      log.first.right,
    )
  }, [log, recorder])

  useEffect(() => {
    leftRef.current = false
    return () => {
      leftRef.current = true
      ended('left')
    }
  }, [ended])

  const submit = async (response: Record<string, unknown>, checkFn: NonNullable<TemplateBoardProps['onCheck']>): Promise<boolean | null> => {
    const answeredAt = new Date().toISOString()
    setChecking(true)
    setError(null)
    try {
      const result = await checkFn(response, log.tries + 1)
      setStuck(false)
      if (!result.correct && result.reason && UNMARKED.has(result.reason)) {
        const noted = result.reason === 'answered'
        const msg = result.message || (noted ? 'Thank you. This one is not marked.' : 'Have another go.')
        tell(msg)
        if (noted) {
          setVerdict(boardVerdict(result, msg))
          setOver('noted')
        // The judge could not settle it, and may not next time either: there must be a way on. The board gets no
        // verdict, which would lock it, so the answer can be changed or sent again.
        } else setStuck(true)
        return null
      }
      log.tries += 1
      log.first ??= { response, at: answeredAt, right: result.correct }
      if (result.correct) {
        const msg = 'That’s right.'
        tell(msg)
        setVerdict(boardVerdict(result, msg))
        setOver('right')
        ended('right')
      } else if (round.tries !== null && round.tries !== undefined && log.tries >= round.tries) {
        const msg = result.message || sentence(result.reason) || 'Not quite yet.'
        tell(msg)
        setVerdict(boardVerdict(result, msg))
        setOver('missed')
        ended('missed')
      } else {
        const msg = result.message || sentence(result.reason) || 'Not quite yet. Have another try.'
        tell(msg)
        setVerdict(boardVerdict(result, msg))
        if (leftRef.current) ended('left')
      }
      return result.correct
    } catch {
      setError('Could not check that answer.')
      return null
    } finally {
      setChecking(false)
    }
  }

  return { over, stuck, checking, error, feedback, said, tell, verdict, setVerdict, setFeedback, submit }
}

/** Boards that say something of their own as they open (a story, a turn to answer aloud): the question waits for it. */
const SPEAKS_FIRST = new Set(['word_problem_story', 'spoken_answer', 'rubric'])
/** Boards whose own words are the whole of the speech: a game says its own question and every move. */
const SPEAKS_ALONE = new Set(['game_engine'])

/** What a board says as it opens: the question, and the board's own instruction where it is another sentence. */
function openingWords(round: TemplateRoundOut): string {
  const stim = stimObj(round)
  const say = round.say || round.prompt
  const more = stimField<unknown>(stim, 'instruction') ?? stimField<unknown>(stim, 'prompt')
  const same = (a: string) => a.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
  return typeof more === 'string' && more && same(more) !== same(say) && same(more) !== same(round.prompt) ? `${say} ${more}` : say
}

/** Says a checked round as a built-in one is said: the question as it opens (after the talk's hello), then each
 * result, once whatever the board says of it has ended (the owner, 2027-01-01: these rounds had no voice-over). */
function useVerifierVoice(round: TemplateRoundOut, turn: VerifierTurn, still: boolean) {
  const voice = useVoice()
  const talk = useTalk()
  const latest = useRef({ voice, talk })
  useEffect(() => { latest.current = { voice, talk } })
  const kind = stimField<string>(stimObj(round), 'kind') ?? ''
  // Such a board starts once its own clips are read, a moment after the voice is ready: asked before that, the question
  // was cut off by the story. Its effects run before this one, so by now it is speaking and the question queues.
  const { ready } = useClips()
  const starting = SPEAKS_FIRST.has(kind) && !ready
  useSaidOnce(starting ? null : round, v => {
    if (still || starting || SPEAKS_ALONE.has(kind)) return
    const line = [latest.current.talk.opening(round.template_id), openingWords(round)].filter(Boolean).join(' ')
    if (SPEAKS_FIRST.has(kind)) v.sayAfter(line)
    else v.say(line)
  })
  useEffect(() => dropQueued, [])
  const { over, said } = turn
  useEffect(() => {
    if (!said || still) return
    const { voice: v, talk: t } = latest.current
    if (over === 'right') v.sayAfter(t.right())
    else if (over === 'missed') v.sayAfter([said.text, t.missed()].filter(Boolean).join(' '))
    else if (over === null && !/try again|another (go|try)/i.test(said.text)) v.sayAfter(`${said.text} ${t.retry()}`)
    else v.sayAfter(said.text)
  }, [said, over, still])
}

type VerifierTurn = ReturnType<typeof useVerifierTurn>

function VerifierShell({ round, turn, onNext, onRated, hideFeedback = false, still = false, children }: { round: TemplateRoundOut; turn: VerifierTurn; still?: boolean; onNext: () => void; onRated?: (v: Face) => Promise<unknown>; hideFeedback?: boolean; children: ReactNode }) {
  const done = turn.over !== null
  const voice = useVoice()
  useVerifierVoice(round, turn, still)
  // An unmarked answer logs no attempt, so a face would land on the round before: none is asked for it.
  const faces = useFaces(turn.over === 'noted' ? undefined : onRated, onNext)
  // It moves on by itself as a built-in round does.
  const next = useNextButton(turn.over, faces.leave)
  if (faces.screen) return faces.screen
  return (
    <FitScreen>
    <section aria-labelledby="prompt" className="grid gap-6">
      <PageHeader
        title={round.prompt}
        actions={<><CueMark /><Say text={round.say} verb="Say again" /></>}
        finding={{
          text: turn.over === 'missed' ? 'Out of tries for this one.' : turn.over === 'noted' ? voice.printed(turn.feedback!) : 'That’s right.',
          hidden: !done,
          action: next,
        }}
      />
      <p id="prompt" className="sr-only">{round.prompt}</p>
      {children}
      {!done && turn.error && <p role="alert" className="type-body text-center text-danger">{turn.error}</p>}
      {!hideFeedback && !done && turn.feedback && <p role="status" className="type-body text-center text-muted-foreground">{voice.printed(turn.feedback)}</p>}
      {!done && turn.stuck && <Button className="justify-self-center" variant="outline" onClick={onNext}>Skip this one</Button>}
    </section>
    </FitScreen>
  )
}

/** Boards answered aloud, or that say their own moves. */
const QUIET_BUTTONS = new Set(['spoken_answer', 'game_engine'])

function ExerciseBoardView({ round, stimulus, onNext, onAnswered, onRated, onCheck, onPlay, onHear, still }: TemplateBoardProps & { stimulus: ExerciseStimulus }) {
  // A sheet drawn on by hand keeps its raw strokes, to go with the answer.
  const [recorder] = useState(() => (stimulus.kind === 'pen_canvas' ? createInkRecorder() : undefined))
  const turn = useVerifierTurn(round, onAnswered, recorder)
  const done = turn.over !== null
  // A game's state is its log, held here: the server replays it from the round's seed for every step.
  const [view, setView] = useState<GameView | undefined>(undefined)
  const [playError, setPlayError] = useState<string | null>(null)
  const playing = useRef(false)
  const lastSent = useRef('')
  const latestView = view ?? (stimulus.kind === 'game_engine' ? (stimulus as unknown as { view: GameView }).view : undefined)
  const play = async (action: GameAction | GuessAction) => {
    // One step at a time: a second tap before the answer would be made against a board that has moved on.
    if (playing.current) return
    playing.current = true
    try {
      const next = await onPlay!(latestView!.events, action)
      setView(next.view as unknown as GameView)
      setPlayError(null)
    } catch {
      setPlayError('Could not make that move. Try again.')
    } finally {
      playing.current = false
    }
  }
  const largest = useMemo(() => largestNumber(stimulus), [stimulus])
  // Keep `verdict` intact for board correctness styling while overriding `VerdictNotice`'s fallback copy on completion
  // (until `strata-react` adds `showVerdictNotice?: boolean` on `ExerciseBoard`).
  const shownVerdict = turn.verdict
    ? done
      ? {
          ...turn.verdict,
          feedback: turn.over !== 'right' ? turn.feedback : 'Well done — every part matches.',
        }
      : turn.verdict
    : null
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated} still={still} hideFeedback={!turn.stuck}>
      <SaidButtons on={!still && !done && !QUIET_BUTTONS.has(stimulus.kind)}>
      {/* Whatever has to be typed has its keys on the screen: every round can be done with a mouse alone. */}
      <TypingPad largest={largest}>
      <ExerciseBoard
        stimulus={stimulus}
        recorder={recorder}
        resetKey={`${round.template_id}-${round.template_version}-${round.seed}-${round.level ?? 0}`}
        label={round.prompt}
        headed={round.prompt}
        verdict={shownVerdict}
        disabled={done || turn.checking}
        onChange={() => { if (turn.verdict && !done) turn.setVerdict(null) }}
        recognise={onHear}
        game={stimulus.kind === 'game_engine' && onPlay ? { view: latestView, onAction: action => void play(action) } : undefined}
        onSubmit={onCheck ? response => {
          // A wrong answer checked again unchanged is not another try: what was wrong with it is said again.
          // The answers are compared, as a board whose press is the answer changes and sends it at once, before the
          // change has cleared the verdict here.
          const sent = JSON.stringify(response)
          if (turn.verdict && !done && sent === lastSent.current) turn.tell(turn.feedback!)
          else {
            lastSent.current = sent
            void turn.submit(response as Record<string, unknown>, onCheck)
          }
        } : undefined}
        className="mx-auto w-full"
      />
      </TypingPad>
      </SaidButtons>
      {playError && <p role="alert" className="type-body text-center text-danger">{playError}</p>}
    </VerifierShell>
  )
}

function SetClockVerifier({ round, clock, onNext, onAnswered, onRated, onCheck, still }: TemplateBoardProps & { clock: NonNullable<Round['clock']> }) {
  const [time, setTime] = useState<ClockTime>({ hours: clock.hours, minutes: clock.minutes })
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated} still={still}>
      <div className="grid justify-items-center gap-4">
        <SetClock
          value={time}
          onChange={setTime}
          step={clock.step as number}
          face={clock.face === 'railway' ? 'railway' : 'teaching'}
          numbers={clock.face === 'teaching' ? clock.numbers : undefined}
          minuteNumbers={clock.minute_numbers}
          isDisabled={done || turn.checking}
          className="w-64"
        />
        {(clock.digits || done) && <DigitalClock face="plain" hours={time.hours} minutes={time.minutes} className="w-32" />}
        {!done && <Button variant="default" disabled={turn.checking || !onCheck} onClick={() => void turn.submit({ hours: time.hours, minutes: time.minutes }, onCheck!)}>Check</Button>}
      </div>
    </VerifierShell>
  )
}

function ChartBuilderVerifier({ round, chart, onNext, onAnswered, onRated, onCheck, still }: TemplateBoardProps & { chart: NonNullable<Round['chart']> }) {
  const [counts, setCounts] = useState<Record<string, number>>({})
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  const pictures = Object.fromEntries(chart.categories.map(c => [c.id, c.picture]))
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated} still={still}>
      <div className="grid justify-items-center gap-4">
        <ChartBuilder
          label={chart.title}
          categories={chart.categories.map(({ id, label }) => ({ id, label }))}
          counts={counts}
          onChange={setCounts}
          kind={chart.look}
          renderPicture={c => <Picture name={pictures[c.id]} label="" className="size-7" />}
          max={chart.max}
          locked={done || turn.checking}
          className="w-full max-w-xl"
        />
        {!done && <Button variant="default" disabled={turn.checking || !onCheck} onClick={() => void turn.submit({ counts: chart.categories.map(c => counts[c.id] ?? 0) }, onCheck!)}>Check</Button>}
      </div>
    </VerifierShell>
  )
}

function StampGridVerifier({ round, stamps, onNext, onAnswered, onRated, onCheck, still }: TemplateBoardProps & { stamps: NonNullable<Round['stamps']> }) {
  const [cells, setCells] = useState<(string | null)[][]>(() => stamps.start.map(row => [...row].map(c => (c === '#' ? stamps.stamp : null))))
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated} still={still}>
      <div className="grid justify-items-center gap-4">
        <StampGrid
          label={stamps.title}
          cells={cells}
          onChange={next => setCells(next.map(row => [...row]))}
          stamps={[{ id: stamps.stamp, label: stamps.label, render: <Picture name={stamps.stamp} label="" className="size-7" /> }]}
          mirror={stamps.mirror ?? undefined}
          target={stamps.target.length ? stamps.target.map(row => [...row].map(c => (c === '#' ? stamps.stamp : null))) : undefined}
          locked={done || turn.checking}
          className="w-full max-w-xl"
        />
        {!done && <Button variant="default" disabled={turn.checking || !onCheck} onClick={() => void turn.submit({ grid: cells.map(row => row.map(Boolean)) }, onCheck!)}>Check</Button>}
      </div>
    </VerifierShell>
  )
}

function StepSequencerVerifier({ round, sequencer, onNext, onAnswered, onRated, onCheck, still }: TemplateBoardProps & { sequencer: NonNullable<Round['sequencer']> }) {
  const [steps, setSteps] = useState<boolean[][]>(() => sequencer.target.map(() => Array.from({ length: sequencer.steps }, () => false)))
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  const pattern = steps.map(row => row.map(on => (on ? '#' : '.')).join('')).join('/')
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated} still={still}>
      <div className="grid justify-items-center gap-4">
        <StepSequencer label={sequencer.title} rows={sequencer.rows} steps={steps} onChange={done || turn.checking ? () => undefined : setSteps} className="w-full max-w-xl" />
        {!done && <Button variant="default" disabled={turn.checking || !onCheck} onClick={() => void turn.submit({ pattern }, onCheck!)}>Check</Button>}
      </div>
    </VerifierShell>
  )
}

function ColourMixerVerifier({ round, mixer, onNext, onAnswered, onRated, onCheck, still }: TemplateBoardProps & { mixer: NonNullable<Round['mixer']> }) {
  const [chosen, setChosen] = useState<string[]>([])
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  const pick = (key: string) => setChosen(now => (now.includes(key) ? now.filter(k => k !== key) : now.length < 2 ? [...now, key] : now))
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated} still={still}>
      <div className="grid justify-items-center gap-4">
        <ColourMixer
          label={mixer.title}
          paints={mixer.paints.map(p => ({ key: p.id, label: p.label, css: p.css }))}
          mixes={[]}
          first={chosen[0] ?? null}
          second={chosen[1] ?? null}
          onPick={done || turn.checking ? () => undefined : pick}
          noMix="Press Check to see what they make."
          className="w-full max-w-xl"
        />
        {!done && <Button variant="default" disabled={chosen.length !== 2 || turn.checking || !onCheck} onClick={() => void turn.submit({ paints: chosen }, onCheck!)}>Check</Button>}
      </div>
    </VerifierShell>
  )
}

function PlanVerifier({ round, plan, onNext, onAnswered, onRated, onCheck, still }: TemplateBoardProps & { plan: PlanStimulus }) {
  const turn = useVerifierTurn(round, onAnswered)
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated} still={still}>
      <PlanBoard
        key={`${round.template_id}-${round.template_version}-${round.seed}-${round.level}`}
        plan={plan}
        done={turn.over !== null}
        busy={turn.checking}
        onEdit={() => turn.setFeedback(null)}
        onCheck={onCheck && ((response, play) => void turn.submit(response, async (r, attempt) => {
          const result = await onCheck(r, attempt)
          if (result.frames) await play(result.frames)
          return result
        }))}
      />
    </VerifierShell>
  )
}

function VerifierFallback({ round, onNext, onAnswered, onRated, onCheck, still }: TemplateBoardProps) {
  const [answer, setAnswer] = useState('')
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated} still={still}>
      {!done && (
        <TypingPad>
        <div className="mx-auto flex flex-wrap items-end justify-center gap-3">
          <Field label="Answer">
            <Input disabled={turn.checking} value={answer} onChange={e => setAnswer(e.target.value)} />
          </Field>
          <Button variant="default" disabled={!answer.trim() || turn.checking || !onCheck} onClick={() => void turn.submit({ answer: answer.trim() }, onCheck!)}>Check</Button>
        </div>
        </TypingPad>
      )}
    </VerifierShell>
  )
}

export function TemplateBoard(props: TemplateBoardProps) {
  const { round, still = false, onNext, onAnswered, onRated } = props
  const mapped = useMemo(() => templateRoundToRound(round, still), [round, still])
  if (round.scoring === 'verifier_check') {
    const exercise = asExerciseStimulus(round.stimulus)
    if (exercise) return <ExerciseBoardView {...props} stimulus={exercise} />
    // A drawing to read and tiles to pick from (Compare with the guess): the tiles are a board's, not a text box's.
    if (mapped.mechanic === 'select_one' && mapped.display && mapped.options.length) return <Board round={mapped} onNext={onNext} onAnswered={onAnswered} onRated={onRated} />
    if (mapped.mechanic === 'set_clock' && mapped.clock) return <SetClockVerifier {...props} clock={mapped.clock} />
    if (mapped.mechanic === 'build_chart' && mapped.chart) return <ChartBuilderVerifier {...props} chart={mapped.chart} />
    if (mapped.mechanic === 'stamp_grid' && mapped.stamps) return <StampGridVerifier {...props} stamps={mapped.stamps} />
    if (mapped.mechanic === 'step_pattern' && mapped.sequencer) return <StepSequencerVerifier {...props} sequencer={mapped.sequencer} />
    if (mapped.mechanic === 'mix_paints' && mapped.mixer) return <ColourMixerVerifier {...props} mixer={mapped.mixer} />
    const plan = stimField<PlanStimulus>(stimObj(round), 'plan')
    if (plan) return <PlanVerifier {...props} plan={plan} />
    return <VerifierFallback {...props} />
  }
  return <Board round={mapped} onNext={onNext} onAnswered={onAnswered} onRated={onRated} />
}
