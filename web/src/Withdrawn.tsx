// "Was the review right to take these out?" The rounds the round review withdrew in the last three days, each with
// what it found, under tomorrow's list (the owner, 2027-01-01: check them next day and carry the good ones over). A
// round opens as a learner meets it, and "Put back" returns it to every set it was made for, where it waits like any
// other. One that could not be played now says why in place of the button. Nothing withdrawn, nothing shown.
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Alert, DataTable, DataView, describeActionError, format, RowAction, Skeleton, TextLink, useLoad, type Column } from 'strata-react'
import { api, keys, type WithdrawnRow } from './api'
import { roundLink, roundName } from './madeRound'

export function Withdrawn() {
  const rows = useLoad({ queryKey: keys.withdrawnRounds, queryFn: api.withdrawnRounds })
  return (
    <DataView state={rows} isEmpty={() => false} skeleton={<Skeleton className="h-8 w-64" />} empty={null}>
      {r => <WithdrawnRows rows={r} />}
    </DataView>
  )
}

function WithdrawnRows({ rows }: { rows: WithdrawnRow[] }) {
  const queryClient = useQueryClient()
  const back = useMutation({
    mutationFn: (r: WithdrawnRow) => api.putBack(r.made),
    // Read again after a failure too: most likely it is back already, or its template has changed.
    onSettled: () => Promise.all([queryClient.invalidateQueries({ queryKey: keys.withdrawnRounds }), queryClient.invalidateQueries({ queryKey: keys.madeRounds })]),
  })
  const failed = back.isError && <Alert tone="danger" title={`${roundName(back.variables)} was not put back`} announce>{describeActionError(back.error)}</Alert>
  if (rows.length === 0) return failed || null
  const columns: Column<WithdrawnRow>[] = [
    { key: 'round', header: 'Round', value: roundName, cell: r => <TextLink to={roundLink(r)}>{roundName(r)}</TextLink> },
    {
      key: 'found',
      header: 'What the review found',
      sort: false,
      cell: r => (
        <ul className="grid gap-2 whitespace-normal">
          {r.findings.map((f, i) => (
            <li key={i}>
              {f.title && <p className="type-label">{f.title}</p>}
              {f.body && <p className="type-body-sm text-muted-foreground">{f.body}</p>}
            </li>
          ))}
        </ul>
      ),
    },
    { key: 'sets', header: 'In sets', numeric: true, hideBelow: 'md', value: r => r.sets, cell: r => format.integer(r.sets) },
    {
      key: 'back',
      header: 'Put back',
      hideHeader: true,
      sort: false,
      cell: r => (r.barred ? <span className="type-body-sm text-muted-foreground whitespace-normal">{r.barred}</span> : <RowAction label="Put back" subject={roundName(r)} disabled={back.isPending} onClick={() => back.mutate(r)} />),
    },
  ]
  return (
    <section className="grid gap-3" aria-labelledby="withdrawn">
      <h2 id="withdrawn" className="type-heading">Withdrawn by the review</h2>
      <p className="type-body-sm text-muted-foreground">Taken out in the last three days and not played. Open one to judge it, and put back what is fine: it waits in the sets again and is not reviewed twice.</p>
      {failed}
      <DataTable caption="Rounds withdrawn by the review" columns={columns} rows={rows} rowKey={r => r.made} />
    </section>
  )
}
