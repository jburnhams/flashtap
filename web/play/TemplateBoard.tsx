// Shared renderer for DB-backed `TemplateRoundOut` payloads (`option_match`, `arrangement_match`, and `verifier_check`).
// `option_match` and `arrangement_match` map directly onto `Board`; `verifier_check` dispatches to the matching
// interactive strata-react widget and grades responses via `onCheck` (POST /api/v1/templates/{id}/check).
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { BeatTap, Button, ChartBuilder, ColourMixer, DigitalClock, Field, Input, NumberPyramid, PageHeader, Picture, SetClock, StampGrid, StepSequencer, type ClockTime } from 'strata-react'
import { Board, HowWasIt, Say } from './Board'
import type { Answered, Face, OnAnswered, Round, TemplateRoundOut } from './round'

export type TemplateCheckResult = { correct: boolean; score: number; reason?: string | null }

export type TemplateBoardProps = {
  round: TemplateRoundOut
  onNext: () => void
  onAnswered?: OnAnswered
  onRated?: (v: Face) => Promise<unknown>
  onCheck?: (response: Record<string, unknown>) => Promise<TemplateCheckResult>
  still?: boolean
}

type PyramidStimulus = {
  kind: 'number_pyramid'
  rows: (number | null)[][]
  hidden: [number, number][]
}

const stimObj = (r: TemplateRoundOut): Record<string, unknown> => r.stimulus ?? {}
const stimField = <T,>(stim: Record<string, unknown>, key: string): T | null => (key in stim ? (stim[key] as T) : null)

function asPyramid(stimulus: Record<string, unknown> | undefined): PyramidStimulus | null {
  if (!stimulus || stimulus.kind !== 'number_pyramid') return null
  if (!Array.isArray(stimulus.rows) || !Array.isArray(stimulus.hidden)) return null
  return stimulus as unknown as PyramidStimulus
}

/** Map a DB-backed `TemplateRoundOut` into `Round` so `option_match` and `arrangement_match` reuse `Board`. */
export function templateRoundToRound(r: TemplateRoundOut, still = false): Round {
  const stim = stimObj(r)
  const show = typeof stim.show === 'string' ? stim.show : (r.pictures ?? []).join(' ')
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
    display: stimField<Round['display']>(stim, 'display'),
    clock: stimField<Round['clock']>(stim, 'clock'),
    until: stimField<Round['until']>(stim, 'until'),
    fraction: stimField<Round['fraction']>(stim, 'fraction'),
    drawing: stimField<Round['drawing']>(stim, 'drawing'),
    map: stimField<Round['map']>(stim, 'map'),
    ring: stimField<Round['ring']>(stim, 'ring'),
    chart: stimField<Round['chart']>(stim, 'chart'),
    grid: stimField<Round['grid']>(stim, 'grid'),
    stamps: stimField<Round['stamps']>(stim, 'stamps'),
    mixer: stimField<Round['mixer']>(stim, 'mixer'),
    experiment: stimField<Round['experiment']>(stim, 'experiment'),
    beat: stimField<Round['beat']>(stim, 'beat'),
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
      group: null,
      plates: null,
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
      picture: p.picture ?? p.label,
      word: p.word,
      takes: p.takes,
      holds: p.holds,
    })),
    done_feedback: r.done_feedback,
    tries: r.tries ?? null,
    read_aloud: still ? false : r.read_aloud,
    say_on_hover: r.say_on_hover,
  }
}

