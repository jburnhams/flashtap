import { coinWidth, fitGrid } from '../../play/fit'
import { describe, expect, it } from 'vitest'
import { longestSharedLine, promptSize, tileText, WRAPS_FROM, longestSharedWord, sharedWordSize } from '../../play/fit'

describe('tileText: what a tile string is drawn as', () => {
  it.each([
    ['noto:cat', 'picture'],
    ['lucide:ear', 'picture'],
    ['4 + 2 = 6 + 0', 'sentence'],
    ['34 and 44', 'sentence'],
    ['2 + 4', 'sentence'],
    ['6 cm', 'sentence'], // an amount stays on one line
    ['7', 'plain'],
    ['Wednesday', 'plain'],
    ['police car', 'plain'],
    ['noto:banana noto:banana noto:banana', 'plain'], // a run of pictures is a group, drawn by its own view
    ['The glue held it', 'wrapped'],
    ['Goldilocks put a napkin under the short leg of the table', 'wrapped'],
  ])('%s is %s', (text, kind) => {
    expect(tileText(text)).toBe(kind)
  })

  it('starts wrapping at the length where a phrase stops fitting a tile at the picture size', () => {
    const phrase = (n: number) => `${'a'.repeat(Math.floor((n - 1) / 2))} ${'b'.repeat(Math.ceil((n - 1) / 2))}` // n characters with one space
    expect(phrase(WRAPS_FROM - 1)).toHaveLength(WRAPS_FROM - 1)
    expect(tileText(phrase(WRAPS_FROM - 1))).toBe('plain')
    expect(tileText(phrase(WRAPS_FROM))).toBe('wrapped')
  })
})

describe('promptSize: a prompt steps its title down with its length', () => {
  it('keeps a short question at the normal size and steps a sentence or two down', () => {
    expect(promptSize('Which one is a cat?')).toBe('normal')
    expect(promptSize('Why did the spoon stay on the table this time?')).toBe('long')
    expect(promptSize('Why did the spoon stay on the table this time, when it fell off before and nobody knew why it fell?')).toBe('longer')
  })

  it('has its boundaries at 45 and 90 characters', () => {
    expect(promptSize('a'.repeat(45))).toBe('normal')
    expect(promptSize('a'.repeat(46))).toBe('long')
    expect(promptSize('a'.repeat(90))).toBe('long')
    expect(promptSize('a'.repeat(91))).toBe('longer')
  })
})

describe('longestSharedWord', () => {
  it('gives the longest length for printed words of different lengths, so no tile is drawn smaller than the rest', () => {
    expect(longestSharedWord(['were', 'what', 'where', 'when'])).toBe(5)
    expect(sharedWordSize(5)).toBe('min(var(--type-picture-size, 4.5rem), 75cqi, 28cqi)')
  })
  it('is 0 for words of one length, a numeral, a letter, a picture name or a single tile', () => {
    expect(longestSharedWord(['were', 'what', 'when'])).toBe(0)
    expect(longestSharedWord(['12', '345'])).toBe(0)
    expect(longestSharedWord(['b', 'dd'])).toBe(0)
    expect(longestSharedWord(['noto:cat', 'noto:dog-face'])).toBe(0)
    expect(longestSharedWord(['where'])).toBe(0)
  })
})

describe('longestSharedLine', () => {
  it('sizes a short amount as the longest sum beside it, so the odd one out is no clue', () => {
    expect(longestSharedLine(['2p and 1p', '2p', '2p and 2p'])).toBe(9)
    expect(longestSharedLine(['6 cm', '10 cm'])).toBe(5)
  })
  it('is 0 with no sum, or with a picture or a phrase among them', () => {
    expect(longestSharedLine(['2', '12'])).toBe(0)
    expect(longestSharedLine(['2p and 1p', 'noto:cat'])).toBe(0)
    expect(longestSharedLine(['2p and 1p', 'The glue held it'])).toBe(0)
  })
})

describe('a round of picture tiles', () => {
  it('is laid out in one row up to four, and two beyond, fewer across on a phone', () => {
    expect(fitGrid(4)).toEqual({ '--wide': 4, '--deep': 1, '--narrow': 2, '--tall': 2 })
    expect(fitGrid(6)).toEqual({ '--wide': 3, '--deep': 2, '--narrow': 3, '--tall': 2 })
  })
})

describe('coinWidth: a coin is as large as the fullest tile lets it be', () => {
  it.each([[1, 'w-[70%]'], [2, 'w-[44%]'], [4, 'w-[44%]'], [5, 'w-[28%]'], [0, 'w-[28%]']])('%s coins', (most, width) => {
    expect(coinWidth(most)).toBe(width)
  })
})
