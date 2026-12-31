import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { joined, partsOf, printed, segments } from '../../play/voice'

// The server cuts a sentence into lines the same way (src/flashtap/voice.py `segments`, tests/unit/test_voice.py reads
// this file too): a clip is found by its line's text, so the two must agree to the character.
const fixture = JSON.parse(readFileSync(new URL('../fixtures/voice-segments.json', import.meta.url), 'utf8')) as {
  cases: [string, string[]][]
  joins: [string, string[], string[] | null][]
}

describe('voice segments', () => {
  it.each(fixture.cases)('cuts %j as the server does', (text, want) => {
    expect(segments(text)).toEqual(want)
  })
})

describe('voice joins', () => {
  // A sentence that ends in a noun is made as a head and a tail (voice.py `split`); the server's `parts` finds them the same way.
  it.each(fixture.joins)('says %j with the clips it has (%j)', (line, have, want) => {
    expect(joined(line, Object.fromEntries(have.map(h => [h, `${h}.wav`])))).toEqual(want ?? [line])
  })

  it('plays a head and a tail as two parts of one sentence', () => {
    const clips = { clips: { 'Yes!': 'yes.wav', 'There are': 'are.wav', '3 ducks.': 'ducks.wav' }, sounds: [] }
    expect(partsOf('Yes! There are 3 ducks.', clips).map(p => [p.text, p.clip])).toEqual([['Yes!', 'yes.wav'], ['There are', 'are.wav'], ['3 ducks.', 'ducks.wav']])
  })
})

describe('voice parts', () => {
  const voice = { clips: { 'Find the sound': 'find.wav' }, sounds: [{ line: '/b/', describe: 'the first sound in bus' }] } as unknown as Parameters<typeof partsOf>[1]
  it('plays a sound said again at once from its clip each time, and describes it once when the browser says the sentence', () => {
    expect(partsOf('Find the sound /b/ /b/ /b/, as in bus.', voice).map(p => p.text)).toEqual(['Find the sound', 'the first sound in bus.', 'as in bus.'])
    const recorded = { ...voice!, clips: { ...voice!.clips, '/b/': 'b.wav', 'as in bus.': 'bus.wav' } }
    expect(partsOf('Find the sound /b/ /b/ /b/, as in bus.', recorded).map(p => p.clip)).toEqual(['find.wav', 'b.wav', 'b.wav', 'b.wav', 'bus.wav'])
    // one line short of a clip: the browser says it all, the sound described once
    expect(partsOf('Find the sound /b/ /b/ /b/, as in bus.', { ...recorded, clips: { 'Find the sound': 'find.wav', '/b/': 'b.wav' } }).map(p => p.text)).toEqual(['Find the sound', 'the first sound in bus.', 'as in bus.'])
  })
})

describe('a rhyme', () => {
  it('plays a repeated line each time it comes', () => {
    const clips = { clips: { 'Rain, go away.': 'rain.wav', 'Come again.': 'come.wav' }, sounds: [] }
    expect(partsOf('Rain, go away. Come again. Rain, go away.', clips).map(p => p.clip)).toEqual(['rain.wav', 'come.wav', 'rain.wav'])
  })
})

describe('printed sounds', () => {
  const voice = { clips: {}, sounds: [{ line: '/ʃ/', describe: 'the first sound in ship' }] } as unknown as Parameters<typeof printed>[1]

  it('says where a sound is heard, never its symbol, and leaves other slashes alone', () => {
    expect(printed('Yes! sh makes /ʃ/. 1/2/3', voice)).toBe('Yes! sh makes the first sound in ship. 1/2/3')
  })
})