function useVerifierTurn(round: TemplateRoundOut, onAnswered: OnAnswered | undefined) {
  const latest = useRef(onAnswered)
  useEffect(() => { latest.current = onAnswered })
  const leftRef = useRef(false)
  const [log] = useState(() => ({
    presented: new Date().toISOString(),
    first: null as { response: Record<string, unknown>; at: string; right: boolean } | null,
    tries: 0,
    sent: false,
  }))
  const [over, setOver] = useState<'right' | 'missed' | null>(null)
  const [checking, setChecking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const ended = useCallback((outcome: Answered['outcome']) => {
    if (log.sent || !log.first) return
    log.sent = true
    latest.current?.(
      { first_answer: { response: log.first.response }, tries: log.tries, outcome, presented_at: log.presented, answered_at: log.first.at },
      log.first.right,
    )
  }, [log])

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
      const verdict = await checkFn(response)
      log.tries += 1
      log.first ??= { response, at: answeredAt, right: verdict.correct }
      if (verdict.correct) {
        setFeedback('That’s right.')
        setOver('right')
        ended('right')
      } else if (round.tries !== null && round.tries !== undefined && log.tries >= round.tries) {
        setFeedback(verdict.reason || 'Not quite yet.')
        setOver('missed')
        ended('missed')
      } else {
        setFeedback(verdict.reason || 'Not quite yet. Have another try.')
        if (leftRef.current) ended('left')
      }
      return verdict.correct
    } catch {
      setError('Could not check that answer.')
      return null
    } finally {
      setChecking(false)
    }
  }

  return { over, checking, error, feedback, submit }
}

type VerifierTurn = ReturnType<typeof useVerifierTurn>

function VerifierShell({ round, turn, onNext, onRated, children }: { round: TemplateRoundOut; turn: VerifierTurn; onNext: () => void; onRated?: (v: Face) => Promise<unknown>; children: ReactNode }) {
  const done = turn.over !== null
  return (
    <section aria-labelledby="prompt" className="grid gap-6">
      <PageHeader
        title={round.prompt}
        actions={<Say text={round.say} verb="Say again" />}
        finding={{
          text: turn.over === 'missed' ? 'Out of tries for this one.' : 'That’s right.',
          hidden: !done,
          action: <Button variant="default" onClick={onNext}>Next</Button>,
        }}
      />
      <p id="prompt" className="sr-only">{round.prompt}</p>
      {children}
      {!done && turn.error && <p role="alert" className="type-body text-center text-danger">{turn.error}</p>}
      {!done && turn.feedback && <p role="status" className="type-body text-center text-muted-foreground">{turn.feedback}</p>}
      {done && onRated && <HowWasIt onRated={onRated} />}
    </section>
  )
}

const cellKey = (row: number, col: number) => `${row},${col}`

function PyramidView({ round, pyramid, onNext, onAnswered, onRated, onCheck }: TemplateBoardProps & { pyramid: PyramidStimulus }) {
  const [raw, setRaw] = useState<Record<string, string>>({})
  const [active, setActive] = useState<[number, number] | null>(() => pyramid.hidden[0] ?? null)
  const [statuses, setStatuses] = useState<Record<string, 'correct' | 'wrong'>>({})
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null

  const values: Record<string, number | undefined> = {}
  for (const [r, c] of pyramid.hidden) {
    const key = cellKey(r, c)
    const text = (raw[key] ?? '').trim()
    if (/^-?\d+$/.test(text)) values[key] = Number(text)
  }
  const allFilled = pyramid.hidden.every(([r, c]) => typeof values[cellKey(r, c)] === 'number')
  const activeKey = active ? cellKey(active[0], active[1]) : null

  const check = async () => {
    const response = { values: pyramid.hidden.map(([r, c]) => values[cellKey(r, c)] as number) }
    const right = await turn.submit(response, onCheck!)
    if (right === null) return
    const nextStatus: 'correct' | 'wrong' = right ? 'correct' : 'wrong'
    setStatuses(Object.fromEntries(pyramid.hidden.map(([r, c]) => [cellKey(r, c), nextStatus])))
  }

  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated}>
      <NumberPyramid
        rows={pyramid.rows}
        values={values}
        statuses={statuses}
        active={done ? null : active}
        onSelectCell={done || turn.checking ? undefined : (r, c) => setActive([r, c])}
        label={round.prompt}
        className="mx-auto w-full max-w-lg"
      />
      {!done && active && activeKey && (
        <div className="mx-auto flex flex-wrap items-end justify-center gap-3">
          <Field label={`Row ${active[0] + 1}, brick ${active[1] + 1}`}>
            <Input
              inputMode="numeric"
              disabled={turn.checking}
              value={raw[activeKey] ?? ''}
              onChange={e => {
                const next = e.target.value
                setRaw(prev => ({ ...prev, [activeKey]: next }))
                setStatuses({})
              }}
            />
          </Field>
          <Button variant="default" disabled={!allFilled || turn.checking || !onCheck} onClick={() => void check()}>Check</Button>
        </div>
      )}
    </VerifierShell>
  )
}

