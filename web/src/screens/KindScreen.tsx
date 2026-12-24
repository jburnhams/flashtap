// The grown-up's question about one kind or DB-backed template: "Is this ready for a learner?"
// Supports both legacy `Mode` kinds (including syncing with matching `round_templates` rows when present) and DB-only
// templates (using shared `TemplatePublishPanel`, `TemplateRevisionList`, and `VerificationReportView` from
// `strata-react` to enforce the human-gated `publish`-mode verification workflow).
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import {
  Button,
  ButtonLink,
  DataTable,
  DataView,
  EmptyState,
  Field,
  type HttpError,
  format,
  Input,
  Metric,
  MetricStrip,
  NativeSelect,
  PageHeader,
  Skeleton,
  TableSkeleton,
  TemplateProvenanceBadge,
  TemplatePublishPanel,
  TemplateRevisionList,
  templateReviewProvenance,
  TextLink,
  VerificationReportView,
  useLoad,
  useSearchParam,
  type Column,
  type TemplateReviewSummary,
  type TemplateRevision,
  type TemplateTrialMeta,
  type VerificationReport as StrataVerificationReport,
} from 'strata-react'
import { Board, RoundSkeleton, TemplateBoard } from '../../play'
import { hearTake, playStep, api, isMode, keys, type KindDetail, type KindStatus, type KindStep, type Mode, type Round, type TemplateDetail, type TemplateSummary, type TemplateVersionOut, type VerdictReason, type VerificationReport } from '../api'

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

function toTemplateRevision(v: TemplateVersionOut): TemplateRevision {
  const raw = v.review_summary
  const review_summary: TemplateReviewSummary | null = raw
    ? {
        ...raw,
        ...(typeof raw.errors === 'number' ? { error_count: raw.errors } : {}),
        ...(typeof raw.warnings === 'number' ? { warning_count: raw.warnings } : {}),
      }
    : null
  return {
    template_id: v.template_id,
    version: v.version,
    content_hash: v.content_hash,
    author: v.author,
    author_run_id: v.author_run_id,
    created_at: v.created_at,
    review_summary,
  }
}

function toStrataReport(report: VerificationReport): StrataVerificationReport {
  return report as StrataVerificationReport
}

function VerificationPanel({
  versions,
  report,
  latestVersion,
  liveVersion,
  trialVersion,
  verifying,
  onVerify,
}: {
  versions: TemplateVersionOut[]
  report: VerificationReport | null
  latestVersion: number
  liveVersion: number | null
  trialVersion: number | null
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
      {report && <VerificationReportView report={toStrataReport(report)} label="Publish verification report" />}
      <TemplateRevisionList
        revisions={versions.map(toTemplateRevision)}
        liveVersion={liveVersion}
        latestVersion={latestVersion}
        trialVersion={trialVersion}
        label="Template revisions"
      />
    </section>
  )
}

// The words strata-agent's own page uses, so a reason reads the same wherever it was picked.
const reasonWords: Record<VerdictReason, string> = {
  '': 'No reason given',
  incorrect: 'Something is wrong',
  unclear: 'Unclear or confusing',
  too_hard: 'Too hard',
  too_easy: 'Too easy',
  looks_wrong: 'Looks wrong',
  off_brief: 'Not what was asked for',
  not_needed: 'Not needed',
  other: 'Something else',
}

/** The quick reason beside the note, asked only of work strata-agent drafted: it is told what became of its draft. */
function ReasonField({ versions, value, disabled, onChange }: { versions: TemplateVersionOut[]; value: VerdictReason; disabled: boolean; onChange: (reason: VerdictReason) => void }) {
  if (!versions.some(v => v.author === 'strata-agent')) return null
  return (
    <Field label="Reason">
      <NativeSelect value={value} disabled={disabled} onChange={e => onChange(e.target.value as VerdictReason)}>
        {Object.entries(reasonWords).map(([reason, words]) => (
          <option key={reason} value={reason}>{words}</option>
        ))}
      </NativeSelect>
    </Field>
  )
}

