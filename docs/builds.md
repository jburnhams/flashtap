# Charts the learner builds

Added in 0.100.0 (utility@51). The first use of strata-react's `ChartBuilder`: a chart made a count at a time, the making that `kinds/charts.py`'s reading kinds lead to.

## How a build round works

- The skills are the research graph's: `maths.data.pictogram_one` ("show them in a one-to-one pictogram") and `maths.data.pictogram_scaled` ("construct pictograms"). No new skill or pack, and no new held-out kind: Count the pictures and Tally for a number already hold those skills out, and reading a chart is the same skill the other way round.
- A chart round is `Mechanic.BUILD_CHART`, a choose round whose options are **every set of counts** the chart can hold (`mechanics.check` requires `(max + 1) ** rows` of them, each id told apart). The option's id is the counts in row order, `"3,5"`; the web board's Check sends the option whose id is what the chart shows. This is how a set clock is judged, so the server, the player's journeys and the answer log change nowhere.
- The shapes are chosen so the list stays at most 125 (three rows stop at 4 each, since 5 would be 216): `builds.SHAPES`.
- `Round.chart` (`ChartPicture`: title, look, categories with an id, label and picture, the most in a row) is drawn by `BuildTheChart` in `web/play/Board.tsx` as `ChartBuilder`, with each category's picture from the catalogue. After a miss the chart shows the right counts.
- What is said is kept to a few lines: the tally says its number; the pictogram's counts are printed, not said, since a line for every thing and count would be millions of clips. Voice sweeps use a set clock's seeds (`voice.BUILT`).

## Kinds

| Kind | Skill | What |
|---|---|---|
| `make_tally` | `maths.data.pictogram_scaled` | Make a tally of a number: to 10, to 20, to 30. The gates of five form as strokes are added |
| `make_pictogram` | `maths.data.pictogram_one` | Make a pictogram of two or three things: two rows to 5, two to 8, three to 4 |

Wrong sets are named for their slip: a bundle of five counted as one stroke (`gates_counted`), one row one out (`one_row_off`), the right counts in the wrong rows (`rows_swapped`), and near numbers.

## Next

`ChartBuilder` also draws a block diagram (`blocks`) and a table (`table`); the kinds that use them (and "how many more" from a chart) would add a look to `ChartPicture` and a skill the graph already has. A science record (a weather log, a class vote) shares the model.
