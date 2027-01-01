// A grown-up's "Not this": withdraw a round made ahead, and every unplayed round of its template, with room for a note
// (learning-research design/flashtap-way-forward.md, phase 3 steps 4 and 5). On the Rounds page it is a button. In
// Play it must be out of a young child's reach: the corner control answers only to a press held for a second and a
// half, and the dialog then asks a sum to be typed, which a child who cannot add past ten does not pass. No exact
// timing is asked of anyone: a longer hold is as good.
//
// HoldToConfirmButton in strata-react/game does the hold, but that entry needs the games' optional peers, which
// Flashtap does not install; this stand-in is the hold alone and is named in docs/implementation-plan.md.
import { useRef, useState, type FormEvent } from 'react'
import { AsyncButton, Button, Dialog, Field, Input, useAsyncAction } from 'strata-react'
import { api } from './api'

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
  const withdraw = useAsyncAction(
    async () => {
      await api.notThis(which, note)
      onDone()
    },
    { validate: () => (gate && Number(typed.trim()) !== sum.a + sum.b ? { sum: 'That is not the answer. This step is for a grown-up.' } : undefined) },
  )
  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    void withdraw.run()
  }
  return (
    <Dialog open onOpenChange={onClose} title="Not this round?" description={`${name}: its rounds not yet played leave every set now. One still being watched goes back to be repaired.`}>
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
          <Button onClick={onClose}>Keep it</Button>
          {withdraw.phase === 'error' && <p className="type-body-sm text-danger">{withdraw.error} Nothing was withdrawn.</p>}
        </div>
      </form>
    </Dialog>
  )
}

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
