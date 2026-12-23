// The grown-up's question: "Which kinds of round can a learner be given, and which are still being reviewed?" The finding
// is the split: how many kinds are live and how many are drafts. A draft is never chosen for a learner (src/flashtap/
// kindstatus.py); it is played here, by hand, until it has been looked over and published.
//
// A table of every kind with its state, how often it has been played and how often answered right. When DB-backed
// templates exist that are not legacy `Mode` entries, a second table lists them with their live/latest revisions.
// A kind or template opens to its own review screen (./KindScreen.tsx).
import { useQueryClient } from '@tanstack/react-query'
import { useMemo } from 'react'
import {
  ButtonLink,
  DataTable,
  DataView,
  EmptyState,
  format,
  NativeSelect,
  PageHeader,
  Skeleton,
  Status,
  TableSkeleton,
  TemplateProvenanceBadge,
  TemplateTrialQueue,
  TextLink,
  useLoad,
  useSearchParam,
  type Column,
  type TemplateReviewProvenance,
  type TemplateTrialEntry,
  type TemplateTrialMeta,
} from 'strata-react'
import { api, keys, type KindStatus, type TemplateSummary, type TrialQueueOut } from '../api'

export type Show = 'all' | 'draft' | 'trial' | 'live'
const SHOWN: readonly Show[] = ['all', 'draft', 'trial', 'live']

export function KindsScreen() {
  const kinds = useLoad({ queryKey: keys.kinds, queryFn: api.kinds })
  const templates = useLoad({ queryKey: keys.templates, queryFn: api.templates })
  const trials = useLoad({ queryKey: keys.templateTrials, queryFn: api.templateTrials })
  return (
    <DataView state={kinds} isEmpty={k => k.length === 0} skeleton={<KindsSkeleton />} empty={<EmptyState title="No kinds">The server has no kinds of round.</EmptyState>}>
      {k => (
        <Kinds
          kinds={k}
          templates={templates.status === 'ready' ? templates.data : []}
          trials={trials}
        />
      )}
    </DataView>
  )
}

function KindsSkeleton() {
  return (
    <div className="grid gap-6" aria-hidden>
      <div className="grid gap-2">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-96" />
      </div>
      <TableSkeleton rows={6} columns={6} />
    </div>
  )
}

const columns: Column<KindStatus>[] = [
  { key: 'name', header: 'Kind', value: k => k.name, cell: k => <TextLink to={`/kinds/${k.mode}`}>{k.name}</TextLink> },
  { key: 'status', header: 'State', value: k => k.status, cell: k => <Status tone={k.status === 'live' ? 'success' : 'warning'}>{k.status === 'live' ? 'Live' : 'Draft'}</Status> },
  { key: 'mechanic', header: 'How it is answered', value: k => k.mechanic.replaceAll('_', ' ') },
  { key: 'steps', header: 'Steps', numeric: true, value: k => k.steps, cell: k => format.integer(k.steps) },
  { key: 'played', header: 'Played', numeric: true, value: k => k.played, cell: k => format.integer(k.played) },
  { key: 'right', header: 'Right', numeric: true, value: k => k.right, cell: k => format.integer(k.right) },
  { key: 'note', header: 'Note', value: k => k.note, sort: false },
]

const statusTone = (status: TemplateSummary['status']): 'success' | 'info' | 'warning' | 'neutral' =>
  status === 'live' ? 'success' : status === 'trial' ? 'info' : status === 'retired' ? 'neutral' : 'warning'

const statusLabel = (status: TemplateSummary['status']): string =>
  `${status[0]!.toUpperCase()}${status.slice(1)}`

