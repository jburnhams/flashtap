import { useEffect, useRef, type ReactNode } from 'react'

/** The smallest the game screen is drawn: below this it is unreadable, so a tiny window scrolls instead. */
const LEAST = 0.4

/**
 * How far the game screen is scaled to fit its window: `height` px of it, starting `top` px down with `below` px of the
 * page under it, in a window `room` px high.
 */
export function fitScale(room: number, top: number, height: number, below: number): number {
  return height > 0 ? Math.max(LEAST, Math.min(1, (room - top - below) / height)) : 1
}

/**
 * The game screen, never scrolled (the owner, 2026-12-30: "no scrolling on game screen"): where what is on it is
 * taller than the window, all of it is drawn smaller. It follows the window and the round as they change.
 */
export function FitScreen({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = ref.current
    /* v8 ignore next -- the ref is set by now, and every browser that runs the app has ResizeObserver */
    if (!el || typeof ResizeObserver === 'undefined') return
    const fit = () => {
      // neither measure moves with the scale (its origin is the top), so it is set without being cleared first
      const top = el.getBoundingClientRect().top + window.scrollY
      const height = el.offsetHeight
      // the page's own space under the screen, which stays when the screen is drawn smaller
      let below = 0
      for (let up = el.parentElement; up; up = up.parentElement) below += parseFloat(getComputedStyle(up).paddingBottom) || 0
      const scale = fitScale(window.innerHeight, top, height, below)
      el.style.willChange = scale === 1 ? '' : 'transform' // drawn as its own layer from the start, the same each time
      el.style.transformOrigin = 'top center'
      el.style.transform = scale === 1 ? '' : `scale(${scale})`
      el.style.marginBottom = scale === 1 ? '' : `${(scale - 1) * height}px`
    }
    const watch = new ResizeObserver(fit)
    watch.observe(el)
    window.addEventListener('resize', fit)
    fit()
    return () => {
      watch.disconnect()
      window.removeEventListener('resize', fit)
    }
  }, [])
  return <div ref={ref}>{children}</div>
}
