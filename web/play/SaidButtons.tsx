import { useRef, type MouseEvent, type PointerEvent, type ReactNode } from 'react'
import { isSpeaking } from 'strata-react'
import { useVoice } from './voice'

const BUTTONS = 'button, [role=button], [role=radio], [role=checkbox], [role=option], [role=row]'
/** Said when a mouse comes over them, but not when pressed: what pressing them brings is said instead. */
const DOES_SOMETHING = /^(check|undo|start again|clear|watch|skip)/i

/** What a button is, in words: what is printed on it, else the end of its name ("Row 1, space 3, yellow triangle"),
 * which is the picture on it. Nothing for an empty space, or a button that says something itself. */
export function wordsOn(button: Element): string {
  const name = button.getAttribute('aria-label') ?? button.querySelector('[aria-label]')?.getAttribute('aria-label') ?? button.querySelector('img')?.alt ?? ''
  if (/^(say|hear)\b/i.test(name)) return ''
  const printed = (button.textContent ?? '').replace(/\s+/g, ' ').trim()
  if (/[\p{L}\p{N}]/u.test(printed)) return printed
  const parts = name.split(',').map(p => p.trim()).filter(p => !/^(look here|wrong|right|correct|chosen)$/i.test(p))
  const last = parts.at(-1) ?? ''
  return /^(empty|a mark|space \d+|row \d+)$/i.test(last) ? '' : last
}

/** Says each button on one of strata-react's boards: as a mouse comes over it, and as it is pressed (the owner,
 * 2027-01-01: "no voice over on buttons"). The boards draw dozens of sorts of button, so it listens over all of them
 * here rather than asking each one. A board that says a press itself is left to. */
export function SaidButtons({ on, children }: { on: boolean; children: ReactNode }) {
  const voice = useVoice()
  const over = useRef<Element | null>(null)
  const mine = useRef(false) // a button's word is being said: the next button may cut it off, as nothing else may be
  const say = (words: string) => {
    mine.current = true
    voice.say(words, () => { mine.current = false })
    mine.current = isSpeaking()
  }
  const buttonAt = (target: EventTarget) => {
    const button = (target as Element).closest(BUTTONS)
    return button && !button.matches(':disabled, [aria-disabled=true]') ? button : null
  }
  const hover = (e: PointerEvent) => {
    const button = buttonAt(e.target)
    if (button === over.current) return
    over.current = button
    if (e.pointerType !== 'mouse' || !on || !button || (isSpeaking() && !mine.current)) return
    const words = wordsOn(button)
    if (words) say(words)
  }
  const press = (e: MouseEvent) => {
    const button = buttonAt(e.target)
    if (!on || !button) return
    const words = wordsOn(button)
    if (words && !DOES_SOMETHING.test(words)) say(words)
  }
  return <div className="contents" onPointerOver={hover} onPointerLeave={() => { over.current = null }} onClickCapture={press}>{children}</div>
}
