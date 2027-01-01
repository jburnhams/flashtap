// A grown-up's "Not this": withdraw a round made ahead, and every unplayed round of its template, with room for a note
// (learning-research design/flashtap-way-forward.md, phase 3 steps 4 and 5). On the Rounds page it is a button. In
// Play it must be out of a young child's reach: the corner control answers only to a press held for a second and a
// half, and the dialog then asks a sum to be typed, which a child who cannot add past ten does not pass. No exact
// timing is asked of anyone: a longer hold is as good.
//
// HoldToConfirmButton in strata-react/game does the hold, but that entry needs the games' optional peers, which
// Flashtap does not install; this stand-in is the hold alone and is named in docs/implementation-plan.md.
import { useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { AsyncButton, Button, Dialog, Field, Input, useAsyncAction } from 'strata-react'
import { api, keys, type Next } from './api'

export const HOLD_MS = 1500

type Sum = { a: number; b: number }
// Two numbers from 6 to 9: past counting on fingers at a glance, easy for any grown-up.
const newSum = (): Sum => ({ a: 6 + Math.floor(Math.random() * 4), b: 6 + Math.floor(Math.random() * 4) })

type Which = { made: string } | { decision: string }

/** The dialog: an optional sum to pass, a note, and the withdrawal. `onDone` runs once the server has taken it. */
export function NotThisDialog({ which, gate, name, onDone, onClose }: { which: Which; gate?: boolean; name: string; onDone: () => void; onClose: () => void }) {
  const [sum] = useState(newSum)
  const [typed, setTyped] = useState('')
  const [note, setNote] = useState('')
  const queryClient = useQueryClient()
  const withdraw = useAsyncAction(
    async () => {
      try {
        await api.notThis(which, note)
      } catch (e) {
        // A reply that never came says nothing about what the server kept: the list is read again, to show it.
        void queryClient.invalidateQueries({ queryKey: keys.madeRounds })
        throw e
      }
      onDone()
    },
    { validate: () => (gate && Number(typed.trim()) !== sum.a + sum.b ? { sum: 'That is not the answer. This step is for a grown-up.' } : undefined) },
  )
  // Not closed while the withdrawal is out: its reply would then land on whatever was opened next.
  const busy = withdraw.phase === 'pending'
  const close = () => {
    if (!busy) onClose()
  }
  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    void withdraw.run()
  }
  return (
    <Dialog open onOpenChange={close} title="Not this round?" description={`${name}: its rounds not yet played leave every set now. One still being watched goes back to be repaired.`}>
      <form onSubmit={onSubmit} noValidate className="grid gap-5">
        {gate && (
          <Field label={`For a grown-up: what is ${sum.a} + ${sum.b}?`} error={withdraw.fieldErrors.sum}>
            <Input value={typed} inputMode="numeric" autoComplete="off" onChange={e => setTyped(e.target.value)} />
          </Field>
        )}
        <Field label="Note" hint="Optional: what is wrong with it, for whoever repairs it. No names.">
          <Input value={note} maxLength={500} onChange={e => setNote(e.target.value)} />
        </Field>
        <div className="flex flex-wrap items-center gap-3">
          <AsyncButton type="submit" variant="default" phase={withdraw.phase} error={withdraw.error} labels={{ idle: 'Withdraw it', pending: 'Withdrawing…', done: 'Withdrawn' }} />
          <Button onClick={close} disabled={busy}>Keep it</Button>
          {withdraw.phase === 'error' && <p className="type-body-sm text-danger">{withdraw.error} It may not have been withdrawn: look at tomorrow’s rounds to see.</p>}
        </div>
      </form>
    </Dialog>
  )
}

/** What a decision's round is made from: its template, or its built-in kind. */
const source = (n: Next) => n.template_round?.template_id ?? n.round?.mode ?? null

/** Whether the decision fetched ahead, if any, is a round from the same template or kind as the one withdrawn: it was
 * marked as played when it was chosen, so the withdrawal could not take it, and Play steps past it unseen. */
export const fromSame = (after: Next | undefined, withdrawn: Next) => after?.action === 'round' && source(after) !== null && source(after) === source(withdrawn)

/** The corner control in Play: held for `HOLD_MS`, it opens the dialog with its sum. A tap does nothing. */
export function NotThisHold({ decision, name, onDone }: { decision: string; name: string; onDone: () => void }) {
  const [open, setOpen] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const release = () => {
    if (timer.current) clearTimeout(timer.current)
    timer.current = null
  }
  const press = () => {
    release()
    timer.current = setTimeout(() => setOpen(true), HOLD_MS)
  }
  return (
    <>
      <Button
        variant="ghost"
        size="sm"
        aria-label="For a grown-up: hold to withdraw this round"
        onPressStart={press}
        onPressEnd={release}
        onBlur={release}
      >
        Not this
      </Button>
      {open && <NotThisDialog which={{ decision }} gate name={name} onClose={() => setOpen(false)} onDone={() => { setOpen(false); onDone() }} />}
    </>
  )
}
