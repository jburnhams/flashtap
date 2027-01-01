// What a round made ahead is called and where it is drawn, for the lists that show one.
import type { MadeRow } from './api'

type Drawn = Pick<MadeRow, 'mode' | 'template_id' | 'version' | 'level' | 'seed'>
export const nameOf = (r: Drawn) => (r.template_id ?? r.mode).replaceAll('_', ' ')
export const roundName = (r: Drawn) => `${nameOf(r)}${r.level === null ? '' : `, step ${r.level + 1}`}`

/** Where the round is drawn alone: the same page the round review takes its screenshots of. */
export const roundLink = (r: Drawn) => {
  const q = new URLSearchParams(r.template_id ? { template: r.template_id, version: String(r.version) } : { mode: r.mode })
  q.set('seed', String(r.seed))
  if (r.level !== null) q.set('level', String(r.level))
  return `/review/round?${q.toString()}`
}
