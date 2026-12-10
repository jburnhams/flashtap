import { describe, expect, it } from 'vitest'
import { fireEvent } from '@testing-library/react'
import { bookWay } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Parts of a book (0.68.0): strata-react's BookScene drawn as the big picture, only to look at, named by what it is.

describe('Parts of a book', () => {
  it('shows the book as the big picture and takes the name of the highlighted part', async () => {
    const { user } = openApp('/?mode=book_parts')
    expect(await screen.findByRole('heading', { level: 1, name: 'What part of the book is highlighted?' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'A book with a part highlighted' })).toBeInTheDocument()
    // The scene is inert for a person; a tap that reaches it anyway changes nothing.
    const scene = screen.getByRole('img', { name: 'A book with a part highlighted' })
    const part = scene.querySelector('button')
    expect(part).not.toBeNull()
    fireEvent.click(part as HTMLElement)
    const choices = screen.getByRole('grid', { name: 'Choices' })
    expect(within(choices).getAllByRole('row')).toHaveLength(3)
    await user.click(within(choices).getByRole('row', { name: /^front cover/ }))
    expect(within(choices).getByRole('row', { name: /^front cover/ })).toHaveTextContent('Right')
  })

  it('draws the way-of-reading step with nothing highlighted', async () => {
    server.use(bookWay)
    openApp('/?mode=book_parts')
    expect(await screen.findByRole('img', { name: 'A book with a part highlighted' })).toBeInTheDocument()
  })
})