function SetClockVerifier({ round, clock, onNext, onAnswered, onRated, onCheck }: TemplateBoardProps & { clock: NonNullable<Round['clock']> }) {
  const [time, setTime] = useState<ClockTime>({ hours: clock.hours, minutes: clock.minutes })
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated}>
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

function ChartBuilderVerifier({ round, chart, onNext, onAnswered, onRated, onCheck }: TemplateBoardProps & { chart: NonNullable<Round['chart']> }) {
  const [counts, setCounts] = useState<Record<string, number>>({})
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  const pictures = Object.fromEntries(chart.categories.map(c => [c.id, c.picture]))
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated}>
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
          className="w-full max-w-lg"
        />
        {!done && <Button variant="default" disabled={turn.checking || !onCheck} onClick={() => void turn.submit({ counts: chart.categories.map(c => counts[c.id] ?? 0) }, onCheck!)}>Check</Button>}
      </div>
    </VerifierShell>
  )
}

function StampGridVerifier({ round, stamps, onNext, onAnswered, onRated, onCheck }: TemplateBoardProps & { stamps: NonNullable<Round['stamps']> }) {
  const [cells, setCells] = useState<(string | null)[][]>(() => stamps.start.map(row => [...row].map(c => (c === '#' ? stamps.stamp : null))))
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated}>
      <div className="grid justify-items-center gap-4">
        <StampGrid
          label={stamps.title}
          cells={cells}
          onChange={next => setCells(next.map(row => [...row]))}
          stamps={[{ id: stamps.stamp, label: stamps.label, render: <Picture name={stamps.stamp} label="" className="size-7" /> }]}
          mirror={stamps.mirror ?? undefined}
          target={stamps.target.length ? stamps.target.map(row => [...row].map(c => (c === '#' ? stamps.stamp : null))) : undefined}
          locked={done || turn.checking}
          className="w-full max-w-lg"
        />
        {!done && <Button variant="default" disabled={turn.checking || !onCheck} onClick={() => void turn.submit({ grid: cells.map(row => row.map(Boolean)) }, onCheck!)}>Check</Button>}
      </div>
    </VerifierShell>
  )
}

function StepSequencerVerifier({ round, sequencer, onNext, onAnswered, onRated, onCheck }: TemplateBoardProps & { sequencer: NonNullable<Round['sequencer']> }) {
  const [steps, setSteps] = useState<boolean[][]>(() => sequencer.target.map(() => Array.from({ length: sequencer.steps }, () => false)))
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  const pattern = steps.map(row => row.map(on => (on ? '#' : '.')).join('')).join('/')
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated}>
      <div className="grid justify-items-center gap-4">
        <StepSequencer label={sequencer.title} rows={sequencer.rows} steps={steps} onChange={done || turn.checking ? () => undefined : setSteps} className="w-full max-w-lg" />
        {!done && <Button variant="default" disabled={turn.checking || !onCheck} onClick={() => void turn.submit({ pattern }, onCheck!)}>Check</Button>}
      </div>
    </VerifierShell>
  )
}

