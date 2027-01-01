import { createContext, useContext, useLayoutEffect, useRef, type ReactNode } from 'react'
import { cn } from 'strata-react'

/** The smallest and largest a round is drawn: below the one it is unreadable, so a tiny window scrolls instead; above
 * the other a round with little in it (two numerals) would be a poster. */
export const LEAST = 0.4
export const MOST = 2.4
/** The narrowest a round is laid out: a small phone's width, under which its rows break up. */
const NARROWEST = 320
/** How much a bigger drawing counts against a fuller screen, when a layout is chosen (`fitScore`): 2 is the screen covered
 * alone, 3 that times how large it is drawn. Under 3, two answers filled the window and left the question tiny. */
const SIZE_COUNTS = 3

export type Room = { width: number; height: number }

/** How far a round laid out `size` is scaled so that all of it is seen in `room`. */
export function fitScale(room: Room, size: Room): number {
  if (size.width <= 0 || size.height <= 0 || room.width <= 0) return 1
  return Math.max(LEAST, Math.min(MOST, room.width / size.width, room.height / size.height))
}

/** How good a layout is: how much of the screen it covers, and more so the larger it is drawn. Rows of square tiles
 * grow with the width they are laid out at while the words above them do not, so this settles with the tiles about
 * twice as deep as everything else, and neither small words over huge tiles nor the other way about. */
export function fitScore(room: Room, size: Room): number {
  return fitScale(room, size) ** SIZE_COUNTS * size.width * size.height
}

/** The widths a round is tried at, from the narrowest up to one it would be drawn at 60% from. */
export function fitWidths(room: number): number[] {
  const out: number[] = []
  const last = room / 0.6
  for (let w = Math.min(NARROWEST, room); w < last; w *= 1.12) out.push(Math.round(w))
  return [...out, Math.round(room), Math.round(last)]
}

/** What a layout with one thing left alone on a line is worth beside an even one: it is kept only where nothing else
 * fits at near half the size (the owner, 2027-01-01: "split so multiple on each line never single"). */
const ALONE_COUNTS = 0.3
/** What a pattern broken over lines is worth beside one on a single line, which shows its repeats: it is split only
 * where one line would be drawn much smaller. */
const SPLIT_COUNTS = 0.4
/** What a layout is worth whose tiles are too narrow for what is in them ("365", three plates), which then runs over their edges. */
const SPILT_COUNTS = 0.3

/** Whether a row of things in `el` has wrapped and left one by itself. */
function oneAlone(el: HTMLElement): boolean {
  const lists = new Set<Element>(el.querySelectorAll('[role=grid], [role=group], ul, [data-pictures]'))
  for (const place of el.querySelectorAll('[data-place]')) lists.add(place.parentElement!) // the boxes of an arrangement, in a list with no role
  return [...lists].some(list => {
    const lines = new Map<number, number>()
    for (const item of list.children) {
      if (item.hasAttribute('data-sign')) continue // a plus between pictures is no thing to count
      const { top, width } = item.getBoundingClientRect()
      if (width > 0) lines.set(Math.round(top), (lines.get(Math.round(top)) ?? 0) + 1)
    }
    const counts = [...lines.values()]
    return counts.length > 1 && counts.at(-1) === 1 && counts.slice(0, -1).every(n => n > 1)
  })
}

/** Whether something in `el` is wider than the tile it is on. */
function spills(el: HTMLElement): boolean {
  return [...el.querySelectorAll<HTMLElement>('[role=row], [role=gridcell], button')].some(tile => tile.clientWidth > 0 && tile.scrollWidth > tile.clientWidth + 1)
}

/** Whether a strata-react `BalancedRow` in `el` is on more than one line. */
function isSplit(el: HTMLElement): boolean {
  return [...el.querySelectorAll<HTMLElement>('[data-balanced]')].some(row =>
    new Set([...row.querySelectorAll('[data-line]')].map(line => Math.round(line.getBoundingClientRect().top))).size > 1)
}

const Inside = createContext(false)

/** Play's screen: the area its rounds fill (`FitScreen`), with whatever goes above and below them. */
export function FitArea({ className, children, ...rest }: { className?: string; children: ReactNode; 'data-testid'?: string }) {
  return <Inside value={true}><div data-fit-area {...rest} className={cn('grid w-full gap-3', className)}>{children}</div></Inside>
}

