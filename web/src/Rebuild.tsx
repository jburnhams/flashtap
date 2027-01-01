// The night job by hand (learning-research design/flashtap-way-forward.md, phase 2, night job step 12), for a fix that
// should be in play today. Two of its three sizes are here: quick makes again only what no longer builds as it was
// made, in minutes, and full is the whole night job. The third, withdraw, is "Not this" (./NotThis.tsx). Play carries on
// through either: a round already played is not touched, and a rebuild that fails leaves the sets as they were.
//
// The status is the latest run's, the night's own included, so a night that failed is said here and not only in the
// job's record.
import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { AsyncButton, Button, ChoiceGroup, Dialog, format, JobStatus, useAsyncAction, useJob } from 'strata-react'
import { api, keys, type Rebuild } from './api'

const going = (r: Rebuild | null) => r !== null && (r.state === 'queued' || r.state === 'running')

function told(r: Rebuild): string {
  if (r.state === 'queued') return 'Asked for, and starts when the work before it is done. Play carries on.'
  if (r.state === 'running') return 'Making rounds and checking each one. Play carries on.'
  const when = format.dateTime(r.at)
  if (r.size === null) return `It ended on ${when}.`
  const kept = r.size === 'quick' ? 'as they were' : 'carried over'
  return `${format.count(r.made, 'round')} made, ${format.integer(r.carried)} ${kept} and ${format.integer(r.dropped)} dropped by a check, for ${format.count(r.learners, 'learner')}, on ${when}.`
}

/** How the latest run is going or went, read every two seconds while it goes; the list of rounds is read again when it
 * ends. Nothing before the first. It reads for itself, so that a poll draws this line again and not the whole table. */
export function RebuildStatus() {
  const job = useJob<Rebuild | null>({ queryKey: keys.rebuild, queryFn: api.lastRebuild, isRunning: going, invalidates: [keys.madeRounds] })
  const r = job.status === 'ready' ? job.data : null
  if (!r) return null
  return (
    <JobStatus
      label="Making rounds"
      running={going(r)}
      words={{ running: r.state === 'queued' ? 'Waiting' : 'Making rounds', finished: 'Made', failed: 'Not all made' }}
      summary={told(r)}
      cancelled={r.state === 'cancelled'}
      failed={r.state === 'failed'}
      failures={r.failed.map((reason, i) => ({ key: String(i), label: 'A set', reason }))}
      failuresLabel="Sets not made"
    />
  )
}

const SIZES = [
  { value: 'quick', label: 'Quick', detail: 'Only rounds whose template, picture or words have changed. Minutes.' },
  { value: 'full', label: 'The whole night job', detail: 'A new set for each learner who is due one, as at night. Much longer.' },
]

/** Asks which size, or confirms one kind (`only`), and starts it. */
export function RebuildDialog({ only, onClose }: { only?: { template: string; name: string }; onClose: () => void }) {
  const queryClient = useQueryClient()
  const [size, setSize] = useState<'quick' | 'full'>('quick')
  const start = useAsyncAction(async () => {
    try {
      const run = await api.rebuild(only ? 'quick' : size, only?.template)
      // A read sent before the run was asked for must not put its older answer over this one.
      await queryClient.cancelQueries({ queryKey: keys.rebuild })
      // The answer is the run itself, waiting: shown at once, and being read as going is what starts the polling.
      queryClient.setQueryData(keys.rebuild, run)
    } catch (e) {
      // The reply may be what was lost, with the run begun: the status line finds out.
      void queryClient.invalidateQueries({ queryKey: keys.rebuild })
      throw e
    }
    onClose()
  })
  const busy = start.phase === 'pending'
  const close = () => {
    if (!busy) onClose()
  }
  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    void start.run()
  }
  return (
    <Dialog
      open
      onOpenChange={close}
      title={only ? `Make ${only.name} again?` : 'Make rounds again?'}
      description={only ? 'Its rounds not yet played are made again if anything in them has changed. Rounds already played stay as they are.' : 'Rounds already played stay as they are, and play carries on while it runs.'}
    >
      <form onSubmit={onSubmit} noValidate className="grid gap-5">
        {!only && <ChoiceGroup legend="How much" name="size" value={size} onChange={v => setSize(v as 'quick' | 'full')} choices={SIZES} />}
        <div className="flex flex-wrap items-center gap-3">
          <AsyncButton type="submit" variant="default" phase={start.phase} error={start.error} labels={{ idle: 'Make again', pending: 'Asking…', done: 'Asked for' }} />
          <Button onClick={close} disabled={busy}>Cancel</Button>
          {start.phase === 'error' && <p className="type-body-sm text-danger">{start.error} It may not have started: the page says so if it has.</p>}
        </div>
      </form>
    </Dialog>
  )
}
