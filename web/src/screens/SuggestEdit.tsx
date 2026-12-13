// The grown-up's question: "What should be different about this story?" A few words go to the editor model with the
// story as one more thing to cure; the edit comes back as a new attempt, judged like the others. Until it does the story
// is `review` ("Edit requested") and the Review queue skips it, so the person is not asked to decide on a story that is
// about to change. Only a draft can be sent: an approved or retired story is set back to draft first, so an edit never
// quietly changes something already decided.
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { AsyncButton, Field, Textarea, useAsyncAction } from 'strata-react'
import { api, keys } from '../api'

/** Words of a request that are worth sending: the server needs at least three characters. */
const MIN = 3

export function SuggestEdit({ id, status }: { id: string; status: string }) {
  const queryClient = useQueryClient()
  const [prompt, setPrompt] = useState('')
  const send = useAsyncAction(async () => {
    await api.suggestEdit(id, prompt.trim())
    setPrompt('')
    // The status is now "Edit requested": the story and the list read again, and Review moves on to the next story.
    await Promise.all([queryClient.invalidateQueries({ queryKey: keys.story(id) }), queryClient.invalidateQueries({ queryKey: keys.stories })])
  })
  const waiting = status === 'review'
  const hint = waiting ? 'An edit is already waiting for this story.' : status === 'draft' ? 'A few words on what to change; the editor makes it as a new attempt.' : 'Only a draft can be edited: set it to Draft first.'
  return (
    <div className="grid max-w-xl gap-3">
      <Field label="Suggest an edit" hint={hint}>
        <Textarea value={prompt} rows={2} maxLength={500} disabled={status !== 'draft'} onChange={e => setPrompt(e.target.value)} />
      </Field>
      <div>
        <AsyncButton variant="outline" phase={send.phase} labels={{ idle: 'Ask for an edit', pending: 'Asking…', done: 'Edit requested' }} error={send.error} disabled={status !== 'draft' || prompt.trim().length < MIN} onPress={() => void send.run()} />
      </div>
    </div>
  )
}
