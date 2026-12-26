import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { Picture, StrataQueryProvider } from 'strata-react'
import { describe, expect, it } from 'vitest'
import { StoryPicture, SvgPicture } from '../../play/pictures'
import { addresses, LibraryPictures } from '../../src/pictures'
import { server } from '../utils/server'

const library = { url: '/etch/', pictures: { 'noto:green-apple': { concept_id: 7, tags: ['green'] } } }

describe('pictures from the library', () => {
  it('asks for a picture by concept, look and tags, and for nothing it has no concept for', () => {
    const from = addresses(library)
    expect(from.picture('noto:green-apple')).toBe('/etch/api/v1/concepts/7/picture?look=child-vivid&fallback=noto&tag=green')
    expect(from.picture('art:scene-farm-yard')).toBe('/etch/api/v1/picture?name=farm+yard+scene')
    expect(from.picture('art:picture-bendy-straw')).toBe('/etch/api/v1/picture?name=bendy+straw')
    expect(from.picture('noto:green-apple~red')).toBe('/etch/api/v1/concepts/7/picture?look=child-vivid&fallback=noto&tag=green&colour=red')
    expect(from.picture('noto:cat~red')).toBeNull()
    expect(from.picture('noto:cat')).toBeNull()
    expect(from.story('bear cave')).toBe('/etch/api/v1/picture?name=story+bear+cave')
    expect(addresses({ url: '', pictures: library.pictures }).picture('noto:green-apple')).toBeNull()
  })

  it('draws every kind of picture from the library, and the bundled one where it fails', async () => {
    server.use(http.get('*/api/pictures/library', () => HttpResponse.json(library)))
    const view = render(
      <StrataQueryProvider>
        <LibraryPictures>
          <Picture name="noto:green-apple" label="Apple" />
          <svg>
            <SvgPicture name="noto:green-apple" x={0} y={0} />
          </svg>
          <StoryPicture id="cave" fallback="noto:speaker-high-volume" />
        </LibraryPictures>
      </StrataQueryProvider>,
    )
    const apple = screen.getByRole('img', { name: 'Apple' })
    await waitFor(() => expect(apple.getAttribute('src')).toContain('/etch/api/v1/concepts/7/'))
    fireEvent.error(apple)
    expect(apple.getAttribute('src')).toContain('pictures/noto/green-apple.svg')
    const drawn = view.container.querySelector('image')!
    fireEvent.error(drawn)
    expect(drawn.getAttribute('href')).toContain('pictures/noto/green-apple.svg')
    const story = view.container.querySelector('img[src*="name=story"]')!
    fireEvent.error(story)
    expect(view.container.querySelector('img[src*="speaker-high-volume"]')).not.toBeNull()
  })
})
