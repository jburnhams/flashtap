# Try it and see

Added in 0.101.0 (utility@52). The uses of four more strata-react components (`GridWorld`, `StampGrid`, `ColourMixer`, `Experiment`), each for a skill of the research graph that is not maths or English: a robot to steer, a picture to mirror, paints to mix and a thing to float. Music (`StepSequencer`, `BeatTap`, `PitchLadder`) came in 0.102.0: [music.md](music.md).

## The skills

The five skills are the research graph's (`learning-research`, synced into `curriculum/bundle.json` with their ids in `curriculum/ids.toml`), in a new pack `packs/explore.toml` (draft, for a teacher to check):

| Skill | Research id | Band |
|---|---|---|
| `computing.robot.commands` | `computing.eyfs.programmable_toy_commands` | L0.4 |
| `computing.robot.predict` | `computing.cs.predict_program_behaviour` | L1.2 |
| `maths.geometry.symmetry` | `maths.geometry.shapes.line_symmetry` | L1.2 |
| `art.colour.mixing` | `art.techniques.colour_mixing` | L0.4 |
| `science.materials.properties` | `science.materials.everyday_properties` | L0.3 |

The things to try (the robot's grids, the stamps, the paints and what they make, the things in the tank) are data in the kinds' modules, small and checked by `tests/unit/test_explore.py`, not pack content a teacher edits.

## Kinds

| Kind | Skill | What | Held out |
|---|---|---|---|
| `steer_robot` | `commands` | The grid is drawn; pick the run of commands (printed as words: the bundled faces have no arrow glyphs) that takes the robot to the star. 3 by 3 and 2 commands, 4 by 4 and 3, 5 by 5 with walls and 4 | `robot_commands`: the grid told in words |
| `robot_ends` | `predict` | The grid and a run of commands; pick the square the robot stops on | `robot_where`: told in words |
| `make_mirror` | `symmetry` | Stamp a picture on a grid. First the mirror stamps both sides and a picture is shown to copy; then half is given and the learner stamps the other half; then a 3 by 4 (or 4 by 3, a line across) | `mirror_side`: which column a mirror puts a square in |
| `mix_colours` | `mixing` | "Mix two paints to make purple": pick two. Three paints, then four with white | `mix_makes`: "what do red and yellow make" |
| `predict_float` | `properties` | One thing over a tank; say float or sink, then Run it. Plain things, then the tricky ones (a boat floats, a paperclip sinks) | `which_floats`: pick the one that floats |

A held-out form asks the same knowledge a different way (in words, or as a pick with no board), so a learner who learnt the board is told from one who knows the thing.

## How the rounds are judged

- **The robot** is a plain choose round with a grid drawn above the tiles (`Round.grid`). A move is up, down, left or right; a move into a wall or off the grid leaves the robot where it is (`robot.step`). Every wrong run ends somewhere else than the star (checked by simulating it), so two runs that reach the star by different roads are never both tiles. The star in Where does the robot end up is never the end, so the picture does not give the answer away.
- **A stamp grid** (`Mechanic.STAMP_GRID`, `Round.stamps`) and **a mixer** (`Mechanic.MIX_PAINTS`, `Round.mixer`) are choose rounds whose options are every state the board can reach, as a set clock's are every time (`mechanics.check` holds a round to it): a grid's id is its rows ("#..#/.##.", `#` a stamp), a pair's id the two paints sorted and joined by "+". A mirrored board reaches only grids that are the same each side of the line (16 or 64 of them); a finish-the-picture board reaches every grid that keeps the half it was given, and the web board refuses a change that would leave them. A mixer's pairs are three or six. `RoundShape.options` counts the same sets, so the engine's chance of a guess is right (`mirror.answer_set`, `paints.answer_set`).
- **What a pair makes** is shown only after Check: shown before, the mixer would let a learner try pairs until one gave the colour, and tell nothing of what they knew.
- **The tank** is a two-tile choose round (`floats`, `sinks`) drawn in strata-react's `Experiment` frame (`Round.experiment`): Run it is the moment the prediction is sent, and one run ends the round (`play/turns.ts`: a second guess would be made after seeing the thing), however many tries are set.

## Voice

Every sentence a round can say is made once as a clip, so a different line for every seed is a clip for each. The commands, squares and grids are therefore printed and not said (the said line is the same question), feedback is one line however many tiles, and the stamp grid and mixer are swept with a set clock's seeds (`voice.BUILT`).

## Slips named

`stops_short`, `goes_past`, `left_for_right`, `next_square` (the robot); `mirror_copied` (the half copied across, not reflected), `one_cell_off` (a mirror); `one_paint_right`, `other_mix` (the paints); `float_sink_swapped`.

## The robot's plan (`flashtap.robot_plan`)

A round kept in the database, not a kind. The robot has a front, and a plan is a row of cards: forward, turn left, turn right. `variant` says what the learner does: `make` a plan that reaches the flag, `mend` the one wrong card, or `predict` the square it stops on.

- The server runs every plan (`strata_python.exercises.run`) and sends `frames`, where the robot is after each card. The board (`web/play/PlanBoard.tsx`) draws the run, then the verdict. Any plan that ends on the flag is right.
- A step sets the grid, the number of cards in the shortest plan, how many are turns, the walls, and whether the robot starts facing up (`faces = "up"`, so its left is the learner's left).
- A miss is named: a turn taken to move the robot too (`turn_moves`), left for right, past the flag, short of it, off course, or, when predicting, the flag tapped though the plan does not reach it (`flag_taken`; the flag is where the plan ends in about a third of rounds). Predicting shows the run only when right or from the second miss, because it is the answer.
- The lines after a miss are printed, not said, as on the other boards the server marks.

## Next

`StampGrid` takes more than one stamp (a pattern of colours, not only a mirror), which the option list would need a way to hold (3 to the number of cells is too many to lay out); `Experiment` draws other scenes than `SinkFloat` (plant growth, shadows).
