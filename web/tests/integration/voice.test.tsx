import { afterEach, describe, expect, it, vi } from 'vitest'
import { installFakeSpeech, renderWithStrata } from 'strata-react/testing'
import { screen, waitFor } from '@testing-library/react'
import { dropQueued, ProvideVoice } from '../../play/voice'
import { useVoice } from '../../src/voice'

// Outside the app's VoiceProvider (a story of one part, a screen rendered alone) the voice is the browser's: no clips
// list is read, and a sound is described, never spelled out.
function Probe() {
  const voice = useVoice()
  return <button onClick={() => voice.say('Listen. /ʃ/')}>{voice.words('Listen. /ʃ/')} {voice.parts('Try again.')[0]?.clip ?? 'no clip'}</button>
}

describe('useVoice outside the app', () => {
  let speech: ReturnType<typeof installFakeSpeech>
  afterEach(() => speech.uninstall())

  it('speaks with the browser alone', () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    renderWithStrata(<Probe />)
    const b = screen.getByRole('button', { name: 'Listen. a sound. no clip' })
    b.click()
    expect(speech.said).toMatchObject([{ text: 'Listen. a sound.', clip: null, lang: 'en-GB' }])
  })

  it('says a line after the one being said has ended, and drops it when a newer line takes over', async () => {
    speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    let voice!: ReturnType<typeof useVoice>
    function Grab() {
      voice = useVoice()
      return null
    }
    renderWithStrata(<Grab />)
    voice.say('First.')
    const ended = vi.fn()
    voice.sayAfter('Second.', ended)
    expect(speech.said.map(s => s.text)).toEqual(['First.']) // queued, not talking over it
    speech.finish()
    await waitFor(() => expect(speech.said.map(s => s.text)).toEqual(['First.', 'Second.']))
    speech.finish()
    expect(ended).toHaveBeenCalledOnce()
    // a line still waiting is dropped by a newer say, and can be cancelled
    voice.say('Third.')
    voice.sayAfter('Stale.')
    voice.say('Fourth.')
    const cancel = voice.sayAfter('Cancelled.')
    cancel()
    cancel()
    voice.sayAfter('Left behind.')
    dropQueued() // the screen has gone
    dropQueued()
    speech.finish()
    await new Promise(resolve => setTimeout(resolve, 120))
    expect(speech.said.map(s => s.text)).toEqual(['First.', 'Second.', 'Third.', 'Fourth.'])
  })

  it('reports a queued line as ended at once where nothing can be said', () => {
    let voice!: ReturnType<typeof useVoice>
    function Grab() {
      voice = useVoice()
      return null
    }
    renderWithStrata(<Grab />) // no speech installed: jsdom has none, so there is nothing to wait for or to say
    const ended = vi.fn()
    voice.sayAfter('Nothing to say it with.', ended)
    expect(ended).toHaveBeenCalledOnce()
  })

  it('does the same over the app’s clips', () => {
    let voice!: ReturnType<typeof useVoice>
    function Grab() {
      voice = useVoice()
      return null
    }
    renderWithStrata(<ProvideVoice clips={{ clips: { 'Try again.': 'voice/clips/a.wav' }, sounds: [] }} ready><Grab /></ProvideVoice>)
    const ended = vi.fn()
    voice.sayAfter('Nothing to say it with.', ended)
    expect(ended).toHaveBeenCalledOnce()
    expect(voice.printed('Listen. /ʃ/')).toBe('Listen. /ʃ/')
    expect(voice.parts('Try again.')[0]?.clip).toContain('voice/clips/a.wav') // the line's own clip is what plays
    expect(voice.words('Try again.')).toBe('Try again.')
  })
})
