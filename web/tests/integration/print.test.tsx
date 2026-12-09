import { describe, expect, it } from 'vitest'
import { fireEvent } from '@testing-library/react'
import { openApp, screen, within } from '../utils/render'

// Parts of a book (0.68.0): strata-react's BookScene drawn as the big picture, only to look at, named by what it is.

describe('Parts of a book', () => {
  it('shows the book as the big picture and takes the name of the ringed part', async () => {
    const { user } = openApp('/?mode=book_parts')
    expect(await screen.findByRole('heading', { level: 1, name: 'What part of the book is ringed?' })).toBeInTheDocument()
    expect(screen.getByLabelText('A book with a part ringed')).toBeInTheDocument()
    // The scene is inert for a person; a tap that reaches it anyway changes nothing.
    const scene = screen.getByLabelText('A book with a part ringed')
    const part = scene.querySelector('button')
    expect(part).not.toBeNull()
    fireEvent.click(part as HTMLElement)
    const choices = screen.getByRole('grid', { name: 'Choices' })
    expect(within(choices).getAllByRole('row')).toHaveLength(3)
    await user.click(within(choices).getByRole('row', { name: /^front cover/ }))
    expect(within(choices).getByRole('row', { name: /^front cover/ })).toHaveTextContent('Right')
  })
})