function useTemplateVerify(id: string) {
  const [report, setReport] = useState<{ templateId: string; version: number; data: VerificationReport } | null>(null)
  const [verifying, setVerifying] = useState(false)
  const [error, setError] = useState<string | undefined>()
  const verify = async (version: number) => {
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
  const forVersion = (version: number) => (report && report.templateId === id && report.version === version ? report.data : null)
  return { forVersion, verifying, error, verify }
}

function specSteps(spec: Record<string, unknown> | undefined): { label: string }[] {
  const raw = spec?.steps
  return Array.isArray(raw) ? raw.map((s, i) => ({ label: typeof s === 'object' && s !== null && 'label' in s ? String((s as { label: unknown }).label) : `Step ${i + 1}` })) : [{ label: 'Default' }]
}

function specText(spec: Record<string, unknown> | undefined, field: 'title' | 'description', fallback: string): string {
  const val = spec?.[field]
  return typeof val === 'string' && val ? val : fallback
}

function TemplateKind({ detail }: { detail: TemplateDetail }) {
  const queryClient = useQueryClient()
  const versions = useLoad({ queryKey: keys.templateVersions(detail.id), queryFn: () => api.templateVersions(detail.id) })
  const [selectedVersion, setSelectedVersion] = useState(detail.latest_version)
  const selectedRev = versions.status === 'ready' ? versions.data.find(v => v.version === selectedVersion) : undefined
  const activeSpec = selectedRev?.spec ?? detail.latest?.spec
  const steps = specSteps(activeSpec)
  const [chosen, setChosen] = useSearchParam<string>('step', { default: '1' })
  const level = Math.min(Math.max(Math.trunc(Number(chosen)) || 1, 1), steps.length) - 1
  const [seed, setSeed] = useState(1)
  const [statusNote, setStatusNote] = useState('')
  const [reason, setReason] = useState<VerdictReason>('') // of the next decision only: each one that is kept clears it
  const [pending, setPending] = useState(false)
  const [refusal, setRefusal] = useState<string | undefined>()
  const check = useTemplateVerify(detail.id)
  const preview = useLoad({
    queryKey: keys.templateRound(detail.id, selectedVersion, level, seed),
    queryFn: ({ signal }: { signal?: AbortSignal }) => api.templateRound(detail.id, { version: selectedVersion, level, seed }, signal),
  })
  const live = detail.status === 'live'
  const activeReport = check.forVersion(selectedVersion)
  const refresh = () => Promise.all([
    queryClient.invalidateQueries({ queryKey: keys.templates }),
    queryClient.invalidateQueries({ queryKey: keys.templateTrials }),
    queryClient.invalidateQueries({ queryKey: keys.template(detail.id) }),
    queryClient.invalidateQueries({ queryKey: keys.templateVersions(detail.id) }),
  ])
  const runTrialOp = async (fn: () => Promise<unknown>) => {
    setPending(true)
    setRefusal(undefined)
    try {
      await fn()
      setReason('')
    } catch (e) {
      const reason = (e as HttpError).reason
      setRefusal(reason)
      throw e
    } finally {
      await refresh()
      setPending(false)
    }
  }
  const publish = async (version: number, note: string) => runTrialOp(() => api.publishTemplate(detail.id, version, note, false, reason))
  const startTrial = async (version: number, note: string) => runTrialOp(() => api.startTemplateTrial(detail.id, version, note))
  const promoteTrial = async (note: string) => runTrialOp(() => api.promoteTemplateTrial(detail.id, note, detail.trial_version, reason))
  const quarantineTrial = async (why: string, note: string) =>
    runTrialOp(() => api.quarantineTemplateTrial(detail.id, why, note, detail.trial_version, reason))
  const rollbackLive = async (version: number, note: string) =>
    runTrialOp(() => api.rollbackTemplateLive(detail.id, version, note, detail.live_version, reason))
  const setStatus = async (status: 'draft' | 'retired') => {
    setPending(true)
    setRefusal(undefined)
    try {
      await api.setTemplateStatus(detail.id, status, statusNote, false, reason)
      setStatusNote('')
      setReason('')
      await refresh()
    } catch (e) {
      setRefusal((e as HttpError).reason)
    } finally {
      setPending(false)
    }
  }
  const revisions = (versions.status === 'ready' ? versions.data : []).map(toTemplateRevision)
  const provenanceSummary =
    selectedRev !== undefined
      ? selectedRev.review_summary
      : (detail.live?.review_summary ?? detail.latest?.review_summary)
  const provenance = templateReviewProvenance(provenanceSummary as TemplateReviewSummary | null | undefined)
  const error = refusal ?? check.error
  return (
    <>
      <PageHeader
        title={specText(activeSpec, 'title', detail.id)}
        scope={specText(activeSpec, 'description', `Template ${detail.id}`)}
        finding={{ text: `${detail.status}: latest v${detail.latest_version}${detail.live_version === null ? ', never published' : `, live v${detail.live_version}`}${detail.trial_version !== null ? `, trial v${detail.trial_version}` : ''}.` }}
        actions={
          <div className="flex flex-wrap items-end gap-2">
            {detail.status !== 'retired' && versions.status === 'ready' && <ReasonField versions={versions.data} value={reason} disabled={pending} onChange={setReason} />}
            {detail.status !== 'retired' && (
              <Field label="Status note">
                <Input value={statusNote} maxLength={200} onChange={e => setStatusNote(e.target.value)} placeholder="Reason for status change" />
              </Field>
            )}
            {live && <Button variant="outline" disabled={pending} onClick={() => void setStatus('draft')}>Back to draft</Button>}
            {detail.status !== 'retired' && <Button variant="outline" disabled={pending} onClick={() => void setStatus('retired')}>Retire</Button>}
          </div>
        }
      />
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
            onCheck={(response, attempt) => api.templateCheck(r.template_id, { version: r.template_version, level: r.level, seed: r.seed, response, attempt })}
            onPlay={playStep(r)}
            onHear={hearTake(r)}
            onNext={() => setSeed(n => n + 1)}
          />
        )}
      </DataView>
      <TemplatePublishPanel
        template={{
          id: detail.id,
          status: detail.status,
          live_version: detail.live_version,
          latest_version: detail.latest_version,
          trial_version: detail.trial_version ?? null,
          trial_meta: (detail.trial_meta ?? null) as TemplateTrialMeta | null,
          review_provenance: provenance,
          note: detail.note,
          title: specText(activeSpec, 'title', detail.id),
          description: specText(activeSpec, 'description', `Template ${detail.id}`),
          updated_at: detail.updated_at,
        }}
        revisions={revisions}
        report={activeReport ? toStrataReport(activeReport) : null}
        selectedVersion={selectedVersion}
        onSelectVersion={version => { setSelectedVersion(version); setChosen(null); setSeed(1) }}
        verifyMode="publish"
        onVerify={version => check.verify(version)}
        onPublish={publish}
        onStartTrial={startTrial}
        onPromoteTrial={promoteTrial}
        onQuarantineTrial={quarantineTrial}
        onRollbackLive={rollbackLive}
        verifying={check.verifying}
        publishing={pending}
        trialBusy={pending}
        error={error ?? null}
        requirePassingVerification
        confirmPublish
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
  const [reason, setReason] = useState<VerdictReason>('')
  const round = useLoad({ queryKey: keys.example(kind.mode, level, seed), queryFn: ({ signal }: { signal?: AbortSignal }) => api.example(kind.mode, level, seed, signal) })
  const kinds = useLoad({ queryKey: keys.kinds, queryFn: api.kinds })
  const templates = useLoad({ queryKey: keys.templates, queryFn: api.templates })
  const dbRow: TemplateSummary | null = templates.status === 'ready' ? templates.data.find(t => t.id === kind.mode) ?? null : null
  const dbVersions = useLoad({ queryKey: keys.templateVersions(kind.mode), queryFn: () => api.templateVersions(kind.mode), enabled: dbRow !== null })
  const dbCheck = useTemplateVerify(kind.mode)
  const latestVersion = dbRow?.latest_version ?? 1
  const dbReport = dbCheck.forVersion(latestVersion)
  const priorLiveRaw = (dbRow?.trial_meta as TemplateTrialMeta | null | undefined)?.prior_live_version
  const priorLiveVersion =
    typeof priorLiveRaw === 'number' && Number.isInteger(priorLiveRaw) && priorLiveRaw >= 1 && priorLiveRaw !== dbRow?.live_version
      ? priorLiveRaw
      : null
  const dbLiveSummary =
    dbVersions.status === 'ready'
      ? (dbVersions.data.find(v => v.version === (dbRow?.live_version ?? latestVersion))?.review_summary ?? null)
      : null
  const live = kind.status === 'live'
  const [refusal, setRefusal] = useState<string | undefined>()
  const [pending, setPending] = useState(false)
  const rollbackLegacy = async (targetVersion: number) => {
    setPending(true)
    setRefusal(undefined)
    try {
      await api.rollbackTemplateLive(kind.mode, targetVersion, note, dbRow!.live_version, reason)
      setReason('')
    } catch (e) {
      setRefusal((e as HttpError).reason)
    } finally {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: keys.kind(kind.mode) }),
        queryClient.invalidateQueries({ queryKey: keys.kinds }),
        queryClient.invalidateQueries({ queryKey: keys.templates }),
        queryClient.invalidateQueries({ queryKey: keys.templateTrials }),
        queryClient.invalidateQueries({ queryKey: keys.template(kind.mode) }),
        queryClient.invalidateQueries({ queryKey: keys.templateVersions(kind.mode) }),
      ])
      setPending(false)
    }
  }
  const run = async () => {
    setPending(true)
    setRefusal(undefined)
    try {
      const target = live ? 'draft' : 'live'
      if (dbRow) {
        if (target === 'live') await api.publishTemplate(kind.mode, latestVersion, note, true, reason)
        else await api.setTemplateStatus(kind.mode, 'draft', note, true, reason)
      } else {
        await api.setKinds([kind.mode], target, note)
      }
      setReason('')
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
  const publishBlocked = !templatesReady || (!live && dbRow !== null && !(dbReport !== null && dbReport.ok))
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
            {dbVersions.status === 'ready' && <ReasonField versions={dbVersions.data} value={reason} disabled={pending} onChange={setReason} />}
            <Field label="Note" error={change.error}>
              <Input value={note} maxLength={200} onChange={e => setNote(e.target.value)} />
            </Field>
            {live && dbRow && priorLiveVersion !== null && (
              <Button variant="outline" disabled={change.pending} onClick={() => void rollbackLegacy(priorLiveVersion)}>{`Rollback to v${priorLiveVersion}`}</Button>
            )}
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
        <div className="grid gap-3">
          {dbVersions.status === 'ready' && (
            <div>
              <TemplateProvenanceBadge provenance={templateReviewProvenance(dbLiveSummary as TemplateReviewSummary | null)} />
            </div>
          )}
          <VerificationPanel
            versions={dbVersions.status === 'ready' ? dbVersions.data : []}
            report={dbReport}
            latestVersion={latestVersion}
            liveVersion={dbRow.live_version}
            trialVersion={dbRow.trial_version ?? null}
            verifying={dbCheck.verifying}
            onVerify={() => void dbCheck.verify(latestVersion)}
          />
        </div>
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
