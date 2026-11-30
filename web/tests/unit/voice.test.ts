import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { partsOf, segments } from '../../play/voice'

// The server cuts a sentence into lines the same way (src/flashtap/voice.py `segments`, tests/unit/test_voice.py reads
// this file too): a clip is found by its line's text, so the two must agree to the character.
const fixture = JSON.parse(readFileSync(new URL('../fixtures/voice-segments.json', import.meta.url), 'utf8')) as { cases: [string, string[]][] }

describe('voice segments', () => {
  it.each(fixture.cases)('cuts %j as the server does', (text, want) => {
    expect(segments(text)).toEqual(want)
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