/**
 * A round, drawn as large as the window takes with all of it in view (the owner, 2027-01-01: "everything should be as
 * big as possible to fill screen"; 2026-12-30: "no scrolling on game screen"). It is laid out at each of a range of
 * widths and the one that fills the window best is kept, scaled up or down to fit: shrinking alone left a round of a
 * few small things small, and one too tall narrow as well. It follows the window, and the round until it is first
 * pressed; after that it only ever shrinks, and only if it no longer fits, so nothing moves under a finger. Mount one
 * for each round. Outside a `FitArea` (a round shown on a grown-up's page) it is drawn as it is.
 */
export function FitScreen({ children }: { children: ReactNode }) {
  const inside = useContext(Inside)
  const outer = useRef<HTMLDivElement>(null)
  const ref = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const el = ref.current
    const box = outer.current
    /* v8 ignore next -- the refs are set by now, and every browser that runs the app has ResizeObserver */
    if (!inside || !el || !box || typeof ResizeObserver === 'undefined') return
    let pressed = false
    let left = 0
    let drawn = '' // what the last fit was for: our own change of size is no reason to fit again
    const sizeAt = (width: number): Room => {
      el.style.width = `${width}px`
      return { width: Math.max(width, el.scrollWidth), height: el.offsetHeight }
    }
    const fit = (again: boolean, changed = false) => {
      const room = roomFor(box)
      const width = parseFloat(el.style.width) || room.width
      const now = [room.width, Math.round(room.height), el.offsetHeight].join()
      if (now === drawn && !changed) return
      el.style.transform = '' // measured as laid out, so the answer is not swayed by how it was drawn before
      let best = width
      if (again || !drawn) {
        let score = -1
        for (const w of fitWidths(room.width)) {
          const s = fitScore(room, sizeAt(w)) * (spills(el) ? SPILT_COUNTS : 1) * (oneAlone(el) ? ALONE_COUNTS : isSplit(el) ? SPLIT_COUNTS : 1)
          if (s > score) [score, best] = [s, w]
        }
      }
      const size = sizeAt(best)
      const before = parseFloat(el.dataset.scale ?? '') || MOST
      const scale = again || !drawn ? fitScale(room, size) : Math.min(before, fitScale(room, size))
      // Once pressed, a round drawn at the same size stays where it is for as long as it fits there: what has grown
      // narrower is not centred again, which would slide an answer out from under the finger.
      const spare = Math.max(0, room.width - size.width * scale)
      left = !again && drawn && scale === before ? Math.min(left, spare) : spare / 2
      el.dataset.scale = String(scale)
      el.style.transformOrigin = 'top left'
      el.style.transform = `translateX(${left}px) scale(${scale})`
      box.style.height = `${size.height * scale}px`
      drawn = [room.width, Math.round(roomFor(box).height), el.offsetHeight].join()
    }
    const press = () => { pressed = true }
    const resized = () => fit(true)
    // A face or a picture that arrives late can change only widths, which no observer tells of: without this what was
    // kept depended on which came first.
    const arrived = () => fit(!pressed, true)
    const watch = new ResizeObserver(() => fit(!pressed))
    watch.observe(el)
    watch.observe(box.closest('[data-fit-area]')!) // what is above or below the round may come, go or wrap
    el.addEventListener('pointerdown', press, true)
    el.addEventListener('keydown', press, true)
    window.addEventListener('resize', resized)
    el.addEventListener('load', arrived, true) // an image's load does not bubble
    document.fonts?.addEventListener('loadingdone', arrived)
    fit(true)
    return () => {
      watch.disconnect()
      el.removeEventListener('pointerdown', press, true)
      el.removeEventListener('keydown', press, true)
      window.removeEventListener('resize', resized)
      el.removeEventListener('load', arrived, true)
      document.fonts?.removeEventListener('loadingdone', arrived)
    }
  }, [inside])
  if (!inside) return <>{children}</>
  return <div ref={outer} className="min-w-0"><div ref={ref} data-fit>{children}</div></div>
}

/** What the window leaves a round: the width it is given, and the height under it less what the page puts below it. */
function roomFor(box: HTMLElement): Room {
  const at = box.getBoundingClientRect()
  const area = box.closest<HTMLElement>('[data-fit-area]')!
  let below = area.getBoundingClientRect().bottom - at.bottom
  for (let up = area.parentElement; up; up = up.parentElement) {
    const s = getComputedStyle(up)
    below += (parseFloat(s.paddingBottom) || 0) + (parseFloat(s.marginBottom) || 0)
  }
  return { width: box.clientWidth, height: window.innerHeight - (at.top + window.scrollY) - below }
}
