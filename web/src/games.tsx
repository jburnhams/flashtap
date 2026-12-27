// A game beside the rounds (strata-game; src/flashtap/games.py): offered before a round, played in a frame over the page,
// and over when the game says so or the learner goes back to rounds. The server reads how it went from the games server,
// so nothing the frame says is a score. Whatever fails here, the rounds go on.
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Button, ChoiceGrid, Dialog, EmptyState, PageHeader, stopSpeaking } from 'strata-react'
import { pickMarks, pictureNode, Say } from '../play'
import { api, type GameOut } from './api'
import { useVoice } from './voice'

const WAIT_MS = 2000 // for the graphics to answer: longer, and the first round would be held up

/** Whether this device can draw the games, which need WebGPU. */
export async function canDraw(): Promise<boolean> {
  const { gpu } = navigator as { gpu?: GPU } // absent on an older browser and over plain http
  if (!gpu) return false
  const slow = new Promise<null>(done => { setTimeout(() => done(null), WAIT_MS) })
  return (await Promise.race([gpu.requestAdapter().catch(() => null), slow])) !== null
}

/** A started game, over the whole page. `onOver` comes once, whoever ended it. */
export function GameFrame({ play, onOver }: { play: GameOut; onOver: () => void }) {
  const frame = useRef<HTMLIFrameElement>(null)
  const over = useRef(false)
  const queryClient = useQueryClient()
  const end = () => {
    if (over.current) return
    over.current = true
    // Not waited for. An end that does not reach the server is read before the learner's next game.
    void api.endGame(play.id).then(() => queryClient.invalidateQueries({ queryKey: ['learners'] })).catch(() => undefined)
    onOver()
  }
  const latest = useRef(end)
  useEffect(() => { latest.current = end })
  useEffect(() => {
    const hear = (e: MessageEvent) => {
      const said = e.data as { type?: unknown; run?: unknown } | null
      if (e.source === frame.current?.contentWindow && said?.type === 'strata-game:finished' && said.run === play.run) latest.current()
    }
    window.addEventListener('message', hear)
    return () => window.removeEventListener('message', hear)
  }, [play.run])
  return (
    <Dialog title={play.title} hideTitle open closable={false} size="full" actions={<Button onClick={end}>Back to rounds</Button>}>
      <iframe ref={frame} title={play.title} src={play.url ?? undefined} allow="autoplay; fullscreen" className="block size-full" />
    </Dialog>
  )
}

const MORE = { id: 'more', title: 'More of these', picture: 'noto:input-numbers' }

/** A game offered before a round: the learner plays it, or says no and has the round. `onDone` when either is over. */
export function GameOffer({ game, onDone }: { game: GameOut; onDone: () => void }) {
  const [play, setPlay] = useState<GameOut | null>(game.state === 'playing' ? game : null)
  const [step, setStep] = useState<'asking' | 'starting' | 'failed'>('asking')
  const voice = useVoice()
  const question = `Shall we play ${game.title}, or do more of these?`
  const asking = step === 'asking' && !play
  useEffect(() => { if (voice.ready && asking) voice.say(question) }, [question, voice, asking])
  const decline = () => {
    void api.declineGame(game.id).catch(() => undefined)
    onDone()
  }
  const start = () => {
    stopSpeaking()
    setStep('starting')
    api.startGame(game.id).then(setPlay, () => setStep('failed'))
  }
  if (play) return <GameFrame play={play} onOver={onDone} />
  if (step === 'starting') return <p role="status" className="type-title">Getting {game.title} ready…</p>
  if (step === 'failed') return <EmptyState title={`${game.title} is not ready`} action={<Button variant="default" onClick={decline} autoFocus>More rounds</Button>}>It could not be opened just now.</EmptyState>
  return (
    <section aria-label={game.title} className="grid gap-6">
      <PageHeader title={`Shall we play ${game.title}?`} actions={<Say text={question} verb="Say again" />} />
      <ChoiceGrid
        label={question}
        items={[{ id: game.id, title: game.title, picture: game.picture }, MORE]}
        itemKey={o => o.id}
        itemLabel={o => o.title}
        renderPicture={o => pictureNode(o.picture)}
        state={() => 'open'}
        marks={pickMarks}
        onChoose={o => (o.id === MORE.id ? decline() : start())}
        size="lg"
        stretch
      />
    </section>
  )
}
