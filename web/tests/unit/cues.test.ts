// The server's signs (src/flashtap/cues.py `Sign`, in the generated types) are strata-react's, no more and no fewer.
import { CUE_SIGNS } from 'strata-react'
import { expect, it } from 'vitest'
import openapi from '../../openapi.json'

it('names the signs strata-react draws', () => {
  expect([...openapi.components.schemas.Cue.properties.sign.enum].sort()).toEqual([...CUE_SIGNS].sort())
})
