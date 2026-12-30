# Fixing a round from its template

What a template can change about a generator's rounds without a change of code. All are `params` (the template's, or
one step's), listed with their descriptions in `flashtap templates capabilities` and `/api/v1/templates/capabilities`,
and each is empty by default, leaving a seed's round as it was (`src/flashtap/templates/own_wording.py`).

| Param | What it does | Example |
|---|---|---|
| `use_wording` | Shows the template's `wording` (prompt, say, lead, hear, success, wrong, reveal) over the generator's lines; an empty field keeps the line | `true` |
| `wrong_for` | A wrong-tap line for each kind of mistake, over `wording.wrong`; works without `use_wording` | `{"wrong_operation": "That takes away. {explain}"}` |
| `not_words` | Draws no round that shows or says these words (whole words, any case) | `["gun"]` |
| `not_mistakes` | Draws no wrong option of these kinds; the number of tiles stays | `["near_number"]` |
| `pictures` | Draws a word's tile or piece with another picture | `{"chicken": "noto:hen"}` |

Placeholders in `wording` and `wrong_for`: `{answer}` and `{tapped}` (the right tile's word and the tapped one's),
`{prompt}` and `{say}` (the generator's lines), `{explain}` (its line for that tile, so a new line can keep the reason).
The phonics rounds' `wording` also has `{word}`, `{letters}` and `{sound}`; `wrong_for` does not.

A sampled wrong option's `distractor` is its kind of mistake. A wrong line that is only "No, …" or "Not …" still has
the round's question and a nudge added after it (`templates/nudges.py`), whoever wrote it.

## Where they apply

The generators that draw their own questions: the families, the Track B generators, `flashtap.array_count` and
`flashtap.particle_state`. Not `pool_pick`, `robot_plan`, `authored_*` or `sentence_build`, whose lines and content are
the template's already, nor `strata.maths.*`, which belong to strata-python.

## A param that changes nothing

Checking or saving a template warns `PARAM_CHANGES_NOTHING` for each step's param whose rounds are those of leaving it
out (advice: it holds nothing back). Common causes: `top` on a variant with one fixed range, and a number where `top`
is a step code (the bonds take 0, an empty spot for each one missing, or 1; Add takes 0 to 3). `top` is the largest
number on `which_bond`, `frame_for_number`, `make_balance` and `next_number`. `pool_pick`'s `cue` and
`fraction_give`'s `count` do nothing and are kept only so that stored templates load. A step's `choices` sets the tiles
of an arrangement round too.

Of the step `aids`, `read_aloud` and `say_on_hover` reach every round; `hide_cue` only changes the generators that have
a cue to hide (`choose`, `pool_pick`, the maps, the authored builds and `sentence_build`, among others); nothing here
reads `worked_example`, and `scaffolding` is a label.

## When the generator cannot ask it at all

Write the question instead: `flashtap.authored_choice` (a question and its answers, pictures allowed),
`flashtap.authored_sort` (things into groups) or `flashtap.authored_build` (an order or a sentence from pieces).

## Limits

- A round with no tiles to filter (set a clock, build a chart, stamp grid, mix paints, step pattern) takes no
  `not_mistakes` or `wrong_for`: its wrong answers are not drawn as options.
- `pictures` does not change a tile drawn as a clock, shape or other drawing.
- A filter the generator cannot satisfy fails the build, which the templates check reports as `SWEEP_CRASH`. A very
  common word or mistake can fail on a rare seed only: run the check with its full sweep.
- `wrong_for` lines are not read by the check's wording layer, which only sees `wording`; review them as wording.

Not here: wording or aids that differ by step, which need the step's shape in strata-python.
