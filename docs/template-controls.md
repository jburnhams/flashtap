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
| `pictures` | Draws a word's tile or piece with another picture | `{"chicken": "noto:chicken"}` |

Placeholders in `wording` and `wrong_for`: `{answer}` and `{tapped}` (the right tile's word and the tapped one's),
`{prompt}` and `{say}` (the generator's lines), `{explain}` (its line for that tile, so a new line can keep the reason).
The phonics rounds' `wording` also has `{word}`, `{letters}` and `{sound}`; `wrong_for` does not.

A sampled wrong option's `distractor` is its kind of mistake. A wrong line that is only "No, …" or "Not …" still has
the round's question and a nudge added after it (`templates/nudges.py`), whoever wrote it.

## Where they apply

The generators that draw their own questions: the families, the Track B generators, `flashtap.array_count` and
`flashtap.particle_state`. Not `pool_pick`, `robot_plan`, `authored_*` or `sentence_build`, whose lines and content are
the template's already, nor `strata.maths.*`, which belong to strata-python.

## Number rounds that can be tapped without the maths

Params of the early number, money and pattern generators, off by default, so a stored seed builds as it
did. A variant that has no use for one refuses it.

| Param | Where | What it does |
|---|---|---|
| `fair` | `bonds_5`, `bonds_10`, `number_bond` | No tile is the part shown or the whole, and a bond never has an empty part. Tiles stay under the whole, unless it is too small to fill them (up to one more than the number of tiles): then the numbers just past it are borrowed |
| `fair` | `number_bond` | The part shown is said with the whole ("3 and how many make 5?"), and after the last miss so is the whole fact |
| `fair` | `bonds_5`, `bonds_10`, `number_bond`, `ten_frame` | The answer is no more often the middle tile of three than an end one, where there are numbers on both sides |
| `fair` | `pairs_5`, `pairs_10` | No two wrong tiles are one pair turned round (2 + 6 and 6 + 2), which rules both out |
| `fair` | every kind in the rows here but `pairs_5` and `pairs_10` | The answer's place among the tiles is drawn first, each as likely as the next of those the step's numbers allow (`templates/domains/even.py`) |
| `fair` | `count_steps` | Every tile is a multiple of the step, so in tens the right one is not the only one ending in 0 |
| `fair` | `add`, `take_away`, `doubles` | The answer is as likely to be the biggest or the smallest tile as one between, so neither is a way to win with no sum done |
| `only_ten` | `bonds_10`, `pairs_10` | Every question makes 10 (by default some make 6 to 9) |
| `add_coins` | `pay_exactly` (`flashtap.money_pick`) | Every tile has two coins or more, so none is read off one coin |
| `units` | `flashtap.pattern_next` | The repeating units to draw from (`AB`, `AAB`, `ABB`, `ABC`), so a step can have one of its own |
| `kind: how_many_between` | `flashtap.row_position` | How many animals stand between two named ones in a queue of `top` (3 to 7), with nothing to read. At least one always does |
| `top: 3` | `odd_even` | One number on its own, 1 to 9: the step between pictures in pairs and numbers to 20 (`top: 2`) |
| `none_share` | `count_none` | How often the frame is empty; half the rounds when left out |
| `plate` | `count_none` | Things on a plate, or an empty plate, in place of counters on a frame: its empty rings look like counters. Needs a `top` of 5 at most |
| `most`, `most_second` | `add`, `take_away` | The largest total (or number taken from) and the largest second number, under the step's own limit, so pictures can go to 5, then 7, then 10 |
| `most` | `doubles` | The largest double asked for, so the first step can stop at double 3 |
| `most` | `count_steps` | The largest number in the run, so counting in 5s starts at 5 to 25. Never under one whole run: 8 in 2s, 20 in 5s, 40 in 10s |
| `least` | `give` | The smallest number asked for, beside `top`: a later step never asks for fewer than an easier one |
| `most`, `at_end` | `count_on` | The largest number in the run, in whole tens from 20; and the number missing is always the last, so a first step asks only what comes next, after any run up to `most` |
| `back` | `count_steps` | Always or never counted back; left out, only the mixed step is, half the time |
| `most_part` | `number_bond` | The largest missing part, so a whole of 13 comes in before an answer over 10 |

## A param that changes nothing

Checking or saving a template warns `PARAM_CHANGES_NOTHING` for each step's param whose rounds are those of leaving it
out (advice: it holds nothing back). Common causes: `top` on a variant with one fixed range, and a number where `top`
is a step code (the bonds take 0, an empty spot for each one missing, or 1; Add takes 0 to 3). `top` is the largest
number on `which_bond`, `frame_for_number`, `make_balance` and `next_number`. `pool_pick`'s `cue` and
`fraction_give@1`'s `count` do nothing and are kept only so that stored templates load (`fraction_give@2` shares exactly
`count` things when it is a multiple of `parts` and at least `parts`, and ignores it otherwise). `spelling_build`'s `top` is ignored with explicit `words`. A step's `choices` sets the tiles
of an arrangement round too.

Of the step `aids`, `read_aloud` and `say_on_hover` reach every round (a tile says its name on hover whatever `say_on_hover`
is, unless the name is the answer: `templates/quiet.py` `names_said`; turning it on says it even then); `hide_cue` only changes the generators that have
a cue to hide (`choose`, `pool_pick`, the maps, the authored builds and `sentence_build`, among others); nothing here
reads `worked_example`, and `scaffolding` is a label.

