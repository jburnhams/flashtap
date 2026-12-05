import { describe, expect, it } from 'vitest'
import { missingWord, robotTalk, wordForPicture } from '../../src/mocks/handlers'
import { server } from '../utils/server'
import { openApp, screen, within } from '../utils/render'

// Hearing and reading words (0.42.0): a word's sounds heard and its picture found, a written word read for its
// picture, tricky words on the tiles, a robot's sounds checked and a sentence with a word missing.

const tiles = () => within(screen.getByRole('grid', { name: 'Choices' })).getAllByRole('row')

describe('Phonics rounds', () => {
  it('says the sounds and lays out pictures, the word never written', async () => {
    const { user } = openApp('/?mode=sound_talk')
    expect(await screen.findByRole('heading', { level: 1, name: 'Listen to the sounds, then tap the picture.' })).toBeInTheDocument()
    expect(tiles()).toHaveLength(4)
    expect(screen.queryByText('map')).not.toBeInTheDocument()
    await user.click(screen.getByRole('row', { name: /^map/ }))
    expect(within(screen.getByRole('row', { name: /^map/ })).getByText('Right')).toBeInTheDocument()
  })

  it('shows a word to read and pictures to pick from', async () => {
    openApp('/?mode=read_word')
    expect(await screen.findByRole('heading', { level: 1, name: 'Read the word, then tap its picture.' })).toBeInTheDocument()
    expect(screen.getByText('cap')).toBeInTheDocument()
    expect(tiles().map(t => t.querySelector('img')?.getAttribute('src')?.split('/').slice(-2).join('/'))).toContain('noto/billed-cap.svg')
  })

  it('puts tricky words on the tiles', async () => {
    openApp('/?mode=tricky_words')
    expect(await screen.findByRole('heading', { level: 1, name: 'Listen, then tap the word.' })).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toEqual(['when', 'push', 'put', 'pull'])
  })

  it('asks if the robot is right, with a thumb up and a thumb down', async () => {
    server.use(robotTalk)
    const { user } = openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'Is the robot right? Is it a map?' })).toBeInTheDocument()
    expect(tiles().map(t => t.querySelector('img')?.getAttribute('src')?.split('/').slice(-2).join('/'))).toEqual(['noto/thumbs-up.svg', 'noto/thumbs-down.svg'])
    await user.click(screen.getByRole('row', { name: /^no/ }))
    expect(within(screen.getByRole('row', { name: /^no/ })).getByText('Right')).toBeInTheDocument()
  })

  it('shows written words for a picture', async () => {
    server.use(wordForPicture)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'Which word is it?' })).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toEqual(['map', 'cap', 'boat', 'moon'])
  })

  it('shows a sentence with its tricky word missing', async () => {
    server.use(missingWord)
    openApp('/')
    expect(await screen.findByRole('heading', { level: 1, name: 'Listen, then tap the missing word.' })).toBeInTheDocument()
    expect(screen.getByText('He ___ the map in the box.')).toBeInTheDocument()
    expect(tiles().map(t => t.textContent)).toContain('put')
  })
})
