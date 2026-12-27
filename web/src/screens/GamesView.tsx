// The learner's games, for the grown-up: which level each is on and how the last one went, with a way to open one now.
// Kept apart from skills: a game touches several loosely and tests none, so nothing here is evidence of one.
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { AsyncButton, DataTable, DataView, EmptyState, format, TableSkeleton, useAsyncAction, useLoad, type Column } from 'strata-react'
import { api, keys, type GameOut, type GameStanding } from '../api'
import { GameFrame } from '../games'

const columns: Column<GameStanding>[] = [
  { key: 'title', header: 'Game', value: g => g.title, cell: g => g.title },
  { key: 'level', header: 'Next level', numeric: true, value: g => g.level, cell: g => (g.levels ? `${g.level} of ${g.levels}` : format.integer(g.level)) },
  { key: 'plays', header: 'Played', numeric: true, value: g => g.plays, cell: g => format.integer(g.plays) },
  { key: 'last_score', header: 'Last score', numeric: true, value: g => g.last_score, cell: g => format.share(g.last_score), missing: 'None yet' },
  { key: 'last_played', header: 'Last played', value: g => (g.last_played ? new Date(g.last_played) : null), cell: g => format.dateTime(g.last_played), missing: 'Never' },
]

export function GamesView({ id, name }: { id: string; name: string }) {
  const games = useLoad({ queryKey: keys.games(id), queryFn: () => api.games(id) })
  const [play, setPlay] = useState<GameOut | null>(null)
  const all: Column<GameStanding>[] = [...columns, { key: 'play', header: 'Play', hideHeader: true, sort: false, cell: g => <PlayNow learner={id} game={g} onStarted={setPlay} /> }]
  return (
    <div className="grid gap-3">
      <DataView state={games} isEmpty={g => g.length === 0} skeleton={<TableSkeleton columns={6} rows={1} />} empty={<EmptyState title="No games here">This server has not been told where the games are.</EmptyState>}>
        {g => <DataTable caption="Games" columns={all} rows={g} rowKey={x => x.game} sortParam="gsort" />}
      </DataView>
      <p className="type-body-sm text-muted-foreground">
        {name} is offered a game now and then, in place of two rounds, and can say no. The score is how much of the level they did by themselves: it moves the next level up or down, and never changes a skill.
      </p>
      {play && <GameFrame play={play} onOver={() => setPlay(null)} />}
    </div>
  )
}

function PlayNow({ learner, game, onStarted }: { learner: string; game: GameStanding; onStarted: (g: GameOut) => void }) {
  const queryClient = useQueryClient()
  const open = useAsyncAction(async () => {
    const offered = await api.openGame(learner, game.game)
    onStarted(await api.startGame(offered.id))
    void queryClient.invalidateQueries({ queryKey: keys.games(learner) })
  })
  return <AsyncButton variant="outline" phase={open.phase} error={open.error} onPress={() => void open.run()} labels={{ idle: `Play ${game.title}`, pending: 'Opening…', done: 'Opened' }} />
}
