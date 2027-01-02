import { describe, expect, it } from 'vitest'
import { http, HttpResponse } from 'msw'
import { paths } from '../../src/api'
import { rounds } from '../../src/mocks/fixtures'
import { server } from '../utils/server'
import { render } from '@testing-library/react'
import { pictureNode } from '../../play/Board'
import { Picture } from '../../play/Picture'
import { Addresses } from '../../play/pictures'
import { addresses } from '../../src/pictures'
import { openApp, screen, within } from '../utils/render'

// Pictures by name (0.56.0): the server sends a catalogue name (`noto:cat`) for a picture, and the tile draws the
// icon strata-react's Picture serves from the icon folder; any other text is still drawn as it is.

const NAMES = ['noto:cat', 'noto:dog', 'noto:frog'] as const

describe('Pictures by name on a tile', () => {
  it('draws a sum on its own as one line, sized by its length', () => {
    const { container } = render(<>{pictureNode('4 + 2 = 6')}</>)
    expect(container.querySelector<HTMLElement>('.fit-line')?.style.getPropertyValue('--chars')).toBe('9')
  })

  it('draws a catalogue name as the icon file, hidden from a screen reader', async () => {
    const round = rounds.left_right
    const named = { ...round, options: round.options.map((o, i) => ({ ...o, picture: NAMES[i % NAMES.length]! })) }
    server.use(http.get(`*${paths.round}`, () => HttpResponse.json(named)))
    openApp('/')
    await screen.findByRole('heading', { level: 1, name: /^Which one is on the (left|right)/ })
    const tiles = within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')
    expect(tiles.length).toBeGreaterThanOrEqual(2)
    const icon = document.querySelector('img[src$="pictures/noto/cat.svg"]')
    expect(icon).not.toBeNull()
    expect(icon?.closest('[aria-hidden="true"]')).not.toBeNull()
  })

  it('keeps a sign between pictures as text, between the icons', async () => {
    // A round's `show` can mix names with a sign (`+` in an addition): the names are icon files, the sign is text.
    const round = rounds.add
    server.use(http.get(`*${paths.round}`, () => HttpResponse.json({ ...round, show: 'noto:cat + noto:dog' })))
    openApp('/')
    await screen.findByRole('heading', { level: 1, name: round.prompt })
    expect(document.querySelector('img[src$="pictures/noto/cat.svg"]')).not.toBeNull()
    expect(document.querySelector('img[src$="pictures/noto/dog.svg"]')).not.toBeNull()
    expect(document.body.textContent).toContain('+')
  })

  it('draws pictures set out in groups, an em space or several between them', async () => {
    const round = rounds.add
    server.use(http.get(`*${paths.round}`, () => HttpResponse.json({ ...round, show: 'noto:cat noto:cat\u2003noto:dog noto:dog\u2003\u2003noto:frog' })))
    openApp('/')
    await screen.findByRole('heading', { level: 1, name: round.prompt })
    const icon = (name: string) => document.querySelectorAll(`img[src$="pictures/noto/${name}.svg"]`)
    expect([icon('cat').length, icon('dog').length, icon('frog').length]).toEqual([2, 2, 1])
    expect(document.body.textContent).not.toContain('noto:')
  })

  it("keeps the speaker for a story when there is no picture library", async () => {
    const round = rounds.add
    server.use(http.get(`*${paths.round}`, () => HttpResponse.json({ ...round, show: 'story:bear-cave' })))
    openApp('/')
    await screen.findByRole('heading', { level: 1, name: round.prompt })
    // With no library to ask (the app's entry provides one, src/pictures.tsx), the speaker stays.
    expect(document.querySelector('img[src$="pictures/noto/speaker-high-volume.svg"]')).not.toBeNull()
  })

  it('draws artwork made for a template from the library', () => {
    const from = addresses({ url: '/etch/', pictures: {} })
    render(
      <Addresses.Provider value={from}>
        <Picture name="art:scene-farm-yard" label="Farm yard" />
      </Addresses.Provider>,
    )
    expect(document.querySelector('img[src="/etch/api/v1/picture?name=farm+yard+scene"]')).not.toBeNull()
  })

  it('draws no artwork where there is no library to ask', () => {
    const view = render(<Picture name="art:scene-farm-yard" label="Farm yard" />)
    expect(view.container.querySelector('img')).toBeNull()
  })
})