function ColourMixerVerifier({ round, mixer, onNext, onAnswered, onRated, onCheck }: TemplateBoardProps & { mixer: NonNullable<Round['mixer']> }) {
  const [chosen, setChosen] = useState<string[]>([])
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  const pick = (key: string) => setChosen(now => (now.includes(key) ? now.filter(k => k !== key) : now.length < 2 ? [...now, key] : now))
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated}>
      <div className="grid justify-items-center gap-4">
        <ColourMixer
          label={mixer.title}
          paints={mixer.paints.map(p => ({ key: p.id, label: p.label, css: p.css }))}
          mixes={[]}
          first={chosen[0] ?? null}
          second={chosen[1] ?? null}
          onPick={done || turn.checking ? () => undefined : pick}
          noMix="Press Check to see what they make."
          className="w-full max-w-lg"
        />
        {!done && <Button variant="default" disabled={chosen.length !== 2 || turn.checking || !onCheck} onClick={() => void turn.submit({ paints: chosen }, onCheck!)}>Check</Button>}
      </div>
    </VerifierShell>
  )
}

function BeatTapVerifier({ round, beat, onNext, onAnswered, onRated, onCheck }: TemplateBoardProps & { beat: NonNullable<Round['beat']> }) {
  const turn = useVerifierTurn(round, onAnswered)
  const [run, setRun] = useState(0)
  const done = turn.over !== null
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated}>
      {!done && (
        <div className="grid justify-items-center gap-4" inert={turn.checking}>
          <BeatTap
            key={run}
            label={beat.title}
            pulse={beat.pulse}
            beats={beat.beats}
            onFinish={taps => {
              setRun(n => n + 1)
              if (onCheck) void turn.submit({ onsets_ms: taps, start_ms: 0 }, onCheck)
            }}
            startLabel="Start"
            tapLabel="Tap"
            className="items-center"
          />
        </div>
      )}
    </VerifierShell>
  )
}

function VerifierFallback({ round, onNext, onAnswered, onRated, onCheck }: TemplateBoardProps) {
  const [answer, setAnswer] = useState('')
  const turn = useVerifierTurn(round, onAnswered)
  const done = turn.over !== null
  return (
    <VerifierShell round={round} turn={turn} onNext={onNext} onRated={onRated}>
      {!done && (
        <div className="mx-auto flex flex-wrap items-end justify-center gap-3">
          <Field label="Answer">
            <Input disabled={turn.checking} value={answer} onChange={e => setAnswer(e.target.value)} />
          </Field>
          <Button variant="default" disabled={!answer.trim() || turn.checking || !onCheck} onClick={() => void turn.submit({ answer: answer.trim() }, onCheck!)}>Check</Button>
        </div>
      )}
    </VerifierShell>
  )
}

export function TemplateBoard(props: TemplateBoardProps) {
  const { round, still = false, onNext, onAnswered, onRated } = props
  const mapped = useMemo(() => templateRoundToRound(round, still), [round, still])
  if (round.scoring === 'verifier_check') {
    const pyramid = asPyramid(round.stimulus)
    if (pyramid) return <PyramidView {...props} pyramid={pyramid} />
    if (mapped.mechanic === 'set_clock' && mapped.clock) return <SetClockVerifier {...props} clock={mapped.clock} />
    if (mapped.mechanic === 'build_chart' && mapped.chart) return <ChartBuilderVerifier {...props} chart={mapped.chart} />
    if (mapped.mechanic === 'stamp_grid' && mapped.stamps) return <StampGridVerifier {...props} stamps={mapped.stamps} />
    if (mapped.mechanic === 'step_pattern' && mapped.sequencer) return <StepSequencerVerifier {...props} sequencer={mapped.sequencer} />
    if (mapped.mechanic === 'mix_paints' && mapped.mixer) return <ColourMixerVerifier {...props} mixer={mapped.mixer} />
    if (mapped.beat) return <BeatTapVerifier {...props} beat={mapped.beat} />
    return <VerifierFallback {...props} />
  }
  return <Board round={mapped} onNext={onNext} onAnswered={onAnswered} onRated={onRated} />
}
