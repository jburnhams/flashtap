// The grown-up's question about one kind or DB-backed template: "Is this ready for a learner?"
// Supports both legacy `Mode` kinds (including syncing with matching `round_templates` rows when present) and DB-only
// templates (showing immutable revisions, step previews, `review_summary`, Verify in `publish` mode, and a Publish
// button gated on verification passing).
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { Button, ButtonLink, DataTable, DataView, EmptyState, Field, type HttpError, format, Input, Metric, MetricStrip, PageHeader, Skeleton, Status, TableSkeleton, TextLink, useLoad, useSearchParam, type Column } from 'strata-react'
import { Board, RoundSkeleton, TemplateBoard } from '../../play'
import { api, isMode, keys, type KindDetail, type KindStatus, type KindStep, type Mode, type Round, type TemplateDetail, type TemplateSummary, type TemplateVersionOut, type VerificationReport } from '../api'

const TEMPLATE_ID = /^[a-z0-9_]+$/

export function KindScreen() {
  const { mode = '' } = useParams()
  if (isMode(mode)) return <LegacyKindLoader mode={mode} />
  if (TEMPLATE_ID.test(mode)) return <TemplateKindLoader id={mode} />
  return <EmptyState title="Not a kind of round">{`“${mode}” is not a kind of round. `}<TextLink to="/kinds">All kinds</TextLink></EmptyState>
}

function LegacyKindLoader({ mode }: { mode: Mode }) {
  const kind = useLoad({ queryKey: keys.kind(mode), queryFn: () => api.kind(mode) })
  return (
    <DataView state={kind} isEmpty={() => false} skeleton={<KindSkeleton />} empty={null}>
      {k => <Kind key={mode} kind={k} />}
    </DataView>
  )
}

function TemplateKindLoader({ id }: { id: string }) {
  const detail = useLoad({ queryKey: keys.template(id), queryFn: () => api.template(id) })
  return (
    <DataView state={detail} isEmpty={() => false} skeleton={<KindSkeleton />} empty={null}>
      {d => <TemplateKind key={id} detail={d} />}
    </DataView>
  )
}

function KindSkeleton() {
  return (
    <div className="grid gap-6" aria-hidden>
      <Skeleton className="h-8 w-64" />
      <RoundSkeleton />
      <TableSkeleton rows={3} columns={6} />
    </div>
  )
}

const pct = (n: number, of: number) => (of ? format.percent(n / of) : format.missing)

const stepColumns: Column<KindStep>[] = [
  { key: 'step', header: 'Step', numeric: true, value: s => s.level, cell: s => format.integer(s.level + 1) },
  { key: 'says', header: 'What it asks', value: s => s.says },
  { key: 'choices', header: 'Choices', numeric: true, value: s => s.choices, cell: s => format.integer(s.choices) },
  { key: 'aids', header: 'Aids taken away', value: s => aids(s), sort: false },
  { key: 'played', header: 'Played', numeric: true, value: s => s.played, cell: s => format.integer(s.played) },
  { key: 'first', header: 'Right first time', numeric: true, value: s => (s.played ? s.first_right / s.played : -1), cell: s => pct(s.first_right, s.played) },
  { key: 'right', header: 'Ended right', numeric: true, value: s => s.right, cell: s => format.integer(s.right) },
  { key: 'missed', header: 'Missed', numeric: true, value: s => s.missed, cell: s => format.integer(s.missed) },
  { key: 'left', header: 'Left', numeric: true, value: s => s.left, cell: s => format.integer(s.left) },
  { key: 'tries', header: 'Tries on average', numeric: true, value: s => s.mean_tries ?? -1, cell: s => (s.mean_tries === null ? format.missing : format.decimal(s.mean_tries)) },
]

/** What a step takes away: the target only said, no tile read out, a brief look and how many looks again. */
function aids(s: KindStep): string {
  const out = [s.heard && 'heard, not shown', s.unaided && 'tiles not read out', s.exposure_ms !== null && `shown ${s.exposure_ms / 1000} s`, s.peeks > 0 && `${format.count(s.peeks, 'look')} again`].filter(Boolean)
  return out.length ? out.join(', ') : format.missing
}

