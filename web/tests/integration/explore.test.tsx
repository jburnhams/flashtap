import { describe, expect, it } from 'vitest'
import { expectOneFilledButton } from 'strata-react/testing'
import { mock, server } from '../utils/server'
import { finishThePicture } from '../../src/mocks/handlers'
import { openApp, screen } from '../utils/render'

// Try it and see (0.101.0): a robot on strata-react's `GridWorld`, a picture on its `StampGrid`, paints in its
// `ColourMixer` and a tank in its `Experiment` frame. Each is judged as a choose round: the robot's tiles are the
// options, a stamped grid and a pair of paints are the option whose id they make, and Run it sends the prediction.

// The board's own big Run it; strata-react's small one is hidden by a class that jsdom does not apply, so both are in the
// tree here and in a browser only this one is.
const runIt = () => screen.getAllByRole('button', { name: 'Run it' }).at(-1) as HTMLElement

describe('Steer the robot and Where does the robot end up', () => {
  it('draws the grid above the commands, and takes the run that reaches the star', async () => {
    const { user } = openApp('/?mode=steer_robot')
    await screen.findByRole('heading', { level: 1, name: 'Which commands take the robot to the star?' })
    expect(screen.getByRole('img', { name: /The robot is at column 2, row 1, facing east. The goal is at column 3, row 2/ })).toBeInTheDocument()
    await user.click(await screen.findByRole('row', { name: 'right' })) // one move short of the star: not yet
    expect(screen.queryByRole('button', { name: /^Next/ })).toBeNull()
    await user.click(screen.getByRole('row', { name: 'right, down' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })

  it('asks for the square the commands end on', async () => {
    const { user } = openApp('/?mode=robot_ends')
    await screen.findByRole('heading', { level: 1, name: 'The robot follows right, down. Which square does it stop on?' })
    await user.click(await screen.findByRole('row', { name: 'column 3, row 2' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })
})

describe('Make it match', () => {
  it('stamps both sides with the mirror, shows the picture to copy, and checks the grid on the screen', async () => {
    const { user } = openApp('/?mode=make_mirror')
    await screen.findByRole('heading', { level: 1, name: 'Copy the picture. The mirror down the middle stamps both sides.' })
    expect(screen.getByRole('img', { name: /^To copy/ })).toBeInTheDocument()
    expectOneFilledButton()
    const cells = screen.getAllByRole('gridcell')
    await user.click(cells[0]) // the first column of each row: the mirror stamps the last as well
    await user.click(cells[4])
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Check' })).toBeNull()
  })

  it('keeps the half it was given when the picture is to be finished, and takes the stamps made on the other half', async () => {
    server.use(finishThePicture)
    const { user } = openApp('/?mode=make_mirror')
    await screen.findByRole('heading', { level: 1, name: /^Finish the picture/ })
    const stamped = () => screen.getAllByRole('gridcell').map(c => (c.querySelector('img') ? '#' : '.')).join('')
    expect(stamped()).toBe('#.......')
    await user.click(screen.getAllByRole('gridcell')[0]) // the given stamp would be taken away: refused
    await user.click(screen.getAllByRole('gridcell')[1]) // so would an empty one filled
    expect(stamped()).toBe('#.......')
    await user.click(screen.getAllByRole('gridcell')[3]) // the matching square, on the right
    expect(stamped()).toBe('#..#....')
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })

  it('lets a wrong grid be changed and checked again when the round allows more than one try', async () => {
    mock.tries = 2
    const { user } = openApp('/?mode=make_mirror')
    await screen.findByRole('heading', { level: 1, name: /^Copy the picture/ })
    await user.click(screen.getAllByRole('gridcell')[1])
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled() // that grid was checked
    expect(screen.queryByRole('button', { name: /^Next/ })).toBeNull()
    await user.click(screen.getAllByRole('gridcell')[1]) // taken off again
    await user.click(screen.getAllByRole('gridcell')[0])
    await user.click(screen.getAllByRole('gridcell')[4])
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })

  it('keeps a missed grid on the screen as the right one and stops the board', async () => {
    mock.tries = 1
    const { user } = openApp('/?mode=make_mirror')
    await screen.findByRole('heading', { level: 1, name: /^Copy the picture/ })
    await user.click(screen.getAllByRole('gridcell')[1])
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.getByRole('img', { name: /^To copy/ })).toBeInTheDocument()
  })

  it('asks how it was once it is right, for a learner whose faces are asked', async () => {
    mock.settings = { ...mock.settings, rate_every: 1 }
    const { user } = openApp(`/?mode=make_mirror&learner=${'a'.repeat(32)}`)
    await screen.findByRole('heading', { level: 1, name: /^Copy the picture/ })
    const cells = screen.getAllByRole('gridcell')
    await user.click(cells[0])
    await user.click(cells[4])
    await user.click(screen.getByRole('button', { name: 'Check' }))
    await user.click(await screen.findByRole('button', { name: /^Next/ }))
    expect(await screen.findByRole('heading', { name: 'How was the last round?' })).toBeInTheDocument()
  })
})

describe('Mix two paints', () => {
  it('takes two paints, checks the pair in either order, and shows what they make only after', async () => {
    const { user } = openApp('/?mode=mix_colours')
    await screen.findByRole('heading', { level: 1, name: 'Mix two paints to make purple.' })
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled() // no pair yet
    expect(screen.getByRole('status')).not.toHaveTextContent('Purple')
    await user.click(screen.getByRole('button', { name: 'Blue' }))
    await user.click(screen.getByRole('button', { name: 'Red' }))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.getByRole('status')).toHaveTextContent('Purple')
    await user.click(screen.getByRole('button', { name: 'Yellow' })) // the round is over: the pair stays
    expect(screen.getByRole('status')).toHaveTextContent('Purple')
  })

  it('lets a wrong pair be changed and checked again when the round allows more than one try', async () => {
    mock.tries = 2
    const { user } = openApp('/?mode=mix_colours')
    await screen.findByRole('heading', { level: 1, name: 'Mix two paints to make purple.' })
    await user.click(screen.getByRole('button', { name: 'Red' }))
    await user.click(screen.getByRole('button', { name: 'Yellow' }))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(screen.getByRole('button', { name: 'Check' })).toBeDisabled() // that pair was checked
    expect(screen.queryByRole('button', { name: /^Next/ })).toBeNull()
    expect(screen.getByRole('status')).not.toHaveTextContent('Orange') // still not shown: the round is not over
    await user.click(screen.getByRole('button', { name: 'Yellow' }))
    await user.click(screen.getByRole('button', { name: 'Blue' }))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
  })

  it('lets a paint be put back, and shows the right pair once the round is missed', async () => {
    mock.tries = 1
    const { user } = openApp('/?mode=mix_colours')
    await screen.findByRole('heading', { level: 1, name: 'Mix two paints to make purple.' })
    await user.click(screen.getByRole('button', { name: 'Yellow' }))
    await user.click(screen.getByRole('button', { name: 'Yellow' })) // put back
    await user.click(screen.getByRole('button', { name: 'Red' }))
    await user.click(screen.getByRole('button', { name: 'Yellow' }))
    await user.click(screen.getByRole('button', { name: 'Blue' })) // a third paint is not taken
    await user.click(screen.getByRole('button', { name: 'Check' }))
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.getByRole('status')).toHaveTextContent('Purple') // the pair that makes it is shown
    expect(screen.getByRole('button', { name: 'Red' })).toBeVisible()
  })

  it('asks how it was once it is right, for a learner whose faces are asked', async () => {
    mock.settings = { ...mock.settings, rate_every: 1 }
    const { user } = openApp(`/?mode=mix_colours&learner=${'a'.repeat(32)}`)
    await screen.findByRole('heading', { level: 1, name: 'Mix two paints to make purple.' })
    await user.click(screen.getByRole('button', { name: 'Red' }))
    await user.click(screen.getByRole('button', { name: 'Blue' }))
    await user.click(screen.getByRole('button', { name: 'Check' }))
    await user.click(await screen.findByRole('button', { name: /^Next/ }))
    expect(await screen.findByRole('heading', { name: 'How was the last round?' })).toBeInTheDocument()
  })
})

describe('Will it float', () => {
  it('predicts, runs it and sees the thing in the tank', async () => {
    const { user } = openApp('/?mode=predict_float')
    await screen.findByRole('heading', { level: 1, name: 'Will the duck float or sink?' })
    expect(screen.getByRole('img', { name: /duck above the water/ })).toBeInTheDocument()
    expect(runIt()).toBeDisabled() // nothing to run until there is a prediction
    await user.click(screen.getByRole('button', { name: 'floats' }))
    await user.click(runIt())
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.getByText('The duck floats.')).toBeInTheDocument()
  })

  it('ends the round on a wrong prediction after the one run, with no second guess after seeing it', async () => {
    const { user } = openApp('/?mode=predict_float')
    await screen.findByRole('heading', { level: 1, name: 'Will the duck float or sink?' })
    await user.click(screen.getByRole('button', { name: 'sinks' }))
    await user.click(runIt())
    expect(await screen.findByRole('button', { name: /^Next/ })).toBeVisible()
    expect(screen.getByText('The duck floats.')).toBeInTheDocument()
  })
})
