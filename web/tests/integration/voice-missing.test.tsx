import { describe, expect, it, vi } from 'vitest'
import { installFakeSpeech, renderWithStrata } from 'strata-react/testing'
import { waitFor } from '@testing-library/react'
import { ProvideVoice, useVoice, type Voice } from '../../play/voice'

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
    speech.uninstall()
  })
})
