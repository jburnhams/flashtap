/**
 * How a tile's text and a round's prompt are sized (docs/stories.md: a story's questions and answers are sentences, not a
 * word or a picture). Pure, so the choice is unit tested; the sizes themselves are CSS (`styles/theme.css`: `fit-line`,
 * `prompt-long`), which reads the tile's own width and the text's length, so the same text renders the same twice and
 * needs no measuring in script. A story's wrapped answer is sized by strata-react's ChoiceGrid `fitText` (2.4.9), not here.
 */

/** A picture name from the server's catalogue (`noto:cat`, `lucide:ear`). */
export const PICTURE_NAME = /^(noto|lucide):[a-z0-9-]+$/
/** A number sentence ("4 + 2 = 6 + 0", "34 and 44"): numerals and a space, never a picture name. */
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
  if (SENTENCE.test(picture) && picture.length > 5) return 'sentence'
  if (PICTURE_NAME.test(picture)) return 'picture'
  // A run of picture names (a group of bananas) is drawn by its own view, not as words.
  if (picture.split(' ').every(t => PICTURE_NAME.test(t))) return 'plain'
  if (picture.length >= WRAPS_FROM && picture.includes(' ')) return 'wrapped'
  return 'plain'
}

/** Printed words of different lengths among one question's tiles (were, what, where): the library sizes a word by its
 * own length, so the longer one is drawn smaller and the odd size points at the answer. True when they should share one
 * size (ChoiceGrid's `fitText`, which sizes every tile by the longest). */
export function wordsShareASize(pictures: readonly string[]): boolean {
  if (pictures.length < 2) return false
  if (!pictures.every(p => tileText(p) === 'plain' && /^\p{L}{3,}$/u.test(p))) return false
  return new Set(pictures.map(p => [...p].length)).size > 1
}

export type PromptSize = 'normal' | 'long' | 'longer'
/** A prompt's size step, from its length: the title's size follows it down so a question of a sentence or two fits the phone. */
export function promptSize(prompt: string): PromptSize {
  const n = prompt.length
  if (n > 90) return 'longer'
  if (n > 45) return 'long'
  return 'normal'
}
