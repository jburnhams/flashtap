// What does this learner play now? The Flashtap player's one screen (docs/player.md): sign in with the name a grown-up
// made on Flashtap, then play the journey Flashtap planned, round after round, on the board Flashtap draws its own
// rounds with (web/play/). A device stays signed in; a name's first sign-in chooses its password.
import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { flushSync } from 'react-dom'
import { AsyncButton, Button, DataView, EmptyState, Field, Input, PageHeader, useAsyncAction, useLoad } from 'strata-react'
import { Demonstrate, FitArea, NextAfter, ProvideTalk, ProvideVoice, Rounds, RoundSkeleton } from '../play'
import { api, keys, type Me } from './api'
import { playerSource, type PlayerSource } from './source'

const newVisit = () => crypto.randomUUID()

export function PlayerScreen() {
  const me = useLoad({ queryKey: keys.me, queryFn: api.me, staleTime: Infinity })
  return (
    <main className="p-4">
      <FitArea className="mx-auto max-w-[110rem]">
      <DataView state={me} isEmpty={() => false} skeleton={<RoundSkeleton />} empty={<EmptyState title="Nobody signed in">Sign in to play.</EmptyState>}>
        {who => (who === null ? <SignIn /> : <Signed me={who} />)}
      </DataView>
      </FitArea>
    </main>
  )
}

function Signed({ me }: { me: Me }) {
  const queryClient = useQueryClient()
  // One visit per sign-in: the Worker starts a journey pushed since at a new visit. The source lives here, above the
  // board, so signing out can send what it holds before the cookie that lets it send them goes.
  const [visit] = useState(newVisit)
  const [source] = useState(() => playerSource(visit))
  const [leaving, setLeaving] = useState(false)
  const signOut = useAsyncAction(async () => {
    // Take the board down first, at once, so a round half played is reported as left into the source's queue, then send
    // the queue; an answer still unsent when the cookie is cleared could never be sent.
    flushSync(() => setLeaving(true))
    try {
      await source.flush()
    } catch {
      setLeaving(false)
      throw new Error('Your last answers have not reached Flashtap yet. Sign out again once you are online.')
    }
    await api.signOut()
    queryClient.setQueryData(keys.me, null)
  })
  // Who is playing, quietly: the round's own question is the screen's heading (web/play/Board.tsx)
  const header = (
    <div className="flex items-center justify-between gap-4">
      <p className="type-label text-muted-foreground">Playing as {me.nickname}</p>
      <AsyncButton variant="ghost" size="sm" phase={signOut.phase} onClick={() => void signOut.run()} labels={{ idle: 'Sign out', pending: 'Signing out…', done: 'Signed out' }} error={signOut.error} />
    </div>
  )
  return (
    <div className="grid gap-6">
      {header}
      {leaving ? null : me.ready ? <Play me={me} source={source} visit={visit} /> : <EmptyState title="Nothing to play yet">Flashtap makes the rounds each night. Come back tomorrow.</EmptyState>}
    </div>
  )
}

function Play({ me, source, visit }: { me: Extract<Me, { ready: true }>; source: PlayerSource; visit: string }) {
  return (
    <ProvideVoice clips={me.clips} ready>
      <ProvideTalk learner={me.nickname} pools={me.talk}>
        <NextAfter.Provider value={3}>
          <Demonstrate.Provider value={me.nickname}>
            <Rounds source={source} visit={keys.round(visit)} />
          </Demonstrate.Provider>
        </NextAfter.Provider>
      </ProvideTalk>
    </ProvideVoice>
  )
}

/** The name first, then its password: a name's first sign-in chooses one, every later one types it. */
function SignIn() {
  const queryClient = useQueryClient()
  const [nickname, setNickname] = useState('')
  const [password, setPassword] = useState('')
  const [known, setKnown] = useState<{ nickname: string; password: 'new' | 'set' } | null>(null)
  const find = useAsyncAction(async (name: string) => setKnown(await api.nickname(name)), {
    validate: name => (name.trim() ? undefined : { nickname: 'Type your name first.' }),
  })
  const signIn = useAsyncAction(
    async (word: string) => {
      await api.signIn(known!.nickname, word)
      await queryClient.invalidateQueries({ queryKey: keys.me })
    },
    { validate: word => (word ? undefined : { password: 'Type your password first.' }) }, // gitleaks:allow (a message, not a password)
  )
  const onName = (e: FormEvent) => {
    e.preventDefault()
    void find.run(nickname)
  }
  const onPassword = (e: FormEvent) => {
    e.preventDefault()
    void signIn.run(password)
  }
  if (known === null) {
    return (
      <>
        <PageHeader title="Who is playing?" />
        <form onSubmit={onName} noValidate className="max-w-xl">
          <Field label="Your name" hint="The name a grown-up gave you on Flashtap." error={find.fieldErrors.nickname ?? (find.phase === 'error' ? find.error : undefined)} action={<AsyncButton type="submit" variant="default" phase={find.phase} labels={{ idle: 'Next', pending: 'Looking…', done: 'Found' }} error={find.error} />}>
            <Input value={nickname} maxLength={40} autoComplete="username" onChange={e => { setNickname(e.target.value); find.clearFieldError('nickname') }} />
          </Field>
        </form>
      </>
    )
  }
  const choosing = known.password === 'new'
  return (
    <>
      <PageHeader title={`Hello, ${known.nickname}`} finding={choosing ? { text: 'This is your first time here: choose a password to keep your name yours.' } : undefined} />
      <form onSubmit={onPassword} noValidate className="grid max-w-xl gap-4">
        <Field
          label={choosing ? 'Choose a password' : 'Password'} /* gitleaks:allow (a label) */
          hint={choosing ? 'At least 4 letters or numbers. A grown-up can clear it on Flashtap if it is forgotten.' : undefined}
          error={signIn.fieldErrors.password ?? (signIn.phase === 'error' ? signIn.error : undefined)}
          action={<AsyncButton type="submit" variant="default" phase={signIn.phase} labels={{ idle: 'Play', pending: 'Signing in…', done: 'Signed in' }} error={signIn.error} />}
        >
          <Input type="password" value={password} autoComplete={choosing ? 'new-password' : 'current-password'} onChange={e => { setPassword(e.target.value); signIn.clearFieldError('password') }} /> {/* gitleaks:allow (autocomplete names) */}
        </Field>
        <Button variant="ghost" className="justify-self-start" onClick={() => { setKnown(null); setPassword('') }}>
          Not {known.nickname}?
        </Button>
      </form>
    </>
  )
}