## Choosing the words

Params of their own on the generators that have a word pool (`src/flashtap/templates/own_words.py`):

| Generator | Param | What it does |
|---|---|---|
| `flashtap.phonics_words` (`read_word`, `word_for_picture`, `tricky_words`) | `words` | Asks and lays out only these; `top` then picks no words |
| `flashtap.spelling_build` | `words` | Spells only these, with their `parts` as tiles |
| `flashtap.phonics_group` (sound-pick) | `wrong_graphemes` | The letters wrong tiles come from, any the packs teach (j, v, qu); `graphemes` limits only what is asked |
| `flashtap.grapheme_sound` | `graphemes` | The cards and the wrong sounds, from the same list |

A word is a string, or `{"word": "station", "picture": "noto:station", "article": "a", "parts": ["s","t","a","tion"]}`.
A word the app has needs no picture, and no `parts` if the app knows its sounds. Saving refuses a list that is too
short, a repeated or unsuitable word, one of the American spellings or homophones `own_words.py` names (short lists, not
a dictionary), a picture that is not in the catalogue, two words that share a picture, and tiles that do not spell the
word or repeat. A step with more `choices` than there are words fails the check. A new picture may be named
`picture:name` and made later (`docs/wanted-assets.md`).

No setting is needed to keep a wrong picture from showing the answer too (the picture for "dig" is a dog digging, so
it is never beside "dog"): every round is drawn again until none does, and a template whose own words always clash fails
to build and says which two (`src/flashtap/pictured.py`).

The sound-talk, blending, rhyme and Phase 4 rounds need each word's sounds, so they still take no list; `not_words`
leaves words out of them.

## The sign and the short cue

`extensions.cue` is `{"sign": "count", "say": "How many?"}` (`src/flashtap/cues.py`, 0.145.0). The sign, one of
strata-react's twelve (`same`, `different`, `listen`, `say`, `most`, `fewest`, `next`, `count`, `find`, `order`,
`match`, `sort`), stands beside the question on every round. `say`, five words at most, is said in place of the whole
sentence, which follows only on a kind's first three rounds and after a miss. Leave `say` out where the sentence names
what to find ("Find the cow") or the answer is in something heard: such a round is said whole and opens after it. Saving
refuses a cue that cannot be read (`CUE_INVALID`). A template without one plays as before, with no sign. The
built-in kinds' cues are in `cues.NATIVE`, and a template's own stands in for its kind's.

## When the generator cannot ask it at all

Write the question instead: `flashtap.authored_choice` (a question and its answers, pictures allowed),
`flashtap.authored_sort` (things into groups) or `flashtap.authored_build` (an order or a sentence from pieces).

`authored_choice` draws one thing above its tiles (0.172.0): `picture`, or `things` to count
(`{"kind": "picture_row", "items": ["noto:cat", "noto:cat"]}`, `rows`, `groups`, `plate`, or `take_away` with the ones
that went crossed out), or `drawing`, a maths picture by its `kind`: `ten_frame`, `number_line`, `jumps` (counting on,
back or in steps), `array`, `groups`, `base_ten`, `bond`, `tally`, `pictogram`, `blocks` (a block diagram), `table`,
`ruler`, `thermometer`, `parts` (a shape cut up, parts shaded), `shape` (a flat shape at a `size`, turned by `rotate`), `coins`, `length`, `fill`,
`money`, `solid`, `balance`, `rekenrek` and `turn` (`src/flashtap/mechanics.py`; the science pictures, the globe and the
book have generators of their own). `drawings` puts one on every tile in
place of its text, for "which picture shows it?". Nothing checks that a picture agrees with the answer.

## Limits

- A round with no tiles to filter (set a clock, build a chart, stamp grid, mix paints, step pattern) takes no
  `not_mistakes` or `wrong_for`: its wrong answers are not drawn as options.
- `pictures` does not change a tile drawn as a clock, shape or other drawing.
- A filter the generator cannot satisfy fails the build, which the templates check reports as `SWEEP_CRASH`. A very
  common word or mistake can fail on a rare seed only: run the check with its full sweep.
- `wrong_for` lines are not read by the check's wording layer, which only sees `wording`; review them as wording.

Not here: wording or aids that differ by step, which need the step's shape in strata-python.

`grapheme_sound`'s `wrong` (with `graphemes`) and `letters_for_sound`'s take `apart` or `near`: how close in sound the
wrong answers are. `word_for_picture` takes `top` 0 for three-letter words and 1 for words with no cluster. `first_sounds` takes `top` 1 for one letter and two pictures, 0 for sounds of one letter only (no sh, ch), and
`cluster_word_for_picture` takes `top` 0 for clusters at the start of the word only. `long_word_for_picture` takes `top` 0 for words whose
every vowel is one letter (rocket, not lightning); `read_long_word` takes 2 (syllables apart) and 3 (plain) for the same words. `er_word_for_picture` takes `top` 0 for
ladder beside lad and 1 for father beside fat too. `colour_box`'s `top` is the most shapes to find. `spelling_choice`'s `top` on
`spelled_right` is how many sounds the word has (3, 4, or 5 for five to seven).