function summarizeReview(summary: Record<string, unknown> | null): string {
  if (!summary) return format.missing
  const mode = String(summary.mode)
  const errors = Number(summary.errors)
  const warnings = Number(summary.warnings)
  return `${summary.ok ? 'Passed' : 'Failed'} (${mode}): ${format.count(errors, 'error')}, ${format.count(warnings, 'warning')}`
}

const versionColumns: Column<TemplateVersionOut>[] = [
  { key: 'version', header: 'Version', numeric: true, value: v => v.version, cell: v => `v${format.integer(v.version)}` },
  { key: 'author', header: 'Author', value: v => (v.author_run_id ? `${v.author} (${v.author_run_id})` : v.author) },
  { key: 'hash', header: 'Content hash', value: v => v.content_hash.slice(0, 12), sort: false },
  { key: 'review', header: 'Review summary', value: v => summarizeReview(v.review_summary), sort: false },
  { key: 'created', header: 'Saved', value: v => v.created_at, cell: v => format.date(v.created_at) },
]

function VerificationPanel({
  versions,
  report,
  latestVersion,
  verifying,
  onVerify,
}: {
  versions: TemplateVersionOut[]
  report: VerificationReport | null
  latestVersion: number
  verifying: boolean
  onVerify: () => void
}) {
  return (
    <section aria-labelledby="template-revisions" className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="template-revisions" className="type-heading">Template revisions</h2>
        <Button variant="outline" disabled={verifying} onClick={onVerify}>
          {verifying ? 'Verifying…' : `Verify v${latestVersion} for publish`}
        </Button>
      </div>
      {report && (
        <div role="status" className="grid gap-2 rounded-surface border border-border p-3 type-body-sm">
          <div className="flex flex-wrap items-center gap-2">
            <Status tone={report.ok ? 'success' : 'danger'}>{report.ok ? 'Ready to publish' : 'Publish blocked'}</Status>
            <span>{`v${latestVersion} (${report.mode}): ${format.count(report.issues.filter(i => i.severity === 'error').length, 'error')}, ${format.count(report.issues.filter(i => i.severity === 'warning').length, 'warning')}`}</span>
          </div>
          {report.issues.length > 0 && (
            <ul className="list-disc pl-5">
              {report.issues.map((issue, idx) => (
                <li key={`${issue.code}-${idx}`}>{`${issue.severity}: ${issue.code} — ${issue.message}`}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      <DataTable caption="Template revisions" columns={versionColumns} rows={versions} rowKey={v => String(v.version)} />
    </section>
  )
}

function useTemplateVerify(id: string, version: number) {
  const [report, setReport] = useState<{ templateId: string; version: number; data: VerificationReport } | null>(null)
  const [verifying, setVerifying] = useState(false)
  const [error, setError] = useState<string | undefined>()
  const verify = async () => {
    setVerifying(true)
    setError(undefined)
    try {
      const data = await api.verifyTemplateVersion(id, version, 'publish')
      setReport({ templateId: id, version, data })
    } catch (e) {
      setError((e as HttpError).reason)
    } finally {
      setVerifying(false)
    }
  }
  const current = report && report.templateId === id && report.version === version ? report.data : null
  return { report: current, verifying, error, verify }
}

function specSteps(detail: TemplateDetail): { label: string }[] {
  const raw = detail.latest?.spec.steps
  return Array.isArray(raw) ? raw.map((s, i) => ({ label: typeof s === 'object' && s !== null && 'label' in s ? String((s as { label: unknown }).label) : `Step ${i + 1}` })) : [{ label: 'Default' }]
}

function specText(detail: TemplateDetail, field: 'title' | 'description', fallback: string): string {
  const val = detail.latest?.spec[field]
  return typeof val === 'string' && val ? val : fallback
}

function TemplateKind({ detail }: { detail: TemplateDetail }) {
  const queryClient = useQueryClient()
  const versions = useLoad({ queryKey: keys.templateVersions(detail.id), queryFn: () => api.templateVersions(detail.id) })
  const steps = specSteps(detail)
  const [chosen, setChosen] = useSearchParam<string>('step', { default: '1' })
  const level = Math.min(Math.max(Math.trunc(Number(chosen)) || 1, 1), steps.length) - 1
  const [seed, setSeed] = useState(1)
  const [note, setNote] = useState(detail.note)
  const [pending, setPending] = useState(false)
  const [refusal, setRefusal] = useState<string | undefined>()
  const check = useTemplateVerify(detail.id, detail.latest_version)
  const preview = useLoad({
    queryKey: keys.templateRound(detail.id, detail.latest_version, level, seed),
    queryFn: ({ signal }: { signal?: AbortSignal }) => api.templateRound(detail.id, { version: detail.latest_version, level, seed }, signal),
  })
  const live = detail.status === 'live'
  const canPublish = check.report !== null && check.report.ok
  const refresh = () => Promise.all([
    queryClient.invalidateQueries({ queryKey: keys.templates }),
    queryClient.invalidateQueries({ queryKey: keys.template(detail.id) }),
    queryClient.invalidateQueries({ queryKey: keys.templateVersions(detail.id) }),
  ])
  const publish = async () => {
    setPending(true)
    setRefusal(undefined)
    try {
      await api.publishTemplate(detail.id, detail.latest_version, note)
      await refresh()
    } catch (e) {
      setRefusal((e as HttpError).reason)
    } finally {
      setPending(false)
    }
  }
  const setStatus = async (status: 'draft' | 'retired') => {
    setPending(true)
    setRefusal(undefined)
    try {
      await api.setTemplateStatus(detail.id, status, note)
      await refresh()
    } catch (e) {
      setRefusal((e as HttpError).reason)
    } finally {
      setPending(false)
    }
  }
  const versionRows = versions.status === 'ready' ? versions.data : []
  const error = refusal ?? check.error
  return (
    <>
      <PageHeader
        title={specText(detail, 'title', detail.id)}
        scope={specText(detail, 'description', `Template ${detail.id}`)}
        finding={{ text: `${detail.status}: latest v${detail.latest_version}${detail.live_version === null ? ', never published' : `, live v${detail.live_version}`}.` }}
        actions={
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Note" error={error}>
              <Input value={note} maxLength={200} onChange={e => setNote(e.target.value)} />
            </Field>
            <Button disabled={pending || !canPublish} onClick={() => void publish()}>Publish</Button>
            {live && <Button variant="outline" disabled={pending} onClick={() => void setStatus('draft')}>Back to draft</Button>}
            {detail.status !== 'retired' && <Button variant="outline" disabled={pending} onClick={() => void setStatus('retired')}>Retire</Button>}
          </div>
        }
      />
      {!live && <p role="status" className="type-body-sm text-warning">Draft: run Verify for publish before publishing so learners can be given this template.</p>}
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Step of difficulty">
        {steps.map((s, idx) => (
          <Button key={s.label} variant={idx === level ? 'default' : 'outline'} aria-pressed={idx === level} onClick={() => { setChosen(String(idx + 1)); setSeed(1) }}>{`Step ${idx + 1}`}</Button>
        ))}
        <Button variant="outline" onClick={() => setSeed(n => n + 1)}>Next question</Button>
      </div>
      <p className="type-caption text-muted-foreground">{`Step ${level + 1} of ${steps.length}: ${steps[level]!.label}. Played here as a learner would play it. Nothing you tap is recorded.`}</p>
      <DataView state={preview} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={null}>
        {r => (
          <TemplateBoard
            key={`${r.template_id}-${r.template_version}-${r.seed}-${level}`}
            round={r}
            onCheck={response => api.templateCheck(r.template_id, { version: r.template_version, level: r.level, seed: r.seed, response })}
            onNext={() => setSeed(n => n + 1)}
          />
        )}
      </DataView>
      <VerificationPanel
        versions={versionRows}
        report={check.report}
        latestVersion={detail.latest_version}
        verifying={check.verifying}
        onVerify={() => void check.verify()}
      />
      <ButtonLink to="/kinds" variant="outline">All kinds</ButtonLink>
    </>
  )
}

function Kind({ kind }: { kind: KindDetail }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [review] = useSearchParam<string>('review', { default: '' })
  const [chosen, setChosen] = useSearchParam<string>('step', { default: '1' })
  const level = Math.min(Math.max(Math.trunc(Number(chosen)) || 1, 1), kind.steps.length) - 1 // a step in a link that is not one is the nearest
  const [seed, setSeed] = useState(1)
  const [note, setNote] = useState(kind.note)
  const round = useLoad({ queryKey: keys.example(kind.mode, level, seed), queryFn: ({ signal }: { signal?: AbortSignal }) => api.example(kind.mode, level, seed, signal) })
  const kinds = useLoad({ queryKey: keys.kinds, queryFn: api.kinds })
  const templates = useLoad({ queryKey: keys.templates, queryFn: api.templates })
  const dbRow: TemplateSummary | null = templates.status === 'ready' ? templates.data.find(t => t.id === kind.mode) ?? null : null
  const dbVersions = useLoad({ queryKey: keys.templateVersions(kind.mode), queryFn: () => api.templateVersions(kind.mode), enabled: dbRow !== null })
  const dbCheck = useTemplateVerify(kind.mode, dbRow?.latest_version ?? 1)
  const live = kind.status === 'live'
  const [refusal, setRefusal] = useState<string | undefined>()
  const [pending, setPending] = useState(false)
  const run = async () => {
    setPending(true)
    setRefusal(undefined)
    try {
      const target = live ? 'draft' : 'live'
      if (dbRow) {
        if (target === 'live') await api.publishTemplate(kind.mode, dbRow.latest_version, note, true)
        else await api.setTemplateStatus(kind.mode, 'draft', note, true)
      } else {
        await api.setKinds([kind.mode], target, note)
      }
    } catch (e) {
      setRefusal((e as HttpError).reason)
    } finally {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: keys.kind(kind.mode) }),
        queryClient.invalidateQueries({ queryKey: keys.kinds }),
        queryClient.invalidateQueries({ queryKey: keys.templates }),
        queryClient.invalidateQueries({ queryKey: keys.template(kind.mode) }),
        queryClient.invalidateQueries({ queryKey: keys.templateVersions(kind.mode) }),
      ])
      setPending(false)
    }
  }
  const templatesReady = templates.status === 'ready'
  const publishBlocked = !templatesReady || (!live && dbRow !== null && !(dbCheck.report !== null && dbCheck.report.ok))
  const change = { error: refusal ?? dbCheck.error, pending, run }
  const all: KindStatus[] = kinds.status === 'ready' ? kinds.data : []
  const drafts = all.filter(k => k.status === 'draft')
  const after = all.slice(all.findIndex(k => k.mode === kind.mode) + 1).find(k => k.status === 'draft')
  return (
    <>
      <PageHeader
        title={kind.name}
        scope={kind.description}
        finding={{ text: `${live ? 'Live' : 'Draft'}: ${kind.played ? `played ${format.count(kind.played, 'time')} by ${format.count(kind.learners, 'learner')}` : 'never played by a learner'}.` }}
        actions={
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Note" error={change.error}>
              <Input value={note} maxLength={200} onChange={e => setNote(e.target.value)} />
            </Field>
            <Button disabled={change.pending || publishBlocked} onClick={() => void change.run()}>{live ? 'Back to draft' : 'Publish'}</Button>
          </div>
        }
      />
      {templates.status === 'error' && (
        <div role="alert" className="flex flex-wrap items-center gap-3 type-body-sm text-danger">
          <span>Could not check whether this kind has a matching DB template.</span>
          <Button variant="outline" onClick={() => void queryClient.invalidateQueries({ queryKey: keys.templates })}>Retry</Button>
        </div>
      )}
      {review && (
        <nav aria-label="Review of drafts" className="flex flex-wrap items-center gap-3 type-body-sm">
          <span>{`${format.count(drafts.length, 'draft')} to review`}</span>
          {after ? <Button variant="outline" onClick={() => void navigate(`/kinds/${after.mode}?review=1`)}>Next draft</Button> : <span className="text-muted-foreground">No more drafts after this one.</span>}
          <TextLink to="/kinds?show=draft">All drafts</TextLink>
        </nav>
      )}
      {!live && <p role="status" className="type-body-sm text-warning">Draft: learners are never given this kind until it is published.</p>}
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Step of difficulty">
        {kind.steps.map(s => (
          <Button key={s.level} variant={s.level === level ? 'default' : 'outline'} aria-pressed={s.level === level} onClick={() => { setChosen(String(s.level + 1)); setSeed(1) }}>{`Step ${s.level + 1}`}</Button>
        ))}
        <Button variant="outline" onClick={() => setSeed(n => n + 1)}>Next question</Button>
      </div>
      <p className="type-caption text-muted-foreground">{`Step ${level + 1} of ${kind.steps.length}: ${kind.steps[level].says}. Played here as a learner would play it. Nothing you tap is recorded.`}</p>
      <DataView state={round} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={null}>
        {r => (
          <div className="grid gap-4">
            <Board key={`${r.mode}-${r.seed}-${level}`} round={r} onNext={() => setSeed(n => n + 1)} />
            <RoundFacts round={r} />
          </div>
        )}
      </DataView>
      {dbRow && (
        <VerificationPanel
          versions={dbVersions.status === 'ready' ? dbVersions.data : []}
          report={dbCheck.report}
          latestVersion={dbRow.latest_version}
          verifying={dbCheck.verifying}
          onVerify={() => void dbCheck.verify()}
        />
      )}
      <section aria-labelledby="kind-about" className="grid gap-3">
        <h2 id="kind-about" className="type-heading">About this kind</h2>
        <MetricStrip label="Play history">
          <Metric label="Played" value={format.integer(kind.played)} />
          <Metric label="Learners" value={format.integer(kind.learners)} />
          <Metric label="Chosen by the engine" value={format.integer(kind.by_engine)} />
          <Metric label="Chosen by hand" value={format.integer(kind.by_hand)} />
        </MetricStrip>
        <dl className="grid gap-x-6 gap-y-1 type-body-sm sm:grid-cols-[max-content_1fr]">
          <Fact name="How it is answered" value={kind.mechanic.replaceAll('_', ' ')} />
          <Fact name="Version" value={String(kind.version)} />
          <Fact name="Skills" value={kind.skills.map(s => `${s.skill} (${s.role})`).join(', ')} />
          <Fact name="Held out" value={kind.held_out ? 'Yes: only checks that a skill carries over' : 'No'} />
          <Fact name="Most choices" value={String(kind.most_choices)} />
          <Fact name="Words read aloud" value={kind.read_aloud ? 'Yes' : 'No'} />
          <Fact name="Said on hover" value={kind.hover ? 'Yes' : 'No'} />
          <Fact name="Cues by step" value={kind.has_cue ? 'Yes' : 'No'} />
          <Fact name="First played" value={kind.first_played ? format.date(kind.first_played) : format.missing} />
          <Fact name="Last played" value={kind.last_played ? format.date(kind.last_played) : format.missing} />
          <Fact name="State" value={kind.changed_at ? `${live ? 'Live' : 'Draft'} since ${format.date(kind.changed_at)}` : live ? 'Live' : 'Draft'} />
        </dl>
      </section>
      <section aria-labelledby="kind-steps" className="grid gap-3">
        <h2 id="kind-steps" className="type-heading">How each step has gone</h2>
        <DataTable caption="Steps of difficulty" columns={stepColumns} rows={kind.steps} rowKey={s => String(s.level)} />
      </section>
      <ButtonLink to="/kinds" variant="outline">All kinds</ButtonLink>
    </>
  )
}

function Fact({ name, value }: { name: string; value: string }) {
  return (
    <>
      <dt className="text-muted-foreground">{name}</dt>
      <dd>{value}</dd>
    </>
  )
}

/** The round on screen, as its own parameters: what rebuilds it exactly, and what it is credited to. */
function RoundFacts({ round }: { round: Round }) {
  const packs = Object.entries(round.content).map(([p, v]) => `${p}@${v}`).join(', ')
  return (
    <details className="type-body-sm">
      <summary className="cursor-pointer type-label">This round’s parameters</summary>
      <dl className="mt-2 grid gap-x-6 gap-y-1 sm:grid-cols-[max-content_1fr]">
        <Fact name="Kind" value={`${round.mode} version ${round.version}`} />
        <Fact name="Seed" value={String(round.seed)} />
        <Fact name="Step" value={String(Number(round.level) + 1)} />
        <Fact name="Choices" value={String(round.choices)} />
        <Fact name="Answered by" value={round.mechanic.replaceAll('_', ' ')} />
        <Fact name="Skills" value={round.skills.map(s => `${s.skill} (${s.role})`).join(', ')} />
        <Fact name="Packs" value={packs} />
        <Fact name="Said" value={round.say} />
      </dl>
    </details>
  )
}
