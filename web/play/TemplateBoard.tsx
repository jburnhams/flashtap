// Shared renderer for DB-backed `TemplateRoundOut` payloads (`option_match`, `arrangement_match`, and `verifier_check`).
// `option_match` and `arrangement_match` map directly onto `Board`; `verifier_check` renders interactive widgets
// (such as `strata-react`'s `NumberPyramid`) and grades responses via `onCheck` (POST /api/v1/templates/{id}/check).
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Button, Field, Input, NumberPyramid, PageHeader } from 'strata-react'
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

function asPyramid(stimulus: Record<string, unknown> | undefined): PyramidStimulus | null {
  if (!stimulus || stimulus.kind !== 'number_pyramid') return null
  if (!Array.isArray(stimulus.rows) || !Array.isArray(stimulus.hidden)) return null
  return stimulus as unknown as PyramidStimulus
}

/** Map a DB-backed `TemplateRoundOut` into `Round` so `option_match` and `arrangement_match` reuse `Board`. */
export function templateRoundToRound(r: TemplateRoundOut, still = false): Round {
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
    show: (r.pictures ?? []).join(' '),
    display: null,
    clock: null,
    until: null,
    fraction: null,
    drawing: null,
    map: null,
    ring: null,
    chart: null,
    grid: null,
    stamps: null,
    mixer: null,
    experiment: null,
    beat: null,
    ladder: null,
    sequencer: null,
    run: [],
    exposure_ms: null,
    peeks: 0,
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

  useEffect(() => () => ended('left'), [ended])

  const submit = async (response: Record<string, unknown>, checkFn: NonNullable<TemplateBoardProps['onCheck']>): Promise<boolean | null> => {
    setChecking(true)
    setError(null)
    try {
      const verdict = await checkFn(response)
      log.tries += 1
      log.first ??= { response, at: new Date().toISOString(), right: verdict.correct }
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

const cellKey = (row: number, col: number) => `${row},${col}`

function PyramidView({
  round,
  pyramid,
  onNext,
  onAnswered,
  onRated,
  onCheck,
}: TemplateBoardProps & { pyramid: PyramidStimulus }) {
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
      <NumberPyramid
        rows={pyramid.rows}
        values={values}
        statuses={statuses}
        active={done ? null : active}
        onSelectCell={done ? undefined : (r, c) => setActive([r, c])}
        label={round.prompt}
        className="mx-auto w-full max-w-lg"
      />
      {!done && active && activeKey && (
        <div className="mx-auto flex flex-wrap items-end justify-center gap-3">
          <Field label={`Row ${active[0] + 1}, brick ${active[1] + 1}`} error={turn.error ?? undefined}>
            <Input
              inputMode="numeric"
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
      {!done && turn.feedback && <p role="status" className="type-body text-center text-muted-foreground">{turn.feedback}</p>}
      {done && onRated && <HowWasIt onRated={onRated} />}
    </section>
  )
}

function VerifierFallback({ round, onNext, onAnswered, onRated, onCheck }: TemplateBoardProps) {
  const [answer, setAnswer] = useState('')
  const turn = useVerifierTurn(round, onAnswered)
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
      {!done && (
        <div className="mx-auto flex flex-wrap items-end justify-center gap-3">
          <Field label="Answer" error={turn.error ?? undefined}>
            <Input value={answer} onChange={e => setAnswer(e.target.value)} />
          </Field>
          <Button variant="default" disabled={!answer.trim() || turn.checking || !onCheck} onClick={() => void turn.submit({ answer: answer.trim() }, onCheck!)}>Check</Button>
        </div>
      )}
      {!done && turn.feedback && <p role="status" className="type-body text-center text-muted-foreground">{turn.feedback}</p>}
      {done && onRated && <HowWasIt onRated={onRated} />}
    </section>
  )
}

export function TemplateBoard(props: TemplateBoardProps) {
  const { round, still = false, onNext, onAnswered, onRated } = props
  const mapped = useMemo(() => templateRoundToRound(round, still), [round, still])
  if (round.scoring === 'verifier_check') {
    const pyramid = asPyramid(round.stimulus)
    return pyramid ? <PyramidView {...props} pyramid={pyramid} /> : <VerifierFallback {...props} />
  }
  return <Board round={mapped} onNext={onNext} onAnswered={onAnswered} onRated={onRated} />
}
