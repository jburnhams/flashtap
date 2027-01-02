/**
 * How a tile's text and a round's prompt are sized (docs/stories.md: a story's questions and answers are sentences, not a
 * word or a picture). Pure, so the choice is unit tested; the sizes themselves are CSS (`styles/theme.css`: `fit-line`,
 * `prompt-long`), which reads the tile's own width and the text's length, so the same text renders the same twice and
 * needs no measuring in script. A story's wrapped answer is sized by strata-react's ChoiceGrid `fitText` (2.4.9), not here.
 */

/** A picture name from the server's catalogue (`noto:cat`, `lucide:ear`), or artwork made for a template (`art:scene-farm-yard`). */
export const PICTURE_NAME = /^(noto|lucide|art):[a-z0-9-]+$/
/** A number sentence or an amount ("4 + 2 = 6 + 0", "34 and 44", "2 + 4", "6 cm"): numerals and a space, never a picture
 * name. However short, it is one line: broken over two it reads as two things. */
const SENTENCE = /^(?=.*\d)(?=.* )[\d?+−=<> a-z]+$/
/** Text longer than a word or two that wraps on its tile: a story's answer ("The glue held it"). */
export const WRAPS_FROM = 12

export type TileText =
  | 'picture' // a name from the catalogue, drawn by Picture
  | 'sentence' // a number sentence, one line sized to the tile
  | 'wrapped' // a phrase or sentence of words: drawn as text, ChoiceGrid's `fitText` wraps and sizes it
  | 'plain' // a numeral, a letter, a word: drawn as it is, at the picture's size

/** What a tile's `picture` string is, which decides how it is drawn. */
export function tileText(picture: string): TileText {
  if (SENTENCE.test(picture)) return 'sentence'
  if (PICTURE_NAME.test(picture)) return 'picture'
  // A run of picture names (a group of bananas) is drawn by its own view, not as words.
  if (picture.split(' ').every(t => PICTURE_NAME.test(t))) return 'plain'
  if (picture.length >= WRAPS_FROM && picture.includes(' ')) return 'wrapped'
  return 'plain'
}

/** Printed words of different lengths among one question's tiles (were, what, where): the library sizes a word by its
 * own length, so the longer one is drawn smaller and the odd size points at the answer. When they differ, every word is
 * drawn at the size the longest would get (`sharedWordSize`), as the library sizes a word of that length. */
export function longestSharedWord(pictures: readonly string[]): number {
  if (pictures.length < 2) return 0
  if (!pictures.every(p => tileText(p) === 'plain' && /^\p{L}{3,}$/u.test(p))) return 0
  const lengths = pictures.map(p => [...p].length)
  return new Set(lengths).size > 1 ? Math.max(...lengths) : 0
}

/** The length every tile of a question is sized as when one of them is a number sentence or an amount: the longest's. Sized
 * by its own, a lone "2p" beside "2p and 1p" filled its tile and pointed at the answer. 0 when no tile is one, or when one
 * is a picture or a phrase that wraps. */
export function longestSharedLine(pictures: readonly string[]): number {
  const kinds = pictures.map(tileText)
  if (!kinds.includes('sentence') || !kinds.every(k => k === 'sentence' || k === 'plain')) return 0
  return Math.max(...pictures.map(p => p.length))
}

/** The CSS font size of a word among tiles whose longest word has `n` letters (strata-react's own word rule, 140 / n of the tile's width). */
export function sharedWordSize(n: number): string {
  return `min(var(--type-picture-size, 4.5rem), 75cqi, ${Math.round((140 / n) * 10) / 10}cqi)`
}

export type PromptSize = 'normal' | 'long' | 'longer'
/** A prompt's size step, from its length: the title's size follows it down so a question of a sentence or two fits the phone. */
export function promptSize(prompt: string): PromptSize {
  const n = prompt.length
  if (n > 90) return 'longer'
  if (n > 45) return 'long'
  return 'normal'
}

/** How `n` picture tiles are laid out so that all fit the screen (theme.css `fit-board`): across and down, wide and narrow. */
export function fitGrid(n: number) {
  const few = n <= 4
  return {
    '--wide': few ? n : Math.ceil(n / 2),
    '--deep': few ? 1 : 2,
    '--narrow': few ? 2 : 3,
    '--tall': Math.ceil(n / (few ? 2 : 3)),
  }
}

/** How wide each coin is where the tile with the most has `most`: as large as they fit, and the same on every tile, so
 * that a 2p is no bigger for being alone. 0: not on a tile, where a row of three is as wide as it gets. */
export const coinWidth = (most: number) => (most === 1 ? 'w-[70%]' : most >= 2 && most <= 4 ? 'w-[44%]' : 'w-[28%]')
