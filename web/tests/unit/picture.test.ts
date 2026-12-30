import { describe, expect, it } from 'vitest'
import type { ReactElement } from 'react'
import { pictureNode } from '../../play/Board'

describe('a tile picture', () => {
  it('is sized by the type step, not by the file it is drawn from', () => {
    const { className } = (pictureNode('noto:scarf') as ReactElement<{ className: string }>).props
    expect(className).toContain('size-[1em]')
    expect(className).not.toContain('h-full')
  })
})
