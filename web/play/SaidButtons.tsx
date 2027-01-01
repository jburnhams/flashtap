import { useRef, type PointerEvent, type ReactNode } from 'react'
import { isSpeaking } from 'strata-react'
import { isQueued, useVoice } from './voice'

const BUTTONS = 'button, [role=button], [role=radio], [role=checkbox], [role=option], [role=row]'
/** Not said when a finger presses them: what pressing them brings is said instead. */
const DOES_SOMETHING = /^(check|undo|start again|clear|watch|skip)/i

/** What a button is, in words: what is printed on it, else the end of its name ("Row 1, space 3, yellow triangle"),
 * which is the picture on it. Nothing for an empty space, or a button that says something itself. */
export function wordsOn(button: Element): string {
  const name = button.getAttribute('aria-label') ?? button.querySelector('[aria-label]')?.getAttribute('aria-label') ?? button.querySelector('img')?.alt ?? ''
  if (/^(say|hear)\b/i.test(name)) return ''
  // What a picture draws in letters is not print: a tile of six ducks says "ducks".
  const print = button.cloneNode(true) as Element
  print.querySelectorAll('[role=img], [aria-hidden=true]').forEach(p => p.remove())
  const printed = (print.textContent ?? '').replace(/\s+/g, ' ').trim()
  if (/[\p{L}\p{N}]/u.test(printed)) return printed
  const parts = name.split(',').map(p => p.trim()).filter(p => !/^(look here|wrong|right|correct|chosen)$/i.test(p))
  const last = parts.at(-1) ?? ''
  if (/^(empty|a mark|space \d+|row \d+)$/i.test(last)) return ''
  return last.replace(/^(\p{L}.*?) \d+$/u, '$1') // a figure with no name is numbered ("duck 2"), which says its place in the line
}

/** What a mouse can be over: a button, else a picture (a figure in a line that nobody picks). */
const thingAt = (target: EventTarget) => {
  const el = target as Element
  const button = el.closest(BUTTONS)
  if (button) return button.matches(':disabled, [aria-disabled=true]') ? null : button
  const picture = el.closest('[role=img], img')
  // A picture's name with a number in it says what is to be counted or read from it ("7 apples", "a ruler, 5 cm").
  return picture && !/\d/.test(wordsOn(picture)) ? picture : null
}

/** Says everything on one of strata-react's boards as a mouse comes over it. A press only chooses, and says nothing (the
 * owner, 2027-01-01: "Every component should have name read on mouse over not click. Click is to choose"). A finger has
 * no mouse-over, so a finger's press is when it says it. The boards draw dozens of sorts of button, so it listens over
 * all of them here rather than asking each one, and a new board is covered the day it is added. */
export function SaidButtons({ on, children }: { on: boolean; children: ReactNode }) {
  const voice = useVoice()
  const over = useRef<Element | null>(null)
  const mine = useRef(false) // a name is being said: the next may cut it off, as nothing else may be
  const say = (thing: Element | null) => {
    const words = thing && wordsOn(thing)
    // A line waiting its turn is a round's result: a name said now would drop it.
    if (!on || !words || isQueued() || (isSpeaking() && !mine.current)) return
    mine.current = true
    voice.say(words, () => { mine.current = false })
    mine.current = isSpeaking()
  }
  const hover = (e: PointerEvent) => {
    const thing = thingAt(e.target)
    if (thing === over.current) return
    over.current = thing
    if (e.pointerType === 'mouse') say(thing)
  }
  const touch = (e: PointerEvent) => {
    const thing = thingAt(e.target)
    if (e.pointerType === 'touch' && thing && !DOES_SOMETHING.test(wordsOn(thing))) say(thing)
  }
  return <div className="contents" onPointerOver={hover} onPointerLeave={() => { over.current = null }} onPointerUpCapture={touch}>{children}</div>
}
