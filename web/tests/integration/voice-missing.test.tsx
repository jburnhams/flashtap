import { describe, expect, it, vi } from 'vitest'
import { installFakeSpeech, renderWithStrata } from 'strata-react/testing'
import { waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { isQueued, ProvideVoice, useVoice, type Voice } from '../../play/voice'
import { VoiceProvider } from '../../src/voice'
import { mock, server } from '../utils/server'

const logged = vi.hoisted(() => vi.fn())
vi.mock('strata-react', async importActual => ({ ...(await importActual<object>()), logClientEvent: logged }))

describe('a line with no voice clip', () => {
  it('is logged each time it is said, and once for a hear button', async () => {
    const speech = installFakeSpeech([{ lang: 'en-GB', name: 'Daniel' }])
    let voice!: Voice
    function Grab() {
      voice = useVoice()
      return null
    }
    renderWithStrata(
      <ProvideVoice clips={{ clips: { 'Well done.': 'a.wav' }, sounds: [] }} ready>
        <Grab />
      </ProvideVoice>,
    )
    voice.say('Well done. Try again.')
    voice.say('Try again.')
    voice.parts('Find the cow.')
    voice.parts('Find the cow.')
    expect(logged.mock.calls).toEqual([
      ['error', 'No voice clip: Try again.'],
      ['error', 'No voice clip: Try again.'],
      ['error', 'No voice clip: Find the cow.'],
    ])
    // a queued line is logged when it is said, and not at all when it is dropped first
    logged.mockClear()
    voice.sayAfter('Stale line.')()
    voice.sayAfter('Queued line.')
    expect(logged).not.toHaveBeenCalled()
    speech.finish()
    await waitFor(() => expect(logged.mock.calls).toEqual([['error', 'No voice clip: Queued line.']]))
    speech.finish()
    speech.uninstall()
  })

  it('may bring on another queued line as it ends, which is not dropped', () => {
    let voice!: Voice
    function Grab() {
      voice = useVoice()
      return null
    }
    renderWithStrata(<ProvideVoice clips={undefined} ready><Grab /></ProvideVoice>)
    const last = vi.fn()
    // No speech on this machine: each line ends as soon as it is asked for.
    voice.sayAfter('One.', () => { voice.sayAfter('Two.', last) })
    expect(last).toHaveBeenCalledTimes(1)
    expect(isQueued()).toBe(false)
  })

  it('has the list read again, once it is old and not at every line', async () => {
    let voice!: Voice
    function Grab() {
      voice = useVoice()
      return null
    }
    const reads = vi.fn()
    server.use(http.get('*/api/v1/voice', () => { reads(); return HttpResponse.json(mock.voice) }))
    renderWithStrata(<VoiceProvider><Grab /></VoiceProvider>)
    await waitFor(() => expect(voice.ready).toBe(true))
    voice.say('A line nobody made.')
    expect(reads).toHaveBeenCalledTimes(1) // just read
    const now = Date.now()
    vi.spyOn(Date, 'now').mockReturnValue(now + 11 * 60_000)
    voice.say('A line nobody made.')
    voice.say('Another line nobody made.')
    await waitFor(() => expect(reads).toHaveBeenCalledTimes(2))
    vi.restoreAllMocks()
  })
})