function Kinds({ kinds, templates, trials }: { kinds: KindStatus[]; templates: TemplateSummary[]; trials: ReturnType<typeof useLoad<TrialQueueOut>> }) {
  const queryClient = useQueryClient()
  const [chosen, setChosen] = useSearchParam<string>('show', { default: 'all' })
  const show: Show = SHOWN.find(s => s === chosen) ?? 'all'
  const drafts = kinds.filter(k => k.status === 'draft')
  const rows = useMemo(
    () => (show === 'all' ? kinds : show === 'trial' ? [] : kinds.filter(k => k.status === show)),
    [kinds, show],
  )
  const trialData = trials.status === 'ready' ? trials.data : null
  const provenanceById = useMemo(() => {
    const map = new Map<string, TemplateReviewProvenance>()
    if (!trialData) return map
    for (const a of trialData.active) map.set(a.id, a.review_provenance)
    for (const q of trialData.queued) {
      if (!map.has(q.id)) map.set(q.id, q.review_provenance)
    }
    return map
  }, [trialData])
  const templateColumns = useMemo<Column<TemplateSummary>[]>(() => [
    { key: 'id', header: 'Template', value: t => t.id, cell: t => <TextLink to={`/kinds/${t.id}`}>{t.id}</TextLink> },
    {
      key: 'status',
      header: 'State',
      value: t => t.status,
      cell: t => (
        <div className="flex flex-wrap items-center gap-1.5">
          <Status tone={statusTone(t.status)}>{statusLabel(t.status)}</Status>
          {t.status === 'live' && t.trial_version !== null && (
            <Status tone="info">{`Trial v${format.integer(t.trial_version)}`}</Status>
          )}
        </div>
      ),
    },
    {
      key: 'provenance',
      header: 'Provenance',
      value: t => provenanceById.get(t.id) ?? null,
      cell: t => <TemplateProvenanceBadge provenance={provenanceById.get(t.id)!} />,
    },
    { key: 'live_version', header: 'Live version', numeric: true, value: t => t.live_version ?? 0, cell: t => (t.live_version === null ? format.missing : `v${format.integer(t.live_version)}`) },
    { key: 'latest_version', header: 'Latest version', numeric: true, value: t => t.latest_version, cell: t => `v${format.integer(t.latest_version)}` },
    { key: 'note', header: 'Note', value: t => t.note, sort: false },
  ], [provenanceById])
  const extraTemplates = useMemo(() => {
    const known = new Set<string>(kinds.map(k => k.mode))
    return templates
      .filter(t => !known.has(t.id))
      .filter(t => {
        if (show === 'all') return true
        if (show === 'live') return t.status === 'live'
        if (show === 'trial') return t.status === 'trial' || t.trial_version !== null
        return t.status !== 'live' && t.status !== 'retired' && t.status !== 'trial'
      })
  }, [kinds, templates, show])
  const refreshTrials = () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: keys.templateTrials }),
      queryClient.invalidateQueries({ queryKey: keys.templates }),
      queryClient.invalidateQueries({ queryKey: keys.kinds }),
    ])
  const runQueueAction = async (fn: () => Promise<unknown>) => {
    try {
      await fn()
    } finally {
      await refreshTrials()
    }
  }
  const toActiveEntries = (data: TrialQueueOut): TemplateTrialEntry[] =>
    data.active.map(a => ({
      id: a.id,
      title: a.title,
      band: a.band,
      status: a.status,
      live_version: a.live_version,
      trial_version: a.trial_version,
      trial_meta: a.trial_meta as TemplateTrialMeta,
      review_provenance: a.review_provenance,
    }))
  const first = drafts[0]
  return (
    <>
      <PageHeader
        title="Kinds"
        scope="Every kind of round, and whether a learner can be given it yet"
        finding={{ text: `${format.count(kinds.length - drafts.length, 'kind')} live, ${format.count(drafts.length, 'kind')} still drafts.` }}
        actions={first && <ButtonLink to={`/kinds/${first.mode}?review=1`}>Review drafts</ButtonLink>}
      />
      <DataView
        state={trials}
        isEmpty={q => q.active.length === 0 && q.queued.length === 0}
        skeleton={<Skeleton className="my-4 h-24 w-full" />}
        empty={null}
      >
        {q => (
          <TemplateTrialQueue
            className="my-4"
            active={toActiveEntries(q)}
            queued={q.queued}
            maxActive={q.max_active}
            maxPerBand={q.max_per_band}
            renderLink={(id, label) => <TextLink to={`/kinds/${id}`}>{label}</TextLink>}
            onPromote={entry => runQueueAction(() => api.promoteTemplateTrial(entry.id, '', entry.trial_version))}
            onQuarantine={entry => runQueueAction(() => api.quarantineTemplateTrial(entry.id, 'manual_quarantine', '', entry.trial_version))}
            onRollback={entry => {
              const prior = entry.trial_meta?.prior_live_version as number
              return runQueueAction(() => api.rollbackTemplateLive(entry.id, prior, '', entry.live_version))
            }}
          />
        )}
      </DataView>
      <label className="grid max-w-xs gap-1 type-label">
        Show
        <NativeSelect value={show} onChange={e => setChosen(e.target.value === 'all' ? null : e.target.value)}>
          <option value="all">All kinds</option>
          <option value="draft">Drafts</option>
          <option value="trial">In trial</option>
          <option value="live">Live</option>
        </NativeSelect>
      </label>
      <DataTable caption="Kinds of round" columns={columns} rows={rows} rowKey={k => k.mode} />
      {extraTemplates.length > 0 && (
        <section aria-labelledby="db-templates" className="grid gap-3">
          <h2 id="db-templates" className="type-heading">DB templates</h2>
          <DataTable caption="DB templates" columns={templateColumns} rows={extraTemplates} rowKey={t => t.id} />
        </section>
      )}
    </>
  )
}
