# Changelog

## 2027-01-02: charts to read without reading, and rows that split evenly (0.174.0)

**The review of 31 maths rounds found five faults in the drawing and not in the rounds**

- `src/flashtap/mechanics.py`: **new** `CountedRow`: a column of a block diagram or a row of a table takes a `picture`, drawn with
  its name, above the tiles or on one. `templates/runtime.py` (**new** `drawn_chart`) finds its artwork; `voice.py`
  (**new** `chart_names`) voices the names, in a round made overnight too, which `web/play/Board.tsx` says as a mouse comes over one.
- `web/play/Board.tsx`: **new** `Evenly`: groups, and things to take away, that do not fit on one line split in even lines
  (four groups were three and one alone; seven with some crossed out were one tall column). An empty group is as big
  as the others. The empty places of a bond fill with its things once the round is over. An array above the tiles is in
  the middle, and the tile with the most rows of dots is no taller than the rest.
- `web/scripts/review-shots.mjs`: two roads on a map no longer "overlap" because the boxes round their curves cross. A
  road is reported only when most of its own line cannot be pressed.
- strata-python 1.18.9 or later (odd or even sorting from one number), strata-react 3.26.9 (pictures in its charts).
- Tests and stories: `tests/unit/test_authored_choice.py`, `test_voice_templates.py`, `web/tests/integration/calculation.test.tsx`,
  `read-aloud.test.tsx`; `web/src/mocks/handlers.ts` and `web/stories/play.stories.tsx` (**new** stories: take away from
  seven, an empty group), with the baselines of every board above in `web/tests/visual/baselines/`.
- Version and dependencies: `pyproject.toml`. Written by command: `web/openapi.json`, `web/src/api.generated.ts`, `uv.lock`, `web/package.json`, `web/package-lock.json`.

## 2027-01-02: the picture on the right is on the right among the tiles too (0.173.2)

**"Which one is on the right?" had the same pictures as tiles below the row, shuffled, so the tile on the right could be marked wrong**

Found by the nightly round review, which withdrew the round.

- `src/flashtap/templates/domains/position.py`, `src/flashtap/templates/families/fractions_measures_space.py`: Left and
  right keeps its tiles in the row's order, and so does "Which one is between" with four pictures, where a wrong tile
  could stand between the two named. Rounds already made keep the order they have.
- `tests/unit/test_position.py`; `docs/content.md`; `AGENTS.md`, `pyproject.toml`, `uv.lock`: 0.173.2, and strata-python
  1.18.10, whose checks let a question about a place keep its tiles in order.

## 2027-01-02: old voice jobs cannot hold up the night's rounds (0.173.1)

**After the restart onto 0.173.0 the night job still waited behind two old voice builds**

- `src/flashtap/jobs.py`, `src/flashtap/engine/tomorrow.py`: a voice build's half hour counts the time spent working out
  its lines, which alone had passed it (0.172.0 counted only the clips); the lines are kept, so the next try starts on the
  clips. Jobs that make rounds to play run before any other job waiting: two unfinished builds could take turns in front.
  The engine's fit goes before them, since the night plans by it.
- `tests/unit/test_jobs.py`: both. `docs/night-job.md`; `pyproject.toml`, `uv.lock`: 0.173.1.

## 2027-01-02: the same shape in another size, and squares on a plan (0.173.0)

**Two Key Stage 1 skills no generator could ask, and a first step of days with two to order**

- `src/flashtap/mechanics.py`: **new** drawing `shape`, a flat shape at a size, turned or stretched, for
  `authored_choice`; `MapPicture.squares`, a plan ruled into squares. `web/play/Board.tsx` draws both.
- `src/flashtap/templates/families/maps_cycles.py`: `flashtap.hotspot_map` variant `squares`: tap the square with a letter
  and a number, or say which square a thing is in; `side` is 2 to 4.
- `src/flashtap/templates/families/charts_dates_timekeeping.py`: days and months in order may start with two; a step that
  asked for two had three.
  From review: with three squares or more to pick from, one wrong square shares the letter and another the number, so both
  are read; a tap on a square may come as a point. A screen reader hears where each thing on the plan is, and what is
  seen of a shape, never the name that may be the answer.
- `web/play/Board.tsx`, `web/play/fit.ts`, from trying 22 new drafts on screen: pictures in boxed groups have a size (pairs
  grew until they ran off the screen); coins and arrays on tiles share one scale, as large as fits; a tall picture of tens
  and ones no longer shrinks the question; a sum as short as "2 + 4" stays on one line.
  `web/tests/visual/baselines/`: Count the groups and Tens and ones changed for this.
- `tests/unit/test_compass_plan.py`, `test_authored_choice.py`, `test_templates_charts_dates_timekeeping.py`, `test_templates_maps_cycles.py`, `web/tests/integration/maps.test.tsx`,
  `charts.test.tsx`, `web/tests/unit/fit.test.ts`: these. `web/src/mocks/`, `web/stories/play.stories.tsx`, `web/tests/visual/baselines/`: **new** rounds and
  pictures of them. `docs/template-controls.md`, `web/openapi.json`, `web/src/api.generated.ts`; `pyproject.toml`, `uv.lock`: 0.173.0.

## 2027-01-02: a question a template writes can show something to count or read (0.172.0)

**Nine new Year 1 and 2 maths drafts asked about things that were not on the screen, and eight skills could not be asked at all**

`flashtap.authored_choice` showed one catalogue picture at most. The board could already draw ten frames, number lines,
arrays and the rest, for the built-in kinds only.

- `src/flashtap/templates/authored_choice.py`: `drawing` (any of the board's maths pictures) or `things` (pictures to
  count: a row, rows, groups, a plate, some crossed out) above the tiles, and `drawings` on every tile. One thing above
  the tiles, and a drawing for every tile or none, or the odd one out is a clue.
- `src/flashtap/mechanics.py` **new** drawings: `jumps` on a number line, something on a `ruler`, a `thermometer`, a block
  diagram (`blocks`), a `table` and a shape in `parts`; each refuses what its picture could not draw. `web/play/Board.tsx` draws them
  with strata-react, where jumps, the thing on a ruler, the block diagram and the table are new in 3.26.7.
- `src/flashtap/templates/runtime.py`: a template that is no built-in kind sends its tiles' drawings.
- `web/play/fit.ts`: an amount ("6 cm") stays on one line however short. `web/play/Board.tsx`: a sum or an amount on a tile
  is in the middle of it; it sat low, on the line of the tile's own larger type. Tiles with one among them are all written at
  the longest one's size: a lone "2p" beside "2p and 1p" filled its tile and pointed at the answer.
- `src/flashtap/templates/domains/structured.py`: a line to choose from that goes to 100 is numbered in tens, as 95 and
  100 touched in fives.
- `src/flashtap/mechanics.py`: a number line, a length, a bond and a pictogram are refused when the board could not draw
  them, now that a template may write one; a long line numbers only the ticks it has room for.
- `tests/unit/test_authored_choice.py`, `tests/unit/test_params_used.py`: the new parameters and what is refused.
- `web/src/mocks/handlers.ts`, `web/stories/play.stories.tsx`: **new** rounds and stories for the five pictures.
  `web/tests/integration/charts.test.tsx`, `pictures.test.tsx`, `TemplateBoard.test.tsx`, `web/tests/unit/fit.test.ts`: how they and the sums are
  drawn. `web/tests/visual/baselines/`: **new** ones for the five; those with a sum on their tiles moved up.
- `web/package.json`, `web/package-lock.json`: strata-react 3.26.7. `pyproject.toml`, `uv.lock`: 0.172.0.
- `docs/template-controls.md`, `web/openapi.json`, `web/src/api.generated.ts`.

**A voice build of 454,748 clips held up every other job, the night's rounds and the nightly update**

- `src/flashtap/voice.py`: a board that is built (a chart, a clock, a stamped grid, a paint mix, a rhythm) lists every
  answer it could end up as; none is a tile, so none is voiced (`shown_tiles`). Make a pictogram alone had asked for
  413,868 lines since names were said on mouse-over (0.147.0). `src/flashtap/reviewkit.py` leaves them out too.
- `src/flashtap/jobs.py`: a voice build stops after half an hour for the jobs behind it and goes on afterwards, and its
  progress counts the clips that are there and not those that failed. One clip is waited for ten minutes at most.
  Tests: `tests/unit/test_jobs.py`, `test_builds.py`, `test_made_voice.py`;
  `tests/fixtures/player-journey.json` no longer lists every time a clock can be set to.

## 2027-01-01: a dot on the globe (0.171.0)

**A round about continents and oceans on a real globe, not a flat map**

- `src/flashtap/templates/globe.py` (`flashtap.globe@1`): the globe faces a dot, and one tap says land or sea, which
  continent, or which ocean. The places are well inside what they are called.
- `web/play/Board.tsx`: strata-etch draws the globe (`map:world ... view=globe centre=... dot=true`); without Etch,
  strata-react's `Globe` does, with no turning buttons.
- `web/package.json`: strata-react 3.26.5, whose `Globe` no longer paints sea as land from some sides.

## 2027-01-01: every place among the tiles wins as often as the next (0.170.0)

**Trying the gentler number drafts at 400 rounds a step showed steps where the smallest tile was right up to three times in four**

`fair` drew wrong tiles on both sides of the answer, which does nothing for an answer with no number under it: the
missing part of a bond to 5 is mostly 1 or 2. No stored template in play uses a round this changes.

- `src/flashtap/templates/domains/even.py` **new**: with `fair`, the answer's place among the tiles is drawn first and the
  round built again until it is there. On `bonds_5`, `bonds_10`, `doubles`, `add`, `take_away`, `count_on`, `count_steps`,
  `number_bond` and `ten_frame`. Without `fair` a seed builds as it did; with it, another round than before.
- `src/flashtap/distractors.py` **new** `steps_either_side`: `count_steps` takes wrong multiples from both sides.
- `src/flashtap/templates/domains/counting.py`: `count_on` with `most` and `at_end` asks for what follows any run to `most`.
  Correction: every run crossed a ten, so to 20 the answer was 20 half the time, and otherwise 11, 12 or 13.
- `src/flashtap/templates/domains/position.py`: `how_many_between` spreads its tiles too, 0 among them. Both mistakes of
  counting the ends are over the answer, so it was always the smallest tile.
- `web/play/TemplateBoard.tsx`: an answer sent again after a miss counts as the same one only when it is the same. A board
  whose press is the answer sends before the miss has cleared, and its next try was lost.
- `src/flashtap/templates/domains/calculation.py`, `src/flashtap/templates/families/maths_early_place.py`: `most` for
  `doubles`, so its first step can stop at double 3. A review found an 11 among its tiles in a band that works to 10.
- `web/play/Board.tsx`: the cross over a picture taken away is two thin lines. The thick one hid what was under it.
- `src/flashtap/templates/domains/structured.py`: a `fair` number bond says the part it shows ("3 and how many make 5?")
  and, after the last miss, the whole fact. It said only the whole, and then "It was 2.".
  A `fair` ten frame of one says "There is one counter.".
- `web/play/Board.tsx`: the right number goes in a number bond's empty box once the round is over, and things given to a
  basket sit in it (strata-react's `basket`) and not on the page under a picture of one.
- Boards with one thing to a place (days in order, numbers in order, capitals): what is placed is large and in the middle
  of its box, where it was small in a corner, and all words are one size. From strata-react, with the baselines.
- `web/tests/integration/TemplateBoard.test.tsx`: where a press is the answer, another press after a miss is the next try.
- `web/package.json`, `web/package-lock.json`: strata-react 3.26.6, for the basket and the boards above.
- `uv.lock`: strata-python 1.18.8, whose shortest of three roads is not always the middle one.
- `tests/unit/test_small_steps.py`, `tests/unit/test_first_steps.py`, `docs/template-controls.md`.

## 2027-01-01: the two questions between rounds are gone (0.169.0)

**"How was the last round?" and "Which one next?" are no longer asked**

The owner: "remove the "how was last round" and "choose which one next", neither is useful". Every fourth round put three
faces on a screen of their own, and every fifth offered two kinds to choose from. A round now goes straight on to the next,
on Play, in a break and when a grown-up picks the kind. This takes back the faces' own screen of 2026-12-30.

- `web/play/Board.tsx`, `TemplateBoard.tsx`, `Rounds.tsx`, `index.ts`, `round.ts`, `talk.ts`, `web/player/source.ts`: the faces and
  `onRated`, `rate` and `rateEvery` are gone, and so is the line that asked which of two.
- `web/src/screens/PlayScreen.tsx`, `BreakScreen.tsx`, `web/src/api.ts`: no choice of two, and nothing waits behind a pick.
- `src/flashtap/settings.py`, `server/app.py`, `web/src/screens/SettingsScreen.tsx`: the settings `choice_every` and `rate_every` are
  gone. A saved value of either is ignored. `web/openapi.json` and `web/src/api.generated.ts` follow.
- `src/flashtap/engine/held.py`: a session planned with choices is not resumed on a reload; a new one starts, and a made
  round it had ready but never showed is put back to play (`_put_back`).
- `src/flashtap/voice.py`, `talk.py`: the clips for both questions and for every pair of kinds ("Counting or Listen?") are no longer
  wanted, nor the written lines that asked. `player/journey.py`: a comment. `tests/fixtures/player-journey.json`: written again.
- Kept: the engine's `Config` fields and its choice and rating code, so older sessions replay; the pick and rating routes, for
  any still waiting on a device; and the faces and picks already given, on a learner's Engagement tab.
- `web/src/mocks/fixtures.ts`, `handlers.ts`, `web/stories/play.stories.tsx`, `web/strata-visual.config.ts` and the baselines: the two
  screens are gone, and the Sessions tab is two fields shorter.
- `tests/unit/test_held.py`, `test_picker.py`: **new** tests that a session which offered choices is not resumed, and that its unseen round is put
  back. The other tests under `tests/unit/` and `web/tests/` no longer expect the questions.
- `README.md`, `AGENTS.md`, `docs/data-protection.md`, `implementation-plan.md`, `night-job.md`, `overview.md`: say so.

## 2027-01-01: a picture that fits two letters is not asked for one (0.168.1)

**First sounds put a rat on r beside an m, and a nut on n beside a p**

Asked: check the first-sound rounds on the live word lists. 420 rounds of six kinds were built: `sort_sounds`, `same_start`, `letters` and `listen` were clean, and two others were not.

- `src/flashtap/templates/domains/place.py`: `first_sounds` leaves out every picture whose names start with different sounds, as `sort_sounds` does (25 of 900 rounds had one that fitted a second letter). `src/flashtap/rounds.py`: First sounds is version 4.
- `src/flashtap/lexicon.py`: **new** `_share_pictures`: words drawn with the very same picture ("father" and "dad", "aeroplane" and "plane") are confusable with each other, whichever list each came from. The word lists did not say so.
- `src/flashtap/templates/pool_pick.py`: `_odd_start` draws the odd one again when a picture that belongs with the others has another name on its sound (dad, a father, beside a fish: 10 of 1,800 rounds). Other seeds keep their board.
- `tests/unit/test_start_sounds.py`, `tests/unit/test_rounds.py`: a test for each. `docs/reading-spine.md`: the two findings. `pyproject.toml`, `uv.lock`: 0.168.1.

## 2027-01-01: put back a round the review withdrew (0.168.0)

**The review's withdrawals can be read the next day, and the good ones returned**

Asked: the nightly review withdrew 18 of 280 rounds, some of them judgement calls. The owner: "we can check them next day and
if ok then carry over to next day".

- `src/flashtap/engine/putback.py` (**new**): the rounds a review withdrew in the last three days with its findings, and
  putting one back for every learner it was made for: unplayed, clean, in the set in play; or why it cannot be.
- `src/flashtap/engine/made.py`: a round put back in the last three days goes on to the next set, and through a quick
  rebuild, though its template sits out for another round; not one on the hold list.
- `src/flashtap/server/app.py`: `GET /api/v1/made/withdrawn`, `POST /api/v1/made/put-back`. `src/flashtap/cli.py`:
  `flashtap rounds withdrawn` and `rounds restore ID...`.
- `web/src/Withdrawn.tsx` (**new**): the list under tomorrow's rounds, with "Put back"; `web/src/madeRound.ts` (**new**): a made
  round's name and link, moved out of `web/src/screens/RoundsScreen.tsx`; `web/src/api.ts`, `web/src/api.generated.ts`,
  `web/openapi.json`, `web/src/mocks/handlers.ts`.
- `tests/unit/test_putback.py` (**new**), `web/tests/integration/RoundsScreen.test.tsx`, `web/stories/rounds.stories.tsx` and two
  new screenshots, light and dark.
- `docs/night-job.md`, `AGENTS.md`: say so. `pyproject.toml`, `uv.lock`: 0.168.0.

## 2027-01-01: no rat that could be a mouse, and two reading rounds kept to their step (0.167.1)

**The review of tonight's made rounds found a rat that reads as a mouse in a sort by first sound**

Asked: look into the findings on tonight's made rounds, and repair the English drafts a review faulted. The word lists say rat and mouse are confusable, and a sort by first sound leaves such pictures out, but Flashtap dropped the first sound of every word whose other sounds are not worked out: 98 of the live list's words, "mouse" among them, were in no round about first sounds since 0.126, and the rat looked as if it had one name only.

- `src/flashtap/wordsource.py`: `_phonics` keeps a first sound given without `segments`. `tests/unit/test_wordsource.py`: a word that has only that.
- `src/flashtap/lexicon.py`: **new** `Thing.start_unsure`, a word confusable with one whose first sound is not known; `ambiguous` counts it.
- `src/flashtap/templates/domains/phonics.py`: `word_for_picture` takes `top` 1, words with no cluster (**new** `_plain_words`). `count_sounds` asks no word of one sound (it said "1 sounds") and keeps hair and bear out of its first step. `robot_bits` (version 4): a wrong robot changes the end of the word three times in four, not half, as the first sound alone answered too many.
- `src/flashtap/templates/domains/phase4.py`: `clusters` leaves a word with a cluster at each end ("stamp") out of the first step, and `cluster_word_for_picture` keeps one with a cluster at the end out of its first wrong words too. `long_word_for_picture` takes `top` 0, words whose every vowel is one letter (rocket, not lightning); `templates/families/wave3_phonics.py` passes it on. `read_long_word` takes `top` 2 and 3: apart and plain, with those words.
- `src/flashtap/templates/domains/er_words.py`, `templates/families/wave3_choose_literacy.py`: `er_word_for_picture` takes `top` 0 (ladder beside lad) and 1 (father beside fat too), so the first letters are not enough.
- `src/flashtap/templates/domains/place.py`, `templates/families/maths_early_place.py`: `colour_box` takes `top`, the most shapes to find; 1 asks for "the red shape".
- `src/flashtap/templates/authored_choice.py`: the picture goes in `show` too. A template with a built-in kind's id ("Spelled right") is drawn from `show` alone, so its board had no picture. `tests/unit/test_authored_choice.py`: such a template shows it.
- `src/flashtap/templates/runtime.py`: a round's diagram or scene with no artwork yet is left out of `show`, as a picture is.
- `src/flashtap/templates/families/overlays.py`, `tests/unit/test_story_repairs.py`: a story problem that shares its fix with another and itself mends a third is no longer a wrong tile, and a gap round's heading counts the missing words in the answer, not in what the story says.
- `tests/unit/test_er_words.py`, `test_place.py`, `test_params_used.py`, `test_start_sounds.py`, `test_phonics.py`, `test_phase4.py`: a test for each.
- `docs/reading-spine.md`, `docs/template-controls.md`: the findings and the new step. `pyproject.toml`, `uv.lock`: 0.167.1.

## 2027-01-01: two wrong answers the story review found (0.167.0)

**"Which has more" after one was eaten, and a cause keyed as what came next**

Asked: look into the findings of the round review of the repaired story drafts. Two were real, each a cause in the generator.

- `src/flashtap/templates/families/overlays.py`: `_compare` refuses a counted thing that a later sentence names beside a word of losing or gaining (`COUNT_CHANGES`, `_stems`): three buns, one fell and was eaten, and the key still said buns. `_next` asks "what happened right after" only of two events told in that order in two sentences with no "because", "before" or "after" in them: the reading lists a sentence's events as told, so a cause was keyed as the next event. The same seed can now build a different "what happened next" round; no story round has been played.
- The same file, from the rest of the 131 findings sorted by cause: how a thing changed is asked of the end alone ("How is the kite at the end of the story?"; the start was named, so the other tile was the answer) and shows no story picture (`UNPICTURED`); "which was not in the story?" has three tiles at both of its steps (`rounds.py`, version 3); a statement to judge is never the one sentence told, word for word; a wrong tile of "what did they do about it?" is never another problem's fix; a gap of two words is headed and asked as "the missing words".
- `tests/unit/test_story_repairs.py`, `tests/unit/test_story_pictures.py`: tests for the two wrong answers, the change question and the three tiles.
- After a review of the same code on another branch: `_problem_fix` keeps the problem it asks about when that event is also an earlier problem's fix, and only a gap round is headed "tap the missing words" (a story that says "Which words were" aloud no longer changes another kind's heading). `tests/unit/test_story_repairs.py`: a test of each.
- `src/flashtap/laidout.py`: a ring of things is worked out once for each count and room (`_ring_of`, cached). The search took 47 ms a round, and checking a counting template asks for thousands of rounds, so a unit test took over 300 s under load and failed the checks on main and on every branch; it now takes under 10 s.
- `docs/story-rounds.md`: **new** section "After the second review", with every finding sorted by cause and what was and was not done. `pyproject.toml`, `uv.lock`: 0.167.0.

## 2027-01-01: number rounds that grow gently, no winning tile, and review sees the board Play draws (0.165.0)

**Reviews of the gentler number drafts found day cards with no numbers, one box alone on a line, and "how many between"
that was always one**

- `src/flashtap/templates/runtime.py`: a round made from a stored template keeps each piece's caption. The days and
  months to put in order had lost the number their first steps give, in play too.
- `web/src/screens/ReviewRoundScreen.tsx`, `web/play/FitScreen.tsx`: the review page fills a `FitArea` as Play does. It
  did not, so a reviewer saw tiles wrap as no learner does. Play's layout now also counts the boxes of an arrangement,
  which it had missed, when it looks for one left alone on a line.
- `src/flashtap/templates/domains/position.py` `how_many_between`: each number between is as likely as the next (one was
  two rounds in three of a queue of four). A stored seed builds another queue than it did.
- `src/flashtap/templates/domains/place.py`, `families/maths_early_place.py`, `docs/template-controls.md`,
  `tests/unit/test_params_used.py`: `least` for `give`, the smallest number asked for, so "up to 10" can mean 8 to 10. `plate` refuses a `top` below 1,
  which crashed the round.
- `src/flashtap/templates/unused_params.py`: compares 60 rounds and not 20, which said `top: 6` changed nothing.
- `src/flashtap/templates/families/charts_dates_timekeeping.py`, `src/flashtap/rounds.py`, `docs/content.md`,
  `tests/unit/test_rounds.py`, `web/src/mocks/fixtures.ts`: Missing day and Missing month show no numbers (the owner,
  2027-01-01), since the gap was found by counting to it; a month keeps its picture. Their numbered step is now a run
  from anywhere inside the week or year. Missing day is version 5 and Missing month 4.
- `tests/unit/test_tomorrow.py`: a round copied into a second set takes its payload too. Without it the test failed
  whenever the random ids listed the copy first.
- `uv.lock`: strata-python 1.18.6, which lets a picture map of two roads be saved.
- `tests/unit/test_first_steps.py`, `tests/unit/test_template_pictures.py`, `web/tests/integration/fit-screen.test.tsx`,
  `web/tests/integration/ReviewRoundScreen.test.tsx`, `web/tests/integration/early.test.tsx` (the plate below had a
  story and no test).

**A stricter review of 29 gentler number drafts failed most of them: numbers grew too fast, a picture was left alone on a
second line, and the middle of three tiles was usually right**

- `src/flashtap/templates/domains/calculation.py`, `counting.py`, `structured.py`, `early.py`,
  `families/maths_early_place.py`: params, off by default: `most` and `most_second` (`add`, `take_away`), `most` and
  `back` (`count_steps`), `most` and `at_end` (`count_on`: what comes next, to 20, as a first step), `most_part` (`number_bond`), and `plate` (`count_none`: things on a plate or an empty one,
  since a frame's empty rings look like counters).
- `src/flashtap/distractors.py` **new** `either_side`: with `fair`, the answer of `number_bond`, `bonds_5`, `bonds_10`,
  and now `ten_frame` and `doubles` is as likely an end tile as the middle one. Correction: `fair` on the bonds still let
  the middle tile win about 7 rounds in 10. A stored seed with `fair` builds other tiles than it did.
- `src/flashtap/mechanics.py` `PlateDisplay`, `templates/helpers.py`, `web/play/Board.tsx` `PlateView`,
  `web/openapi.json`, `web/src/api.generated.ts`, `web/src/mocks/handlers.ts`, `web/stories/play.stories.tsx` and four
  new baselines: the plate.
- `web/play/FitScreen.tsx`: a row of pictures in a sum is laid out so that none is left alone on a line.
- `src/flashtap/reviewkit.py`: the kit says which easier kind a kind follows, and that a name on hover is no fault.
- `src/flashtap/templates/reviews.py`: one screenshot the second model could not be asked about is no finding.
- `docs/template-controls.md`, `docs/round-review.md`; `tests/unit/test_small_steps.py` (**new**),
  `tests/unit/test_round_reviews.py`, `web/tests/integration/fit-screen.test.tsx`.

## 2027-01-01: stories copied with their version numbers (0.164.0)

**A review of a story round found no story: the copy it was drawn from had numbered them again**

Found by the deployed reviewer. Its throwaway home was filled with `templates export` and `import`, which keep only the
live version and what is newer, and number them from 1. A round pinned to version 2 was answered 404, with no screenshot.

- **new** `flashtap templates copy-overlays HOME` (`cli.py`, `templates/export.py` `copy_overlays`): every story and lesson,
  each version under its own number, with the snapshots that pin them, into the empty database of another home. It only ever
  writes to that folder's own file, never to a configured database. strata-agent uses it from now on.
- `tests/unit/test_template_overlays.py`; `AGENTS.md`, `docs/round-review.md`.
- False alarms in the first night's review: `web/scripts/review-shots.mjs` took a quick look's picture during its 3, 2, 1,
  and the reviewer read the number as the answer given away, so it waits for the pictures; `reviewkit.py` `GUIDE` says that
  the Wait and Go lamp is a sign, not a button.
## 2027-01-01: things to count drawn large, and pictures kept in their tiles (0.163.0)

**Quick look and Counting drew each thing 48px wide in a small square**

The owner, of Quick look: "the items are too small. Arguably they should all be same size so as to make consistent but
size should still be bigger", the space shared out by the most there can be, "maybe 8". Each thing was an eighth of a
square 384px wide, small enough for the most crowded layout there is. Now the picture is as wide as the round and cut into
places: eight for a quick look at every step, the step's own most for Counting (half as many again when scattered), and
each thing fills its place whatever the count, so its size says nothing of how many there are. In the 1440 by 900
screenshots a quick look's things are over three times as wide as they were.

- `src/flashtap/laidout.py` **new**: the line, array, circle and scatter, with the size things are drawn at; none ever touch,
  and an array never leaves one by itself. It takes over from `strata_python.arrange`, whose points fit only small things.
- `src/flashtap/mechanics.py`: `ArrangedDisplay` gains `aspect` and `size`, with what was drawn before as their defaults, so a
  round already made looks as it did. `web/openapi.json` and `web/src/api.generated.ts` follow.
- `src/flashtap/templates/domains/choose.py`: counting, quick look and quick dots lay out for the most there can be. A seed gives
  the same number and answers as before; only where the things are has moved. A quick look played by hand, with no step, is
  now scattered as its steps to five are.
- `web/play/Board.tsx`: `Arranged` draws them, dots too. Each is no bigger than itself: the layers it was placed by reached past the
  picture, and the round was measured as that wide and drawn smaller for it.
- `web/src/mocks/`, `web/stories/play.stories.tsx`: Quick look's sample rounds had no layout, as live ones do, so its screenshots
  showed large pictures that Play never drew; they are laid out now. New stories: five in a quick look (and on a phone),
  counting in a line.

**A picture hung out of its tile when the tile had a speaker**

The owner, with a photo of "Which one is pink?": "The speaker item is pushing pictures out of the box". The browser set the
picture on a line of text up to 160px tall; with the speaker's strip above it there was less room than that, and it slid
down, 8 to 35px past the tile's edge at the four window sizes measured. It is now 11px or more inside at each.

- `web/src/styles/theme.css`: a tile's picture is a block, not a letter on a line.
- `web/play/Board.tsx`: with a mouse a tile has no speaker, as coming over it says its name, so its picture has that room
  too and does not shrink when the board opens. A touch screen keeps them. A tile come to with the keyboard says its name.
- `web/stories/play.stories.tsx`: pictures with speakers, wide and on a phone. Speech never ends under the visual suite, so no
  screenshot had ever shown a speaker; in these it ends at once.
- `web/tests/integration/read-aloud.test.tsx`: speakers by touch, none by mouse, names by keyboard.

**Tests**

- `tests/unit/test_laidout.py` **new**, `tests/unit/test_rounds.py`, `web/tests/integration/counting.test.tsx`,
  `tests/fixtures/player-journey.json` (a counting picture's new layout).


## 2027-01-01: the night job no longer plays its clips back to a recogniser (0.159.0)

**A made clip is trusted to say its words; the night still checks it is there and of a sensible length**

One night named 335 lines as "heard back as other words". The owner: the voice is trusted, and is more accurate than the
recogniser. The check never dropped a round, and it cost a `transcribe` call for every new clip.

- `src/flashtap/voice.py`: gone are the play-back in `check_whole` and `MadeVoice`, `misheard`, `HEARD_DROPS`, the
  waits for a stuck recogniser, `Store.note_heard` and `Clip.heard`. A voice manifest that has `heard` still reads, and
  its clips are kept.
- The job's `voice` result loses `misheard`, `misheard_first` and `unheard`; `src/flashtap/cli.py`: `rounds make` prints
  the lines and the clips made.
- `src/flashtap/engine/made.py` (a comment), `docs/night-job.md`, `tests/unit/test_made_voice.py`.
- `pyproject.toml`, `uv.lock`: 0.159.0.

## 2027-01-01: a story step with nothing to tell takes the next place up (0.156.0)

**A story template whose first step found no story could not be saved**

Asked: the "Which came first" draft did not save on the deployed machine ("no story overlay could build a clean first round"); look at it. Its first step tells up to four sentences, and the part has to hold two events: few stories can give that (10 of the 69 measured, none of the deployed library's), and a step that found nothing failed the whole template.

- `src/flashtap/templates/families/overlays.py`: `_build_story_built` tries the step's place and then each place above it (`_build_at`, the body it had), so a step with no story at its own place tells a little more where a place above can build one; only a library with no story for the kind at any place still has no round. A step that can build at its place builds what it did.
- `tests/unit/test_story_repairs.py`: a first step that cannot be told in two sentences is told in up to four.
- `docs/story-rounds.md`: says so under "From a sentence to a story". `pyproject.toml`, `uv.lock`: 0.156.0.

## 2027-01-01: review plays each round, and the rules for how a round climbs (0.154.0)

**A board that could not be tried again after a miss passed every review, because review only saw it before an answer**

The owner: "Look at how to improve review to pick up issues I raised", and "we need to use the broken versions to improve our
judging / review agent so it can find these and similar issues". The reviewer's half is strata-agent PR 350.

- `web/scripts/review-shots.mjs`: after a round's picture is taken, the browser answers it anyhow until Next comes. It keeps what
  it pressed and a second picture (`played`), and the boxes to type in and whether there are keys for them (`board`). A
  board with nothing left to press and no Next is an error (`STUCK_AFTER_ANSWER`), which the nightly review reports as a
  major finding. One it cannot work out is a warning. Of 134 kinds of board, 25 locked after a wrong answer before
  0.147.0 and none does now; only `game_engine`, whose game is over, is reported.
- `src/flashtap/reviewkit.py`: the skills a kind needs first (`needs`) for a template as for a built-in kind
  (prerequisites only, not the parts a wider skill is made of), and `follows`, with the pairs `marks.FOLLOWS` knows.
- `AGENTS.md`, "What a round may ask": the owner's rules of today for writers: the smallest first step, multiple choice
  then one entry then several, everything by mouse, the school year.
- `tests/unit/test_reviewkit.py`; `docs/round-review.md`.

## 2027-01-01: a round sized again when its face arrives (0.153.0)

**A round kept the size worked out before its font had arrived**

Found as three screenshots that failed now and then in CI on a pull request with no web changes. `FitScreen` fits a round
again when its height or the room changes; a font that arrives late can change only widths, so the layout chosen with the
fallback face stayed: a first visit on a slow line could show a round smaller than it need be.

- `web/play/FitScreen.tsx`: fits again when a font or a picture arrives (until the round is pressed, after which it only
  shrinks, and is not centred again under the finger while it fits where it is), and measures with no scale applied.
- `web/tests/integration/fit-screen.test.tsx`: a face, then a picture, that changes only widths; one that arrives after
  the press; and a round measured again once it has been scaled.

## 2027-01-01: press the thing itself in number rounds (0.153.0)

**The owner: "Buttons should be a last resort if images or other round parts can be clicked or interacted with directly"**

- `web/package.json`: strata-react 3.26.4, whose boards sort numbers by pressing one of two boxes, count a shape's
  corners, edges, squares and sides as they are pressed, find two numbers that make a total by pressing the numbers, and
  draw the shortest way as a picture map whose roads are pressed. Number keys stop at 5 or 10 under a few things.
- `src/flashtap/voice.py` `BOARD_LINES`: "corner", "edge", "square" and "side", which those boards now say.
  `BOARD_WORDS`: a sorting round's two boxes ("odd", "not prime"), which only the browser's voice said.
  `tests/unit/test_voice.py`.
- `src/flashtap/templates/families/fractions_measures_space.py`: a short queue in `how_many_between` passes Verify. It
  asked every step for three different answers, and a queue of four only ever has one or two animals between.
  `tests/unit/test_first_steps.py`.
- `pyproject.toml`, `uv.lock`, `AGENTS.md`: strata-python 1.18.4, whose sorting round can ask which numbers are prime, or
  are factors of another.

## 2027-01-01: no wrong picture also shows the answer (0.153.0)

**The picture for "dig" is a dog, so it is never beside the dog**

Asked: "which pic is d o g but the pic for dig also showed a dog. Need to know from metadata what is pictured somehow
and spot the clash."

- **new** `src/flashtap/pictured.py`: what a word's picture shows besides the word, and whether two words of a round
  clash. From strata-etch's record (`shows.things`), from two words having the very same drawing, and from ten pictures
  looked at by hand.
- `src/flashtap/wordsource.py`: keeps both with the word, for every picture word, asked for in the look a browser
  is sent (`child-vivid`, else `noto`). Until strata-etch records `things`, the ten by hand and the shared drawings are
  what is known.
- `src/flashtap/templates/own_wording.py`: a round from any generator is drawn again while a wrong tile clashes with the
  right one, a template's own `pictures` laid first. Only pictures on the board count: a tile that reads "dig" may stand
  beside the picture of the dog. A seed whose round had no clash gives the round it always gave.
  `templates/authored_choice.py` refuses such a question; `lexicon.py` `Thing.confusable` counts it, for the kinds that
  pick by that.
- `tests/unit/test_pictured.py` (**new**), `test_wordsource.py`. `AGENTS.md`, `docs/template-controls.md`.
- From the second review of the English drafts (`docs/reading-spine.md` has the table): a sound card no longer asks the
  learner to say anything (`track_b/literacy.py`); wrong sounds "close together" now exist for sounds of two and three
  letters (`distractors.close_sounds`, used by `track_b/first_letters.py`); or and ear are never wrong for the sound of
  ur (`phonics.group_sound`; `ALSO_SAYS` moved to `distractors.py`); `beats_picture` names its pictures (`phonics.py`,
  `native_body.py`); `word_for_picture` takes `top` 0 for three-letter words only (`families/wave3_phonics.py` passes
  it); the later steps of `count_cluster_sounds` ask words that end in a cluster (`phase4.py`). Tests in
  `test_first_letters.py` and `test_phonics.py`; `test_params_used.py` lists `top`. `pyproject.toml`, `uv.lock`: the
  version.
- `src/flashtap/templates/seed.py` `catalogue_assets`: the pictures rounds may use always include boy, man, woman and
  tooth (`helpers.EXTRA_NOTO`). They were there only while the live word list happened to name them, so when it stopped,
  drafts that use them could be neither saved nor reviewed. Test in `test_upstream_snapshots.py`.
- From a third review, of the eight drafts the second had passed: a template's written words are no longer read out
  before the tap (`templates/quiet.py` knew a skill by the packs' name alone, so no template of `english.word_reading`
  kept its words quiet; a picture with a bare name is now told from print). `domains/phase4.py`:
  `cluster_word_for_picture` lays the nearest spellings beside the word and takes `top`; a shelf and "stand" are not
  asked there or in `track_b/literacy.py`. `domains/place.py`: `first_sounds` takes `top` 0 for sounds of one letter;
  `colour_box` has no white shapes, which are drawn grey. `pictured.py`: a lamp is a light. `templates/nudges.py`: a
  word spelt like the answer is met with "Look at each letter in turn." Tests in `test_hover_names.py`,
  `test_phase4.py`, `test_rounds.py`.

## 2027-01-01: The repaired skill graph, and a count that can close (0.153.0)

**The curriculum bundle is re-synced after the graph repairs, and the skills no round can ask are listed**

The owner asked for the rest of learning-research `design/flashtap-way-forward.md` to be done; this is phase 7, steps 8
and 10, with the list step 9 needs. The repairs themselves are in learning-research (its PR 195).

- `src/flashtap/curriculum/bundle.json`: 562 skills to 3,112. No kind changes band and no policy version changes, but
  the edges that decide what opens do:
  - Sounds, reading and spelling kinds no longer wait on telling letters apart by look (`literacy.letters.same`) or, for
    the later letter groups, on finding the letter for a sound. The research found learners could do the one without
    the other. The scheduler's own waits (first words, capitals) stay.
  - Number words no longer wait on a word's first letter, nor the alphabet on letter names.
  - Tally, Which sign, Make a balance, Which is true and the scaled pictogram now wait on counting objects, and the kinds
    that print numerals on telling numerals apart. Coins in total waits on knowing the coins.
  - One-to-one counting and the last number said are parts of counting objects and gate nothing. No kind asks them alone.
- `src/flashtap/curriculum/ids.toml`: titles for two English frameworks, whose objectives now show (122 to 170).
- **new** `src/flashtap/curriculum/cannot_ask.toml`, **new** `src/flashtap/content/coverage.py`; `src/flashtap/cli.py`:
  `flashtap content coverage` and `flashtap content adopted` (`docs/content.md`).
- `src/flashtap/engine/waits.py`, `docs/night-job.md`, `tests/unit/test_made.py`: a draft on watch (0.146.0) also waits
  for what the curriculum only says comes first (`facilitates`, from the same band or an earlier one). The repairs moved
  most of the letter groups' order there, so without this a round on tch and dge could again reach a learner on first
  letters. Live kinds and logged decisions are unchanged.
- **new** `tests/unit/test_coverage.py`; `tests/unit/test_content.py`, `test_cli.py`, `test_server.py`,
  `test_engine.py`, `test_learned.py` (the play-off needs eight sessions to show a worse fit),
  `tests/fixtures/player-journey.json`: the edges and counts above.
- `AGENTS.md`, `docs/content.md`, `pyproject.toml`, `uv.lock`.
- A deployment that has stored a `curriculum_bundle` input snapshot must store the new one for template verification to
  see the new skills.

## 2027-01-01: a made round of a built-in kind is reviewed at its stored version (0.153.0)

**The nightly review asked for template versions that do not exist, and `rounds report --days` took any number**

The first real nightly review could not read four kinds ("no spec for" `fair_share@3`, `same_letter@3` and `sort_sounds@4`;
`rhyme@2` was read but did not save). **Correction** to 0.131.0 and 0.139.0: a built-in kind is stored as a template too, but
its round carries the kind's own version in the code, and that number was sent as the template's version. Where the
store happened to have a version of that number, the reviewer was shown another version's round.

- `templates/native_body.py`: `stored_version`, the stored version a built-in kind is built from (the first, or the one in
  use where there is no first), taken out of `_lookup_in_store`, which now reads it.
- `engine/made.py`: `template_versions`, which gives a made round the template version it was built from. Rounds already
  made are put right too, since it reads the round and changes no row.
- `engine/madereview.py`: `due` and `record` go by it. A kind no longer stored is not asked for.
- `engine/tomorrow.py`: the page of tomorrow's rounds opens a round at it (the same fault).
- `templates/seed.py`: `sound_word_assets`. `rhyme` failed the save check at every stored version: it may show the sound word
  "man", whose picture left the list of known pictures when "father" got its own drawing.
- `engine/weekly.py`, `cli.py`: `MAX_DAYS` (3660) and `check_days`; `rounds report --days 1000000` said OverflowError and now
  says what `--days` may be and exits 2, before the database is opened.
- `tests/unit/test_madereview.py`, `test_tomorrow.py`, `test_weekly.py`, `test_library_picture_refs.py`; `docs/night-job.md`.

## 2027-01-01: off the shared recommender (0.153.0)

**The draw is Flashtap's own again, and decisions are no longer copied to a second log (branch `claude/project-thread-m78tkp`)**

Asked for in learning-research `design/flashtap-way-forward.md`, phase 2: the shared engine gave Flashtap only a draw
and a log, and both go. What is played does not change: the draw is the same for the same key, so the policy keeps its
version and every decision replays.

- `src/flashtap/engine/draw.py`: **new**. The softmax and the uniform share by area. 20,000 random draws agreed exactly
  with `strata_python.recommend.decide` before it was replaced; `tests/unit/test_draw.py` (**new**) pins some.
- `src/flashtap/engine/policy.py`, `template_policy.py`: call it.
- `src/flashtap/engine/shared.py`: **removed**, with its calls in `engine/sessions.py` and `learners/store.py`. Flashtap's
  own `decisions` has everything it copied except each candidate's `p_corrected`, which nothing read.
- `src/flashtap/engine/correction.py`: `form_at`, which the picker uses, moved here.
- `src/flashtap/learners/models.py`: the three `recommend_*` tables stay, unwritten, until the owner says to drop them.
  Deleting a learner still deletes their copies.
- `tests/unit/test_engine.py`: the copy's tests go; one that nothing is copied and a deleted learner's old copies leave.
- `docs/night-job.md`, `docs/learned-policy.md`.
- `web/play/WatchFirst.tsx` (`stepMs`), `web/stories/play.stories.tsx`: the watch-first screenshot holds the board before its first move. It raced the example's own 1.5 s timer and failed a CI run.

## 2027-01-01: make rounds again from the Rounds page (0.152.0)

**A button for the rebuild by hand, and how the last night went (branch `claude/project-thread-m78tkp`)**

Asked for in learning-research `design/flashtap-way-forward.md`, phase 2, night job step 12: the rebuild had only its
command, and a night that failed was said only in the job's record.

- `src/flashtap/engine/tomorrow.py`: `rebuild` queues a quick or full run (one kind, for a quick one), `latest` reads the
  newest run's state, counts and reasons. Neither names a learner: an error is told by its kind, not its own words
  (`made.told`).
- `src/flashtap/server/app.py`: `GET` and `POST /api/v1/made/rebuild`. `web/openapi.json`, `web/src/api.generated.ts`: made again.
- `web/src/Rebuild.tsx`: **new**. The dialog, and the status line (strata-react's `useJob` and `JobStatus`).
- `web/src/screens/RoundsScreen.tsx`: "Make again" above the list and on each row; "Make rounds now" when there are none.
- `web/src/api.ts`, `web/src/mocks/handlers.ts`, `web/stories/rounds.stories.tsx`, `web/strata-visual.config.ts`: the two
  requests, their mocks, three stories and a route state. New and changed visual baselines: the Rounds page.
- `tests/unit/test_tomorrow.py`, `web/tests/integration/RoundsScreen.test.tsx`: both sides.
- `docs/night-job.md`: a section for it, and "Not built yet".

## 2027-01-01: each area at its own level, and ten rounds to open with (0.151.0)

**The night job works out a band for each area, takes new rounds in the plan's waves, and keeps ten easy rounds for opening a sitting (branch `claude/project-thread-m78tkp`)**

Asked for in learning-research `design/flashtap-way-forward.md`, phase 2, night job steps 2 and 3 and "The choice".

- `src/flashtap/engine/aim.py`: **new**. `area_bands`, `placed` (opens what the engine closed only for its band, closes
  what sits too far above), `near` (the soft edge), `rank` and `WAVES` (the order inside an area).
- `src/flashtap/engine/made.py`: uses them; `plan` takes an `order`; `_Night.openers` and the rounds made from it
  first; a carried round made to open with stays one. The counts gain `openers`.
- `src/flashtap/engine/made.py`, a fix to 0.150.0: a known kind tried to fill a short set that failed its checks is
  named as dropped only, not also as left out for its review. A kind a stuck one rests on is made whatever its band.
- `src/flashtap/engine/picker.py`: policy `picker@6`. A round made to open with opens a sitting, and is otherwise kept
  while another unplayed round may be played. Logged as `kept`.
- `src/flashtap/engine/sessions.py`: a made round whose kind the engine sets aside only for its band may be played.
- `src/flashtap/engine/template_policy.py`: `bands` and `unvoiced` are functions other modules can ask; no choice changes.
- `src/flashtap/learners/models.py`, `migrations/20270101_17785d2de0fe_*`: **new** column `made_rounds.opener`.
- `tests/unit/test_aim.py`: **new**. `tests/unit/test_made.py`, `tests/unit/test_picker.py`: the openers, and playing a
  round of a band only its own area has reached.
- `docs/night-job.md`: a section for it, and "Not built yet".

## 2027-01-01: what is known through and through waits for its review (0.150.0)

**The night job makes a known kind only when the engine says its review is due (branch `claude/project-thread-m78tkp`)**

Asked for in learning-research `design/flashtap-way-forward.md`, phase 2 ("Known rounds go to spaced review only"): a
set was partly filled with kinds the learner gets right every time.

- `src/flashtap/engine/made.py`: `fully_known` (the top step, 95% of the last 20 first answers right; fewer than 20
  answers is not known) and `without_known`, run after the stuck rule. A known kind still comes when its review is due
  (`spaced_review`), when a stuck kind rests on it, when a quick rebuild names it, and when the other kinds cannot fill
  the set. `Made.known` and the set's counts say which were left out. The ten rounds fit to open a sitting with,
  which the plan wants on known kinds even when no review is due, come in 0.151.0.
  Fixed here too: since 0.127.0 every set was made a step too low, because the engine lays a session's first round out
  a step easier to warm up and the night job read that as the learner's step. A carried round's place beside the
  learner's step (`spread`) is brought up to date.
- `src/flashtap/jobs.py`, `src/flashtap/cli.py`: the job's result and `flashtap rounds make` name the known kinds.
- `tests/unit/test_made.py`: what counts as known, and nights that leave a known kind out, need it, or are asked for it.
- `docs/night-job.md`: a row for it, and "Not built yet".

## 2027-01-01: story rounds repaired by cause (0.149.0)

**The story rounds' review findings, each cause fixed once in the generator.** Asked: the first part of phase 6 of the rounds plan: repair the drafted story rounds, which all had a major finding, and build "put events in order". The table of causes, with what is not mended and why, is the **new** `docs/story-rounds.md`. Story and lesson rounds stay on the hold list; nothing here reaches a learner.

- `src/flashtap/templates/families/overlays.py`: a step's place on its ladder picks how long a story it tells (`_rung`, `_shorter`: the shortest third, two thirds, any; it was every story at every step, because the tapped kinds never passed their step on); the generator's new `top` parameter gives that place for a kind whose tiles do not; every tapped kind but the counted ones shows the story's picture on its first step (`_pictured`; it was answer, heard and not-in); `_compare` skips a thing counted twice, `_ordinal` a count a listener would not make, `_problem_fix` a fix or wrong tile no character did; `_feelings` offers a feeling the story says of someone else first; a tile that tells an event is at most `TILE_WORDS` words; put in order lays out `MOST_IN_ORDER` events at most, with capitals.
- `src/flashtap/rounds.py`: every story kind's version raised (its rounds changed). The nine kinds that always have two tiles have two steps (`_STORY_STEPS`, `_STORY_STEPS_COUNTED`); Story in order is 3, 4 and 4 events (it was 3, 4, 5); cause and scene say "up to".
- `tests/unit/test_story_repairs.py` (**new**): one test a cause. `tests/unit/test_story_pictures.py`: the two-tile kinds' picture, and none for a count. `tests/unit/test_story_structure.py`: two stand-ins take the new argument.
- `docs/stories.md`, `AGENTS.md`: point to the new doc. `pyproject.toml`, `uv.lock`: 0.149.0.
- After the first review and the owner's answer (same day):
  - **From a sentence to a story.** The owner: five sentences is too many to start on, when the rounds before say one or two. `overlays.py`: a step's place is now one of five (`PLACES`, `_place`, which took over from `_rung`): one or two sentences (`_part`: the sentences the question rests on), up to four, then whole stories from the shortest third, two thirds, any. `rounds.py`: `_told`, `_story`; who, true or false, gap and compare have four steps; answer, heard, feelings and next four (the tile is added on the last); first three; count and difference four; ordinal, change and problem fix keep two whole-story steps. Corrects this entry's lines above where they say a first step tells a short story and a two-tile kind has two steps.
  - **Fix the story and Which sentence said it are retired** (the owner): `rounds.DISABLED`; `engine/template_policy.py` sets a live stored template of a retired kind aside (`_RETIRED_KINDS`; a draft keeps its draft mark, so logged decisions replay as they were); `web/src/api.ts`, `PlayScreen.tsx`, the mocks, `web/stories/play.stories.tsx` and `web/tests/integration/early.test.tsx` drop the two, with their four visual baselines; `tests/unit/test_server.py`, `test_story_rounds.py`.
  - Review findings. `storypictures.py`: a pictured round is credited with pictures for the curriculum's story skills too (`UNAIDED`; it was the built-in id alone). `overlays.py`: `_feelings` never offers a feeling word the reading gives to nobody (it could be the same character's), and `_tap_built` keeps its chosen wrong tile (a shuffle dropped it two times in three); `_problem_fix` hands the library only the events a character does, so a later action is not lost behind two outcomes; `_build_answer` takes the shortest stories as stories, not as questions; `_compare` counts only `count` records; `_clean_structure` takes longer stories when none of the shortest can build its board; a kind's last step draws from every story whatever its number of tiles (`_MOST_TILES`); a route lays out five places again (`MOST_ON_ROUTE`; the four-event limit was meant for order). Comments no longer name a release.
  - Not done, with the reason in `docs/story-rounds.md`: the generator keeps version 1, because no stored template on it has been played.
  - `tests/unit/test_story_repairs.py`: a test for each of these (the four-event test now has a fifth event). `tests/unit/test_rounds.py`: six more story kinds whose `top` is a place.
- Correction to the plan: "putting events in order has no round" was not so. Story in order existed as a draft and was broken; it is repaired here.
- Not in Git: the 17 edited templates (finer skills, the new steps), to load as drafts on the deployed machine.

## 2027-01-01: first steps that start small (0.148.0)

**The owner found two rounds on watch far too hard to start with: names to read in a line of people, and eight numbers,
some of two digits, to sort into odd and even**

- `src/flashtap/templates/domains/position.py`, `families/fractions_measures_space.py`: **new** `how_many_between`
  for `flashtap.row_position`: how many animals stand between two of them in a queue of 3 to 7. Nothing is read, and
  the two named are never side by side. `distractors.py`, `templates/nudges.py`: the slip of counting the ends in.
- `src/flashtap/templates/domains/calculation.py`: `NUMERAL_TO_9`, a step of `odd_even` with one single-digit number.
- `pyproject.toml`, `uv.lock`: strata-python 1.18.3, whose odd or even boxes say just "odd" and "even" and whose
  shortest way can be a picture map (`path_count` `walks`).
- `src/flashtap/engine/made.py`: a kind never answered right is not made a step harder than the learner's own, which is
  how the second step of a round nobody had met came up; a kind waits for the easier kind of its skill;
  a draft on watch starts at its first step, and is left out where the learner is unlikely to get it right (`first_met`).
- `src/flashtap/engine/marks.py`: **new** `extensions.follows` on a template, and `FOLLOWS` for the pairs known now: a
  round to sort or type in comes after the one to choose from. `templates/wanted.py`: Verify refuses a bad value.
- **new** `tests/unit/test_first_steps.py`; `tests/unit/test_made.py`, `test_marks.py`; `docs/night-job.md`, `docs/template-controls.md`.

## 2027-01-01: number rounds that cannot be tapped without the maths (0.148.0)

**A template can ask for bonds, pairs and counting in steps whose wrong tiles are not ruled out on sight**

Phase 5 of learning-research `design/flashtap-way-forward.md`. Reviews of the number drafts found tiles a learner could
rule out without the maths, which no template could change: the part already shown, the whole, the same pair turned
round, and the only multiple of ten when counting in tens. Each is a param, off by default, so stored seeds build as
they did and live rounds do not change until a template asks for it.

- `src/flashtap/templates/families/maths_early_place.py`, `domains/calculation.py`, `counting.py`, `early.py`,
  `structured.py`: `fair` (bonds, pairs, count in steps, and add and take away, whose answer was nearly always the
  biggest or the smallest tile), `only_ten` (bonds and pairs to 10), `none_share` (how often
  the frame of `count_none` is empty). A variant that would drop one refuses it.
- `families/fractions_measures_space.py`, `domains/everyday.py`: `add_coins` (Pay exactly with two coins or more) and
  `units` (which repeating units a pattern step draws).
- `src/flashtap/templates/runtime.py`, `native_body.py`: a new template's row of pictures is drawn as pictures. The
  board printed the names ("llama llama") for a template that is no built-in kind, such as bonds to 20.
- **new** `tests/unit/test_fair_numbers.py`; `tests/unit/test_params_used.py`; `docs/template-controls.md`.

## 2027-01-01: built-in kinds on watch, at the version that was reviewed (0.148.0)

**A reviewed draft of a built-in kind can reach play, and a draft nobody has played no longer closes other rounds**

Phase 5 of learning-research `design/flashtap-way-forward.md` (number and maths drafts into the nightly set). Many
drafts with clean reviews could never be made: they are built-in kinds, which the night job left out, and the built-in
road builds only a kind's first version, so a repaired one was not played even when live.

- `src/flashtap/engine/made.py`: `watching` takes built-in kinds (not those in `rounds.DISABLED`); `_Night.stored`
  says which stored version a built-in kind's round is made from; the night's decision asks for no taste of a harder
  band, which had cut some sets to a few kinds.
- `src/flashtap/engine/marks.py`: **new** `WEIGHED`, the status of a ready draft while it is weighed.
- `src/flashtap/engine/template_policy.py`: a weighed draft teaches nothing yet, so it closes no live kind, lowers
  nobody's band, and two drafts cannot close each other; `taste`.
- `src/flashtap/engine/policy.py`, `sessions.py`, `src/flashtap/learners/store.py`: the reason `as_stored` and
  `from_template`, so play, a reload and the judge build such a round from the store.
- `src/flashtap/engine/watch.py`: a built-in kind made live by play has its kind's status set too.
- `src/flashtap/templates/runtime.py`: the guessing chance of a stored step beyond the built-in ones.
- `tests/unit/test_made.py`, `test_engine.py`, `test_watch.py`; `web/openapi.json`, `web/src/api.generated.ts`;
  `docs/night-job.md`.
- After review: a misconception probe is not searched for at a step only a stored revision has (it raised, and could
  have stopped a night's set); the taste rule is tested on what is chosen, not only on the argument passed.

## 2027-01-01: rounds fill the screen, every board speaks, and a miss can be tried again (0.147.0)

**Play drew rounds too small, the exercise boards were silent, Next cut off the ending and a wrong pattern was a dead end
(branch `claude/project-thread-3but6d`)**

The owner: "everything should be as big as possible to fill screen / viewable area. no voice over on buttons. voice clips
missing"; "the next button countdown cut off the round finishing speech / animation"; "a wrong answer on the pattern
round wouldn't let me click anything to try again"; and a pattern that overflowed by one item "should split so multiple on
each line never single". `FitScreen` only ever shrank a round, and the boards drawn by strata-react had never been
given Flashtap's voice.

Size:
- `web/play/FitScreen.tsx`: a round is laid out at a range of widths and the one that fills the window best is kept, scaled up
  as well as down; a layout with one thing alone on a line, or a pattern broken over lines, is kept only where nothing else
  comes near it in size. **new** `FitArea` marks the screen it fills. Once a round is pressed it only shrinks.
  A layout that leaves the question tiny beside two big answers, or runs a tile's words over its edge, scores less.
  Every Play screen's baseline is drawn again; **new** baselines for a comparison and a pattern board.
- `web/package.json`, `web/package-lock.json`: strata-react `^3.26.2` (was `^3.26.1`).
- `web/src/screens/PlayScreen.tsx`, `Layout.tsx`, `web/src/styles/theme.css`: the choices above a round are one row, and the
  round's heading is one line with its result and Next, so the height goes to the round. `BreakScreen.tsx`,
  `ReviewRoundScreen.tsx`, `web/player/PlayerScreen.tsx` use the same area.

Voice:
- `web/play/TemplateBoard.tsx`: a board's question is said as it opens, and each result after it is checked; a reason that is
  a code (`wrong_item`) is neither shown nor said. **new** `web/play/SaidButtons.tsx` says everything on a board, a
  picture nobody picks included, as a mouse comes over it. A press only chooses and says nothing; a finger, which has no
  mouse-over, still hears what it presses.
- The names of a round's own tiles, by one rule for every kind (the owner: "Every component should have name read on mouse
  over not click. Click is to choose", "should be universal", "should be exception not to have it"):
  `src/flashtap/templates/quiet.py` `names_said`, used by `rounds.py`, `templates/runtime.py`, `templates/native_body.py`,
  `voice.py` and `reviewkit.py`. They are said at every step unless the name is the answer: the thing asked for by name, a
  letter or word to be read, or how many or how long a picture shows. Corrects 0.64.0, which took them away at the top
  steps, and the templates that never turned them on (203 of 250 rounds made one night).
- `web/play/voice.ts`: strata-react's own boards say their words from Flashtap's clips (`ClipsProvider`); a line with no clip
  takes one of the same words in another case. `web/src/voice.ts` reads the clips list again when a line is missing.
- `src/flashtap/voice.py`: **new** `board_lines` (a board's instruction, tiles and labels, in the sweep and in a made round's
  lines) and `BOARD_LINES` (its fixed buttons); **new** `unmade`. `src/flashtap/jobs.py`: **new** job `voice_lines`, queued by
  `POST /api/v1/templates/{id}/check` for what a board says of an answer, which no build can know beforehand.

By mouse alone (the owner: "all rounds should be able to be done fully by mouse"; "Buttons should be a last resort if images
or other round parts can be clicked"):
- `web/play/TemplateBoard.tsx`: strata-react's `TypingPad` round every board and the plain answer box: a number line while
  the question's numbers are small, else a pad of digits, and letters for a word.
- `web/play/TemplateBoard.tsx`: a round that tells a story or talks first is let finish before its question is asked; the
  story used to cut the question off.
- strata-react PR 765: a compared picture or a drawn route is pressed itself, not through a button about it.

Next and retry:
- `web/play/Board.tsx`: Next counts down only when nothing is being said, waiting to be said or still being shown
  (strata-react `useShowing`); it used to start in the gap before the cheer.
- `web/play/TemplateBoard.tsx`, strata-react PR 765: a wrong answer no longer locks any board while there are tries left; the
  same wrong answer checked again is told again and is not a try. strata-react's `BalancedRow` splits a pattern evenly.

The hold list (the owner: "hold all with issues now and future until fixed"):
- `src/flashtap/engine/marks.py` **new** `held_now`, `engine/sessions.py`, `player/journey.py`, `server/app.py`: a kind in `made_hold` is
  left out of everything the engine plays (its own rounds, the choice of two, a round kept for a reload), of Mixed and of
  a player's journey. Corrects 0.130.0, where the list only stopped the night job, so a held kind was still played as the
  engine's own round. One asked for by name is still served. Stories and lessons are on the list by default.
  One skill of a template (`template:skill`) can be named too. `engine/policy.py` `Config.held` keeps the decision each was held
  from (`as_at`), so the ones before it replay as they ran.

- Tests: **new** `web/tests/integration/board-voice.test.tsx`, `tests/unit/test_hover_names.py`; `test_rounds.py`, `test_reviewkit.py`,
  `test_voice_templates.py`; `fit-screen`, `PlayScreen`, `watch-first`, `test_made_voice.py`,
  `test_jobs.py`. **new** route `board` in `web/strata-visual.config.ts`; baselines of every Play screen change.
- Not done: what a board says of a wrong answer is in the browser's voice the first time, until its clip is made.

## 2027-01-01: a draft waits for the skills before its own (0.146.0)

**A draft on watch is made only for a learner who has shown what the curriculum puts first**

Asked: the owner saw a round choosing between two long words reach a learner on first letters, "way too hard".

- **new** `src/flashtap/engine/waits.py`: the skills before a draft's own, over the whole curriculum and through skills
  no round asks for. The engine's graph holds only the built-in kinds' skills, and it passes over a prerequisite no live
  kind teaches, so such a draft seemed to need nothing first.
- `src/flashtap/engine/made.py`: the night job sets such a draft aside as not yet. The engine and its logged decisions
  are unchanged, so no new policy version.
- `tests/unit/test_made.py`: both, and a draft opening once the skills are shown.
- `AGENTS.md`, `docs/night-job.md`, `pyproject.toml`, `uv.lock`: as built.

## 2027-01-01: a guess moves nothing on its own, and a short cue opens the board (0.145.0)

**The same question again after a miss, two right to leave two tiles, Letters repaired, the clock's quarters held**

Asked for by learning-research `design/flashtap-way-forward.md`, phase 1 steps 2, 5, 7 and 8.

- `src/flashtap/engine/picker.py`: `picker@5`. `follows`: straight after a miss the next round is another of the same kind and step, when the set has one that may be played. One follow-up to a miss, so a second miss lets the day move on; never after a negative round or across two hours away. `Picked.follow`, and `follow` in the decision's log. `engine/policy.py` `Why.FOLLOW` ("same_after_miss") and its sentence; `engine/sessions.py` gives it. A set with no other round of that kind and step plays on as before: the night job does not yet make one for each round.
- `src/flashtap/engine/model.py`, `engine/policy.py`: `utility@65`. `Params.two_tile_up`: two right first answers in a row before a step up from a round with two tiles, where a guess is right half the time; with more tiles one is still enough. 64 and before keep one (`LUCKY_TAP`) and replay.
- `src/flashtap/engine/template_policy.py`: `HOLDS`. Quarter past and to waits until O'clock and half past has been steady at its top step once (`Stair.topped`, two right in a row there). A later miss does not shut it again, a grown-up's "can do it" on the hours opens it, and nothing waits for a kind that cannot be played. A learner who had already begun the quarters waits too.
- `src/flashtap/templates/pool_pick.py` `_letters`, `templates/quiet.py` `READ_TILES`, `templates/registry.py`, `native_body.py`, `runtime.py`: at two and three tiles the pictures' names are read out after the question, and no wrong picture starts with a letter that looks like the answer's or a sound close to it; from four tiles they may, as before. A picture with a second name on another sound is never used. That leaves out the nut (peanut) and the pepper (chilli); the nut was the only picture for N, so Letters asks no N until the word list has another. The rule goes by the number of tiles, so the template in the database needs no change. `rounds.py`: Letters is at version 4.
- `src/flashtap/mistakes.py`: the mirror-letter mistake is looked for in Letters from its third step, the first that now shows b, d and p together. This is not versioned: a replay of an older decision made while that mistake was open can differ in that one bonus.
- `tests/unit/`: `test_picker.py`, `test_engine.py`, `test_slow.py`, `test_phase4a_templates.py`, `test_start_sounds.py`, `test_mistakes.py`, `test_server.py`; `tests/fixtures/player-journey.json`. `web/openapi.json`, `web/src/api.generated.ts`, `web/src/mocks/handlers.ts`: the new reason and versions. `docs/night-job.md`, `pyproject.toml`, `uv.lock`.
- From the review of the pull request: a miss at the end of an earlier sitting no longer uses up the follow-up of a new one; a set played through keeps the same-kind rule; a Letters seed gives the answer it gave before (only nut and pepper are drawn again), so a stored template's board on a screen during the update is marked as shown; `docs/night-job.md` names the reason `same_after_miss`.
- `src/flashtap/cues.py` (**new**): the plan's three layers of instruction. A sign and a short cue for each of the built-in practice kinds (`NATIVE`), or a template's own (`extensions.cue`, checked on saving as `CUE_INVALID`, `templates/wanted.py`). A kind has a short cue only where the board shows the rest of the question; where the sentence names what to find, or the answer is heard, it has a sign alone and is said whole.
- `src/flashtap/engine/sessions.py`: `Next.cue`, the decision's sign and short cue with `known` (five rounds of the kind, the last two right first time) and `explain` (its first three rounds, or the round after a miss).
- `web/play/Board.tsx`, `TemplateBoard.tsx`, `index.ts`, `web/src/screens/PlayScreen.tsx`: `ForCue` and `CueMark` (strata-react's `CueSign` beside the question). The board opens at once on a known kind, when the short cue ends on any other, and as before (after the whole sentence, 4 seconds at most) with no short cue. The whole sentence follows over the open board a sentence at a time, and an answer drops what is left. Correction to 0.135.0: when the 4-second escape opened a board its tiles began to be read out over a sentence still being said; the reading now waits for the sentence.
- `src/flashtap/voice.py`, `engine/made.py`: short cues are made and checked as clips, in the sweep and for the night's rounds.
- `tests/unit/test_cues.py`, `web/tests/unit/cues.test.ts`, `web/tests/integration/cues.test.tsx` (**new**), `test_made_voice.py`, `web/strata-visual.config.ts` and four new baselines, `docs/template-controls.md`.
- From the second review: a wrong tap that leaves the round open stops the rest of the question being said, as a last one did, and leaving a round starts no other sentence of it (`web/play/Board.tsx` `Tried`, `Mechanic`); what a learner knows of a kind leaves out answers struck before the decision, trial rounds and the decision's own answer, and a version on trial or on watch has its own cue, not the live version's (`engine/sessions.py` `_first_answers`, `_cue`), which the sweep voices (`voice.py` `_add_cues`; `fingerprint` now changes with a built-in kind's trial). Tests in `test_cues.py` and `cues.test.tsx`; `mocks/handlers.ts` `nextWithCue` takes changes to the round.
- Not done: review does not refuse a template with no cue yet; player journeys and rounds played by hand carry none.
- Not changed: the Flashtap player's own step rule (`player/rule.py` and its twin), which still steps up at two tiles on its journey's `up_after`.

## 2027-01-01: the reading spine: causes fixed, missing letter rounds written (0.144.0)

**The major findings on early English drafts are fixed by cause, and the three skills with no round have one**

Asked: phase 4 of learning-research `design/flashtap-way-forward.md`. The table of causes, and what is left, is **new**
`docs/reading-spine.md`.

- **new** `src/flashtap/templates/track_b/first_letters.py`: `flashtap.letter_shapes@1` (a letter told from its
  look-alikes, alone or in a word) and `flashtap.letters_for_sound@1` (the letters for a sound heard alone or in a
  word, or a robot's sound to judge); registered in `track_b/__init__.py`.
- `templates/track_b/literacy.py`: `grapheme_sound` takes `wrong` (`apart` or `near`) and never offers a sound the
  letters also make; `cluster_decode` prefers words with another cluster.
- `templates/wanted.py`: a numbered tile's number is no missing picture, which had kept every `grapheme_sound` template
  with `graphemes` from verifying.
- `templates/domains/phonics.py`, `phase4.py`, `er_words.py`, `spelling.py`, `opposites.py`, `place.py`: the causes in
  the table. `distractors.py`: **new** `SOUNDS_RIGHT`. `families/wave3_choose_literacy.py`: `spelling_choice` takes `top`.
- `rounds.py`: the changed kinds' versions go up by one; logged rounds keep their own.
- `templates/reviews.py`, `engine/marks.py`, `engine/made.py`: the steps a review names as negative questions are kept
  with it and count as marked.
- `templates/export.py`: a release import checks a live template as publishing by hand does (numbered tiles and
  `picture:` names known, the app's own extensions aside), so numbered tiles or a `negative` mark no longer stage it.
- After review: a template's own `wrong_graphemes` cannot put ure beside or; a wrong tap on th or oo is told both its
  sounds; `double_count` is checked for having two answers.
- Correction: `pal` is a word, so "paw" no longer has it as a misspelling (`spelling.REAL_WORDS`).
- **new** `tests/unit/test_first_letters.py`; `tests/_synthetic.py` and the tests of each changed kind.
- `AGENTS.md`, `docs/night-job.md`, `docs/template-controls.md`, `pyproject.toml`, `uv.lock`: as built, 0.144.0.

## 2027-01-01: The trial machinery retired (0.143.0)

**No round is drawn as a trial any more: a ready draft goes on watch, and play decides**

The last step of phase 3 of learning-research `design/flashtap-way-forward.md` (step 7). The two-stage trial, its
slots and its draw are replaced by the watch of 0.139.0.

- **removed** `src/flashtap/templates/trials.py` and `tests/unit/test_template_trials.py`: the queue, the slots,
  the two stages, the refinement brief.
- `src/flashtap/server/app.py`, `src/flashtap/templates/api.py`: the routes `/api/v1/templates/trials`,
  `/trials/rotate`, `/{id}/trial`, `/{id}/trial/promote` and `/{id}/trial/quarantine` are gone, with what watched
  each answer and rating for a trial; a session starts with no trial slots (`trial_max_active=0`), so the engine's
  draw never runs. `/rollback` stays.
- `src/flashtap/settings.py`: the settings `trial_max_active` and `trial_max_per_band` are gone.
- `src/flashtap/engine/watch.py`: `release_trials` takes every never-live template left in `trial` back to draft at
  the start of each settling, so it goes on watch when first made. `engine/sessions.py` no longer records a trial's
  build error.
- Kept, so that older sessions replay: the trial draw in `engine/template_policy.py`, `Attempt.trial`, the `trial_*`
  columns and the `TRIAL_*` reasons. The draw now reads only the slots a session logged: the branch that worked
  slots out from the templates is gone. `engine/sessions.py`: a session begun before this that still holds slots has
  them all ended at its next decision (`revoked_at_seq`), so no session draws a trial from here on. `engine/policy.py`: `Config.trial_max_active` defaults to 0 (it was 4).
- **new** `tests/unit/test_trial_replay.py`: the tests of the kept draw and of a trial answer staying out of the
  estimates, moved from the removed file, with one for a logged slot that is broken, revoked, retired or out of
  reach. `tests/unit/test_watch.py`: a template left in trial goes back to draft and on watch.
- **new** `tests/unit/test_round_reviews.py`: the test of `templates/reviews.py` and `templates record-review`, which
  was in the removed file and still matters: a clean review is what makes a draft ready for watch.
  `tests/unit/test_verdicts.py`: a rollback with no version goes to the one live before.
- `src/flashtap/engine/marks.py`, `tests/unit/test_marks.py`: comments say why `trial` still counts as never live.
  `tests/unit/test_server.py`: the two settings and the session's trial slots are gone from what is expected.
  `tests/unit/test_music.py`, `tests/unit/test_voice_templates.py`: publish only, no trial. `tests/unit/test_picker.py`:
  an older session's slots end at its next decision. `tests/unit/test_tomorrow.py`: the copied round takes its watch
  mark too; without it the test failed now and then, since made ids are random.
- `web/tests/integration/KindsScreen.test.tsx`: a template left in trial is listed with the drafts, no trial is
  offered, and rollback still works; the trial queue's tests are gone.
- Not done: strata-python's `templates/trial.py` is untouched (`is_perfect_review` and the frozen draw still read
  it). A later version of a template that is already live has no canary now: it goes live by a hand publish.
- `web/tests/visual/baselines/`: the two Canary trials shots are removed; no other baseline changed.
- `web/src/screens/KindsScreen.tsx`, `KindScreen.tsx`, `web/src/api.ts`, `web/src/mocks/`: no trial queue, no
  "In trial" filter, no provenance column (it came from the queue), no start, promote or quarantine; rollback stays.
  `web/stories/kinds.stories.tsx` loses its Canary trials story. `web/openapi.json`, `web/src/api.generated.ts`.
- `AGENTS.md`, `docs/night-job.md`, `docs/wanted-assets.md`, `tests/unit/README.md`, `pyproject.toml`, `uv.lock`.

## 2027-01-01: the night job holds no transaction while it voices a round (0.142.0)

**Making a set no longer fails when its new lines take longer to speak than the database's idle limit**

On a real night about 280 rounds took 29 minutes to voice. `made.make` read the learner's log first and kept that
transaction open through every voice call, so Postgres ended the session (`idle_in_transaction_session_timeout`, two
minutes) and the set failed on its last insert.

- `src/flashtap/engine/made.py`: **new** `_let_go` ends the transaction before each round's voice check, in `make` and
  `quick`, and keeps the rows already read. It refuses when anything is waiting to be written, so half a set is never
  kept; a carried round's watch and negative marks are therefore written with the set at the end, not as it is checked.
- `tests/unit/test_made_voice.py`: no transaction is open in any voice call, for a first set, a carried one and a quick
  rebuild; a night that fails after a wait leaves the set before as it was.
- `docs/night-job.md`; `pyproject.toml`, `uv.lock`: 0.142.0.

## 2027-01-01: a round waits for its review (0.141.0)

**The picker keeps back a round whose agent review has not come back (branch `claude/project-thread-m78tkp`)**

Asked for in learning-research `design/flashtap-way-forward.md`, phase 2, night job step 8: a made round drawn for the
agent review is reviewed before a learner sees it. Until now a `due` round stayed in play.

- `src/flashtap/engine/picker.py`: policy `picker@4`. `Scored.waiting`; with `choose(hold=)` a waiting round is no candidate, and `pick`
  tries the new rounds, then the set going round, and only then the waiting ones, since nothing is built during
  play. The log gains `waiting` and `hold`, and each candidate kept back is marked `waiting` (after review: the
  first version showed a waiting round before a reviewed one seen before).
  A repeat played in place of waiting new rounds logs them as `held`. A quick rebuild's round (`made_rounds.quick`,
  0.138.0) is never waiting: the plan lets it be played before its review.
- `src/flashtap/engine/madereview.py`: `at_work`, whether any review came back in the last 36 hours. The picker
  holds only then: where no reviewer runs, `due` never clears and holding would keep every round on watch out of play.
  Corrects the module's note that `due` rounds always stay in play.
- `tests/unit/test_picker.py`: the hold in `choose`, and through play with and without a reviewer at work.
- `tests/unit/test_tomorrow.py`: a test from 0.139.0 failed for some random ids (seen on Windows). It made one round a
  copy of another but left out the `watch` mark, so the copy listed could be one not on watch. It copies the mark now.
- `docs/night-job.md`: the review table's row and "Not built yet".

## 2027-01-01: a ready light on the choice board (0.140.0)

**The board says when a tap can count: red "Wait", then green "Go"**

Asked for by learning-research `design/flashtap-way-forward.md`, phase 1 ("Open the board as soon as the aim is clear": a ready light, red then green, and a press on the shut board counted). strata-react 3.26.1 has the light (`ReadyLight`, strata-react#761); this puts it on the board.

- `web/play/Board.tsx`: `Choose` draws `ReadyLight` between what the round shows and its tiles: shut while the prompt is said and until a quick look has shown once, open after, its room kept (hidden) once the round is over so the board does not move. Each press the board could not take (on the shut board, before a quick look, in the settle after a miss) is one pulse of the light as well as one on the tap summary's `shut`. The settle after a miss turns it red for as long as it lasts. Not done: the arrangement boards (give, order, match, sort, set a clock) have no light.
- `web/package.json`, `web/package-lock.json`: strata-react `^3.26.1` (was `^3.24.6`).
- `web/tests/integration/PlayScreen.test.tsx`: the shut-board test reads the light before and after the board opens; the quick look's test finds its own status beside the light's.
- `web/tests/visual/baselines/`: every shot of a choice board changed (the light is on it; 376 of 696, play, break, counting, the pathway's example and the `screens-play` stories), written with the container's Chromium 159 and then rewritten on the CI runner with the pinned Chromium (the Update visual baselines workflow), since two `which-balance` shots differed by 21 pixels between the two browsers.
- `web/play/Board.tsx` `PicturedBalance`: each pan's picture is on its own layer (`will-change-transform`). Sized in shares of the balance, it lands on a fraction of a pixel and was drawn a shade differently from one load to the next, which failed CI twice on `screens-play--which-balance` (20 pixels); its two baselines rewritten.
- `pyproject.toml`, `uv.lock`: 0.140.0. `docs/night-job.md`.

## 2027-01-01: "Not this round" in play, and the page of tomorrow's rounds (0.139.0)

**A grown-up can see tomorrow's rounds, play one with nothing recorded, and withdraw one there or during play**

The rest of phase 3 of learning-research `design/flashtap-way-forward.md`, second part: steps 4 and 5. Not in this
change: retiring the trial machinery.

- **new** `src/flashtap/engine/tomorrow.py`: `rows` lists every learner's unplayed made rounds as one row a distinct
  round, newest templates on watch first, naming no learner; `not_this` finds the round by its made id or by the
  decision that showed it and hands it to `watch.not_this`.
- `src/flashtap/engine/watch.py`: `withdraw` and `not_this` take a built-in kind (`mode`) as well as a template; the
  logged use carries what was withdrawn.
- `src/flashtap/server/app.py`: `GET /api/v1/made/rounds`, `POST /api/v1/made/not-this` (a pulled strata-agent draft
  is told to its authoring run); `web/openapi.json`, `web/src/api.generated.ts`, `web/src/api.ts`.
- **new** `web/src/NotThis.tsx`: the dialog (note, and in Play a sum to type) and the press-and-hold control, a
  stand-in for strata-react's `HoldToConfirmButton` (strata-react issue 763).
- **new** `web/src/screens/RoundsScreen.tsx`, route `/rounds` and the "Rounds" item in `Layout.tsx`;
  `web/src/screens/PlayScreen.tsx` shows the hold beside "Why this round" on a round from a made set.
- `web/src/mocks/handlers.ts`, **new** `web/stories/rounds.stories.tsx`, `web/strata-visual.config.ts`: the page's
  states. Baselines: the two new route states and stories are new; every route shot changed by the new "Rounds"
  item in the navigation.
- **new** `tests/unit/test_tomorrow.py`, **new** `web/tests/integration/RoundsScreen.test.tsx`;
  `web/tests/integration/TemplateBoard.test.tsx`, `web/tests/README.md`.
- After review: "Not this" acts at the refused round's own version (a later version on watch is not pulled for it,
  and the verdict sent back names the version pulled); a pull by a grown-up while the night job is checking a
  template keeps it from going live; a round kept for a reload is not shown again once its template is pulled
  (`sessions._pulled_since`); `watch.mend` clears the watch mark of a template that is live, at the start of every
  settling; an over-long `--note` is refused before anything changes; in Play the control is keyed by its decision,
  steps past a round of the same kind already fetched, and the dialog cannot be closed while its request is out
  and no longer says nothing was withdrawn when the reply was lost. Play waits for a round after the withdrawn
  one that is still on its way before it steps on. A pull and the night job's last look before
  it publishes take one file lock in Flashtap's home (`watch._deciding`), so neither can land inside the other. **new** `web/tests/unit/notthis.test.ts`.
- `docs/night-job.md`, `docs/implementation-plan.md`, `AGENTS.md`, `pyproject.toml`, `uv.lock`: as built, 0.139.0.

## 2027-01-01: play makes a template live or pulls it (0.139.0)

**A template on watch goes live, or back to draft, by its first answers; three weeks lifts its nightly limit**

The rest of phase 3 of learning-research `design/flashtap-way-forward.md`, first part: steps 2 and 3, the check's
three-week limit and the counts the weekly report was missing. Not in this change: "Not this round" on the play
screen (the command is here), the page of tomorrow's rounds, and retiring the trial machinery.

- **new** `src/flashtap/engine/watch.py`: `standings` counts a template's first answers on watch (rushed, struck,
  repeat showings and unanswered rounds left out); `verdict` is live at 15 with a share right clearly above chance
  (`clearly_above`, the binomial tail under one in twenty) and pulled at 6 with no better than chance; `settle` does
  it, publishing by the same checks a grown-up's publish passes; `pull` sets draft, keeps the reason and withdraws
  the unplayed rounds; `not_this` is a grown-up's withdrawal; `note_entered` and `overdue` keep the three weeks.
- `src/flashtap/learners/models.py`, **new** `src/flashtap/migrations/20270101_c3a9f0d4e512_what_play_decides_on_watch.py`:
  table `watch_events` (template, version, event, time, reason, note, counts). No learner is named in it.
- `src/flashtap/engine/made.py`: `watching` leaves out a template pulled at its latest version; the limit of three
  rounds a night does not hold for a template over three weeks on watch.
- `src/flashtap/jobs.py`: the night job settles the templates on watch before it makes the sets and records those
  that entered one for the first time; its result has `watch`.
- `src/flashtap/engine/weekly.py`: `made_live`, `pulled`, `not_this`, `watch_overdue`, printed under the rounds on
  watch. Correction: the report no longer says these are not built.
- `src/flashtap/cli.py`: `flashtap rounds watch [--settle]` and `flashtap rounds not-this TEMPLATE [--note]`.
- `src/flashtap/engine/sessions.py`: a round on watch is not played, or shown again, once its template is pulled.
- After review: the three weeks count only for a template still on watch; a set made by hand starts them too
  (`made.make`); going live checks the clips as a publish does, and a template short only of clips waits; answers to
  one version decide nothing about a later one; rounds waiting when their template goes live lose the watch mark;
  the tail is worked in logarithms (a long tally overflowed); exactly at chance is pulled; "Not this" does not block
  a draft that was never made.
- **new** `tests/unit/test_watch.py`; `tests/unit/test_weekly.py`.
- `docs/night-job.md`, `AGENTS.md`, `pyproject.toml`, `uv.lock`: the rules as built, the commands, 0.139.0.

## 2027-01-01: the stuck rule at night, a first set, and the rebuild by hand (0.138.0)

**The night job leaves a stuck kind out and makes what it rests on; adding a learner queues their first set; a rebuild runs in three sizes**

Three items of `docs/night-job.md` "Not built yet", from learning-research `design/flashtap-way-forward.md` phase 2
(the night job's steps 1 and 12, and "A stuck rule"). The rebuild's button on the grown-up's page is not built: there
is no route for it yet.

- `engine/made.py`: **new** `without_stuck` (a kind `picker.stuck` names is not made; kinds on its prerequisite skills
  that the engine had only spaced out join the plan, weighed at least as the stuck kind was), `withdraw`, `quick`,
  `rebuild` and `named`; building and checking one round moved out of `make` into `_Night.build`, which `quick`
  shares with the hold list and the on-watch and negative marks of 0.130.0; `make` no longer carries a round marked `quick`, and takes `quick=True` for a first set; `Made` gains
  `stuck`, `withdrawn` and `size`, and its counts `stuck`.
- `learners/models.py` and **new** migration `7d113162be41` (after `b7c41d2e9a10`): `made_rounds.quick`.
- `jobs.py`: `rounds_make` reads `size` and `templates`, names stuck kinds and withdrawn rounds in its result, and
  answers a size it cannot run in its result (a retry would not mend it); only a full run for everyone counts as the
  night's; **new** `queue_first_set`.
- `server/app.py`: adding a learner queues their first set.
- `cli.py`: **new** `flashtap rounds rebuild withdraw|quick|full [--template T] [--learner NAME]`; `rounds make`
  names stuck kinds.
- `docs/night-job.md`: a "Built (0.138.0)" section for the three parts with the commands, and the three items taken
  out of "Not built yet"; `docs/implementation-plan.md`: the way-forward paragraph names them; `AGENTS.md`: the
  engine's description and the `rounds rebuild` command.
- `pyproject.toml`, `uv.lock`: 0.138.0.
- `tests/integration/test_cli_end_to_end.py`: the first set queued over HTTP and run, and `rounds rebuild` as a
  process.
- Review (CodeRabbit, PR 425): `withdraw` removes a round only while it is still unplayed and marks it withdrawn
  otherwise, so a round picked meanwhile keeps the row its decision points to; a quick rebuild removes a round only
  from the set it read it in; a named kind gets its rounds whatever its area's share; this entry said a new learner
  "gets a set at once", which is a queued job (a correction).
- `tests/unit/test_made.py`: the night job's once-a-night test asked again an hour after the real clock's stamp, which is the next night when the tests run between 02:00 and 03:00 (it failed so on the macOS runner); it asks at the stamp's own instant.
- The first-set tests (`tests/unit/test_made.py`, `tests/integration/test_cli_end_to_end.py`) run only the `rounds_make` jobs: stepping every job a server start queues took the test worker down on the Windows runner.
- Merged with the made-round review (0.131.0): a template a review holds back for a night is held in the rebuild too (`_Night.review_out`); rounds a quick rebuild makes are not drawn for a review; this is 0.132.0 and its migration follows `7e0655679608`.
- Merged with whole voice clips (0.132.0): a quick rebuild and a first set check the clips of each round they make (`voiced` through `rebuild` and `quick`; a round that comes out as it was keeps its clips unchecked); the withdraw size asks strata-models nothing. Main took 0.133.0 to 0.137.0 while this waited, so this is 0.138.0. In a quick rebuild the clip check comes last, after the tiles and the repeat checks, as in the night's (strata-agent's review).
- Review (strata-agent, PR 425): a kind on the hold list leaves before the stuck rule is read, so a held kind is not named as stuck and nothing is made in its place; `withdraw` fails for an unknown learner as the other sizes do; a quick rebuild takes a round the set already holds only where the round came out as it was, and drops a negative round that comes out with fewer than three tiles, saying so in `dropped`; the job's answer for a size it cannot run has `withdrawn` and `stuck` too (`engine/made.py`, `jobs.py`, `tests/unit/test_made.py`).
- `tests/unit/test_made.py`: the stuck rule on candidates and on stored answers, each size, the first set through
  the route and the job, the command.

## 2027-01-01: a give-a-number round's count lines are checked with its voice (0.137.0)

**A made give-a-number round needs clips for "That’s too many." and "That’s not enough."**

A reviewer of a later change found that 0.132.0's doc said every line a made round can say is checked, while these two,
said after the count, came only from the voice build's sweep, so a missing clip did not drop the round.

- `voice.py`: `GIVE_N_SAID`, in `APP_LINES` as before and now in `made_lines` for a give-a-number round.
- `docs/night-job.md`: correction to 0.132.0's text: the words around every round alike ("Not yet.", "Try again.",
  the talk) are the voice build's and drop no round.
- `tests/unit/test_made_voice.py`; `pyproject.toml`, `uv.lock`: 0.137.0.

## 2027-01-01: a rushed miss counts for less in the skill estimates (0.136.0)

**The picker's rules, second part begun: a rushed miss in the estimates (branch `claude/project-thread-m78tkp`)**

Asked for in learning-research `design/flashtap-way-forward.md` ("a rushed miss counts less in the estimate"). The
picker's own chance and day already weighed it (0.129.0); the skill estimates did not. Still to come: known kinds
made only when a review is due.

- `src/flashtap/learners/taps.py`: `RUSHED_WEIGHT` (0.3) lives here, one number for the picker and both estimates.
- `src/flashtap/learners/evidence.py`: `rushed_miss(event)`, the one reading of the mark, and `Observation.rushed`.
  Corrects the comment on `Event.taps`, which said no estimate reads it.
- `src/flashtap/learners/estimators.py`: `bkt@3` moves three tenths as far on a rushed miss. The learner page's
  numbers are computed on every read, so they change for past rushed misses too.
- `src/flashtap/engine/model.py`: `Params.rushed`; the engine's estimate moves less on a rushed miss. The stairs and
  the half-life still take the miss whole.
- `src/flashtap/engine/policy.py`: `utility@64`; 63 and before fold every miss whole (`WHOLE_MISS`), so they replay.
- `src/flashtap/engine/picker.py`: reads the mark through `rushed_miss`; no change in what it does.
- `web/src/screens/LearnerScreen.tsx`, `web/src/api.ts`, `web/src/mocks/learners.ts`: the Known column reads
  `bkt@3`. The learner page's visual baselines change by that one character and the longer description.
- Tests: `tests/unit/test_learners.py`, `test_engine.py` (new cases), `test_server.py`, `test_teacher.py`,
  `test_template_trials.py` (ids), `tests/fixtures/player-journey.json` (policy id), `web/openapi.json`,
  `web/src/api.generated.ts`.
- `docs/night-job.md`: the row for a rushed miss and "Not built yet".

## 2027-01-01: guessing pays less (0.135.0)

**A break ends on right first answers, no spare try at two tiles, a shorter wait for the board and a settle after a miss**

The rest of phase 1 of learning-research `design/flashtap-way-forward.md` ("Stop rewarding guessing"), first part:
steps 1 and 2 and, from "Taps, speech and the ready light", the 4 second escape and the settle after a miss. Not in
this change: the question that follows a miss at the same kind and step (step 2's engine rule), the three layers of
instruction and the rules for when a board opens (they need a short cue stored on each template), the ready light
(strata-react's `ReadyLight`, once released), and steps 5, 7 and 8 (step 6, the `negative` mark, is 0.130.0's).

- `web/src/screens/BreakScreen.tsx`: `/break?...&right=3` ends the break once that many first answers this visit were
  right, read on Next, with a ceiling of `rounds` when the link gives it and `RIGHT_CEILING` (6) when it does not. A
  link with no `right` ends on rounds as before. The link itself is set in the app that shows the break, which has to
  add `right=3`. `web/src/score.tsx`: `useRightThisVisit`.
- `src/flashtap/settings.py`: `tries` defaults to 2 (was 0, no limit), which `rounds.tries_allowed` already turns into
  one tap at two tiles and two at three or more. **A deployment that saved `tries` keeps its value**: run
  `flashtap set tries 2` there. **New** setting `settle_ms` (0 to 3000, default 700).
- `web/play/Board.tsx`: `PROMPT_AT_MOST` is 4 seconds (was 20); a tap on a tile within the settle after a wrong tap is
  not an answer and is counted as a press on a shut board (`Settle` context, `SETTLE_MS`); `web/play/index.ts` exports
  them, and Play and Break give the setting.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated for `settle_ms`. `web/src/mocks/fixtures.ts`: `settle_ms`
  0, as `next_after` is, so a test need not wait it out.
- Tests: `web/tests/integration/BreakScreen.test.tsx` (ends on rights, a miss is not counted, the ceiling),
  `PlayScreen.test.tsx` (the settle), `tests/unit/test_settings.py`, `tests/unit/test_server.py` (the defaults, one
  try at two tiles).
- `README.md`, `docs/overview.md`, `docs/night-job.md`.

## 2027-01-01: the weekly report (0.134.0)

**`flashtap rounds report` prints the night job's counts and how the picker's guesses held up**

Learning-research `design/flashtap-way-forward.md`, "The choice" step 6: a weekly report, printed where Flashtap runs
and never committed. Not counted, since nothing produces them yet: templates made live and pulled by play, and
first-answer rates by time to first tap.

- **New** `engine/weekly.py`: `report` counts the week from the sets, the made rounds, the picker's log and the
  answers (the night job, predicted chance against the result in bands, each day's rate against the target, the share
  of answers on stuck and on known kinds, the next sitting, new skills, rounds on watch played); `lines` words it.
- `cli.py`: **new** `rounds report [--days N] [--json]`.
- **New** `tests/unit/test_weekly.py`.
- `docs/night-job.md`, `AGENTS.md`, `README.md`, `pyproject.toml` (0.134.0).
- **Correction** to the 0.131.0 entry's title below, `docs/night-job.md` and `AGENTS.md`: a round marked for a review is not kept from play until the review comes; it can be played first, and is then counted as shown unreviewed.

## 2027-01-01: a missed round comes back, and one session a day (0.133.0)

**The picker's rules, first part: a missed round back once, a round seen before counting for less, a gentle opener by time away alone (branch `claude/project-thread-m78tkp`)**

Asked for as the picker's remaining rules in learning-research `design/flashtap-way-forward.md`, phase 2 ("A made
round is shown once. The exception...", "One session a day"). Still to come: a rushed miss in the skill estimates
and known kinds made only when a review is due.

- `src/flashtap/engine/picker.py`: policy `picker@3`. `shown` reads a learner's showings from the decisions' logs,
  `due_back` names the rounds missed today on a first showing with one try, once five other rounds are answered, and
  `pick` adds them to the candidates; the log and `Picked` say `back`. `answers` counts an answer to a round seen
  before half (`REPEAT_WEIGHT`). `first_showings` is for whoever counts answers towards making a template live.
  `choose` no longer takes `opening`: the opener is by two hours away alone.
- `src/flashtap/engine/sessions.py`: no `opening`; the reason `missed_before` on a round that came back.
- `src/flashtap/engine/policy.py`: `Why.BACK` and its sentence.
- `src/flashtap/engine/held.py`: `_opens_cold`: a round the picker made ahead that is first loaded after two hours
  away, and is not a gentle one, is put back in the set and the session started afresh, so its first round is
  gentle. Correction: 0.129.0 made the first round of every session gentle, which the plan does not ask for.
- `tests/unit/test_picker.py`: tests for each; `web/openapi.json`, `web/src/api.generated.ts`: the new reason.
- After review: a considered miss on a round seen before still leans the next round easier (`Answer.rushed`, not
  the weight, says a miss was rushed); when the round due back may not be played (its kind is stuck) the set goes
  round instead of the engine choosing; a round made ahead and put back unseen leaves its decision marked `unseen`,
  which `shown` leaves out, and the made round's `played_at` as it was (the log's `before`), so a round due back is
  still due; `shown` reads three values from each log, once per decision; the rate factor aims a half-counting
  round at the chance that brings the day to the target.
- `docs/night-job.md`, `pyproject.toml`, `uv.lock`.

## 2027-01-01: whole voice clips for the rounds made overnight (0.132.0)

**Every line of a made round is one whole clip, made and checked by the night job**

Carrying on with learning-research `design/flashtap-way-forward.md`, phase 2 steps 6 and 7: no line of a made round
is joined from a head and a closing noun, and every clip is there, of a sensible length and heard back by the speech
model. One part differs from the plan on purpose: a clip heard back as other words is counted and named, and does not
drop its round yet (`voice.HEARD_DROPS`), until real nights show how often the recogniser, not the clip, is wrong.

- `voice.py`: `build` takes `whole` (no line cut; a clip the line already has is kept whatever its ends);
  `made_lines` (every line a stored made round says, read from the round as it is stored);
  `check_whole` (make, then there, length, heard back); `MadeVoice` and `made_voice` (the night's check and its
  counts; None when strata-models does not answer); `Clip.heard` and `Store.note_heard`; `template_lines` split so
  a made round's own aids decide whether tiles are said.
- `engine/made.py`: `make` and `make_all` take `voiced`, the last check on a round; a round whose lines cannot be
  worked out is dropped, not the night.
- `jobs.py`: `rounds_make` runs the check and reports `voice` in its result. `cli.py`: `flashtap rounds make` does
  the same and prints the counts and the first lines misheard.
  Review fixes: a clip whose file has gone from the store is made again (a lost recording drops the round), and a
  clip the speech model failed on is asked about once a night, not once for every round that says its line.
  More review fixes: the wait for the recogniser is bounded (`HEAR_WAIT_S`) and it is given up on for the night
  after three failures running; a made round's lines are read from the round as stored (the first commit built a
  template's round again for them);
  they now include a run as its replay says it and a sentence's words as they are picked up, which the sweep's
  `round_lines` and `template_lines` still leave to the browser's voice.
  Last review fix: the voice check runs after a round is left out for too few tiles or as a repeat, so no clip is
  made for a round that is not kept.
  Correction to 0.127.0's test of the night job being due once a night: it asked an hour after the real clock's
  stamp, which is the next night when the suite runs in the hour before three, so it failed then.
- **New** `tests/unit/test_made_voice.py`; `tests/unit/test_made.py`: the job's result without strata-models.
- `docs/night-job.md`: what is built, and what is left of the voice; `README.md`, `AGENTS.md`.
- `pyproject.toml`, `uv.lock`: 0.132.0.

## 2027-01-01: some made rounds are marked for a review, which can withdraw them if it comes before play (0.131.0)

**Every made round of a template nobody has answered, and one in ten of the rest, waits for strata-agent's round review**

Learning-research `design/flashtap-way-forward.md`, phase 2, night job step 8, "An agent review of some". The
reviewer is strata-agent's round review, which sees the board; a first version of this change read rounds as words
with a model of Flashtap's own, and the owner had it taken out the same day ("don't duplicate it with a worse
version"). Rounds on watch are reviewed in full, as are rounds of a template nobody has answered. `docs/night-job.md` says what
is left. strata-agent's review of the first push found seven points, all taken: a withdrawing finding past the
twelfth was cut before it counted; a finding on the whole kind now withdraws every waiting round of the template, not
only those the kit held; rounds made for one target skill are not drawn, since a kit cannot rebuild them; reasons are
listed once; `--rounds` without a template is refused.

- **New** `engine/madereview.py`: `choose` draws the rounds when a set is made; `due` lists the rounds waiting by
  template and version, with nothing of a learner; `record` keeps a review's findings on each round it covered and
  withdraws a round with a blocker, a major or a doubted key; `held` names the templates kept out of the next night.
- `engine/made.py`: `make` leaves out what `held` names and calls `choose` on the new set.
- `reviewkit.py`: `make_template(exact=)` puts the named rounds (step and seed) in a kit in place of a sample.
- `cli.py`: `kinds kit --rounds`; **new** `rounds due [--json]` and `rounds reviewed FILE`; `rounds made` says how a
  set's reviews stand.
- `server/app.py`: **new** `GET /api/v1/made/reviews/due` and `POST /api/v1/made/reviews`; `web/openapi.json` and
  `web/src/api.generated.ts` follow.
- `learners/models.py` and **new** migration `7e0655679608`: `made_rounds.review`, `review_notes`, `reviewed_at`.
- `docs/night-job.md`, `docs/round-review.md`, `docs/data-protection.md`, `README.md`, `AGENTS.md`.
- **New** `tests/unit/test_madereview.py`.

## 2026-12-31: ready drafts on watch, the hold list and negative rounds (0.130.0)

**The night job makes ready drafts on watch and limits negative rounds; the picker keeps both from opening a sitting (branch `claude/project-thread-xphr86`)**

Asked: the part of learning-research `design/flashtap-way-forward.md` on ready drafts going live on watch with a
hold list, plus the negative and on-watch marks and the picker rules that read them (phase 1 step 6, phase 2 night
job steps 2 and 9 and "The choice", phase 3 step 1). Made live or pulled by play, and retiring the trial machinery,
are not in this change; `docs/night-job.md` lists them.

- **New** `engine/marks.py`: `negative` (a template's `extensions.negative`, or a built-in kind in
  `NATIVE_NEGATIVE`), `ready` (never live, latest review clean), `parse_hold` and `held` (the hold list, with the
  groups `stories` and `lessons`).
- `engine/made.py`: `watching` finds the ready drafts not on the hold list, and `make` weighs them as live kinds and
  marks their rounds on watch (a fifth of a set, three of a template until it has six answers, `answered`); nothing
  held is made; negative rounds are a tenth of a set, need three tiles and wait for the learner to be steady on a
  positive round of the skill (`steady_from`); a carried round takes tonight's marks; a set's counts give `watch`
  and `negative`. `make` and `make_all` take `hold`.
- `engine/picker.py`: `picker@2`. A negative round is not within five rounds of another nor straight after a miss,
  and neither a negative round nor one on watch is the first question, unless nothing else is left; `Answer.negative`
  and the marks in the log. Correction to 0.129.0's doc, which listed these two rules as not built.
- `engine/sessions.py`: a round on watch may be played though its template is a draft, while it is the version made
  and not held; reason `on_watch` (`engine/policy.py`).
- `learners/models.py` and **new** migration `b7c41d2e9a10`: `made_rounds.watch`, `made_rounds.negative`.
- `templates/wanted.py`: the mark is kept from the generator with `extensions.assets`, and a malformed one is the
  verify error `NEGATIVE_MARK_INVALID`.
- `settings.py`: `made_hold` (default `stories,lessons`); `jobs.py` and `cli.py` pass it, and `flashtap rounds made`
  prints how many rounds are on watch and negative. `web/openapi.json`, `web/src/api.generated.ts`,
  `web/src/mocks/fixtures.ts` and `tests/unit/test_server.py` follow.
- `docs/night-job.md`, `AGENTS.md`, `pyproject.toml` (0.130.0).
- **New** `tests/unit/test_marks.py`; `tests/unit/test_made.py`, `tests/unit/test_picker.py`.

## 2026-12-31: play from the rounds made overnight (0.129.0)

**Flashtap's own picker chooses each round from the learner's made set, and logs what it weighed**

The next part of learning-research `design/flashtap-way-forward.md`, phase 2, "The picker". A learner with a good set
is now shown rounds from it; one without is served by the engine as before. `docs/night-job.md` lists what of the
picker is built and what is not (coming back after a miss, repeats counting for less, negative and on-watch rounds,
the stuck rule in the night job, one session a day, the weekly report).

- **New** `engine/picker.py`: the predicted chance of a right first answer (`predicted`, `guess`), the five factors
  and their weighted score (`score`), the draw among the best three (`choose`), the gentle opener, the stuck rule,
  going round a set that has been played through, and the log each choice keeps (`pick`). A rushed miss
  (`learners/taps.py`) counts 0.3 of a considered answer.
- `engine/sessions.py`: `next_decision` asks the picker where the engine would play a round (`_from_set`); a made
  round is played only if it builds now as it was stored (`_as_made`), else it is withdrawn; a picker that fails is
  logged and the engine's round is played. The round is marked played with its decision.
- `engine/policy.py`: reasons `made_ahead`, `gentle_opener`, `seen_again`, with their sentences.
- `engine/shared.py`: the picker's decisions and their answers are not copied to the shared recommender's log
  (`engines`); `form_at` gives the picker the kept correction.
- `learners/models.py` and **new** migration `6f9d59d01f52`: `decisions.picker`.
- `settings.py`: `picker` (on, off) and `picker_weights`; `web/openapi.json`, `web/src/api.generated.ts`,
  `web/src/mocks/fixtures.ts` and `tests/unit/test_server.py` follow.
- `docs/night-job.md`, `docs/data-protection.md`, `docs/implementation-plan.md`, `AGENTS.md`.
- **New** `tests/unit/test_picker.py`.

- Review (CodeRabbit, PR 419): a made round is refused when the engine has its kind set aside as closed
  (`policy.CLOSED`), not only when the kind is missing from its candidates, so a kind taken back since the night is
  not played; `replay.replay` passes over a decision that is not the engine's, so `flashtap learners rebuild` does
  not fail on a picked round; `correction.answers` reads the engine's own decisions only; the picker runs in a
  savepoint, so a failure no longer rolls back the caller's lock; `picker.stuck` counts its fortnight back from the
  answer that made twelve and rests the kind a week from it, at step 0 whatever is left in the set; a set going
  round again takes the first round that may be played, in order, and is never called a gentle opener. Tests for
  each in `tests/unit/test_picker.py`, the taken-back one now by taking the real template back to draft.
- Review (strata-agent, PR 419): a kind's record across all play is read once for a decision, not once for each
  made round tried, over a new index on `attempts (mode, level)` (`learners/models.py`, **new** migration
  `20261231_282e1517eadd`); the default weights are one list, `settings.PICKER_WEIGHTS`; the `seen_again` sentence
  no longer says every round was played, since some may have been withdrawn (`engine/policy.py`); `picker.py`'s
  opening says the chosen round is still built again to check and to serve it; the record's test has two learners.
- `flashtap learners rebuild` (`cli.py`) says how many picked rounds it did not remake, with a test on an export.

## 2026-12-31: how a round was tapped, and the rushed mark (0.128.0)

**Tap summary with each answer on a board of tiles, and a rushed mark for an answer and a sitting**

Carrying on with learning-research `design/flashtap-way-forward.md`: its "Tap and pointer tracking" says the rushed
mark is built before the picker, and that recording starts before phase 1's changes so before and after can be
compared. This records and marks; nothing yet weighs a rushed miss differently (that is the picker's).

- **New** `learners/taps.py`: `TapSummary` (presses on the shut board, when it opened, each tap's time and tile, the
  pointer kind), `rushed` (three or more presses on the shut board, or a miss under 1.5 s after it opened) and
  `sitting_rushed` (at least three rushed answers that are at least a third of those with a summary; these two
  thresholds are this change's own first guess, not the plan's).
- `learners/models.py`, **new** migration `20261231_4a4bffb5828d`: `attempts.taps`, nullable.
- `learners/store.py`: `AttemptIn.taps`, stored with the attempt and no part of what makes two sendings the same
  event; `learners/evidence.py`: `Event.taps`, so it is in a learner's export.
- `engine/appraisal.py`: `Day.rushed`, the day's rushed sittings; `web/src/screens/AppraisalViews.tsx` shows it as
  a column of Days played.
- `web/play/Board.tsx`: the choice board keeps the summary (`useAttempt`'s `tracked`); `web/play/round.ts`: `Taps`.
  `web/player/source.ts` leaves it out of what goes to the player.
  Review fix: its times are held at 0 and above as well as under the ceiling, so a device clock stepped back
  mid-round cannot have the server refuse the answer.
  Review fixes: the pointer kind is read as a press goes down to a tile (a tile keeps its press from bubbling),
  and not after the report has gone; a quick look opens once its pictures have shown, and a tap before that is a
  press on a shut board; a tile id may be as long as 256 and the board cuts a longer one by whole characters; a sitting is judged
  whole and counted on the day it began (`taps.rushed_days`), so one that runs past midnight is not cut in two.
- Not built, from the plan's list: speech position at the first tap, speaker and tile-listen taps, taps in the
  settle after a miss, the mouse's travel and hover, summaries on arrangements and template boards, the weekly
  report's figures.
- `docs/data-protection.md`: what is kept and why. `web/openapi.json`, `web/src/api.generated.ts`,
  `web/src/mocks/pathway.ts` regenerated or updated.
- **New** `tests/unit/test_taps.py`; `tests/unit/test_teacher.py`, `web/tests/integration/PlayScreen.test.tsx` and
  `PlayerScreen.test.tsx` extended.

## 2026-12-31: a gap is a pause, spellings are not read out, and a kit lists a repeated line

**Three faults from agent reports about heard authored_choice rounds (2087, 2222, 2223).**

- `templates/authored_choice.py`: a printed gap (`___`) is said as a pause ("..."), not "blank", in the question,
  `say`, `hear`, hints and the right and wrong lines. Tiles that are near spellings of the answer (`cities` | `citys`)
  are marked so they are not read aloud or said on hover; picture tiles still are. No version raised: the draws, tiles
  and marking are unchanged, and stored templates get the fix as they are.
- **New** `templates/quiet.py`: which tiles are near spellings (at most two letters apart, and at most half the word).
- `templates/runtime.py`, `templates/native_body.py`: a marked round is served with `read_aloud` and `say_on_hover` off.
- `voice.py`: the sweep voices a round's `hear` line, which had no clip unless it matched the question, and leaves
  out the tile words of a marked template round.
- `reviewkit.py`: a kit lists the question's lines each time they are said. It listed a repeated line once, so a
  rhyme's refrain looked left out of the audio (the player already played it twice). It also cuts `hear` into its
  lines as the player does.
- `tests/unit/test_authored_choice.py`, `test_voice_templates.py`, `test_reviewkit.py`: cover these.
- `web/tests/unit/voice.test.ts`, `web/tests/fixtures/voice-segments.json`: a pause at a gap and a repeated line.

## 2026-12-31: tomorrow's rounds are made overnight (0.127.0)

**The night job: each learner's next day of rounds, made ahead and checked**

The owner asked to start building learning-research `design/flashtap-way-forward.md`. This is the first part of its
phase 2: the set of made rounds and the job that makes it. Nothing plays from a set yet; `docs/night-job.md` lists
what is built and what is not.

- **New** `engine/made.py`: how many rounds (twice the busiest day of the last 30, never under the floor), which
  (the present engine's open candidates), the shares by area, a step below and above, the checks on every round,
  carry over of unplayed rounds, and a failed night that leaves the last good set.
- `learners/models.py`, **new** `migrations/20261231_982e91a4b4fa_sets_of_rounds_made_ahead.py`: the tables
  `made_sets` and `made_rounds`, deleted with their learner.
- `jobs.py`, `server/app.py`: the job `rounds_make`, asked about every quarter of an hour and due from 03:00 once a
  night.
- `cli.py`: `flashtap rounds make [--learner NAME]` and `flashtap rounds made`.
- `settings.py`: `made_floor`, `made_factor` and `made_shares`; `web/openapi.json`, `web/src/api.generated.ts`
  regenerated for them.
- `engine/sessions.py`: `build_round` and `engine_of`, the names the night job builds rounds by.
- **New** `docs/night-job.md`; `docs/data-protection.md`, `docs/implementation-plan.md`, `README.md`, `AGENTS.md`
  updated.
- **New** `tests/unit/test_made.py`; `tests/integration/test_cli_end_to_end.py`: the two commands as a subprocess;
  `tests/unit/test_jobs.py`, `test_server.py`: the job queued at start and the three settings; `web/src/mocks/fixtures.ts`.
- Review fixes: `learners/store.py` `delete_learner` now deletes a learner's made rounds and sets itself (it had relied on the cascade, which that function says it does not trust); `made.make_all` keeps one learner's error from stopping the others and records it as their failed night; the shares setting reads the area names from `engine/made.py` (`AREA_NAMES`) instead of a second list.
- Review fixes (CodeRabbit): a tile is told apart by what it shows, not its unprinted word (`made.problems`, `_face`: a clock, fraction or drawing in place of the picture, as the board draws it); answers dated ahead of now no longer size a set (`wanted`); a round whose pictures strata-etch would not vouch for is dropped (`pictures/ready.py` `answer`, which `complete` now reads; play is unchanged); carried rounds move only while still in the set they were read from, so a build by hand beside the night job cannot take them; `jobs.make_due` goes by the latest 03:00, not a 20-hour gap, and a job for named learners no longer marks the night as done; `docs/night-job.md` and `docs/data-protection.md` name each stored round's step beside the learner's and its chance (corrects "nothing else about them"); the integration test reads `CliResult.out`.
- Review fixes (strata-agent, second pass): the night's 03:00 is found from the local date, so the night the clocks change does not run twice (`jobs.make_due`, which now names a night by the date its 03:00 fell on by the clock's face, so a skipped 03:00 is right too, and takes a zone so its test needs no `tzset`); a round that draws nothing of Etch's is passed during Etch's quiet spell (`ready.answer`); the carry guard compares with the set read at the start of the build, not the row's own value (the test now moves the rows to another set, which showed the guard did not hold).
- `web/play/WatchFirst.tsx`: the example board's do-nothing `onMove` is a named function with its coverage note on its own line. Main's web coverage gate had failed since the web dependency bump (PR 370), under which the note inside the JSX no longer applied; no behaviour changes.

## 2026-12-31: a multiplication fact in Add the groups, and plain words for a departing plane

**Two faults from agent reports.**

- `templates/domains/structured.py`: a right answer in Add the groups also says the multiplication fact ("Three times
  five is fifteen"), as Groups of does.
- `rounds.py`: `groups_sum` version 2.
- `tools/run_title_checks.py`: a title set from a report (`title_by` "report: …") is kept on a rerun, as the owner's are.
- `pictures/catalogue.json`, `pictures/plural_checks.json`: the 🛫 picture is titled "aeroplane taking off", not
  "airplane departure", so a screen reader says plain words. Its id and name are unchanged, so a rebuild keeps it.
- `tests/unit/test_charts.py`, `test_pictures.py`: cover both.

## 2026-12-31: rounds are credited with the skill they show

The owner, on round reviews that found skills credited for more than their rounds test: credit what rounds show.

- `rounds.py`: Count the tally, Tally for a number and Make a tally credit `maths.statistics.tally_charts`, not the
  scaled pictogram (which now has no held-out second form); Rekenrek credits `maths.counting.objects`, not bonds to
  10; `groups_of` version 2. Attempts already logged keep the skills they were logged with.
- `templates/domains/structured.py`: a right answer in Groups of also says the multiplication fact ("Three times five
  is fifteen").
- `packs/maths-structure.toml` (version 3): the tally skill; the pictogram skill's title and description drop tallies.
- `rounds.py`: new versions for Rekenrek and the three tally kinds, so a round served before the change is not rebuilt
  under the new credit (the policy version is unchanged: no decision rule changed, and a replay over a changed template
  reports the decision, as `docs/progress.md` says).
- `docs/builds.md`, `docs/content.md`: the tally kinds credit `maths.statistics.tally_charts`.
- `tests/fixtures/player-journey.json`, `tests/integration/test_cli_end_to_end.py` and the unit tests for the CLI,
  content, engine, rounds and server: updated to the new credit and counts.
- **New** `packs/grammar.toml`: `english.grammar.terminology_ks1`, which templates could credit but no pack listed.
- `engine/pathway.py`: the band L1.3 is named for its groups and charts as well as the clock.
- `docs/implementation-plan.md`: the halves of skills with no round yet.
- `tests/unit/test_builds.py` and **new** `tests/unit/test_skill_credit.py`.

## 2026-12-31: fixes from agent reports

**Wording, tiles and step settings from the authoring agents' reports**

The owner asked to keep fixing the open reports.

- `templates/track_b/literacy.py`: grapheme sound tiles are numbers with heard sounds. Option ids and seeded draws are
  unchanged, so rounds served before are still marked (correction: the ids were first changed).
- `templates/families/charts_dates_timekeeping.py`: Tomorrow has no day numbers across Sunday and Monday; a wrong day or
  month is placed by its neighbours without naming the answer; tally rounds say "Count the fives, then the rest".
- `templates/families/builds_mirrors_rhythm.py`: the rhythm is in both the printed and spoken lines.
- `templates/authored_build.py`: two-tile words are shuffled evenly.
- `templates/domains/start_sounds.py`: Same oo and Same th are described as hearing.
- `templates/families/fractions_measures_space.py`: `fraction_give`'s `count` sets the pieces drawn when it is a
  multiple of `parts`, in a new version 2 of the generator (version 1 is unchanged, so rounds it served are still
  marked); the pay round asks for "coin or coins".
- `templates/families/wave3_choose_literacy.py`, `maps_cycles.py`: `spelling_build`'s `top` and `cycle_wheel`'s ids are
  documented; `cycle_wheel` takes the curriculum skill ids.
- `templates/families/overlays.py`: "Then and now" and order or route feedback use articles and lower case; a story's own
  plural settles the number, a name keeps its capital and a state with a full stop in it stays whole.
- `english.py`: "the sun", "the moon", "the sky".
- `templates/domains/structured.py`: "One bead is slid along."
- `templates/domains/th_sounds.py`, `phonics.py`, `phase4.py`: wrong taps name both th sounds, the onset and rime, or
  the sound count.
- `templates/domains/timekeeping.py`, `nudges.py`, `charts.py`, `dates.py`, `equations.py`: more useful wrong-tap lines
  for Roman numbers and clocks, tallies, dates and Ten apart.
- `templates/families/clocks.py`, `robot_audio_mirror_rhythm.py`, `authored_choice.py`, `authored_sort.py`,
  `templates/runtime.py`: default feedback where there was none, the start board is drawn (with the moves, where the
  learner says where the robot stops), and lines no longer name things not shown (`authored_sort` drops such a `why`
  or `hint`, irregular plurals included, and draws the same pieces as before).
- `docs/template-controls.md`: `fraction_give@2`'s `count`; `spelling_build`'s `top` is ignored with `words`.
- `rounds.py`: new versions for the rounds that changed, including every round that now says "the moon" or "the sun"; `tests/fixtures/player-journey.json` regenerated.
- **New** `tests/unit/test_tile_giveaways.py`, `test_wording_reports.py`, `test_wrong_tap_reports.py`; other tests
  updated.

## 2026-12-31: word sources, skills and phonics read live

**Take each word's sources, skills and phonics from strata-taxonomy too.**

The owner: strata-taxonomy is the master for the word lists, and Flashtap should use it directly.

- `src/flashtap/wordsource.py`: a kept row carries the service's sources, skills and phonics (not the phonics where
  the word is shown in its British form).
- `src/flashtap/snapshots/__init__.py`: they win over the pinned provenance, which still serves a word with none.
- `src/flashtap/templates/families/spelling_patterns.py`: a live word's skill is used; a word given no skill there are
  rounds for is left out, and a group never loses a spelling altogether.
- `src/flashtap/lexicon.py` too: a word's first sound is its first segment's or none, never a later one's.
- `src/flashtap/lexicon.py`: a word with a sound the inventory lacks has no sounds, rather than some of them.
- `src/flashtap/content/summary.py`: the content summary counts a word decodable the same way.
- `docs/words.md`, `tests/unit/test_wordsource.py` follow.

## 2026-12-31: the circuit round no longer spells out its switch

- The round review found that the board's "Switch: on/off" button answered the question for a switch that is off. The
  button is hidden, and the drawn switch shows its state. The picture's accessible name still says on or off, which is
  how someone who cannot see the drawing is told what it shows.
- Files: `web/play/Board.tsx`, visual baselines.

## 2026-12-30: naming a thing with a key

- Asked (the owner, 2026-12-30): carry on with learning-research's `design/unbuilt.md`; next, `BranchingKey`.
- New generator `flashtap.sorting_key@1`: a yes/no key to read, a thing described by what it has, one tap on its name.
  New drawing kind `key`. No learner gets it until a template using it is saved and trialled.
- Files: `templates/sorting_key.py`, `templates/registry.py`, `mechanics.py`, `web/play/Board.tsx`, the API schema and
  types, stories, tests.

## 2026-12-30: spelling words read live

**Read the spelling words live from strata-taxonomy.**

The owner: Flashtap should use strata-taxonomy directly. The spelling list was the one word list still read only from
the pinned copy.

- `src/flashtap/wordsource.py`: the refresh keeps `spelling-words` beside the picture words.
- `src/flashtap/templates/families/spelling_patterns.py`: live rows are laid over the pinned ones by id; a live
  row no round can be made of (unknown sound or spelling) leaves the pinned one in place.
- `src/flashtap/voice.py`: a changed spelling list changes the voice fingerprint.
- `src/flashtap/wordsource.py` also: a rejected picture list no longer hides that the spelling or sound words changed.
- `docs/words.md`: how the spelling words are read live, and what is not read.
- `tests/unit/test_soundwords.py`: a sound change beside a rejected picture list is still reported.
- `tests/unit/test_wordsource.py`: the live list and its fingerprint, rows that are refused, the list's own spellings, and
  a spelling change beside a rejected picture list; also an unknown id left unread and an unchanged refresh.

## 2026-12-30: will the lamp light

- Asked (the owner, 2026-12-30): carry on with learning-research's `design/unbuilt.md`; next, `CircuitBench`.
- New generator `flashtap.circuit@1`: a cell, a switch and a lamp, one tap on whether the lamp lights. New drawing
  kind `circuit`. No learner gets it until a template using it is saved and trialled.
- Files: `templates/circuit.py`, `templates/registry.py`, `mechanics.py`, `web/play/Board.tsx`, the API schema and
  types, stories, tests.

## 2026-12-30: reported wrong lines, labels and given-away answers

**Fix a batch of the problems the authoring and review agents reported.**

- `templates/domains/place.py`, `families/maths_early_place.py`, `kinds/__init__.py`, `rounds.py`: letter box and first
  sounds say what to check after a wrong arrangement.
- `templates/domains/everyday.py`: a middle gap "fills the gap", not "carries the pattern on".
- `templates/domains/equations.py`: a wrong line for each kind of sum in place of "No, look again.".
- `templates/families/fractions_measures_space.py`: Worth more says "more" or "the most" as asked; the glasses of the
  most-water step have different screen-reader names.
- `templates/domains/early.py`, `mechanics.py`, `web/openapi.json`, `web/src/api.generated.ts`: Which bond leaves the
  whole empty, so it cannot be matched to the counters.
- `templates/domains/starter.py`: two shape pairs never use a one-colour shape (three pairs still need the diamond).
- `templates/domains/timekeeping.py`: "sleep" is not a wrong answer for the morning.
- `templates/track_b/literacy.py`: sentence reading takes its wrong pictures from the same category first; cluster
  reading no longer says "cluster".
- `rounds.py`: Shape twins, What might you be doing and Which bond have a new version, as their rounds changed.
- `tests/unit/test_report_labels_and_answers.py` (**new**): a check for each of these.
- `tests/unit/test_early.py`: Which bond has no printed whole.

## 2026-12-30: which half has the longer day

- Asked (the owner, 2026-12-30): carry on with learning-research's `design/unbuilt.md`; next, `DaylightModel`.
- New generator `flashtap.daylight@1`: the tilted Earth on its way round a lamp, one tap on which half has the longer
  day. New drawing kind `daylight`. No learner gets it until a template using it is saved and trialled.
- Files: `templates/daylight.py`, `templates/registry.py`, `mechanics.py`, `web/play/Board.tsx`, the API schema and
  types, stories, tests.

## 2026-12-30

**"Which one next?" plays the tapped round at once.** A tap on the choice of two was very slow to respond: the screen waited for the server to record the pick, though both rounds had arrived with the choice, and repeated taps queued more requests behind the first.

- `web/src/screens/PlayScreen.tsx`: the picked round is on screen at the tap; the pick is sent behind it, a refused one puts the server's own decision back, and no later decision is asked for while the pick is unsent.
- `web/src/api.ts`: `keepPick` queues the pick with the answers, and `keepAttempt` takes the pick it must follow, so the server has the pick first, also when it was away.
- `web/tests/integration/PlayScreen.test.tsx`: the pick plays with the server away and reaches it before the answer.

## 2026-12-30: Spelling templates declare what they say

The owner: Flashtap should know which voice clips it needs from the templates, not by generating rounds without end.
First family: Spell the word and Spelled right.

- `src/flashtap/templates/families/wave3_choose_literacy.py`: both generators have `every`, one round for each word
  that can fill them (Spelled right with all its wrong spellings at once).
- `src/flashtap/templates/domains/spelling.py`: `words_to_spell`, `words_to_recognise`, `every_spelled_right`; the
  rounds a seed makes are unchanged.
- `src/flashtap/templates/native_body.py`: `every_native_round` puts those through the same wording and nudges a
  learner's round gets. `not_words` and `not_mistakes` are applied to them too. A kind that
  declares nothing, or is reworded after its generator (`wrong_for`, or `use_wording` on a generator that does not word
  itself), is still swept.
- `src/flashtap/voice.py`: the line sweep takes a declared kind's lines straight from it.
- `tests/unit/test_voice.py`: every line a drawn round says is in the declaration.
- `AGENTS.md`: how to declare.

## 2026-12-30

**A tile's picture fills its tile.** The owner saw a round with one picture much smaller than the other, and asked
for pictures to fit their container (0.126.5).

- `web/src/styles/theme.css`, `web/play/Board.tsx`: a picture on a tile takes the room the tile has left. Before, each
  file drew at about its own size: 512px for a library drawing, 128px for an emoji.
- `web/play/WatchFirst.tsx`: the same for the example board's pictures.
- `web/play/Board.tsx`, `web/src/styles/theme.css`: in a round of pictures the tiles and the picture to match are about
  one size, as large as the screen's width and height allow. Baselines rewritten.
- `web/play/FitScreen.tsx` (**new**), `PlayScreen.tsx`, `BreakScreen.tsx`, `web/tests/unit/fit-screen.test.ts`
  (**new**): the game screen never scrolls; where it is taller than the window it is all drawn smaller.
- `web/tests/integration/library-pictures.test.tsx`: a library and a bundled tile picture are marked the same way.

**A template's own words, and pictures that must exist.** Asked to fix the reports that reading and spelling rounds
draw a fixed word pool (no -tion or -ture words) and that some pictures do not show their word.

- `src/flashtap/templates/own_words.py` (**new**), `families/wave3_phonics.py`, `families/wave3_choose_literacy.py`,
  `domains/phonics.py`, `domains/spelling.py`, `lexicon.py`: `words` on `phonics_words` (read, word for the picture,
  tricky) and `spelling_build`; `wrong_graphemes` on `phonics_group`. Without them a seed's round is unchanged.
- `templates/own_wording.py`: `pictures` refuses a `noto:` or `lucide:` id that is not in the catalogue. Correction:
  the example below and in the docs named `noto:hen`, which does not exist; it is `noto:chicken`.
- `docs/template-controls.md`: the new params.
- `tests/unit/test_own_words.py` (**new**), `test_params_used.py`, `test_authoring_params.py`.
- Picture words drawn oddly (chicken as a rooster, box as a package, fork with a knife, mother as a woman) are set in
  the taxonomies `picture-words` list, which is copied here and not edited.

**Step settings that did nothing, and "some weather".** Asked to fix the reports that a step's params and tiles were
ignored and that lines misused articles.

- `templates/domains/early.py`, `quantity.py`, `equations.py`, `counting.py`, `families/maths_early_place.py`: `top` is
  now the largest number on `which_bond`, `frame_for_number`, `make_balance` and `next_number`; an arrangement round
  takes a step's `choices`. Rounds with neither set are unchanged.
- `families/wave3_choose_literacy.py`: `peeks` works without `exposure_ms`.
- `templates/unused_params.py` (**new**), `templates/api.py`: a check warns `PARAM_CHANGES_NOTHING` (advice) for a step
  param that leaves every round as it was.
- `english.py` (**new**), `lexicon.py`, `cli.py`, `content/registry.py`, `domains/world_facts.py`: one place for
  articles and plurals. Mass nouns are named bare ("No, that's weather."), plural-only ones keep "some", "teddies" not
  "teddys", "An elephant is bigger than a cat" in the world-fact rounds.
- `docs/template-controls.md`: which params and step aids do nothing.
- `tests/unit/test_params_used.py`, `test_english.py` (**new**): every declared param of every Flashtap generator
  changes its rounds or is listed with why not.

**Templates can fix more of a generator's rounds themselves.** The owner asked for agents to be able to fix rounds in
the template where possible; authoring reports listed what they could not.

- `src/flashtap/templates/own_wording.py`: new params `wrong_for` (a wrong-tap line per kind of mistake), `not_words`,
  `not_mistakes` and `pictures`; they and `use_wording` are now described in the capabilities.
- `src/flashtap/templates/worded.py`: an `{explain}` placeholder, the generator's own line for that tile.
- `docs/template-controls.md` (**new**), `AGENTS.md`: what a template can change and where.
- `tests/unit/test_authoring_params.py`: the new params.

**Wrong-tap lines, answers and distractors the authoring agents reported.** Asked to fix the reports about weak wrong-answer lines, answers given away and poor distractors.

- `templates/domains/phonics.py`: Beats and Sound position say what the tapped word has; Two bits says to listen to the start; robot letter rounds never offer a consonant sound for vowel letters.
- `templates/domains/structured.py`, `sizes.py`: Number bond no longer says "count them again" over numerals; Long or short no longer gives the answer in the wrong line.
- `templates/domains/everyday.py`: Missing in pattern says "what was missing".
- `templates/domains/timekeeping.py`: the start-time tile in Earlier and Later says it is the time now.
- `templates/families/maps_cycles.py`, `fractions_measures_space.py`, `robot_audio_mirror_rhythm.py`: a country offered as a continent is called a country; "worth the most" when "most" is asked; "a loud drum" no longer names the answer.
- `templates/nudges.py`: hints for the minutes rounds, and a fuller one for the Roman clock.
- `templates/domains/charts.py`: no row named birds, bugs or flowers, which take in other rows.
- `templates/track_b/literacy.py`: `dropped_cluster_letter` only when a cluster letter really is dropped.
- **new** `tests/unit/test_report_wrong_lines.py`.

## 2026-12-30: a voice build takes at most 4 processes

- Asked (the owner, 2026-12-30): rounds were very slow to load; cap the voice build. A build set off by a deploy was
  sweeping the rounds on one process per core beside the server.
- `sweep_kinds` takes at most `SWEEP_WORKERS` (4) processes.
- Files: `src/flashtap/voice.py`, `tests/unit/test_voice.py`.

## 2026-12-30: the faces get their own screen, so a break ends by itself

Asked: a break inside Tubes waited for Next to be tapped before going back.

- The break that waited had asked how the last round was. The faces were under the board, out of sight, and held the count until one was tapped. They now have a screen of their own, after the round: "How was the last round?", three faces and Next, which counts 5 seconds longer than a round's and goes by itself. A face goes on at once. On Play too.
- A round whose answer the server checks had a plain Next with no countdown at all. It now counts down like every other round.

Files: `web/play/Board.tsx` (`HowWasIt` screen, `useFaces`, `useNextButton`, `FACE_WAIT`), `web/play/index.ts`, `src/flashtap/voice.py`, the face tests, `web/play/TemplateBoard.tsx`, `web/tests/integration/TemplateBoard.test.tsx`, `web/tests/integration/PlayScreen.test.tsx`, `src/flashtap/settings.py`, `docs/implementation-plan.md`, `docs/progress.md`.

## 2026-12-30: who eats what

- Asked (the owner, 2026-12-30): carry on with learning-research's `design/unbuilt.md`; next, the food web.
- New generator `flashtap.food_web@1`: a web drawn from the template's arrows, one tap on what eats something or what
  something eats. New drawing kind `food_web`. No learner gets it until a template using it is saved and then trialled or published.
- Files: `templates/food_web.py`, `templates/registry.py`, `mechanics.py`, `web/play/Board.tsx`, the API schema and
  types, a story, tests.

## 2026-12-30: Capitals has a spare letter

- Asked (the owner, 2026-12-30): apply the recommendations on the agents' learnings; one said the last pair answers itself.
- `templates/domains/place.py`, `rounds.py`: one small letter more than there are capitals, new prompt, version 3.
- `tests/unit/test_rounds.py`.

## 2026-12-30: solid, liquid or gas from the particles

- Asked (the owner, 2026-12-30): carry on with learning-research's `design/unbuilt.md`; next, the particle picture.
- New generator `flashtap.particle_state@1`: particles moving in a box, one tap on solid, liquid or gas. New drawing
  kind `particles`. No learner gets it until a template using it is saved and trialled.
- Files: `templates/particle_state.py`, `templates/registry.py`, `mechanics.py`, `web/play/Board.tsx`, the API schema
  and types, a story, tests.

## 2026-12-30: the sentence builder gets a round

- Asked (the owner, 2026-12-30): carry on with learning-research's `design/unbuilt.md`; next, `SentenceBuilder`.
- New generator `flashtap.sentence_build@1`: hear a sentence, then put its word tiles, a capital letter tile and a full
  stop tile into numbered slots. New round field `builder`.
- No learner gets these rounds until a round template using the generator is saved to the database and trialled.
- Files: `templates/sentence_build.py`, `templates/registry.py`, `mechanics.py`, `web/play/Board.tsx`,
  `web/play/TemplateBoard.tsx`, the API schema and types, a story, tests.

## 2026-12-30: the learner's next round is kept, and shows at once

- Asked (the owner, 2026-12-30): always store a learner's next round in the database so it loads instantly; replace
  it only when it has been answered, so refreshing shows it again; after five refreshes replace it anyway, as it is
  probably broken.
- For "Chosen for them". The latest round the engine makes for a learner is stored as sent; starting a session hands it
  back (`resume`) from the database, without asking the engine. An answer (right, or out of tries) uses it up, and the
  round after, which the browser already asks for as the answer lands, takes its place. When a session ends, the next
  session's first round is made then. After 5 reloads unanswered, the next load starts a new session without that kind.
- A held round from a session whose time is up is played, then a new session starts. A round made ahead starts its
  session's time when it is first opened.
- A held round is dropped if its template is withdrawn or it can no longer be built. An answer still on its way does
  not let the next decision replace it; answers waiting on the device are sent before a session starts.
- Files: **new** `engine/held.py`, **new** migration `migrations/20261230_fea5fa8870b0_*`, `learners/models.py`
  (`held_rounds`), `learners/store.py`, `engine/sessions.py`, `server/app.py`, `web/src/screens/PlayScreen.tsx`,
  `web/src/api.ts`, `web/openapi.json`, `web/src/api.generated.ts`, `AGENTS.md`, `games.py`, `engine/replay.py`,
  **new** `tests/unit/test_held.py`, `tests/integration/test_server_api.py`,
  `web/tests/integration/PlayScreen.test.tsx`.

## 2026-12-30: a second simple baseline for predicting answers

- Asked (the owner, 2026-12-30): build what learning-research's `design/unbuilt.md` lists; its E7.
- `flashtap engine simulate` and a session's model scores now include `average`, a moving average of a skill's answers
  with its weight fitted like the others. A unit test pins the BKT prediction formula.
- Files: `engine/evaluate.py`, `engine/simulate.py`, `tests/unit/test_engine.py`.

## 2026-12-30: no demonstration unless a round needs one

- Asked (the owner, 2026-12-30): the "watch first" examples with My turn seemed needless; show one only where the
  instructions are not enough, which should be very rare.
- No kind now shows one. `NEEDS_DEMO` in `web/play/WatchFirst.tsx` names the kinds that do, and is empty; the
  examples and the component stay for the rare case, named by kind (not by mechanic, which several kinds share). Replaces that day's "watch first" behaviour below.
- Files: `web/play/WatchFirst.tsx`, `web/play/Board.tsx`, `web/play/index.ts`,
  `web/tests/integration/watch-first.test.tsx`, `web/tests/utils/setup.ts`, `web/.storybook/preview.tsx`.

## 2026-12-30: the array grid gets a round

- Asked (the owner, 2026-12-30): build what learning-research's `design/unbuilt.md` lists, which includes the
  components strata-react has and no Flashtap round uses. First, `ArrayGrid`.
- New generator `flashtap.array_count@1`: an array of dots up to 10 by 10, one tap on a numeral. The wrong numerals
  are the sides added, a row missed or counted twice, and a near number. New drawing kind `array`.
- No learner gets these rounds until a round template using the generator is saved to the database and published
  or put on trial (a saved draft can be previewed).
- Files: `templates/array_count.py`, `templates/registry.py`, `mechanics.py`, `web/play/Board.tsx`, the API schema and
  types, tests.

## 2026-12-30: watch first

- Asked (the owner, 2026-12-30): build what learning-research's `design/unbuilt.md` lists; its S1.
- Before a learner's first round of a placing kind (give, order, match, sort) on a device, a small example moves by
  itself and says what to do; My turn goes to the round. It is made in the browser, never from the round. Sessions and
  the player only: choosing a kind by hand shows none. Tap-a-tile kinds have none.
- Files: `web/play/WatchFirst.tsx` (**new**), `web/play/Board.tsx`, `web/play/index.ts`, `web/src/screens/PlayScreen.tsx`,
  `web/player/PlayerScreen.tsx`, `src/flashtap/voice.py` (the four lines), `web/.storybook/preview.tsx`,
  `web/stories/play.stories.tsx` and its baselines, `web/tests/integration/watch-first.test.tsx` (**new**),
  `web/tests/utils/setup.ts`.

## 2026-12-30: fixes for what authoring and review agents reported

- Asked (the owner, 2026-12-30): group what the agents reported and fix what is worth fixing.
- Numbers (`templates/domains/{calculation,choose,counting,early,equations,fractions,quantity,structured}.py`,
  `families/maths_early_place.py`): tiles stay within a step's `top`, Add has no zero addend, headings and prompts no
  longer give the answer, a two-tile round no longer offers only the whole.
- Spoken lines (`authored_choice.py`): the answer is quoted ("x" is right), a `said` spoken form per tile; `api.py` warns when the
  answer is in the question. Retry nudges of their own for six kinds (`nudges.py`, `runtime.py`, `domains/sizes.py`).
- `registry.py`: unknown pool and distractor errors list the valid names. Maps (`families/maps_cycles.py`): Oceania is shown
  as Australia, UK sea naming leaves out the Atlantic, and `find` with a hidden cue no longer prints the name.
- Clocks and dates (`domains/{clocks,dates,timekeeping}.py`, `families/charts_dates_timekeeping.py`): no tile is the name in
  the question, one picture style for events, no 90-minute span, clock kinds keep to the step's minutes.
- Robot grid (`families/robot_audio_mirror_rhythm.py`): shortest routes with no doubling back, walls that matter, command
  tiles of one length. Changed kinds have new versions in `rounds.py`.
- Authoring dossiers (`content/bundle.py`, `reviewkit.py`, `kitsources.py`, `cli.py`, `docs/specs.md`): skill descriptions,
  curriculum text and misconception ids; `flashtap kinds sources --skill ID` for a template not written yet.
- Tests: **new** `tests/unit/{test_number_giveaways,test_spoken_lines_and_maps,test_skill_dossier}.py`, and updates to
  the existing tests for the changed wording and versions.

## 2026-12-30: a repeated right answer counts for less

- Asked (the owner, 2026-12-30): build what learning-research's `design/unbuilt.md` lists; its E5. Answers on one
  template are not independent evidence.
- BKT (now `bkt@2`) moves half as far on a right answer after one already counted on the same kind and step in the same
  sitting. Wrong answers count in full. The estimates shown to a grown-up change; the engine's own choosing does not.
- Files: `learners/evidence.py`, `learners/estimators.py`, `web/src/api.ts`, `web/src/mocks/learners.ts`,
  `tests/unit/test_learners.py`, `tests/unit/test_teacher.py`.

## 2026-12-30: counting rounds lay their things out

- Asked (the owner, 2026-12-30): build what learning-research's `design/unbuilt.md` lists. First, its P2: arrangement
  as a difficulty of counting.
- Counting places its pictures with strata-python's `arrange`: a line to 5, then an array, a circle and, to 20,
  scattered. Quick look and Quick dots are a line to 3 and scattered above. Numbers and options per seed are unchanged.
- Files: `templates/domains/choose.py`, `mechanics.py` (**new** `ArrangedDisplay`), `templates/helpers.py`,
  `web/play/Board.tsx` (dots are strata-react's `DotArrangement`), `web/openapi.json`, `web/src/api.generated.ts`,
  `web/src/mocks/handlers.ts`, `web/stories/play.stories.tsx` and their baselines, `tests/unit/test_rounds.py`,
  `tests/fixtures/player-journey.json`.

## 2026-12-30: a data protection note

- Asked (the owner, 2026-12-30): build what learning-research's `design/unbuilt.md` lists; its S3.
- Files: `docs/data-protection.md` (**new**: what is stored, why profiling is intrinsic, what a grown-up controls),
  `AGENTS.md`.

## 2026-12-29: coverage data files out of the repo

**Coverage files had been committed.** Asked: build the generators the agents asked for; this tidies three
per-process coverage files found on main while doing it.

- `.coverage.vm.*`: removed.
- `.gitignore`: ignores `.coverage.*`.

## 2026-12-29: a correction to the chance of a right answer, logged but not used

- Asked (the owner, 2026-12-29): improve the predictions. On the answers so far the engine's `p_right` is little better
  than the learner's average, and rates skills not yet seen far too low.
- `engine/correction.py` (**new**): a small logistic regression over the `p_right` each decision recorded, recent form (on the kind and on any) and
  whether the kind is new, fitted by the `engine_fit` job and kept only while it predicts the latest answers better.
- `engine/shared.py`: each candidate in the shared log carries `p_corrected` and the correction's id beside `p_right`.
  Nothing is chosen by it.
- Files: `engine/correction.py`, `engine/shared.py`, `jobs.py`, `docs/learned-policy.md`,
  `tests/unit/test_correction.py` (**new**), `tests/unit/test_engine.py`, `tests/unit/test_learned.py`.

## 2026-12-29: a line with no voice clip is logged

- Asked (the owner, 2026-12-29): log an error to the central reporter each time there is no voice clip.
- A line said, or offered on a hear button, with no recorded clip is sent to `/_events` as the error
  "No voice clip: <line>" (the collector replaces numbers with `#` and counts repeats).
- Files: `web/play/voice.ts`, `web/tests/integration/voice-missing.test.tsx` (**new**), `pyproject.toml`, `uv.lock`.

## 2026-12-29: a missing-letters tile can no longer be ruled out by ear

- Asked: a review of the new rounds found "ch" spellings offered for a "j" sound.
- Wrong tiles now say the same sound as the gap (fudge: `ge`; match: `ch`), except `tion` against `ture`.
- Files: `templates/families/spelling_patterns.py`, `tests/unit/test_spelling_gap.py`.

## 2026-12-29: one bad round no longer stops the voice clips

- Asked (the owner, 2026-12-29): some rounds had no recorded voice clips.
- Breathy or voiced th could show "man" beside "father" (one picture), an invalid round that failed the whole voice
  build. Plain words now never share a picture.
- The voice sweep logs and leaves out a round that cannot be made, and voices every other line.
- Files: `voice.py`, `templates/domains/th_sounds.py`, `tests/unit/test_voice_bad_round.py` (**new**),
  `pyproject.toml`, `uv.lock`.

## 2026-12-29: a page that never draws is reported, and is no longer blank

- Asked: a black screen on opening Flashtap, with nothing in the client log. The log's collector is in the app's bundle, so it cannot see the bundle failing to load or to draw. The cause of the black screen is still not known.
- `web/index.html`: a starting line until the app draws; a small inline script reports to `/_events` a page still not drawn after 15 s (or left after 3 s), with the window's size, pixel ratio and any file that failed to load.
- Files: `web/index.html`, `web/tests/unit/logic.test.ts`.

## 2026-12-29: spelling rounds can ask for the missing letters

- Asked: "which is spelt right?" let a learner pick the only real word without knowing the rule.
- A spelling pattern step may set `gap`: the word is heard and shown as `na__`, and the tiles are spellings
  (`ture`, `tion`).
- Files: `templates/families/spelling_patterns.py`, `tests/unit/test_spelling_gap.py`.

## 2026-12-29: sums no longer show clock faces

- Asked (the owner, 2026-12-29): a "1 and how many make 2?" round showed a clock.
- The bonds, doubles, add, take away and pattern rounds drew from every Noto picture, clock faces and scenery included.
  They now draw from `lexicon.counting_pool()` (**new**): animals, plants and food.
- Files: `lexicon.py`, `templates/domains/{calculation,everyday}.py`, `templates/families/fractions_measures_space.py`,
  `tests/unit/test_counting_pool.py` (**new**), `pyproject.toml`, `uv.lock`.

## 2026-12-29: spelling rounds offer no wrong word ending in j

- Asked: fix weak wrong answers in spelling rounds.
- `huj` is now `huje`; after a short vowel (`badge`) the tile is dropped instead. The review kit guide says wrong spellings are not words by design.
- Files: `templates/families/spelling_patterns.py`, `reviewkit.py`, `tests/unit/test_spelling_wrongs.py`.

## 2026-12-29: upper steps can be harder, and a ladder that only adds tiles is warned about

- Asked: improve round difficulty.
- Save and verify warn `STEPS_ONLY_ADD_TILES` when steps differ in nothing but how many tiles there are.
- Spelling pattern rounds: a step may ask only the group's shorter or longer words (`length`).
- Time rounds (earlier, how long, time facts, digital clock for a clock): a step's `top` narrows what is asked.
- Files: `cli.py`, `templates/{api,reviews,trials}.py`,
  `templates/families/{charts_dates_timekeeping,spelling_patterns}.py`, `templates/domains/timekeeping.py`, `tests/unit/test_step_climb.py`.

## 2026-12-29: counting out counters and dots is tapping

- Asked (the owner, 2026-12-29): untimed tapping rounds stay. The retirement rule wrongly dropped two stored pen canvas drafts that stamp counters into boxes and tap groups of dots.
- `templates/runtime.py`: `containers` and `clusters` tasks are tapped tasks; `tests/unit/test_music.py` covers both.

## 2026-12-29: compass directions on a plan

**The authoring agents had no map with north on it.** `flashtap.hotspot_map` now has `variant="compass"`: a north-up
plan with a school in the middle and a place in each direction. `ask="place"` is tapped on the plan, `ask="direction"`
picks the word below it. Keys and symbols and drawing a map are still not covered.

- `src/flashtap/templates/families/maps_cycles.py`: the variant; `map_id` is now needed only by the other variants.
- `src/flashtap/mechanics.py`: `MapPicture.places` and `compass`, `MapPlace`.
- `web/play/Board.tsx`: places and compass drawn on a map; a map with no regions is shown above the tiles.
- `web/openapi.json`, `web/src/api.generated.ts`, `web/src/mocks/fixtures.ts`: the new fields.
- `tests/unit/test_compass_plan.py` (**new**), `web/tests/integration/maps.test.tsx`: tests.
- `docs/maps.md`: the plan.

## 2026-12-29: app starts are logged

- Takes strata-react 3.24.6, so each start of the app, and requests made with plain `fetch`, reach the site's collector.

## 2026-12-29: take the newest curriculum

- Asked: fix which skill each round is credited with. Some had no skill to move to, e.g. parallel lines.
- `curriculum/bundle.json` synced from learning-research (562 skills).
- Review kit guide: a kind that asks only part of its skill is a minor finding; testing another skill stays major.

## 2026-12-29

**Flashtap asks for taps: no timing, drawing, ruler or speaking rounds.** Asked (the owner, 2026-12-29): remove the tap-to-a-beat round, find any other that needs exact timing or dexterity, keep drawing and measuring by hand out of Flashtap, drop speaking too (typing stays while untimed), export what does not fit (learning-research `nonflashtap-rounds/`) and retire it.

- `rounds.DISABLED` holds `tap_beat`; `server/app.py` refuses it by name; `engine/pathway.py` no longer counts a skill only a retired kind practised towards a band.
- `templates/runtime.py`: **new** `retired`: templates on `flashtap.beat_tap`, `strata.maths.ruler`, `draw_cut`, `mirror_fold` or `spoken_answer`, pen canvas templates with a drawing task, and any asking for pen, drawing or speech input, are left out of the catalogue; `templates/api.py` refuses to save one and no longer lists the generators in `capabilities`. Typing stays. Stored templates stay in the database.
- Removed the beat board and generator: `templates/families/robot_audio_mirror_rhythm.py`, `mechanics.py` (`BeatPicture`, `Round.beat`), `kinds/__init__.py`, `templates/native_body.py`, `templates/registry.py`, `web/play/Board.tsx`, `TemplateBoard.tsx`, `turns.ts`, `web/src/api.ts`, mocks, stories, tests, two visual baselines, `web/openapi.json`, `api.generated.ts`, `tests/fixtures/player-journey.json`.
- Review fixes: a saved default of a retired kind plays the mix (`settings.py`); a retired template is refused by id (`templates/api.py`) and left out of a release import, named under `retired` (`templates/export.py`).
- Later review fixes (`templates/runtime.py`, `tests/unit/test_music.py`): a pen canvas is judged by each step and pool entry it can build; a select task needing a drawn ring or mark, and a place task asking which way sticks lie, are retired; a malformed pool entry fails closed; an `input` that is not text no longer aborts an import.
- `AGENTS.md` (**new** section "What a round may ask"), `docs/music.md`.

## 2026-12-29: a two-tile bond round no longer favours the number in its own question

- Asked: fix what round reviews find. In "3 and how many make 5?" the other tile was nearly always 3.
- `templates/domains/calculation.py`, `tests/unit/test_no_giveaways.py`.

## 2026-12-29: a sorting question can name its close wrong answers

- Asked: fix what round reviews find. Many science and PSED rounds were answered by spotting the only food or the
  only piece of clothing, because wrong tiles were drawn from the other questions.
- `templates/track_b/science.py`: a prompt's `near` lists item ids picked as its wrong answers before any other.
- Files: also `tests/unit/test_science_near.py`.

## 2026-12-29: browser faults are logged

- Takes strata-react 3.24.4 and starts its client log in the web app's `main.tsx`, so errors and slow or failed requests reach the site's collector.

## 2026-12-29: two-tile number rounds can't be won by a size rule

- Asked: fix what round reviews find.
- Five and some more, How many more?, missing-number add and take away: at two tiles the wrong tile is no longer
  always the larger number or the one in the question, so "tap the smaller" or "not that one" no longer wins.
- Review kit guide: says the number in a blend (`@60`) is not spoken, which reviewers reported as a fault.
- Files: `templates/domains/{early,quantity,calculation}.py`, `reviewkit.py`, `tests/unit/test_no_giveaways.py`.

## 2026-12-29: Next no longer waits on a slow reply

- Asked: a learner answered right, the count on Next stopped at 1 and it had to be pressed.
- `web/src/screens/PlayScreen.tsx`: a round the engine chose waits at most 2 s for the server to take the answer before moving on (it stays queued on the device). A press while waiting no longer steps a second time, which skipped a round unseen.
- `web/tests/integration/PlayScreen.test.tsx`: the case above.

## 2026-12-29: take the fixed boards and libraries

- strata-react 3.24.3: missing-digit and factor-list rounds have a board, and a tile's speaker no longer covers its words.
- strata-python 1.10.0: path-count "which can get to the flag" maps can't be read off the layout.
- Files: `uv.lock`, `web/package.json`, `web/package-lock.json`.

## 2026-12-28: place names, counted items and named pictures draw properly

- Asked: fix what round reviews find.
- `web/play/TemplateBoard.tsx`: the places of a template round ("first", "second") were drawn as giant pictures that overlapped; they are words again. A one-to-one counting round shows every item, not one.
- `templates/runtime.py`: a picture asked for by name is drawn, never printed as `picture:treasure-chest`.

## 2026-12-28: a review kit's marker says what the board says

- Asked: fix what round reviews find. The round reviewer was shown the marker's private code, or a bare "Not yet", where the real board explains the mistake, and reported both as faults.
- `reviewkit.py`: `mark` returns the board's `feedback` with the verdict.

## 2026-12-28: sound cards for digraphs

**The authoring agents could only draw single-letter sound cards.** `flashtap.grapheme_sound` now takes `graphemes`.

- `src/flashtap/templates/track_b/literacy.py`: with `graphemes`, the card shows those letters and each numbered tile
  says a sound (a sound spelt out on a tile would give a digraph away). Without it, rounds are as before.
- `tests/unit/test_sound_cards.py` (**new**): its tests.

## 2026-12-28: guess, tally, compare

**No generator compared what was seen with a prediction.** `flashtap.chart_build` now says a guess before a tally
(`predicted`) and has a `compare` kind: a made tally, a guess, and whether there were more, fewer or as many.

- `src/flashtap/templates/families/builds_mirrors_rhythm.py`: the param, the kind and its marking.
- `tests/unit/test_compare_guess.py` (**new**): its tests.
- `web/play/TemplateBoard.tsx`: a compare round is played on tiles, not in a text box.
- `src/flashtap/learners/store.py`: its answer is logged from the tile picked.

## 2026-12-28: missing day with `outside` says when it has too few names

**A step asking for more wrong tiles than there are names outside the run now fails.** A late review of #353 asked for it:
`flashtap.dates` showed fewer than the step asked for, silently.

- `src/flashtap/templates/families/charts_dates_timekeeping.py`: raises, naming how many choices fit.
- `tests/unit/test_requested_params.py`: the missing-day refusal and the missing-month case that still fits.
- `CHANGELOG.md`: this entry.

## 2026-12-28: read one sound spelt different ways

The authoring agents asked for rounds that read, not spell, the alternative spellings of a sound.

- `src/flashtap/templates/families/sound_reading.py` (**new**): `flashtap.sound_reading@1`, with `same_sound` (tap the
  word with the same sound as the marked letters) and `hear_word` (tap the word said) over the pinned spelling words.
- `src/flashtap/templates/families/spelling_patterns.py`: `spellings` asks only some of a group's spellings; "appal" is
  no longer offered as a wrong spelling of "apple".
- `src/flashtap/templates/families/__init__.py`, `src/flashtap/templates/nudges.py`: register it, and its nudges.
- `tests/unit/test_sound_reading.py` (**new**), `tests/unit/test_spelling_patterns.py`, `tests/unit/test_templates.py`,
  `tests/_synthetic.py`: tests and the generator count.
- `domains/phonics.py`, `families/wave3_phonics.py`: `phonics_group` takes `graphemes`; `phonics_robot` takes `unseen`
  so robot talk never prints or pictures the word.
- `families/charts_dates_timekeeping.py`: `dates` takes `outside`, so wrong tiles are names not printed in the run.
- `tests/unit/test_requested_params.py` (**new**).

## 2026-12-28: lesson rounds show the speaker, not its name

- Asked: fix the lesson board printing "speaker-high-volume", which the round reviewer reported.
- A new template's `show` that is one of its pictures now gets its icon set back. Files: `templates/runtime.py`, `tests/unit/test_template_pictures.py`.

## 2026-12-28: a path tracing skill

- Asked: a skill for tracing paths, so path counting is credited to the right thing.
- The curriculum bundle now has `maths.geometry.position.trace_paths` (learning-research #148). Files: `curriculum/bundle.json`.

## 2026-12-28: "how many altogether" never says the answer first

- A sum round is no longer built from a story that states the total, which a learner could repeat without adding.

## 2026-12-28: wrong taps that teach something

- Asked: fix the wrong-tap lines the authoring and review agents said teach nothing.
- A tile that names its slip (counted the groups, the letters not the sounds, the wrong direction and so on) now says what to check; a family generator's variant picks its own nudge instead of "Look at each one again" (`templates/nudges.py`, `runtime.py`); a tile with no line gets one; "again" is not said twice.
- A pictogram row is no longer "No, The … row does not."; counting back no longer tells every wrong tile it went the wrong way. Files: `templates/nudges.py`, `templates/runtime.py`, `templates/domains/charts.py`, `templates/track_b/early_maths.py`, `tests/unit/test_nudges.py`, `tests/fixtures/player-journey.json`.

## 2026-12-28: generator faults the authoring and review agents reported

- Sentence reading with `max_words` 4, and tricky words with `top` over 3, no longer crash.
- A wrong tile is no longer a letter the alphabet run shows, or the word "change the sound" starts from when there are two pictures.
- "The books are heavier"; a counting-on heading ends with one question mark; a word spelt the same backwards no longer lists its right order as a mistake.
- The long vowel sounds no longer ask for the short "oo" of "book".
- Files: `templates/track_b/literacy.py`, `templates/track_b/early_maths.py`, `templates/track_b/authored_build.py`, `templates/domains/phonics.py`, `templates/domains/measures.py`, **new** `tests/unit/test_agent_reported_faults.py`.

## 2026-12-28: three word and number rounds that failed verification

- "Same or more?" now has the same number on each side one time in three; it was two in three, so the middle choice was usually right.
- "Which is spelt right?" draws another word when a short one has too few wrong spellings, where it failed.
- The th sound round no longer offers a word twice.
- "Read the word" marks the cluster at its first step, and a wrong tap names the cluster the tapped word really has.
- The robot in "Does this word have these letters?" now says which word it means.

## 2026-12-28: word rounds with library pictures verify again

- A picture that only strata-etch draws, sent with a word by the word service, is now known to verification. Eight word kinds were refused for it.

## 2026-12-28: story sum rounds back, and plural "how many"

- strata-python 1.9.1: "altogether" rounds are built again when the story states the total, and a "how many" question names the thing in the plural.

## 2026-12-28: five more boards, and story keys

- strata-react 3.23.2: rounds with branching arrows, sorting into groups, fold lines, a number grid and a prime list now draw their boards.
- strata-python 1.8.6: a story round only asks "how many" of a thing counted once, so it no longer marks the wrong total right.

## 2026-12-28: pictures in odd and even, and look-alike letter feedback

- A round whose picture is set out in groups (odd or even, a double) draws the pictures; it printed their library names.
- A wrong look-alike letter is no longer called a mirror of the one asked for, which was untrue of n, u, m and w.

## 2026-12-28: fixes from the round reviews

- strata-python 1.8.5 and strata-react 3.23.1: comparing two piles no longer accepts their total, a count-between question says its ends are left out, and a "which can reach the flag" question numbers its starts.

## 2026-12-27: the reviewer can answer pattern-rule and drawing rounds

- A review kit's answer shape shows both halves of a sign and number pair, and writes out a drawing's event words, so the reviewer no longer has every attempt refused.
- A sequence-rule round no longer fails with a server error: its board's `display` word was read as a picture layout.

## 2026-12-27: fixes from the second batch of round reviews

Asked: review more drafts and fix what is found.

- `uv.lock`: strata-python 1.8.3; `web/`: strata-react 3.21.1 (arrow sums within 20, one answer for crossing and number-block questions, first signs only, clearer coin and rule wording).

## 2026-12-27: hear one tile on a touch screen, and mark the letters a question is about

- On a step with `say_on_hover`, each open tile has a speaker button that says it without choosing it.
- `authored_choice` takes `highlight`, such as `u[s]ual`, and the heading marks those letters.
- strata-react 3.21.0.

## 2026-12-27: a built word no longer claims a tap on the picture says it

A built word has no tappable big picture, so a review kit no longer says one says the answer. Dictation is
still in the round's spoken line, and tile names are still spoken only on steps that aid reading.

## 2026-12-27: a wrong tap on a map says where the place is

Asked: faults found by the authoring runs.

- `hotspot_map` `find` and `name`: each place has a short locating hint (`params.hints` to write others), said on a wrong tap in two short sentences; the missed line is "It was the …".

## 2026-12-27: Post Island, a game beside the rounds

Asked: games as longer activities, in place of two rounds; Flashtap gives a level and a player and takes back a score from 0 to 1, and it decides on harder, the same or easier.

- **New** `src/flashtap/games.py`: once in a session, some way in, a learner past the first band is offered a game and can say no. The level goes up after 0.85 or more, stays from 0.5 and drops below that; someone new goes up by twos until a score is under 0.85, and fewer than three puzzles tried says nothing. The game's own server makes the run and gives the score, so the browser is not believed. A game is never evidence of a skill, and the engine's decisions replay as they did.
- **New** table `game_plays` (a migration), in the learner's export, which is now `flashtap-learner@9`. The game knows a learner only by an id made up for it. `engine/policy.py`, `engine/template_policy.py`: a started game counts as its rounds towards the end of the session.
- **New** `web/src/games.tsx`, `web/src/screens/GamesView.tsx`: the offer, asked aloud, on devices with WebGPU and not on the Break page; the game in a frame over the page, always with Back to rounds; and a Games tab on the learner's page with the level, the last score and a button to play now. A game that does not open leads on to the rounds.
- `settings.py`, `SettingsScreen.tsx`: `games_every`, sessions between offers (1), 0 for never. Off without `FLASHTAP_GAMES_URL` ([deploying.md](docs/deploying.md)). 0.126.0.

## 2026-12-27: minor findings stop holding a fixed round back

Asked: after several review rounds with only minors left, let a round into trial, with minors fixed at least once.

- `templates/reviews.py`: on a revised kind that an earlier review found something in, minor findings are kept as `review_minors` and a solver's disagreement does not count, unless the reviewer found worse or doubts the keyed answer.

## 2026-12-27: the naming lessons' false stops

Asked: fix what the naming lessons found.

- `web/scripts/review-shots.mjs`: waits for pictures before calling one failed.
- `hotspot_map`'s `variant` says what the coloured map is and how the names can be read aloud.

## 2026-12-27: fixes from the MEP round reviews

Asked: fix what the reviews of the eight MEP rounds found.

- `uv.lock`: strata-python 1.7.9; `web/`: strata-react 3.20.5 (counting pictures drawn larger, dots on part and whole, clearer arrow and position wording).

## 2026-12-27: the board draws the coloured-in map

Asked: ask which sea or ocean is highlighted. The board printed the map's name, answer and all.

- `web/play/Board.tsx`: a `map:` picture above the tiles is drawn from strata-etch.

## 2026-12-27: the checker knows the coloured-in maps

Asked: fix what the naming lessons found.

- `etchmaps.coloured` names a map with one place coloured in; `templates/seed.py` adds each to the pictures a template may use.

## 2026-12-27: name the sea that is coloured in

Asked: ask which sea or ocean is highlighted.

- `flashtap.hotspot_map` gains `variant: "name"` (`uk`, `oceans`, `uk-seas`): strata-etch colours one place in and the learner picks its name.

## 2026-12-27: a nit does not hold a round back

Asked: a lower level for nitpicks that does not block a trial.
- `templates/reviews.py`: a finding of severity `nit` is saved as `review_nits` and does not count against a clean review.
- `tests/`: the same.

## 2026-12-27: direct strata-taxonomy client, live default, world-facts rounds and canonical colours

- `pyproject.toml`, `uv.lock`: upgraded `strata-python` (and `override-dependencies`) to `>=1.7.0,<2`.
- `src/flashtap/wordsource.py`, `tests/conftest.py`: replaced raw `urllib` `/api/v1/words` calls with `TaxonomyClient.words()`, switched `FLASHTAP_LIVE_WORDS` default ON at runtime (tests set `FLASHTAP_LIVE_WORDS=0` in `tests/conftest.py`), and refreshed canonical colours during live sync.
- `src/flashtap/worldfacts.py`: replaced hand-coded serialization dicts with `dataclasses.asdict` / `Concept.from_json` and skipped `"immovable"` records in `mass_comparisons`.
- **new** `src/flashtap/templates/domains/world_facts.py`: domain round builders wiring live `worldfacts` and extended `strata_python.scene_questions` (size/mass comparisons, affordances, relations, occlusion).
- `src/flashtap/picturecolours.py`: read canonical colour names from `strata-taxonomy` `GET /api/v1/colours` when live.
- `tests/unit/test_worldfacts.py`: added dynamic `dataclasses.fields` round-trip assertions for `Concept` and `WorldFacts` and tests for `world_facts` domain builders.

## 2026-12-27: the screenshot check finds a hollow map region

Asked: fix what the map authoring runs found.

- `web/scripts/review-shots.mjs`: `UNCLICKABLE_HOTSPOT` only when no point of a region's box reaches it; the average of its corners can fall outside a sea in parts.

## 2026-12-26: sorting a lesson's own things

Asked: create a sorting game.

- **new** `templates/authored_sort.py` (`flashtap.authored_sort`): 2 or 3 named groups of a template's own things, sorted on the existing board; `tests/unit/test_authored_sort.py`.

## 2026-12-26: "just to the left of", for real

Asked: fix what reviews of the first MEP rounds found. The 1.6.5 lock did not yet hold the wording fix, which first shipped in 1.6.6.
- `uv.lock`: strata-python 1.6.6.

## 2026-12-26: "just to the left of"

Asked: fix what reviews of the first MEP rounds found.
- `uv.lock`: strata-python 1.6.5 (a position question that wants only the nearest one says "just").

## 2026-12-26: map steps can tap fewer places, and Etch's maps are known pictures

Asked: fix what the map authoring runs found.

- `templates/families/maps_cycles.py`: a step's `choices` sets how many places can be tapped.
- `templates/seed.py`: the maps Etch draws are in the checker's pictures; `tests/unit/test_templates_maps_cycles.py`.

## 2026-12-26: sound words find their pictures

Live `lick` and `lip` asked for `/pictures/noto/concept-….svg`, a file that does not exist: the list of pictures strata-etch holds left out the sound words.

- `pictures/library.py`: sound words are listed with their concepts.
- `tests/unit/test_soundwords.py`.

## 2026-12-26

**Newer boards and generators from the round reviews.** Asked: fix in components and generators what model reviews of the first MEP rounds found.
- `uv.lock`: strata-python 1.6.3 (a take-away is drawn as one set, with the matching model answer; a comparison says which way it asks).
- `web/package.json`, `web/package-lock.json`: strata-react 3.19.1 ("How many more" or "fewer", no never-right "Nobody", clearer arrow buttons, a leaf that does not look crossed out).

## 2026-12-26: maps straight from Etch, with the oceans and UK seas

Asked: Flashtap should use Etch directly, with Etch supplying what is needed; the ocean and UK sea lessons had no map.

- **new** `etchmaps.py`: a map's size and tap regions are read from strata-etch by name; the board shows Etch's picture under them. The packaged countries and continents maps are used only without Etch.
- `mechanics.py`, `web/play/Board.tsx`, `web/src/pictures.tsx`: a map may name its picture.
- `templates/families/maps_cycles.py`: `oceans` and `uk-seas` maps; seas are "the ...".

## 2026-12-26: make, mend and follow a robot's plan

Asked: three rounds on planning, for the computing skills nothing covered: make a plan, mend one, and predict where it ends.

- **new** `templates/robot_plan.py` (`flashtap.robot_plan@1`), `web/play/PlanBoard.tsx`: cards for a robot that turns, run by the server and drawn a card at a time; `docs/explore.md`.
- `templates/feedback.py`, `templates/runtime.py`: a generator may word its own board (`board_feedback`), and a check may carry `frames` (OpenAPI and API types).
- `distractors.py`: `turn_moves`, `off_course`, `flag_taken`.
- **new** `tests/unit/test_robot_plan.py`, `web/tests/integration/plan.test.tsx`.

## 2026-12-26: ask strata-etch for a thing in any colour

Asked: Flashtap should not have to rely on pictures already being the colour it needs.

- `picturecolours.py`, **new** `snapshots/picture-paints.json`: which pictures strata-etch can paint which colours, asked exactly as the browser asks.
- `templates/pool_pick.py`: "Which one is red?" also uses painted things (`noto:dress~red`), only where the browser has strata-etch.
- `web/src/pictures.tsx`: a painted name asks strata-etch for that colour.
- `cli.py`: `flashtap pictures colours` refreshes both copies. `pictures/library.py`: `pictures()`.
- The list is empty until pictures in strata-etch declare paintable parts, so rounds are as before until then.
- `tests/unit/test_picture_colours.py`, `docs/specs.md`.

## 2026-12-26: pictures on authored answer tiles

Asked: fix what the authoring runs found. Young learners had to read every tile.

- `templates/authored_choice.py`: `pictures` draws a picture on each tile; `tests/unit/test_authored_choice.py`.

## 2026-12-26: live Taxonomy world facts and `scene_questions` groundwork

Asked: cache concept-level world facts live from `strata-taxonomy` (via `strata-python>=1.5.0`) and add groundwork helpers for `strata_python.scene_questions` (no production round wired yet); the offline Cloudflare Worker player is on hold while live access takes priority.

- `pyproject.toml`, `uv.lock`: upgraded `strata-python` to `>=1.5.0,<2`.
- **new** `src/flashtap/worldfacts.py`, `src/flashtap/wordsource.py`: cached live loader (`FLASHTAP_LIVE_WORDS=1`, cleared by `wordsource.forget()`, reuses the single `concepts()` fetch per refresh, keeps `wordsource.refresh()`'s bool words-only), `telling_for_moments()`, `told_material()` (only when exactly one typical material is recorded), same-measure `size_comparisons()`, and `mass_comparisons()` (skipping unknowns and `mass_kg == 0` immovable objects).
- **new** `tests/unit/test_worldfacts.py`, `tests/unit/test_soundwords.py`, `docs/overview.md`: unit tests and note that the offline player is on hold.

## 2026-12-26: dictation is said to be dictation

Asked: fix what the spelling authoring runs found.

- `templates/authored_build.py`: the finished line reads "That spells ...", and the params say the word is always said when there is no `say`.
- `reviewkit.py`: the guide tells the reviewer the same; `tests/unit/test_authored_build.py`.

## 2026-12-26: built words are spelt by letter, and the hint stays out of the blind review

Asked: fix what the spelling authoring runs found.

- `templates/authored_build.py`: the finished line spells by letter, and chunk tiles are called parts.
- `reviewkit.py`: a round's `miss` line is in the key, not the blind view; `tests/unit/test_authored_build.py`.

## 2026-12-26: a hint after a wrong arrangement

Asked: fix what the authoring runs found in `flashtap.authored_build`.

- A round may carry `miss`, said after "Not yet." (`mechanics.py`, `templates/native_body.py`, `voice.py`, `reviewkit.py`, `web/play/turns.ts`, `web/play/TemplateBoard.tsx`, mocks, OpenAPI and API types).
- `authored_build` takes `hint`, and does not replay the word when the template asks for it with its own `say`.

## 2026-12-26 (0.125.0): split digraph words in the listening sound kinds

Asked: add split digraphs, so words like cake and bike can be used.

- Sound talk, Blend continuous, Rhyme and Count the sounds also ask cake, bike, snake and other split digraph words.
- Nothing shows or spells them: no pack teaches split digraphs yet.
- Words are now looked up in every taxonomy list, and by meaning where no concept has the word's name, so more words have pictures.

## 2026-12-26: templates can have their own words built

Asked: fix what the authoring runs found. Spelling templates could only test recognising an answer.

- **new** `src/flashtap/templates/authored_build.py`: `flashtap.authored_build`, registered in `templates/registry.py`.
- **new** `tests/unit/test_authored_build.py`; `tests/unit/test_templates.py`, `tests/_synthetic.py` and `AGENTS.md` count it.

## 2026-12-25 (0.124.0): sound rounds draw on many more words

Asked: choose words for sound rounds by level or age and by how they sound, so rounds are not limited to cat and rat.

- With live words on, the sound kinds also draw on about 100 words from strata-taxonomy's word search, each split into the inventory's correspondences and drawn by strata-etch.
- A later step offers words learnt later (5 to 8 years).
- The voice build's fingerprint now includes the live word lists, so a changed list gets its new lines voiced.

## 2026-12-25: a hint for each wrong authored tile

Asked: fix what stopped the trial authoring runs.

- `flashtap.authored_choice` takes `hints`, by tile text, where wrong tiles have different faults.

## 2026-12-25: authored questions keep their question and show all their tiles

Asked: fix what the first authoring runs found in `flashtap.authored_choice`.

- A step without `choices` shows every tile, not two.
- `hint` is said after a wrong tap, so it can teach the rule; a sentence tile is not given a second full stop.
- A template's `wording.prompt` and `say` replace the question only when the prompt carries `{prompt}`.

## 2026-12-25 (errors stay where they happen)

**strata-react 3.11.2 (branch `claude/project-thread-738ib8`)**
Jonathan: apps should not die on one error.

- `web/package.json`, `package-lock.json`: strata-react 3.11.2, which contains a render error to its own section and shows a notice with details.
- `web/src/routes.tsx`: `RouteError` as the root `errorElement`.

## 2026-12-25: a round that exists only as a template is said in Flashtap's voice

**The voice build covers every template learners can be offered** (branch `claude/project-thread-iesqfr`). Asked: why the voice build left out "What colour is it?", and to fix it. It collected its lines from the built-in kinds alone, so a template with an id of its own was read by the browser's voice.

- `src/flashtap/voice.py`: `template_only` and `sweep_templates` collect the lines of every live or trial template that is no built-in kind, and "A or B?" with its title; `fingerprint` changes when one goes live or on trial, so `lines.json` is made again.
- `src/flashtap/jobs.py`, `engine/policy.py`: `reachable` includes those templates once their band is near a learner (`furthest_band`, taken out of `within_reach`).
- `src/flashtap/server/app.py`: publishing, starting or promoting a trial and rolling back each queue a voice build, instead of leaving it to the next session.
- **new** `tests/unit/test_voice_templates.py`; `AGENTS.md`.

## 2026-12-25 (live words with library pictures)

**A live word can use a picture only strata-etch has** (branch `claude/live-etch-pictures`). Asked: combine the word lists with Etch for more varied rounds.

- `wordsource.py`, `snapshots/__init__.py`, `pictures/library.py`: such a word is drawn as `noto:concept-<id>`, fetched from Etch by the browser. Not where a player syncs, which has only bundled files.

## 2026-12-25: picture words are matched by strata-taxonomy

Asked: let strata-taxonomy own the understanding of a request.

- `src/flashtap/wordsource.py`: a word's picture is read with `POST /api/v1/understand` (names only) instead of an exact concept name, so another name, a plural or a variant ("sliced apple") finds it. `snapshots/__init__.py`, `pictures/library.py` carry the variant's tags.
- `pyproject.toml` requires strata-python 1.3.2 or later; `uv.lock` has 1.3.4.
- `tests/unit/test_wordsource.py`.

## 2026-12-25: a round is checked before it is shown

Asked: see that every asset a round needs is there before showing it.

- **new** `src/flashtap/pictures/ready.py`: asks strata-etch's `POST /api/v1/status` about every picture and story picture in a round.
- `engine/sessions.py`: a session sets such a round's kind aside, as it does one that cannot be built (up to 3, then shows it with the bundled drawings). `server/app.py`: hand-picked rounds are made again with another seed. With Etch not set or not answering, nothing changes.
- **new** `tests/unit/test_pictures_ready.py`.

## 2026-12-25 (live words)

**Picture words read live from strata-taxonomy** (branch `claude/live-words`). Asked: no manual copying or drift, American words handled by metadata, and replays keeping what was shown rather than word list versions.

- **new** `src/flashtap/wordsource.py`: with `FLASHTAP_LIVE_WORDS=1`, the service's words are laid over the packaged snapshot every ten minutes, American words shown as British, and the last answer kept.
- **new** `src/flashtap/served.py`: each round served is kept, and an answer is judged and described against it.
- `snapshots/__init__.py`, `content/registry.py`, `lexicon.py`: live rows the app cannot play are left out; a renamed word drops its packaged sounds and sentences.
- `server/app.py`, `engine/sessions.py`, `player/journey.py`, `learners/store.py`, `learners/report.py`: refresh, keep and recall.

## 2026-12-25: newest child-vivid pictures, and artwork straight from strata-etch

Asked: show the newest approved child-vivid picture where there is one, and call strata-etch directly instead of copying artwork.

- `web/src/pictures.tsx`: pictures are asked in `child-vivid`, falling back to the Noto or Lucide drawing.
- `src/flashtap/artwork.py`: asks strata-etch what it has instead of copying files; `flashtap templates artwork`, `/pictures/art/` and `snapshots/artwork/` are gone. `templates/wanted.py`, `runtime.py`, `seed.py`, `pictures/ready.py`, `web/play/Picture.tsx` follow.
- `tests/unit/test_artwork.py`, `docs/wanted-assets.md`.

## 2026-12-25: pictures straight from strata-etch

Asked: consume the asset libraries directly, with no copy or import, and name pictures by concept.

- **new** `src/flashtap/pictures/concepts.json` (from **new** `tools/build_picture_concepts.py`): the strata-taxonomy concept and tags behind each catalogue id; all 902 answer with the same drawing as before.
- **new** `src/flashtap/pictures/library.py`, `GET /api/pictures/library`: with `FLASHTAP_ETCH_BROWSER_URL` set, the browser asks Etch for each picture by concept, and draws strata-react's bundled file where that fails.
- **new** `web/src/pictures.tsx`, `web/play/pictures.tsx`; `web/play/Board.tsx`, `web/src/main.tsx`; strata-react with `PictureSources`.
- Story pictures are no longer copied into `snapshots/story-pictures/`; `flashtap stories pictures` now writes only which stories have one (`snapshots/story-pictures.txt`).

## 2026-12-25: approved artwork reaches the board

**Asked: build the step that brings Etch artwork into Flashtap.**
- **new** `src/flashtap/artwork.py`, `flashtap templates artwork` (`cli.py`): copies the approved strata-etch picture for every `picture:`, `diagram:` and `scene:` a template names into `snapshots/artwork/`.
- `templates/seed.py`: committed artwork counts as there, so its templates can pass publish.
- `templates/runtime.py`, `templates/helpers.py`: boards draw it as `art:<kind>-<name>`; `server/app.py` serves `/pictures/art/`; `web/play/fit.ts` treats `art:` as a picture name.
- **new** `tests/unit/test_artwork.py`; `web/tests/integration/pictures.test.tsx`.

## 2026-12-25: real things asked for by their colour

Asked: use what strata-etch now records of its pictures for colour questions. Colours only asked about coloured shapes, whose pictures say nothing about whether a learner knows the word on a frog or a fire engine.

- **new** pool `thing_of_a_colour` for `flashtap.pool_pick` ("Which one is green?" over a frog, a crown and a dolphin), in `templates/pool_pick.py`. Two colours a learner could take for each other (orange and brown) are never on one board, and a picture with no recorded colour is never shown.
- **new** `src/flashtap/picturecolours.py`: the colours, the near colours, and 15 pictures left out after looking at each one (the egg is as much orange as brown).
- **new** `src/flashtap/snapshots/picture-colours.json`: the colours of 112 of the 192 picture words, copied from strata-etch. `flashtap pictures colours --etch URL` brings it up to date and prints what changed (`cli.py`).
- **new** `tests/unit/test_picture_colours.py`. `AGENTS.md`, `docs/specs.md`: the pool and the copy.
- `pyproject.toml`, `uv.lock`: the strata-python whose Etch client reads `shows`.
- Not here: a template that uses it. Templates live in the database, so one is saved there as a draft.

## 2026-12-25: a generator for questions the template writes

Asked: run more authoring to fill skill gaps. `flashtap.pool_pick` only draws pools written in code, so a new skill that is a choice between written answers could not be authored.

- `flashtap.authored_choice`: the template gives `question`, `answer`, `others` and, in `one_of`, a pool of them. New `templates/authored_choice.py`, `tests/unit/test_authored_choice.py`; `templates/registry.py` registers it.

## 2026-12-25: parameters that authoring runs asked for

Asked: check that authoring feedback reached the generators, and let templates control more.

- `flashtap.phonics_blend` `sounds_picture` obeys `top` (most sounds asked for). `flashtap.phonics_robot` `robot_end` takes `position`: last, middle or both.
- `flashtap.timekeeping` `twenty_four_words` takes `am_pm`, for tiles that say a.m., p.m., noon and midnight.
- Every Flashtap generator takes `use_wording: true`, which puts the template's own heading, spoken line and feedback on the round; without it nothing changes. New `templates/own_wording.py`.
- A cycle round asks what comes "just after", so a later stage is not also right; an unknown `cycle_id` lists the cycles.
- Phonics robot lines say "Not quite, the robot got it right" and start sentences with a capital.
- `pyproject.toml`, `uv.lock`: strata-python 1.2.5, whose maths generators take the matching bounds.
- `templates/domains/phonics.py`, `domains/timekeeping.py`, `families/wave3_phonics.py`, `families/charts_dates_timekeeping.py`, `families/maps_cycles.py`; **new** `tests/unit/test_authoring_params.py`.

## 2026-12-25: asking strata-etch for wanted artwork works for the whole list

**Asked: request the missing pictures through Etch.**
- `src/flashtap/templates/wanted.py`: a note over strata-etch's 300 characters is trimmed and the whole brief goes in the request's spec; every page of earlier requests is read, so none is asked twice; a name that already has a picture awaiting approval is left out.
- `tests/unit/test_wanted_assets.py`: covers the three.

## 2026-12-25: story pictures on the easiest step

- Hear a story and answer, Which was in the story and What was not in it show the approved picture in place of the speaker on their easiest step, credited to listening with pictures.

## 2026-12-25: strata-react 3.6.0 draws five maths rounds that showed only an answer box

`number_order`, `place_value`, `roman_numerals`, `measurement_conversion` and `shape_properties` rounds never drew the
number or shape they asked about. strata-react has their boards now; `web/package.json` takes it.

## 2026-12-25: question pools and the new maths screens

**Templates with fixed questions can vary.** Asked: author templates for the new question types and let them draw from a list of questions.
- `pyproject.toml`, `uv.lock`: strata-python 1.2.1, whose generators take `one_of`, a list of authored questions a round draws from.
- `web/package.json`, `web/package-lock.json`: strata-react 3.5.8, with screens for the new grid, pen and rubric tasks.

## 2026-12-25: tiles for artwork not made yet show their words

A draft tile naming missing artwork printed `picture:sad-face` across the board. `templates/runtime.py` now shows the
tile's words until the picture is there, and draws a `picture:` name that is held.

## 2026-12-24: templates can ask for artwork that does not exist yet

**A template is written first and its artwork made later.** Asked: build templates without pictures that reference them, and keep them off live until the pictures exist.
- **new** `templates/wanted.py`: `picture:`, `diagram:` and `scene:` names; diagrams and scenes say what they must show in `extensions.assets`.
- `templates/api.py`: a draft verifies with stand-ins; publish and trial refuse a name that is not there.
- `templates/registry.py`: a `picture:` name is drawn as its bare name.
- `cli.py`: `flashtap templates assets [--request]` lists what is waited for and asks strata-etch for it.
- **new** `tests/unit/test_wanted_assets.py`, `docs/wanted-assets.md`.

## 2026-12-24 (`fix/story-majors`) Story, spelling and guessing faults from the re-review

- The easiest step of a story round tells only the shorter half of the stories.
- No "How many more boots than boots?" and no adding up people by name. Places and events are never laid out already in order.
- "Double what" no longer puts the answer in the middle of a run of three.
- Spelling: "walk" and "talk" are not asked as or, aw or au words, "word" and "work" not as er, ir or ur, and "wander" not at all ("wonder" is a real word).

## 2026-12-24: redesigns from round authoring

**Sounds on screen are said where they are heard, templates can name a phonics round's word, and 24-hour clocks can be read back.** Asked: the bigger redesigns the authoring runs called for.
- `web/play/voice.ts`, `Board.tsx`, `TemplateBoard.tsx`: a printed `/IPA/` sound is shown as "the first sound in ship"; the voice still says the sound.
- `templates/worded.py`, `families/wave3_phonics.py`, `domains/phonics.py`, `kinds/__init__.py`: `{word}`, `{letters}` and `{sound}` in a phonics template's lines.
- `families/charts_dates_timekeeping.py`: `back` on `flashtap.timekeeping@1` shows a 24-hour time and asks for its a.m. or p.m. time.

## 2026-12-24

**Say which key concepts have no picture.** Asked: check Flashtap against strata-taxonomy's `key-concepts` list.
- `src/flashtap/concepts.py` (**new**): says which pictures and meanings Flashtap has (picture words, aliases, Noto catalogue names, and the exact meanings of the `picture-words` and shared catalogue lists); the comparison is strata-python's `clients.taxonomy.missing`, as strata-etch and strata-threedee use.
- `src/flashtap/cli.py`: `flashtap taxonomy missing [--level N] [--group G] [--json]`, reads only.
- `tests/unit/test_concepts.py` (**new**), `tests/unit/README.md`.
- `pyproject.toml`, `uv.lock`: strata-python 1.1.1, for that comparison.
- `README.md`, `AGENTS.md`: the command.

**Stop four rounds giving the answer away, and let spelling hold spare letters.** Round authoring found rounds that could be passed without the skill.
- `templates/domains/spelling.py`, `templates/families/wave3_choose_literacy.py`: `spare_tiles` (0 to 3) on `flashtap.spelling_build@1` adds letters that stay out.
- `templates/families/maps_cycles.py`: a named cycle no longer asks for a stage that is a word of its own title.
- `templates/domains/phonics.py`: `robot_end` no longer prints the word.
- `templates/families/charts_dates_timekeeping.py`: with two clocks, the wrong one is not always the digit copy.
- **new** `tests/unit/test_generator_giveaways.py`.
- `uv.lock`: strata-python 1.0.36, so templates can bound the drawn maths rounds; its new `strata.maths.diagram_entry` is registered (`tests/_synthetic.py`, generator counts, `AGENTS.md`).

## 2026-12-24: Python 3.13 or later

- `requires-python`, `uv.lock` and the lint and type-check targets now say 3.13, the version CI and the deployments already run.

## 2026-12-24: one CI job per PR

- `.github/workflows/ci.yml`: one Linux job with parallel steps replaces the separate jobs a PR waited for.
- `.github/workflows/extended.yml`: other platforms and older Pythons, which nothing waits for.

## 2026-12-24 (`claude/project-thread-iesqfr`) The pinned word lists can be brought up to date

Asked: get the word lists into the apps that use them. Flashtap already draws its words from pinned copies of them, but nothing here could move a copy forward. No list changed in this entry.
- `tools/refresh_snapshots.py` (**new**): copies each word list from a local checkout of the repository that owns it and pins its commit and SHA-256; `--check` only says what is behind.
- `tests/unit/test_refresh_snapshots.py` (**new**).
- `AGENTS.md`: how to use it. `docs/words-taxonomy.md`: corrected, its plan was carried out and it still read as a proposal.

## 2026-12-24 (`claude/generator-faults`) Generator faults that authoring could not fix from a template

Asked: fix the generator faults the authoring runs reported, and let templates set more.

- `src/flashtap/templates/worded.py` (**new**), `families/wave3_phonics.py`, `wave3_choose_literacy.py` (spelling), `maps_cycles.py`, `charts_dates_timekeeping.py`: a template's `wording` now replaces the generator's lines, with `{answer}`, `{tapped}`, `{prompt}` and `{say}`; before, it was ignored.
- `templates/nudges.py`: rounds that are only heard no longer end "Look at each one again".
- `domains/phonics.py`: sentences no longer start with a lower-case word; a two-letter sound is not read as the word "or".
- `domains/spelling.py`: the spoken line says "tap" like the heading; `spelling_build` takes `single_letters`.
- `domains/timekeeping.py`: with two tiles, the wrong 24-hour time is no longer always the one repeating the digits shown.
- `maps_cycles.py`: `cycle_wheel` takes `same_cycle`, to keep wrong tiles to the cycle asked about.
- `tests/_synthetic.py`, generator tests: `strata.maths.value_entry` (new in that release) registered; synthetic templates of these generators carry no filler wording.
- `uv.lock`: strata-python 1.0.34 (lesson detail rounds no longer offer true sentences as wrong).

## 2026-12-24 (`fix/beats-print`) Beats no longer prints the word

- The heading is "How many beats?" and the word is only said; "van" (drawn as a minibus) is not asked.

## 2026-12-24

**Review kits show both answers of a yes/no kind.** Judging authoring rejections: the fixed sample seeds gave `robot_end` mostly "no", and reviewers reported the answer as always no.
- `src/flashtap/reviewkit.py`: when a step's seeds all give one of yes/no (or true/false), the last is swapped for a seed giving the other.
- `tests/unit/test_kit_answer_mix.py` (**new**).

## 2026-12-24 (`fix/held-rounds`) Beats, "or the same" and "even none" after review

- Beats no longer asks about "web" or "fire engine", whose pictures and speech allow two counts; a wrong tap says "No, not 2."
- Rows to compare never wrap; they shrink together to fit the width. "The same" is the answer about one round in three.
- "How many, even none" asks about an empty frame every other round, always offers 0, and no longer says to count an empty frame.

## 2026-12-22 (pen recordings)

**What is drawn on a pen sheet is kept**
Asked: fix pen recordings.
- `web/play/TemplateBoard.tsx`, `round.ts`, `src/api.ts`, `PlayScreen.tsx`: a `pen_canvas` sheet records its strokes (strata-react's `strata.ink`); after the answer the recording waits in the device's queue and is sent. An empty one, or one over 500,000 characters, is not kept.
- `src/flashtap/learners/ink.py` (**new**), `server/app.py`: **new** `PUT /api/attempts/{event_id}/ink`. Checked by strata-python's `CaptureStore`, stored in the data folder (`captures/`), never exported or scored, deleted with the learner; over 2 MB is refused (413).
- `learners/models.py` and a migration: the capture tables.
- `pyproject.toml`, `web/package.json`: the releases that keep a recording and record keyboard lines. strata-python 1.0.25 also brings four maths generators (grid_work, combinations, growing_pattern, mirror_fold), so there are now 104 generators, 45 of them `strata.maths.*`; `tests/_synthetic.py` has a template for each. No real rounds for them yet.
- `tests/unit/test_ink.py` (**new**), `web/tests/integration/TemplateBoard.test.tsx`.
- Recordings from rounds the grown-up picks by hand are not kept: only an attempt that is logged has one.

## 2026-12-24 (`claude/kinds-mark`) Review kits can mark the rounds a generator marks

- A `verifier_check` round has no single keyed answer, so a reviewer's every attempt read as wrong. Its kit now holds the
  generator, an example right answer (in the key) and the answer's shape (in the blind view).
- `flashtap kinds mark <kit> <round> '<json>'` marks an answer with the generator's own `check` (`reviewkit.py`, `cli.py`).

## 2026-12-24 (dependency age)

**Third-party releases wait 48 hours before we take them** (branch `claude/project-thread-h713dv`)
Asked: drop the ask-first rule for version updates, and hold third-party releases for 48 hours, enforced in code.

- `.github/dependabot.yml`, `AGENTS.md`, `pyproject.toml`, `uv.lock`, `player/.npmrc` (**new**), `web/.npmrc` (**new**): uv `exclude-newer`, npm `min-release-age` and Dependabot `cooldown` where the repo uses them, and the written rule updated to match.

## 2026-12-24 (`spelling-words-more`) More spelling words, and pictures on story tiles

- 30 more spelling words for the thin groups (oi, oy, ow, ou, a as in wash, wr, -tion, -ture): new snapshots of the taxonomies word list and its provenance.
- A story answer whose every choice names one thing draws a picture on each tile (`templates/families/overlays.py`). If any choice has no picture, or two share one, all stay words.

## 2026-12-23 (`fix/code-faults-generators`) Sound, syllable, sum and measuring faults the reviews recorded

- Counting sounds no longer prints the word, which let letters be counted; the word is said once.
- Beats rounds draw each number of beats evenly, not mostly one-beat words. Changing a sound with two pictures no longer offers the word as it was.
- "Double what" with two tiles no longer offers the number shown. Odd or even and "or the same" wrong taps no longer give the answer.
- "How many, even none" keeps its tiles within the step; "The books are heavier"; counting rounds nudge to count, not to "look at each one".
- A wrong "yes" to the robot says it did not say the word, not that the picture is something else.

## 2026-12-23 (`fix/code-faults-story`) Story and spelling faults the reviews recorded

- A wrong tap in a story or lesson round asks the question again; it no longer names the answer or repeats the whole telling (`templates/families/overlays.py`).
- A statement to judge is said as "Is this true?"; "then and now" sets how a thing was at the start of the story.
- A story put in order shows as many places as the step asks; a thing cannot also be a place; a clue question cannot quote its answer.
- Spelling never offers rode, cote, tern, nee or toon as a wrong tile.

## 2026-12-23 (`feat/hear-by-ear`) Listening rounds are answered by ear

- Which sound is higher or louder draws no rungs: a rung's height gave the pitch away (`web/play/Board.tsx`, `PitchLadder byEar`).
- `strata-react` 3.3.0, which also shows a book cover through the pen.

## 2026-12-23 (`fix/authoring-findings`) What the authoring runs could not fix in a template

- A kind with the name of a built-in one and a mechanic only templates have (`hotspot_tap`) no longer fails to build for a learner (`templates/native_body.py`).
- A science step about some categories takes its wrong answers from them, while there are enough, and a step without traps does not show one (`templates/track_b/science.py`).

## 2026-12-23 (`fix/drawn-tiles`) Find the solid draws its shapes again

- A tile with its own drawing is drawn, not printed: solids named "cylinder", "pyramid", "cone" were taken for words of different lengths (`web/play/Board.tsx`).

## 2026-12-23 (`fix/reviewed-rounds`) Fixes from the round reviews: counted pictures and book wording

- A new kind's big picture, and a counted group, are drawn as pictures and not as the picture's name (`templates/runtime.py`).
- How many (`count_last_number`) shows the counted group, asks it plainly, and its wrong answer is not always the larger one (`templates/track_b/early_maths.py`).
- Parts of a book says "the front cover", "the spine" (`templates/domains/print_concepts.py`).

## 2026-12-23 (`feat/record-reviews`)

**Clean reviews start trials, and a brand new skill starts at the ramp**
The owner asked for reviewed drafts to trial by themselves.
- `templates/reviews.py`, `flashtap templates record-review` (**new**): saves `strata-agent round-review --json` results on the version reviewed, only if it is unchanged since and verifies. Clean means finished, nothing found, the solver agreed, and two model families.
- `templates/trials.py`: the answer-leak tripwire (beginners getting harder steps right) no longer counts for a version whose review was clean; the owner: that is a good thing, and the review checks for leaks. It still applies to unreviewed ones.
- `templates/trials.py`, `templates/api.py`: a never-live kind whose skill no live kind teaches starts its trial at the ramp (rotation and by hand), as no learner could calibrate it.

## 2026-12-23 (macOS CI runs apart)

**macOS CI runs in its own workflow, so nothing waits for it**
Asked: still see real macOS failures, without waiting for runners that are slow to start.

- **new** `.github/workflows/macos.yml`: the macOS jobs, moved as they were.
- The other workflows no longer have macOS in their matrices; docs that describe CI say so.

## 2026-12-23 (`claude/spoken-answer`) Spoken answers are heard

Asked: strata-models can transcribe, so use it for `spoken_answer`, the one generator 1.0.29's bump left out.

- `strata.maths.spoken_answer` is registered, with the same judge as the rubric marker (`templates/track_b_mep/`). A small subclass lets its authored turns pass verification until strata-python 1.0.30 is out.
- `POST /api/v1/templates/{id}/hear` (`templates/api.py`, `server/app.py`) transcribes one take through strata-models and keeps nothing; `web/play/TemplateBoard.tsx` and the three screens pass it to the board as `recognise`.
- A private turn is logged without its words (`learners/store.py`; new `tests/unit/test_templates_spoken.py`).
- Known limit: one spoken word is often heard with low confidence (seen with synthetic voices), so the child is asked again or a grown-up confirms; a phrase is heard well.

## 2026-12-23 (`perf/engine-candidate-history`)

**The engine picks a round faster, and CI's ffmpeg install usually skips the package list update**
Asked: see whether the tests are slower than they need to be.
- `engine/policy.py`: each candidate converted the whole sitting's history to find the last four kinds (O(candidates × rounds) on every pick, live too). `_last_played` reads back only that far; same picks. 300 simulated rounds: 12.9s to 5.5s.
- `.github/workflows`: `apt-get update` (one run took 33 minutes there) runs only if installing ffmpeg fails without it.

## 2026-12-23 (`claude/strata-python-1029`)

**Easy one-kind counting**
Asked: cover Reception comparison counting. strata-python 1.0.29 lets `comparison_count` ask about one kind, with fewer and smaller groups.
- `pyproject.toml`, `uv.lock`: `strata-python>=1.0.29`.
- 15 of the 16 `strata.maths` generators it adds register with the rest (116 generators; not `spoken_answer`, which needs a transcription route; `tests/_synthetic.py`, `tests/unit/test_templates*.py`, `AGENTS.md`). No template of theirs is published.
- `web/package.json`: `strata-react>=3.2.12` for their boards.

## 2026-12-23 (`feat/relink-built-ins`)

**Built-in rounds credit the newly arrived skills**
- How much are the coins also credits `count_amounts`, the story sum and difference `one_step_problems`, and Turns and Name the turn `quarter_half_turns`, all as second skills, so no round moves in the order or changes what it waits on. New skills in `packs/measures.toml` (v5) and `packs/maths-number.toml` (v11); the Singapore framework now has a title, as those skills bring one of its objectives.

## 2026-12-23 (`claude/template-pictures`)

**New templates draw pictures, not picture names**
Asked: draft templates for Reception gaps. A template with no built-in mode printed its pictures' names as tiles.
- `src/flashtap/templates/runtime.py`: such a template's option tiles, pieces and places get their picture set back, where the generator called them pictures, as learner rounds of built-in kinds already do.
- `tests/unit/test_template_pictures.py`: covers it.

## 2026-12-23 (`claude/project-thread-aftx63`)

**strata-agent is told what became of its drafts**
Asked: send a person's approve, edit or reject back to strata-agent, with a quick reason and the option of their own words. Off until `FLASHTAP_AGENT_URL` is set (`docs/deploying.md`).
- `src/flashtap/verdicts.py` (**new**): publishing a strata-agent draft, or promoting its trial, says `approved`; publishing a person's version saved over it, `edited` (with the template's text); retiring, pulling a trial back and rolling back, `rejected`. Back to draft is a rejection only with a reason. Trials the canary rules end, and imports, send nothing.
- `jobs.py`: **new** job `agent_verdict`, retried for over two days while strata-agent is away. One that waited while a newer decision was made on the same run is dropped.
- `templates/api.py`, `templates/overlays_api.py`, `server/app.py`: the decision routes take `verdict_reason`. A story or lesson saved again only to add its clips is not an edit, and an edited one is sent without its text. A withdrawal another decision overtook is refused, so the verdict is always about the version that was withdrawn.
- `web/src/screens/KindScreen.tsx`: a Reason picker beside the note, for kinds strata-agent drafted. `api.ts`, the mocks and the generated types follow.
- `tests/unit/test_verdicts.py` (**new**), `web/tests/integration/KindsScreen.test.tsx`, `AGENTS.md`, `docs/deploying.md`, `tests/unit/README.md`.

## 2026-12-23 (`feat/whole-skill-graph`)

**Flashtap holds the whole skill graph**
The owner: the filtered copy meant new rounds' skills never arrived (the spelling rounds could not credit `spell_tion`). Skip the filter; rename only legacy ids.
- `content/bundle.py`: `sync` keeps every skill, edge, misconception, objective and scale; the packs still join prerequisite chains through skills they do not play, and take only objectives that touch their skills.
- `curriculum/bundle.json`: re-synced (486 skills). `curriculum/ids.toml`: the 12 same-name entries removed.
- `lessons.py`, `cli.py`: a lesson import no longer edits `ids.toml`.
- `engine/pathway.py`, `engine/template_policy.py`: the graph's later bands count as the last one Flashtap has.
- Tests and `docs/` updated.

## 2026-12-23 (`claude/fast-rounds`)

**The next round is ready before Next (0.123.2)**
Jonathan: rounds are slow to load and should be instant. On the live server a chosen round took about 1 s, three quarters of it reading and validating all 350 templates again.
- `templates/runtime.py`: the runtime catalog is kept per engine and built again only when the template tables or snapshots change.
- `web/src/screens/PlayScreen.tsx`: once an answer is saved, the next decision is asked for at once, so Next already has it. A face given after that counts from the decision after.
- `tests/unit/test_template_cache.py` (**new**), `web/tests/integration/PlayScreen.test.tsx`.

## 2026-12-21 (`claude/voice-manifest-cache`)

**Serving a voice clip no longer parses the whole manifest (0.123.1)**
Jonathan: loading feels slow. The voice manifest is 17 MB (64,000 lines); `Store.path_of` parsed it and built a 64,000-entry map for every clip the player fetched (0.4 s a clip on the live server), and `GET /api/v1/voice` parsed it again.
- `voice.py`: the parsed manifest and the name map are kept per folder and parsed again only when the file's inode, size or time changes (every write replaces it atomically). `_edit` reads its own copy, so a change that fails halfway never touches what readers share.

## 2026-12-23 (`fix/wrong-keys`)

**First day and First month ask about the days or months shown**
The round review found they marked false answers right: "Which day comes last in the week?" keyed Friday with Sunday off the board.
- `templates/domains/dates.py`: asks "Which of these days comes last in the week?" and praises "Of these, Friday comes last."
- `rounds.py` (the kinds' descriptions), `tests/unit/test_rounds.py` and fixtures updated. Run `flashtap voice build` after deploying.

**A pattern is one line**
The owner: size the pictures to fit rather than wrap. A wrapped pattern read as two rows of a grid, and the round review's model missed the item at the break.
- `web/play/Board.tsx`: a row of pictures with a gap (What comes next, What is missing) shrinks its pictures to fit the width.

## 2026-12-22 (`claude/project-thread-kqgl36`)

**Spelling rounds for sounds with more than one spelling**
Asked: build the unbuilt spelling rounds as new-style templates, with the word list kept in `taxonomies`. Spell the word and Spelled right cover one spelling per sound; nothing asked which spelling a word takes (rain, day, cake).
- `src/flashtap/templates/families/spelling_patterns.py` (**new**): `flashtap.spelling_pattern@1`. A word is said and the learner taps its spelling among others that sound the same. Real words and homophones are never offered. No template is checked in.
- `src/flashtap/snapshots/`: **new** `spelling-words.csv` (`taxonomies`) and `spelling-words-provenance.json` (`learning-research`), pinned in `manifest.json`.
- `src/flashtap/templates/families/__init__.py`: registers the generator.
- `tests/unit/test_spelling_patterns.py` (**new**), `tests/_synthetic.py`, `tests/unit/test_templates.py`, `AGENTS.md`: 101 generators.

## 2026-12-22 (`fix/helpful-wrong-taps`)

**A wrong tap asks the question again and says how to work it out**
The owner: a general fix in code, so a wrong tap restates the question and prods in the right direction ("No, not 4." helps nobody).
- `src/flashtap/templates/nudges.py` (**new**): a bare "No …" line is followed by the round's question and a nudge for that kind. A line that already explains is left as written.
- `native_body.py`, `runtime.py`: applied to learners' rounds and template rounds alike; `rounds.py`: and to the kinds built in code, clocks included.
- A restated question drops "Look quickly!" and a cue word said on its own (review findings on PR 252).
- New nudge lines need voice clips: run `flashtap voice build` after deploying.
- `tests/unit/test_nudges.py` (**new**), exact-line expectations and `tests/fixtures/player-journey.json` updated.

## 2026-12-22 (board games and explanations)

**Board games can be played, `explain` answers are judged, unmarked answers are not misses**
Asked: fix the components for board games and explanations.
- `src/flashtap/templates/api.py`, `server/app.py`: **new** `POST /api/v1/templates/{id}/play`, one step of a `game_engine` round, replayed from the round's seed (nothing is kept on the server).
- `web/play/TemplateBoard.tsx` (`onPlay`), `src/api.ts`, the three screens: the game board is no longer read-only.
- `src/flashtap/templates/judge.py` (**new**), `templates/track_b_mep/__init__.py`: the rubric marker has strata-models' `judge-text` role. A round the judge cannot settle offers "Skip this one", and a noted answer asks for no rating. A reply is kept in the data folder (`judge/`, pruned after 30 days; it quotes the answer), so the board's check and a later logged attempt agree, restarts included.
- `web/play/TemplateBoard.tsx`: an open question ("answered") or an answer the judge could not mark ("review") is no longer a try or a logged miss.
- `web/openapi.json`, `src/api.generated.ts`; tests `tests/unit/test_templates_play_and_judge.py`, `tests/integration/test_templates_play.py` (**new**), `web/tests/integration/TemplateBoard.test.tsx`, `web/tests/utils/game-round.json` (**new**).
- Corrects the entry below: games and the judge are now wired; ink recordings are still not.

## 2026-12-22 (`fix/template-round-pictures`)

**Template rounds draw pictures again**
Asked: fix the live templates until they pass review. The round review found tiles printing picture names ("large-orange-diamond"): a generator names pictures without their set, and only learners' rounds put it back.
- `src/flashtap/templates/native_body.py` (`as_learners_see`), `runtime.py` (`built_round_to_api`): a built-in kind's template round takes its pictures, shown row, display, captions and plates from the same conversion as the learner's round.
- `web/play/TemplateBoard.tsx`: draws a tile's group and plates.
- `tests/unit/test_template_pictures.py` (**new**). Draft templates with no built-in kind (the maths boards, Track B) are unchanged.

## 2026-12-22 (`claude/project-thread-fmni22`)

**Twenty more `strata.maths` generators, with their board feedback**
Asked: add the 20 new generators to Flashtap as draft round templates, and wire what strata-python says about a marked round. #243 (zero templates in Git) landed first, so no template is checked in: the drafts are saved into a database with `flashtap templates save --file`.
- `pyproject.toml`, `uv.lock`: `strata-python>=1.0.23`, so all 41 `strata.maths.*@1` generators are registered. `web/package.json`: `strata-react ^3.2.1`.
- `src/flashtap/templates/feedback.py` (**new**), `runtime.py`, `api.py`: `/templates/{id}/check` takes `attempt` and answers with `message`, `item_statuses`, `item_messages`, `highlight`, `demo` and `act_out` (a story, from the second miss).
- `src/flashtap/learners/store.py`: an open calendar answer is redacted before it is logged.
- `runtime.py`: a `strata.maths` round is sent without its `answer` (review: it could be read before trying).
- `web/play/TemplateBoard.tsx`, the three screens that check a template, `web/openapi.json`, `web/src/api.generated.ts`: every `strata-react` MEP board is drawn (before, only the nine slot kinds; the rest fell back to a text box), and shows the feedback.
- `tests/_synthetic.py`: a synthetic template for each new generator. `tests/unit/test_templates_mep_feedback.py` (**new**), `test_templates_mep_maths.py`, `test_templates.py`, `web/tests/integration/TemplateBoard.test.tsx`.
- `src/flashtap/cli.py`: `templates capabilities` and `verify` write UTF-8 (the new schemas' minus sign broke a Windows console).
- Not wired: stepping a `game_engine` game (no route, so its board is read-only), a judge for `explain` rubric questions, ink recordings.

## 2026-12-22 (`claude/flashtap-trial-lifecycle`)

**WIP-capped, easiest-first `trial` canary lifecycle (`utility@63`, `Attempt.trial`, and `/kinds` queue UI on `strata-react` v3.1.0)**
Implements the automated review, WIP-capped trial lifecycle, and canary promotion flow from `review-and-trial.md`, keeping `utility@1..62` strictly frozen for historical replay and isolating trial rounds from BKT mastery, stairs, misconceptions, ratings, and pathway bands.
- `src/flashtap/learners/models.py`, `src/flashtap/migrations/20261222_b069099188b3_add_trial_flag_to_attempts.py` (**new**): added `Attempt.trial: bool` (`server_default=false()`, linear migration off `ae15bd7c10e8`, checked on SQLite and Postgres).
- `src/flashtap/learners/evidence.py`, `src/flashtap/learners/misconceptions.py`, `src/flashtap/learners/report.py`, `src/flashtap/engine/model.py`, `src/flashtap/learners/store.py`: isolated `trial=True` attempts from `judge`, `Knowledge.observe`, misconception tallies, `skill_reports`, `ratings(..., include_trial=False)` preference updates, and `shared.log_answer`; derived `Attempt.trial` server-side from the logged decision rationale and routed live refinements through template judging instead of legacy `rounds.generate`.
- `src/flashtap/settings.py`: added configurable `trial_max_active` (default `4`) and `trial_max_per_band` (default `2`).
- `src/flashtap/templates/runtime.py`, `src/flashtap/templates/trials.py` (**new**): propagated `trial_version`/`trial_meta` on `RuntimeTemplate` and added `load_trial_runtime_template`; implemented `review_provenance_of`, strictly anonymized `build_refinement_brief` (zero learner/session/event IDs or nicknames), `list_trial_queue`, `rotate_trial_slots` (easiest-first `live` refinements then unpublished `B0 -> B7`, ahead-of-band direct-T2 fallback), `active_trial_snapshots`, `observe_trial_attempt`, `observe_trial_rating`, and `record_trial_runtime_error` with auto-promote (publish-mode verify + `prior_live_version` + slot rotation) and auto-quarantine (anonymized brief + slot rotation).
- `src/flashtap/engine/policy.py`, `src/flashtap/engine/template_policy.py`, `src/flashtap/engine/sessions.py`, `src/flashtap/engine/replay.py`: added `utility@63` (`Why.TRIAL_CALIBRATION`, `Why.TRIAL_RAMP`, `TrialSlotSnapshot`, `Config.trial_*`, `Past.trials`) with sitting safeguards (never first round, max 1 trial per sitting, never when frustrated, ~12% T1 / ~22% T2 exposure) and deterministic replay; kept `utility@1..62` strictly frozen; forced template round building for trial decisions and hooked build failures into `record_trial_runtime_error`.
- `src/flashtap/templates/api.py`, `src/flashtap/server/app.py`, `web/openapi.json`, `web/src/api.generated.ts`: surfaced `trial_version`/`trial_meta` on `TemplateSummary`, added `GET /api/v1/templates/trials`, `POST /api/v1/templates/trials/rotate`, `POST /api/v1/templates/{id}/trial`, `/trial/promote`, `/trial/quarantine`, and `/rollback`, wired session-start slot rotation/snapshotting and attempt/rating telemetry hooks, and regenerated OpenAPI/TS types.
- `web/package.json`, `web/package-lock.json`: upgraded `strata-react` to `^3.1.0`.
- `web/src/api.ts`, `web/src/screens/KindsScreen.tsx`, `web/src/screens/KindScreen.tsx`, `web/src/mocks/{fixtures,templates,handlers}.ts`, `web/stories/kinds.stories.tsx`, `web/tests/integration/KindsScreen.test.tsx`: added `<TemplateTrialQueue>`, `Show=trial` filter, provenance badges, live refinement `Trial vN` pills, full `TemplatePublishPanel` trial/rollback actions (removing the `#240` `'trial' -> 'draft'` cast), legacy `Kind` provenance badge and 1-click rollback, `CanaryTrials` story/baselines, and integration tests.
- `tests/unit/test_template_trials.py` (**new**), `tests/unit/test_engine.py`, `tests/unit/test_server.py`, `tests/fixtures/player-journey.json`: updated policy-version expectations (`utility@63`) and added unit tests covering trial isolation, frozen `utility@62`, safeguards, exposure rates, replay, WIP caps, easiest-first rotation, ahead-of-band direct-T2, live refinement judging/serving, auto-promote/rollback, auto-quarantine tripwires, PII-free refinement briefs, and HTTP routes.

## 2026-12-22 (`claude/overlays-api`)

**Overlay HTTP API (`/api/v1/overlays/*`) for `TemplateOverlay` authoring, verification, and publishing**
Exposes Flashtap's DB-backed `OverlayStore` over HTTP so `strata-agent`'s `story` and `lesson` kinds (and human reviewers) can list, inspect, verify, idempotently submit drafts, and publish overlays without touching Git packs (`docs/tech/code/learning-architecture/review-and-trial.md` §7).
- `src/flashtap/templates/overlays_api.py` (**new**): added typed DTOs (`OverlaySummary`, `OverlayVersionOut`, `OverlayDetail`, `VerifyOverlayIn`, `SaveOverlayVersionIn`, `SaveOverlayVersionOut`, `PublishOverlayIn`, `PublishOverlayOut`), `OverlayConflictError`, raw `story` / `spoken_lesson` coercion into `TemplateOverlay`, `verify_overlay`-gated draft saves with `idempotency_key` / `(author, author_run_id, content_hash)` deduplication and 3-attempt concurrency retry, and publish-mode verification + `input_snapshots` live manifest pinning.
- `src/flashtap/server/app.py`: mounted `add_overlay_routes` (`GET /api/v1/overlays`, `GET /api/v1/overlays/{overlay_id}`, `POST /api/v1/overlays/verify`, `POST /api/v1/overlays/{overlay_id}/versions`, `POST /api/v1/overlays/{overlay_id}/publish`).
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated OpenAPI schema and TypeScript types.
- `tests/unit/test_overlays_api.py` (**new**): unit and TestClient coverage for listing/filtering, detail, verify (envelope + raw + invalid), draft saving (envelope + raw story + raw lesson + idempotency + 409 conflict + kind/id mismatch), and publish-mode gating + snapshot pinning.
- `AGENTS.md`: noted `/api/v1/overlays/*` alongside `/api/v1/templates/*`.

## 2026-12-22 (`claude/export-include-drafts`)

**Full-inventory portable export/import (`--include-drafts`) and `round_status` live-status preservation on seed (`strata-python` v1.0.20)**
Upgrades `strata-python` to `>=1.0.20,<2`, adds the additive Alembic migration for `trial_version`/`trial_meta` on `round_templates` and `template_overlays`, regenerates `web/openapi.json` and `web/src/api.generated.ts`, and extends `flashtap templates export` / `import` to round-trip the complete DB catalog (both `live` and `draft`/`reviewed` templates and overlays plus `input_snapshots`) without auto-publishing drafts, while keeping default `export` strictly `live`-only and compatible with the Cloudflare Worker release schema.
- `pyproject.toml`, `uv.lock`: bumped `strata-python` pin to `>=1.0.20,<2`.
- `src/flashtap/migrations/*_add_trial_columns_to_round_templates_and_template_overlays.py`: additive migration adding nullable `trial_version` and `trial_meta` columns to `round_templates` and `template_overlays` (matching `strata-python` 1.0.20).
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated for `strata-python` 1.0.20's trial endpoints and optional `trial_version`/`trial_meta`/`trial` fields.
- `web/src/screens/KindScreen.tsx`, `web/src/mocks/templates.ts`, `web/tests/integration/KindsScreen.test.tsx`: narrowed `'trial'` to `'draft'` for `strata-react`'s `TemplatePublishPanel` until trial UI lands, updated mock `TemplateSummary` fixtures with `trial_version`/`trial_meta`, and added a `'trial'` rendering test.
- `src/flashtap/templates/export.py`: delegated both `export_release_bundle(..., include_drafts=False)` and `import_release_bundle(...)` directly to `strata_python.templates.export` with `OverlayStore` and overlay-aware `verify_fn`.
- `src/flashtap/cli.py`: added `--include-drafts` to `flashtap templates export` and surfaced overlay import counts and failure exit codes in `flashtap templates import`.
- `src/flashtap/templates/seed.py`: `seed_database()` preserves pre-existing `round_status.status == "live"` rows by promoting matching newly seeded `round_templates` rows to `live` without mutating `round_status` or existing `round_templates`.
- `tests/unit/test_templates.py`, `tests/unit/test_template_overlays.py`: covered live-only vs `--include-drafts` export/import status preservation, overlay counts, CLI flags, and `round_status` live migration on seed.

## 2026-12-21 (`claude/mep-maths-wave2-templates`)

**Track B Part 2 Wave 2: 21 DB-backed MEP maths `RoundTemplate`s wired to `strata_python.maths` (`strata-python` v1.0.18)**
Wires the 12 Wave 2 shared `strata.maths.*@1` generators (`number_grid`, `place_value`, `number_order`, `classification`, `branching_arrows`, `missing_digit`, `measurement_conversion`, `roman_numerals`, `factor_list`, `prime_list`, `shape_properties`, `fold_lines`) into `src/flashtap/templates/track_b_mep/` as draft `RoundTemplate` definitions, bringing the catalog from 9 to 21 templates. Supersedes the earlier 9-template (`strata-python` v1.0.15) entry below.
- `src/flashtap/templates/track_b_mep/__init__.py`: added all 12 Wave 2 generator registrations and draft `RoundTemplate` definitions (`width=4` on `missing_digit` step 2 as required by `use_all_digits=True`); because `src/flashtap/curriculum/bundle.json` currently stops at `L2.1`, `measurement_conversion`, `factor_list`, and `prime_list` link to the closest existing canonical skills (noted inline).
- `tests/unit/test_templates_mep_maths.py`: updated assertions from 9 to 21 templates across registration, uniqueness, catalogued icon checks, `verify_template(..., mode="draft", seeds=200)` with 0 errors, idempotent `seed_mep_maths()`, and `flashtap templates seed --native-only --mep-maths`.
- `AGENTS.md`: updated `strata.maths.*@1` generator count from 9 to 21 (80 total generators currently registered across `default_registry()`).

## 2026-12-21 (`claude/templates-phase4a-web`)

**Phase 4A-2: Typed display payloads, `Board` / `PlayScreen` / `ReviewRoundScreen` template decoupling, and `/kinds` verify-gated Publish workflow**
Eliminates hardcoded `round.mode` display switches and magic string separators (`' | '`, `\u2003\u2003`, `\u2003\u2003\u2003`, `❌`, `'  '`) from `web/play/Board.tsx` in favor of typed backend payloads (`Round.display`, `Option.group`, `Option.plates`). Adds `TemplateBoard` (reusing `Board` for `option_match`/`arrangement_match` and rendering `strata-react@2.7.4`'s `NumberPyramid` for `verifier_check`), wires `template_round` through `PlayScreen` and `?template=` through `ReviewRoundScreen`, adds `POST /api/v1/templates/{template_id}/status`, and updates `/kinds` and `/kinds/:mode` to list DB-backed templates, show immutable revisions and `review_summary`, gate Publish on `verify` (`mode="publish"`), and sync legacy `live`/`draft` toggles with matching `round_templates` rows.
- `src/flashtap/mechanics.py`, `src/flashtap/kinds/__init__.py`, `src/flashtap/rounds.py`: added `TileGroup`, `TakeAwayItem`, `TakeAwayDisplay`, `RowsDisplay`, `PictureRowDisplay`, `GroupsDisplay`, `SentenceDisplay`, and discriminated `RoundDisplay`; added `Option.group`, `Option.plates`, `Body.display`, and `Round.display`.
- `src/flashtap/kinds/{calculation,choose,counting,early,fractions,phonics,position,quantity}.py`: populated typed `group`, `plates`, and `display` payloads while keeping legacy `show`/`picture` strings untouched for parity.
- `src/flashtap/templates/api.py`, `src/flashtap/server/app.py`: added `StatusIn` (`"draft" | "retired"`), `set_template_status`, and `POST /api/v1/templates/{template_id}/status`; regenerated `web/openapi.json` and `web/src/api.generated.ts`.
- `web/package.json`, `web/package-lock.json`: upgraded `strata-react` to `2.7.4` (`NumberPyramid`).
- `web/play/round.ts`, `web/play/Board.tsx`, `web/play/index.ts`, `web/play/TemplateBoard.tsx` (**new**): widened `FirstAnswer` with `{ response }`; removed `GROUP_TILES`, `ROW_KINDS`, `SHARE_GAP`, `SPREAD`, `GONE`, `KINDS_GAP`, and `round.mode` display switches from `Board.tsx` (keeping opaque `talk.opening(round.mode)`); added `TemplateBoard` and `templateRoundToRound` (`NumberPyramid` + `verifier_check` fallback + `useVerifierTurn`).
- `web/src/api.ts`, `web/src/mocks/fixtures.ts`, `web/src/mocks/handlers.ts`, `web/src/mocks/templates.ts` (**new**): widened `OfferOut` and `Next` with `template_round`, added `/api/v1/templates*` client methods/keys/MSW handlers (default empty `mock.templates`), and added typed `display`/`group`/`plates` payloads to mock round fixtures.
- `web/src/screens/PlayScreen.tsx`, `web/src/screens/ReviewRoundScreen.tsx`: rendered `d.template_round` via `<TemplateBoard>` in `PlayScreen` (recording `snapshots` and `first_answer.response` on both `round` and `choice` decisions) and added `?template=&version=&seed=&level=` support in `ReviewRoundScreen`.
- `web/src/screens/KindsScreen.tsx`, `web/src/screens/KindScreen.tsx`: added DB templates table on `/kinds` (hidden when empty), DB-only template review view on `/kinds/:id`, immutable revisions + `review_summary` panel, `Verify vN for publish` (`mode="publish"`), verify-gated Publish, `Back to draft` / `Retire`, and synced status updates on legacy kinds backed by `round_templates`.
- `tests/unit/test_phase4a_templates.py`, `web/tests/integration/TemplateBoard.test.tsx` (**new**), `web/tests/integration/KindsScreen.test.tsx`, `web/tests/integration/ReviewRoundScreen.test.tsx`: added tests for `POST /api/v1/templates/{id}/status`, typed `display`/`group`/`plates`, `TemplateBoard` (`option_match`, `arrangement_match`, `NumberPyramid`, fallback, error/retry/miss/left), `PlayScreen` `template_round`, `ReviewRoundScreen` `?template=`, `/kinds` DB template listing/filtering/error resilience, and `/kinds/:id` verify-gated Publish and synced legacy toggles.
- Review fixes (CodeRabbit `6445200822`) and fixture updates: added `TemplateRoundOut.candidate_key` and submitted it from `PlayScreen.recordTemplate` so dynamic multi-skill template attempts match logged decisions; enforced last-live template protection in `set_template_status` and added atomic `sync_legacy` paired updates with rollback restoration in `publish_version` / `set_template_status` (wired through `server/app.py`, `api.ts`, and `KindScreen.tsx`); added `normalizeRound` in `web/src/reserve.ts` for pre-upgrade offline rounds; mapped visual stimulus keys in `templateRoundToRound` and added interactive `verifier_check` renderers (`SetClock`, `ChartBuilder`, `StampGrid`, `StepSequencer`, `ColourMixer`, `BeatTap`) in `TemplateBoard.tsx`; fixed pending-check unmount finalization, early `answered_at` capture, and disabled edits while checking in `useVerifierTurn` / `PyramidView`; keyed `Kind`/`TemplateKind` and `useTemplateVerify` by template id+version and gated legacy status actions on `/api/v1/templates` readiness with Retry on error; regenerated `tests/fixtures/spec-parity.json` and `tests/fixtures/player-journey.json` for the new nullable `display`/`group`/`plates` fields (verified 0 semantic diffs); updated `tests/unit/test_phase4a_templates.py`, `web/tests/integration/reserve.test.ts`, `web/tests/integration/TemplateBoard.test.tsx`, and `web/tests/integration/KindsScreen.test.tsx`.
- Review fixes (`strata-agent[bot]` `6445693895`): reset `leftRef.current = false` on effect mount in `useVerifierTurn` (fixes `<StrictMode>` premature `'left'` finalization on a non-final wrong try); unmounted `BeatTap` once `turn.over !== null` in `BeatTapVerifier` so a finished round cannot be flipped to `'missed'`; added `r.level` to `TemplateBoard`'s key in `ReviewRoundScreen.tsx`; removed orphan `SHARE_GAP` comment in `Board.tsx`; aligned mock publish refusal status in `handlers.ts` to `400` matching `server/app.py`; passed `display` directly into `_pick_number` in `kinds/calculation.py` (dropping local `dataclasses.replace`); strengthened typed-display parity assertions in `tests/unit/test_phase4a_templates.py`; wrapped `TemplateBoard` retry test in `<StrictMode>`. (Left CodeRabbit #9 fail-safe `publishBlocked` when `/api/v1/templates` fails; `fixtures.ts` already populates `display` on all 11 display-bearing modes.)
- CI timeout fixes: removed `-n auto` from the `RUN_FULL_SWEEP=1` `test_voice.py` step in `.github/workflows/unit.yml` so the single file-locked two-million-round sweep (`tests/conftest.py::_shared`) runs serially without xdist worker overhead or lock contention; added `@pytest.mark.timeout(600)` to `tests/unit/test_engine.py::test_on_simulated_learners_the_engine_predicts_held_out_answers_better_than_the_rule` (matching `test_learned.py`) to prevent Windows `thread`-timeout worker kills under coverage + xdist contention.

## 2026-12-21 (`claude/templates-phase4a`)

**Phase 4A-1: Engine decoupling (`utility@62`), DB-backed template runtime, and pinned `strata-agent` CLI / review-kit contract**
Moves `utility@62` onto DB template metadata (`round_templates` / `round_template_versions`) and `(template_id, target_skill)` candidate/stair keys via `strata_python.recommend` while keeping `utility@1..61` strictly frozen for historical replay. Enables runtime serving and server-side `Verdict` checking for DB-backed templates (including Track B and `verifier_check` MEP maths templates), adds the pinned `kinds kit --template/--template-file`, `kinds sources --template-file`/DB fallback, and `templates save` CLI contract for Phase 4B (`strata-agent`), and adds headless render checks to `web/scripts/review-shots.mjs` per `verification.md` §3.
- `src/flashtap/templates/runtime.py` (**new**): `candidate_key` / `split_candidate_key`, `RuntimeTemplate`, `load_runtime_templates`, cached `fallback_runtime_templates`, `expand_candidates`, `build_template_round`, `check_template_response`, `blind_built_round`, `built_round_to_api`, `TemplateRoundOut`, `TemplateCheckIn`/`TemplateCheckOut`.
- `src/flashtap/engine/template_policy.py` (**new**): `utility@62+` scheduler reading canonical skills, `transfer_for`, `area`, `scheduling` (`band_override`, `wait_on_skills`, `requires_audio_clips`), and `steps` purely from DB templates via `strata_python.recommend`.
- `pyproject.toml`: added `template_policy` to the `S311` per-file lint ignores (deterministic seeded RNG).
- `src/flashtap/migrations/20261221_817540da053d_record_input_snapshots_on_attempts_and_.py` (**new**): Alembic revision adding nullable `snapshots` JSON columns on `attempts` and `decisions`.
- `src/flashtap/engine/{model,policy,replay,sessions,shared,appraisal,compare,learned,simulate}.py`, `src/flashtap/learners/{models,store}.py`, `src/flashtap/player/journey.py`: added nullable `snapshots` JSON column on `attempts`/`decisions`, widened `Candidate`/`Offer`/`Choice` `mode` to `str` with `template_id`/`target_skill`/`group`/`snapshots`, widened `seen` feature dicts to `str` keys, bumped `POLICY.version` to `62` while keeping `utility@1..61` frozen, added DB-backed template attempt ingestion/judging/decision matching (`first_answer.response` and `snapshots`), passed `target_skill`/pinned `snapshot_hashes` through session serving and replay, reported DB template version changes in `replay`, plumbed runtime catalogs through `learned.rows_from`/`rows_of`, and updated `sessions` to serve DB-only templates via `TemplateRoundOut` (with clamped `tries` for `option_match`) and preserve empty live DB template snapshots.
- `src/flashtap/templates/seed.py`: added `PACK_SKILL_ALIASES`/`pack_skill`, preserved `step.choices`, populated scheduler metadata (`area`, `wait_on_skills` excluding all template skills, `band_override`, `requires_audio_clips`) without modifying `src/flashtap/templates/families/`, loaded pinned snapshot payloads by hash in `build_verification_context`, and upgraded migration-authored templates in `seed_database`.
- `src/flashtap/templates/api.py`, `src/flashtap/server/app.py`, `src/flashtap/templates/__init__.py`: added `GET /api/v1/templates/{id}/versions`, `GET /api/v1/templates/{id}/round`, and `POST /api/v1/templates/{id}/check`; preserved empty DB live snapshots in `POST /api/v1/sessions`; regenerated `web/openapi.json` and `web/src/api.generated.ts`.
- `src/flashtap/reviewkit.py`, `src/flashtap/kitsources.py`, `src/flashtap/cli.py`: added `kinds kit --template <id>@<version>` / `--template-file <path.json>` (merging generator + step params in dossier), `kinds sources --template-file <path.json>` with DB fallback for non-`Mode` IDs, and `templates save --file <path.json>`.
- `web/scripts/review-shots.mjs`, `web/src/screens/PlayScreen.tsx`, `web/tests/integration/PlayScreen.test.tsx`: added headless render checks (zero-size/failed `<img>`/`<svg>`, viewport/container clipping, overlapping non-clipped hit targets, unclickable `Hotspots` regions, console/page errors, and caught `ROUND_LOAD_FAILED` round loads) emitting `<kit>/render-report.json`; widened `modeLabel` to accept `string` safely for widened `AttemptIn.mode` with 100% branch coverage.
- `tests/unit/test_phase4a_templates.py` (**new**), `tests/unit/{test_engine,test_learned,test_learners,test_mistakes,test_server,test_slow}.py`, `tests/fixtures/player-journey.json`: updated policy-version assertions to `utility@62`, updated `is Mode.X` identity assertions to `==`, updated `FirstAnswer` validation message assertion in `test_learners.py`, updated `test_learned.py` play-off sample to 10 learners with timeout, and added tests covering `utility@62`, dynamic stairs, N:M `transfer_for`, `verifier_check`, DB-only attempt recording, pinned snapshots, `seed_database` upgrades, `learned.rows_of` with DB/dynamic templates, review-kit, `kitsources`, CLI, and HTTP routes.

## 2026-12-21 (`claude/player-template-releases`)

**Phase 5D: D1 template release bundles and R2-backed Etch assets in the Cloudflare Worker player**
Extends the thin player under `player/` to accept, store, activate, and serve immutable portable release bundles matching `src/flashtap/templates/export.py` (`release.json`) and R2-backed Etch SVG/PNG assets (`etch_assets[].r2_key`) while keeping all existing learner, journey, clip, and activity routes backward-compatible.
- `player/migrations/0002_template_releases.sql` (**new**): adds `template_releases`, single-slot `active_template_release` (`CHECK (slot = 1)`), indexed `release_templates`, and indexed `release_snapshots` tables.
- `player/src/releases.ts` (**new**): strict validation matching `export.py`'s `release.json` shape (`isValidReleaseId` rejecting reserved `latest`, `parseRelease`, canonical JSON sorting safe against `__proto__` keys), strict `etch/*.{svg,png}` key validation and percent-decoding (`isValidAssetKey`, `decodeAssetKey`), upload Content-Type validation (`resolveUploadContentType`), and immutable/security header builder (`assetHeaders`: `Cache-Control: public, max-age=31536000, immutable`, `X-Content-Type-Options: nosniff`, sandboxed CSP on SVG).
- `player/src/worker.ts`, `player/wrangler.toml`: adds `ADMIN_TOKEN`-authenticated `PUT /admin/releases/:release_id` (atomic idempotent insert in D1 with 409 on conflicting immutable content and optional `?activate=1|true`), `POST /admin/releases/:release_id/activate`, `POST /admin/assets/missing`, and `PUT /admin/assets/:key`; adds public read routes `GET /api/releases/latest` (`no-store`), `GET /api/releases/:release_id` (immutable), and `GET /assets/:key`; adds `"/assets/*"` to `run_worker_first` in `wrangler.toml`.
- `player/tests/releases.test.ts` (**new**), `player/tests/fixtures.ts` (**new**), `player/tests/worker.test.ts`: unit and Miniflare/workerd integration tests covering D1 migration constraints, auth, release validation/idempotency/conflict/race safety/activation, `If-None-Match`/`304`, missing-asset diffing, immutable R2 asset create-if-absent/idempotency/conflict/retrieval/security headers/traversal rejection, `env.ASSETS` fallthrough for Vite page bundles under `/assets/*`, and backward compatibility of all existing routes.
- Review fixes (`strata-agent[bot]` review of `4ee47c5c`): fell through to `env.ASSETS.fetch(req)` for non-R2 paths under `/assets/*` so Vite-built JS/CSS bundles are not shadowed (keeping `etch/`, `clips/`, traversal, and `%`-encoded probes blocked at 404); made `PUT /admin/assets/:key` immutable via atomic `onlyIf: { etagDoesNotMatch: '*' }` + SHA-256 `customMetadata` (`200` on identical bytes, `409` on conflict, including fallback hashing for legacy objects without metadata); dropped contradictory `ETag` from `GET /api/releases/latest` (`no-store`) and honoured `If-None-Match` (`304`) on `GET /api/releases/:release_id`; updated comments in `0002_template_releases.sql` and `releases.ts` to reference `docs/player.md`; moved `sampleRelease` into `player/tests/fixtures.ts` so Vitest runs each suite once.

## 2026-12-21 (`claude/templates-track-a-wave3`)

**Track A Wave 3: migrate all 141 remaining non-story/non-lesson modes onto native templates (262 native total; only 78 deferred story/lesson modes remain on `flashtap.legacy@1`)**
Completes Track A migration across three disjoint slices, reusing existing Wave 2 generators for all 67 variant/transfer twins and adding 13 cohesive native generators for `choose`, `er_words`, `opposites`, `print_concepts`, `spelling`, `phonics`, `phase4`, `start_sounds`, and `th_sounds`. All 141 modes pass seed-for-seed `check_parity(..., seeds=PARITY_SEEDS, check_reasons=True)` with 0 mismatches; 140/141 pass `verify_template(..., mode="draft", seeds=200)` with 0 errors and 0 warnings (see `same_or_more` below).
- `src/flashtap/templates/families/wave3_twins.py` (**new**, 67 modes, 0 new generators), plus minimal backward-compatible `Literal`/dispatch extensions in `charts_dates_timekeeping.py`, `fractions_measures_space.py`, and `maths_early_place.py`: reuses existing Wave 2 generators (`flashtap.dates@1`, `timekeeping@1` incl. `day_order`, `fraction_shape@1`, `fair_share@1`, `measure_pick@1`, `money_pick@1`, `solid_pick@1`, `turn_pick@1`, `pattern_next@1`, `row_position@1`, `calculation@1`, `counting_sequence@1`, `early_quantity@1`, `equations@1`, `arrangement_maths@1` incl. box sorts and `sort_sounds`) without duplicating generators or changing existing Wave 2 `BUILDERS`/`GENERATORS`.
  - Pre-existing verifier finding surfaced (not altered here to preserve legacy parity): `early.same_or_more` (`src/flashtap/kinds/early.py`) chooses `"same"` with probability `0.65` in fixed slot 1 (`("top", "same", "bottom")`), causing `DIST_SLOT_BIAS` at `/steps/1` (`0.630 > 0.483`). Rebalance in a follow-up with a `rounds.py` version bump.
- `src/flashtap/templates/families/wave3_choose_literacy.py` (**new**, 20 modes, 6 generators): `flashtap.choose@1` (12 modes incl. `small_letters`), `flashtap.er_words@1` (2), `flashtap.opposites@1` (2), `flashtap.print_concepts@1` (2), `flashtap.spelling_build@1` (`spell_word`, `sequence`/`arrangement_match`), and `flashtap.spelling_choice@1` (`spelled_right`).
- `src/flashtap/templates/families/wave3_phonics.py` (**new**, 54 modes, 7 generators): `flashtap.phonics_blend@1` (12), `flashtap.phonics_letters@1` (7), `flashtap.phonics_words@1` (4), `flashtap.phonics_group@1` (10, replacing the `rounds.py` digraph/vowel/robot lambdas), `flashtap.phonics_robot@1` (11), `flashtap.phase4@1` (6), and `flashtap.digraph_pair@1` (`oo_sound`, `same_oo`, `th_sound`, `same_th`).
- `src/flashtap/templates/families/wave3.py` (**new**), `__init__.py`, `src/flashtap/templates/registry.py`: aggregates `WAVE3_GENERATORS` (13) and `WAVE3_BUILDERS` (141) into `ALL_GENERATORS` (48) and `ALL_BUILDERS` (251; 262 `NATIVE_BUILDERS` total, 67 registered generators total).
- `tests/unit/test_templates_wave3_twins.py`, `test_templates_wave3_choose_literacy.py`, `test_templates_wave3_phonics.py`, `test_templates_wave3.py` (**new**), `tests/unit/test_templates.py`: per-slice verification/parity tests plus Wave 3 completeness checks asserting 262 native modes, 67 unique generators, and 0 non-story/non-lesson modes left on `flashtap.legacy@1`.
- `AGENTS.md`: updated generator and native mode counts.
- Review fix (CodeRabbit `5002299997`): preserved non-asset Unicode event glyphs for `day_order` in `stimulus["piece_pictures"]` (matching `option_pictures` convention in `maths_early_place.py` and `wave3_choose_literacy.py`) while keeping prefixed asset IDs (`noto:alarm-clock`) in `BuiltPiece.picture`, with parity/assertion coverage in `tests/unit/test_templates_wave3_twins.py`.

## 2026-12-21 (`track-b-mep-maths`)

**Track B Part 2: 9 DB-backed MEP maths `RoundTemplate`s wired to `strata_python.maths` (`strata-python` v1.0.15)**
Adds `src/flashtap/templates/track_b_mep/` registering all nine shared `strata.maths.*@1` generators (`number_pyramid`, `bar_model_missing`, `fact_family_add_sub`, `column_addition`, `missing_equation`, `comparison_signs`, `number_sequence`, `operation_chain`, `fraction_shading`) with canonical `learning-research` skill IDs from `bundle.json` and zero duplicated maths engines in Flashtap.
- `pyproject.toml`, `uv.lock`: bumped `strata-python[db]` to `>=1.0.15,<2`.
- `src/flashtap/templates/track_b_mep/__init__.py` (**new**): `build_mep_maths_templates()`, `register_mep_generators()`, and idempotent `seed_mep_maths(engine)`.
- `src/flashtap/templates/registry.py`: registered `strata.maths.*@1` generators via `register_mep_generators(reg)`.
- `tests/unit/test_templates_mep_maths.py` (**new**), `tests/unit/test_templates.py`: verifies all 9 MEP maths templates pass `verify_template(..., mode="draft", seeds=200)` with 0 errors and idempotent DB seeding.
- `AGENTS.md`: documented `src/flashtap/templates/track_b_mep/`.

## 2026-12-21 (`etch-pilot`)

**Etch pilot verifies exact names, SVG digests and PNG bytes for all 192 picture refs**

The first-stage Flashtap→Etch slice proves the real shared-client inventory and byte/metadata boundary before
template export or replay. It preserves the lexical word separately from the exact public Etch name and never
silently selects a missing picture's closest match.

- `src/flashtap/etch_pilot.py` (**new**): typed 71 level-0 + 121 later inventory using 175 catalogue names and 17
  exact Etch seed names, retaining raw refs only as provenance. Sequential shared `EtchClient` requests check every
  name/look/kind/spec, SVG SHA-256 and independently hashed requested-size PNG, continuing to report every failure.
- `tests/unit/test_etch_pilot.py`, `tests/integration/test_etch_pilot_service.py` (**new**): 44 inventory, loopback
  and byte-error tests; the real Etch importer, native renderer and temporary SQLite backend verify all 192 assets
  over metadata/SVG/PNG requests, with exact installed-seed mappings and no personal learner data.
- `tests/fixtures/etch-noto-icons.json`, `tests/fixtures/README.md` (**new**): exact used public Noto SVG subset,
  reproducible source and Apache-2.0 licensing notes.
- `pyproject.toml`, `uv.lock`: pinned development/test Etch at 66bd57c1e3c734606c31655ec0bb1afba7503152, with its
  real native renderer and main's released shared client 1.0.14 from the earlier upstream slice. Latest main
  advances it to 1.0.15 in the same bounded range, retaining `<2` and the deliberate client override. **Correction:** the
  original git client pin is removed; no guessed `EtchAssetSnapshots` API is
  imported and no alternate template writer is introduced.
- `src/flashtap/migrations/20261221_3ea36fde8296_record_the_story_judge_preset.py` (**new**): retained auxiliary
  migration, revised as a no-op descendant because upstream `149662db0048` now owns `judge_preset`; no duplicate add
  or drop and no model change.
- `docs/etch-pilot.md` (**new**), `README.md`, `tests/unit/README.md`, `tests/integration/README.md`: byte-only scope,
  exact sources, explicit base URL, real-service procedure and the remaining shared snapshot/template boundary.
- Coverage investigation: pristine `e421fc5`, with its freshly synced locked environment and without any pilot file,
  ran CI's `uv run pytest tests/unit -n auto --durations=15 --cov -q --cov-report=term-missing
  --cov-report=json`: **13,459 passed**, two pre-existing opt-in sweep skips, 132 missed statements and 122 partial
  branch arcs (3,722 total; branch data 0 means none missed), **98.83%** versus the unchanged 99.0% floor. The
  original locked `f9517f0` baseline likewise ran **13,165 passed** with the same two opt-in skips, 130 missed
  statements and 114 partial branch arcs, **98.60%**. The shortfall therefore already existed on main: it was not
  caused by the pilot, updating main or test concurrency.
- `tests/unit/test_public_validation_errors.py` (**new**): covers existing user-visible CLI refusal output, content
  reference and sound decoding checks, map/cardinality checks and lesson-claim derivation/card consistency, using
  the actual packs and public functions. These tests restore the missing gate coverage without excluding code,
  weakening the floor or removing tests; no template-generator or template-ownership source is changed.

## 2026-12-21 (`track-b-curriculum-templates`)

**Track B Part 1: 17 native `RoundTemplate`s and 8 reusable `Generator`s for unserved and diagnostic literacy, early maths, and science skills**
Covers zero-round literacy (`gpc_initial_clusters`, `gpc_final_clusters`, `read_sentences_fluently`), secondary/diagnostic literacy and early maths (`letters_identify` mirror confusables `b/d/p/q`, `sound_from_grapheme`, `last_number`, `one_to_one`, `forwards_backwards`), and all nine zero-round early science skills (`plant_parts`, `living_dead_never_alive` with `misc.science.fire_is_alive` trap, `animal_food_water`, `plants_need_water_light`, `human_body_and_senses`, `name_everyday_materials`, `early_push_pull`, `light_and_sound_early`, `weather_observation`). Story/comprehension overlays and `letter_formation` stay deferred per the learning architecture doc; `plant_parts` uses verified concept illustrations until `diagram:plant-parts` lands in `strata-etch`.
- `src/flashtap/templates/track_b/__init__.py`, `literacy.py`, `early_maths.py`, `science.py` (**new**): native `Generator`s (`flashtap.cluster_decode@1`, `flashtap.sentence_read@1`, `flashtap.mirror_letters@1`, `flashtap.grapheme_sound@1`, `flashtap.last_number_check@1`, `flashtap.one_to_one_check@1`, `flashtap.verbal_direction@1`, `flashtap.science_classify@1`), `build_track_b_templates()`, and idempotent `seed_track_b(engine)`.
- `src/flashtap/templates/registry.py`: registered `TRACK_B_GENERATORS` in `default_registry()` (zero overlap with Track A family files or `seed_database()` counts).
- `tests/unit/test_templates_track_b.py` (**new**): verifies all 17 templates pass `verify_template(..., mode="draft", seeds=200)` with zero errors, verifies every required scope skill ID and descriptive Etch icon, tests misconception trap reasons, and verifies idempotent DB seeding.
- `AGENTS.md`: documented `src/flashtap/templates/track_b/`.

## 2026-12-21 (`claude/templates-track-a`)

**Track A native template generators and builders for 28 existing modes (121 native total with Wave 2)**
Migrates four existing round families from `flashtap.legacy@1` onto native `strata_python.templates` `Generator`s with full `verify_template(..., seeds=200)` and seed-for-seed `check_parity` coverage (including stimulus, pictures, and exhaustive `Verdict` parity):
- `src/flashtap/templates/families/__init__.py`, `maps_cycles.py` (**new**): `flashtap.hotspot_map@1` (`find_country`, `find_continent`, `which_country`, `which_continent`; `check_hotspot`) and `flashtap.cycle_wheel@1` (`seasons_ring`, `life_ring`, `season_after`, `stage_after`; `check_cycle`).
- `src/flashtap/templates/families/clocks.py` (**new**): `flashtap.clock_set@1` (`set_hours`, `set_quarters`, `set_fives`, `station_hours`, `station_quarters`, `station_fives`) and `flashtap.clock_read@1` (`clock_hours`, `clock_quarters`, `clock_fives`, `read_hours`, `read_quarters`, `read_fives`).
- `src/flashtap/templates/families/experiments_paints.py` (**new**): `flashtap.experiment@1` (`predict_float`, `which_floats`; `strata_python.exercises.floats` + inline `generator.data`) and `flashtap.colour_mix@1` (`mix_colours`, `mix_makes`; inline `generator.data`, `mixer.mixes` omitted from stimulus).
- `src/flashtap/templates/families/builds_mirrors_rhythm.py` (**new**): `flashtap.chart_build@1` (`make_tally`, `make_pictogram`; `check_counts`), `flashtap.stamp_mirror@1` (`make_mirror`; `check_symmetry`/`mirror`), and `flashtap.step_rhythm@1` (`copy_rhythm`).
- `src/flashtap/templates/registry.py`, `src/flashtap/templates/seed.py`: registered all 9 new generators in `default_registry()` and wired all 28 new builders into `NATIVE_BUILDERS` (combined with Wave 2: 37 generators, 121 native modes).
- `tests/unit/test_templates_maps_cycles.py`, `test_templates_clocks.py`, `test_templates_experiments_paints.py`, `test_templates_builds_mirrors_rhythm.py` (**new**), `tests/unit/test_templates.py`, `tests/integration/test_templates_api.py`: full per-family verification, parity, and edge-branch tests; updated seed count assertions to `len(NATIVE_BUILDERS)`.
- `AGENTS.md`: updated template generator/mode counts.
- Review fixes (`strata-agent` review of `ca8e47a`): shared `scaffolding()` exported from `seed.py` (removed duplicate `_scaffolding` helpers across all 4 family modules); mapped `ChartBuildGenerator` and `StampMirrorGenerator` wrong-answer `Verdict.reason` values onto legacy `flashtap.distractors` constants (`GATES_COUNTED`, `NEAR_NUMBER`, `ROWS_SWAPPED`, `ONE_ROW_OFF`, `MIRROR_COPIED`, `ONE_CELL_OFF`, `RANDOM`) with exhaustive reason-parity assertions; documented `stimulus["option_clocks"]` on `ClockReadGenerator` (because `strata_python.templates.BuiltOption` 1.0.14 has no `clock` field) and asserted per-option `Clock` parity against `legacy.options`.
- `tests/unit/test_learned.py`: added `@pytest.mark.timeout(600)` on `test_the_simulated_study_fits_checks_and_plays_off` (its double `learned_report` run exceeded the 300s default under Windows coverage + xdist contention).

## 2026-12-21 (`claude/templates-track-a-w2`)

**Track A Wave 2 native template generators and builders for 82 existing modes (93 native total)**
Migrates four Track A Wave 2 batches from `flashtap.legacy@1` onto 26 native `strata_python.templates` `Generator`s under `src/flashtap/templates/families/` with zero errors/warnings on `verify_template(..., mode="draft", seeds=200)` and zero mismatches on seed-for-seed `check_parity(..., seeds=PARITY_SEEDS)`:
- `robot_audio_mirror_rhythm.py` (**new**, 12 modes): `flashtap.robot_grid@1` (`steer_robot`, `robot_commands`, `robot_ends`, `robot_where`), `flashtap.beat_tap@1` (`tap_beat`, `verifier_check` via `strata_python.exercises.check_beat`), `flashtap.steady_beat@1` (`which_steady`), `flashtap.tone_compare@1` (`hear_higher`, `hear_louder`), `flashtap.tone_words@1` (`which_higher`, `which_louder`), `flashtap.mirror_side@1` (`mirror_side`), `flashtap.which_rhythm@1` (`which_rhythm`).
- `charts_dates_timekeeping.py` (**new**, 15 modes): `flashtap.charts@1` (`tally_count`, `pictogram_most`, `pictogram_read`, `pictogram_count`), `flashtap.dates@1` (`days`, `missing_day`, `tomorrow`, `months`, `missing_month`; `check_order`), `flashtap.timekeeping@1` (`clock_digits`, `later`, `how_long`, `time_facts`, `twenty_four`, `roman_clock`).
- `fractions_measures_space.py` (**new**, 19 modes): `flashtap.fraction_shape@1` (`halves`, `quarters`), `flashtap.fraction_give@1` (`half_of`, `quarter_of`), `flashtap.fair_share@1` (`fair_share`), `flashtap.measure_pick@1` (`longer`, `heavier`, `fuller`), `flashtap.money_pick@1` (`find_coin`, `worth_more`, `pay_exactly`), `flashtap.solid_pick@1` (`shapes_3d`), `flashtap.turn_pick@1` (`turns`), `flashtap.pattern_next@1` (`what_next`), `flashtap.row_position@1` (`next_to`, `left_right`, `hop`), `flashtap.size_arrange@1` (`order_sizes`, `sort_in_two`; `check_order` and `check_labels`).
- `maths_early_place.py` (**new**, 36 modes): `flashtap.structured_maths@1` (`ten_frame`, `rekenrek`, `number_bond`, `tens_ones`, `number_line`, `groups_of`, `blocks_for_number`, `line_for_number`, `groups_sum`, `tally_for_number`), `flashtap.calculation@1` (`more_fewer`, `bonds_5`, `bonds_10`, `doubles`, `odd_even`, `add`, `take_away`), `flashtap.equations@1` (`sign`, `which_true`, `sum_gap`, `ten_more`), `flashtap.counting_sequence@1` (`count_on`, `count_steps`, `number_words`), `flashtap.early_quantity@1` (`match_number`, `how_many_more`, `count_none`, `two_parts`, `five_and`, `same_number_group`, `same_number`), `flashtap.arrangement_maths@1` (`give`, `number_card`, `order`, `frames_and_numbers`, `number_twins`; `check_order` and `check_pairs`).
- `wave2.py` (**new**), `registry.py`, `seed.py`: aggregates `WAVE2_GENERATORS` / `WAVE2_BUILDERS` under a distinct filename to stay conflict-free alongside Track A Wave 1, registers all 28 generators in `default_registry()`, wires all 93 native builders into `NATIVE_BUILDERS`, and includes `dates.MONTH_PICTURES` (`heart-with-ribbon`) in `catalogue_assets()`.
- `parity.py`: uses `picture_or_none(...)` instead of `strip_icon_prefix(...)` for `options[*].picture` and `pieces[*].picture` so multi-token icon strings do not leak raw `noto:` prefixes or demand non-asset names.
- `tests/unit/test_templates_{robot_audio_mirror_rhythm,charts_dates_timekeeping,fractions_measures_space,maths_early_place}.py`, `tests/unit/test_templates.py`, `tests/integration/test_templates_api.py`, `AGENTS.md`: updated counts and removed temporary shims now that `seed.py` and `parity.py` are fixed.

## 2026-12-21 (`claude/templates-phase3`)

**DB-backed round templates, generator registry, 6-layer verifier, `TRANSFERS` shadowing fix, and 23 restored web modes**
Phase 3B-1 of the learning ecosystem architecture (`docs/tech/code/learning-architecture/`): moves round templates into immutable versioned DB tables via `strata_python.templates` while keeping existing `rounds.py` behaviour unchanged.
- `src/flashtap/templates/` (**new**): `__init__.py`, `registry.py` (`flashtap.pool_pick@1` native generator over `specs.POOLS` and `flashtap.legacy@1` transitional wrapper over `rounds.TEMPLATES`, with structured `Verdict` checks for `set_clock`, `build_chart`, `stamp_grid`, `mix_paints`, and `step_pattern` via `strata_python.exercises`), `seed.py` (canonical `learning-research` skill IDs via `LEGACY_SKILL_ALIASES`, Etch asset manifest assembly from `catalogue.json`, words, `rounds.PICTURES`, and maps, `NATIVE_BUILDERS` hook, plus idempotent snapshot/template seeding), `parity.py` (seed-for-seed metadata, round, and exhaustive `Verdict` parity verification against `rounds.at_level`), `export.py` (portable D1/R2 release bundle export/import), and `api.py` (typed Pydantic models and store helpers).
- `src/flashtap/learners/models.py`, `src/flashtap/migrations/20261221_149662db0048_round_templates_versions_and_input_.py` (**new**): added `round_templates`, `round_template_versions`, and `input_snapshots` tables from `strata_python.templates.store.templates_tables`, plus the nullable `story_scores.judge_preset` column introduced by `strata-python` 1.0.13.
- `src/flashtap/server/app.py`: added `/api/v1/templates/capabilities`, `/api/v1/templates/verify`, `/api/v1/templates/parity`, `/api/v1/templates`, `/api/v1/templates/{template_id}`, `/api/v1/templates/{template_id}/versions`, `/api/v1/templates/{template_id}/versions/{version}/verify`, and `/api/v1/templates/{template_id}/publish`.
- `src/flashtap/cli.py`: added `flashtap templates` (`capabilities`, `verify`, `parity`, `seed`, `export`, `import`).
- `src/flashtap/rounds.py`, `src/flashtap/learners/transfer.py`: added N:M `TRANSFERS` preserving dedicated transfer modes (`season_after`, `which_floats`) at slot 0 of `TRANSFER` instead of letting lesson transfer modes shadow them, and updated `is_transfer` to accept any transfer mode for a skill.
- `web/src/api.ts`, `web/tests/integration/PlayScreen.test.tsx`: restored all 23 missing practice modes in `MODES` (199 practice modes + `mixed`).
- `tests/unit/test_templates.py` (**new**), `tests/integration/test_templates_api.py` (**new**): unit and end-to-end coverage for the registry, seeding, export/import, HTTP lifecycle, CLI commands, `TRANSFERS`, and `web/src/api.ts:MODES` parity.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated for the new `/api/v1/templates/*` routes and schemas.
- `AGENTS.md`, `README.md`: documented the DB-backed round template architecture, `flashtap templates` commands, and parity/verification workflows.
- `pyproject.toml`, `uv.lock`: bumped `strata-python[db]` to `>=1.0.14,<2` for `strata_python.templates` and `strata_python.clients.etch`; added `S311` ignore for `src/flashtap/templates/*.py`.

## 2026-12-20 (`claude/word-confusable`)

**Overlapping aliases are refused; confusable words are linked instead (0.123.0)**
Jonathan: overlapping aliases are a red flag, they need a differentiator. `boat` went by "ship" and `rat` by "mouse" while ship and mouse are words of their own.
- `content/model.py`, `registry.py`: a word may name `confusable` words (by id, symmetric); `differs` is required on a confusable word (how it differs; interchangeable words are one word and an alias). `flashtap content check` refuses an alias that is another word's name, an unknown id, and a word confusable with itself.
- `lexicon.py`: `Thing.confusable` uses the link; a confusable word's first sound counts as an alias's did, now for both words (a mouse could be taken for a rat as well as the rat for a mouse).
- `packs/words.toml` (15): `boat` and `rat` drop the aliases and take `confusable`; the review kit's word table has a "confusable with" column. Parity and the player fixture re-recorded (the pack version is in every round).

## 2026-12-20 (`claude/rounds-review`)

**Same start, Same first sound and Hear and find reviewed by the round review agent; the review page can draw held-out kinds**
Jonathan: use the round review agent to put more rounds live, config-driven ones first, repeating reviews until nothing more improves. Five reviews of each (Haiku reviewer), every transcript read.
- `ReviewRoundScreen`: `/review/round` took only the kinds a grown-up can pick, so a held-out kind (Same start, Hear and find, Same first sound) could not be drawn and its kit had no screenshots. It now draws any kind the server knows (test added).
- `specs/same_sound.toml` (version 5) and `specs/same_start.toml` (version 3): a wrong tap now says what to listen for ("Listen again for /b/." / "Listen for how pen starts."), a reviewer finding on both. Parity hashes re-recorded.
- `Hear and find` (version 4): its steps are declared `heard` (the target was already only said, but the level table said otherwise, a reviewer finding on every run); it now draws the speaker picture, not the 🔊 glyph a font draws differently on each machine.
- `ReviewRoundScreen` also draws the board still: the read-aloud lights each tile in turn, and a screenshot caught one tile outlined in dark green (a reviewer reported it as a major fault, an answer cue, on five runs; it is the tile being read). A run of parts (Missing number's) is still read in turn: it is the round's own content.
- Aliases keep confusable words apart (Jonathan: aliases should be taken into account so a board has no confusing answers): a picture that goes by another word's name is never its wrong tile (`Thing.confusable`, `specs.pick`), and `boat` gets the alias `ship` (words pack 13). Parity re-recorded for every spec kind (the pack version is in every round).
- Specs declare `names` = `told` / `inferred` / `unnamed` (Jonathan: rounds decide whether an alias is acceptable, by whether the learner was told the word or infers it). `told`: the word is the answer and no wrong tile goes by its name; `inferred`: any name counts (sound questions already take every alias's first sound); the kit's dossier carries it, so a reviewer can tell an acceptable alias from a real ambiguity.
- Review kits of picture-word kinds carry the word list (`words`), which strata-agent's reviewer reads with `ShowWords` and answers with `words` findings carrying a `word_change` (strata-agent PR 187).
- Findings left for a person: the nut/peanuts, sheep/ewe and chicken/rooster pictures, and the first steps' wrong tiles being random.

## 2026-12-20 (`dependabot/npm_and_yarn/web/web-3aac432547`)

**Storybook 11 builds again: `@storybook/builder-vite` is a direct dependency**
The web group's Storybook 11 imports its Vite builder from `storybook`, but npm nested the copy that `@storybook/react-vite` pulls in out of its reach, so `build-storybook` stopped with "Cannot find package '@storybook/builder-vite'".
- `web/package.json`, `web/package-lock.json`: `@storybook/builder-vite` 11.0.5 is a dev dependency, the exact version `@storybook/react-vite` 11.0.5 pins, so one copy is installed where Storybook looks. The Storybook build, the web typecheck and the 453 web tests pass.

## 2026-12-20 (`claude/daily-snapshot`)

**Each shared-log decision names a daily snapshot**
Jonathan: stamps for consistency with Tubes (recommending-research `design/engine.md` D24).
- `engine/shared.py`: new `stamp`: the first decision of each day writes snapshot `flashtap-YYYY-MM-DD` (the policy version, `fitted: false`) to the shared log, and every decision of the day names it (a snapshot the engine's own fit gives still wins). Nothing is fitted yet. A failure leaves a decision with no version and never reaches a learner.
- `tests/unit/test_engine.py`: the copy test checks the stamp.

## 2026-12-20 (`dependabot/npm_and_yarn/player/player-14af31ea57`)

**The player's tests move to Miniflare 5**
Jonathan: do the Dependabot upgrades properly. Miniflare 5 no longer takes the old option shape.
- `player/tests/worker.test.ts`: the Miniflare options go through `convertV4MiniflareOptions`, Miniflare's own upgrade path, so the worker test runs unchanged on 5.x. The player typecheck and its 24 tests pass.

## 2026-12-18 (`claude/specgen-in-repo`)

**The story spec maker lives in the repo, and refuses key facts that cannot be met**
Jonathan: `specgen` should surely be in the repo. It was a loose script in `~/work/flashtap-stories` (not under git); its first specs (14 Dec) predate its sentence-limit check, so 17 of 27 generated specs had key facts longer than their own words-per-sentence limit (20 words against 7), which a story writer cannot meet because a key fact is stated unchanged in one sentence.
- `tools/story_specs/specgen.py` (**new**, from the loose script): `plan` and `make` as before; a refused answer is now fed back into the retry prompt; **new** `over_limit` and `repair` (`specgen.py repair -o DIR` shortens over-long key facts of every spec file in DIR to full sentences that keep the required words, originals kept as `.json.orig`).
- `tools/story_specs/make_specs_lib.py` (**new**): the levels, limits and shared wording the maker imports.
- Review round: character names are found as names (a capitalised word that is not a sentence start, or `Pip the mole`), so `The` and `Then` no longer refuse every brief, and the whole list is kept; `plan` counts what it has planned so a skill two hooks share stays within its target; each key fact's required words must be in the brief (the word or its stem with an ending such as -s, -ed, -ing, not a longer word that merely starts with it); a repair retry says why each rewrite was refused; a second `repair` run keeps the first `.json.orig`; `repair_dir` holds the command's file handling; the docstring lists `repair`.
- `tests/unit/test_story_specs.py` (**new**): the check, the refusal at build, repair with a fake model (including a refused fragment and giving up), the retry carrying the refusal, `plan` and `have`, the required-word match, `repair_dir`.

## 2026-12-18 (`claude/matching-where-is`)

**Matching asks "Where is the …?", shows no picture above the tiles, and a wrong tap does not name the tile (0.121.0, template version 4)**
The first spec written by the authoring agent (strata-agent `round_spec`, all Haiku, run 9: passed the sweep, the round review and the wording check) and taken in with `flashtap kinds adopt`.
- `specs/matching.toml`: `prompt = "Where is the {word}?"` (was "Find the {word}."); `show = ""` (steps 0 and 1 showed the answer's own picture above the tiles, so a learner could match picture to picture without the word: the review's one real finding); `wrong = "Not quite. Listen again and have another look."` (was "No, that's {a}.", which named the tapped tile and taught the answer by elimination). Nothing else changed.
- Template version 3 to 4, parity hashes re-recorded for Matching. New spoken lines: the voice build makes them.
- Known and left alone (the readers marked them as the pool's, not the spec's): the template says "Where is the scissors?" for the plural; the picture labelled nut is a peanut.

## 2026-12-18 (`claude/adopt-spec`)

**`flashtap kinds adopt`: take a reviewed spec file into the checkout (0.120.0)**
The last step the authoring agent leaves to a person: put its result into Flashtap.
- `adopt.py`, `flashtap kinds adopt --spec FILE [--root DIR]`: sweep, copy over `specs/<mode>.toml`, bump the template version in `rounds.py`, re-record the parity hashes (fresh process); refuses a file that fails the sweep or a kind not built from a spec.
- `tests/unit/test_specs.py`: version bump touches only that kind, the parity script runs, each refusal, the command; `docs/specs.md`.

## 2026-12-18 (`claude/kit-sources`)

**`flashtap kinds sources`: what a spec author may check against (0.119.0)**
Jonathan: the authoring agent should read all the supporting material for a spec (curriculum, word list), and no more.
- `kitsources.py`, `flashtap kinds sources MODE [--spec FILE] --out DIR` writes `sources.json`: the kind's dossier (skills with the programmes' text, step ladder) and, for kinds drawing words by category, a word table up to the highest level the kind's steps open (category, level, source, other names).
- `tests/unit/test_specs.py`: both sources, the level bound, a kind with no words, a spec file, an unknown kind; `docs/specs.md` names the command.

## 2026-12-18 (`claude/serve-spec`)

**A throwaway server can draw a candidate spec's rounds: `FLASHTAP_SPEC_FILES` (0.118.0)**
For the authoring engine's Round spec kind: the review screenshots come from a server, which also has to use the candidate spec, not the repository's.
- `specs.use_env()` reads `FLASHTAP_SPEC_FILES` (paths separated by the OS path separator) and replaces those kinds' specs for the process; `flashtap serve` calls it before starting. Nothing changes when the variable is unset.
- Review fixes: the variable is read lazily in every process (`specs.env_specs`), so the voice-sweep processes a server spawns, which inherit it, draw the candidate too; the voice lines' fingerprint includes the files it names, so a review server's lines never share a key with the normal server's; `FLASHTAP_SPEC_FILES` is removed from the environment for every test.
- `tests/unit/test_specs.py`: two paths, dropping the variable, serve applying it before it starts, a missing file and a non-spec kind stopping the server, the fingerprint; `docs/specs.md` names the variable.

## 2026-12-17 (`claude/kinds-spec-path`)

**`flashtap kinds check --spec FILE` and `kinds kit --spec FILE`: a spec outside the repository can be swept and reviewed (0.117.0)**
For the authoring engine's Round spec kind (strata-agent `docs/authoring.md`): an author writes a spec file that is not merged, so its rounds must be checked and a review kit made from it.
- `specs.use_file(path)`: validates the file like any spec and uses it, for this process, in place of the kind's own (`specs.OVERRIDES`; `SpecBuild` now looks its spec up by mode). It replaces an existing spec kind only: a new kind also needs its template in `rounds.py`, which is code.
- `src/flashtap/speccheck.py` and `flashtap kinds check --spec FILE [--seeds N]` (default 1000): makes N rounds at every step and lists malformed ones (not one right tile, answer not the right tile, shared ids or printed words, a tile with no feedback line, an empty prompt, a nondeterministic seed, fewer than three different answers); exit 1 when anything is wrong. `flashtap kinds kit --spec FILE` makes the kit from that spec.
- `tests/unit/test_specs.py`: an outside file replaces the kind for the run and is swept; each kind of malformed round, a nondeterministic seed, too few answers, empty feedback, a bad pool, a non-spec kind, a wrongly named or duplicated spec file and wrong wordings are reported (the 99% coverage gate). `docs/specs.md`.

## 2026-12-17 (spec-driven kinds: Hear and find)

**Hear and find is a spec file too (0.116.0).** A new pool, `one_category_heard`, draws the category, the answer and the tiles as Matching does and then the answer's sentence (if it has any), in the old order, so the rounds are unchanged for every seed (parity recorded from the old function first). `choose.hear_find` and the now unused `choose._pick` are removed. Next kinds need pools of their own.

## 2026-12-17 (spec-driven kinds, first three)

**Ten kinds are spec files: Matching, Colours, Shapes, the first-sound kinds, Letters and the first-steps Same kinds (0.115.0; Jonathan: "convert the existing rounds … with tests to ensure parity then clean up old code and deploy", from the round reviews, whose findings were all wording, pools and rules).**
- `src/flashtap/specs.py` and `src/flashtap/specs/*.toml`: a spec holds the prompt, the big picture, the success and wrong-tap lines, the pool and the distractor generator; the code holds the pools and the board. No round changes: same versions, same rounds for the same seeds.
- Parity: `scripts/spec_parity.py` and `tests/fixtures/spec-parity.json` (a hash of every step's round for 124 seeds, recorded from the old functions), `tests/unit/test_specs.py` checks it and that a bad spec is refused. The old `matching`, `colours` and `shapes` functions are removed from `kinds/choose.py`.
- Same first sound, Same start and Odd one out by start are specs too (their pools draw in the old order; wording variants for Odd one out's two-, three- and four-tile steps); their old functions are removed from `kinds/choose.py` and `kinds/start_sounds.py`. Parity recorded for them first.
- Letters and the first-steps Same animal, Same colour and Same shape too (their pools, with the old wrong-tile logic, moved into `flashtap/specs.py`; `{letter}` and `{answer_letter}` fields for Letters' wrong-tap line); old functions removed from `kinds/choose.py` and `kinds/starter.py`. Parity recorded first.
- Docs: `docs/specs.md`.

## 2026-12-17 (feedback that teaches, from round reviews)

**Wrong-tap feedback names the sound or the amount (0.114.0; Jonathan: "now look into the issues found").** Round reviews of the kinds with the most wrong answers (odd_start, fair_share, letters, sound_talk, digraph_sounds) agreed on thin feedback and a few descriptions that did not match the round.
- `kinds/start_sounds.py` `odd_start` (version 2): a wrong tap says which word it starts like ("No, tiger and taxi start the same").
- `kinds/choose.py` `letters` (version 3): a wrong tap says the letter that picture starts with.
- `kinds/fractions.py` `fair_share` (version 2): a tile that shares out fewer than the whole says how many are left over ("leaves 2 over", not the shared count); an uneven share says it is not the same on each plate.
- `rounds.py` Sound talk: step texts say what the step draws (words with a two-letter sound, any picture word: mostly three sounds, a few of four or five; only 3 of 42 words are longer).
- `packs/phonics-letters-and-sounds.toml` (version 6): /θ/ offers "three" in place of "bath" (many accents say bath without /θ/).
- `lexicon.py`, `content/`: a picture may have `aliases` (other names, each with its first sound; packs/words.toml version 12, docs/words.md). `Thing.starts_with` / `ambiguous`: Letters, Same first sound, Same start, Odd one out by start and Letter box never offer a picture as a wrong answer for a sound any of its names starts with; Sort by sound leaves such a picture out. Aliases for nut (peanut), pepper (chilli), rat (mouse), chicken (rooster); Letters 3, Same first sound 4, Same start 2, Odd one out by start 2, Letter box 2, Sort by sound 4. Jonathan: "multiple names / aliases for pictures with a preferred one … all names taken into account".
- `web/play/fit.ts` `wordsShareASize`, `Board.tsx`: printed words of different lengths on one question's tiles share one size, the one strata-react gives the longest of them (`sharedWordSize`). strata-react sized each word by its own length, so in Tricky words "where" was drawn smaller than were, what and when and the odd size gave the answer away. Checked on the step 3 board.
- `kinds/fractions.py` `fair_share` (version 3, supersedes 2 above): from the second step a tile "Can’t be shared equally" is always among the tiles, right when the amount leaves some over whatever the shares (7 between 2 or 3, about one round in three; the share tiles then are all wrong: equal with some left over, or uneven), wrong when it shares fairly, so its presence is no cue. The skill names "see when it cannot be shared equally" and no round asked it (round review). New distractor `cant_share`. The first step stays as it was. Checked on the step 3 board.
- `kinds/place.py` `order` (version 3): 0 is in about 1 round in 8, not half of them (the small ranges began at 0, so a learner could place 0 first without comparing; round review of Order, Jonathan: "can still be bad if it gives bad outcome"). After deploy: `flashtap voice build` for the new lines.

## 2026-12-17 (Sounds, second review)

**More Sounds fixes from the re-review (0.113.0; Jonathan: "do all").** Run #5705 of the round review found the spoken example words could spell a tile, an abrupt top step and thin feedback.
- `src/flashtap/kinds/choose.py` `sounds`: an example word spelt like a tile is not said ("ear" beside a tile ear); the words come in an order the seed picks; a wrong tap also asks for the sound again ("No, d says /d/. Find the letters that make /t/."). `src/flashtap/rounds.py`: Sounds version 4 with a fifth step, Phase 2 and the Phase 3 letters (34 sounds, 5 to pick from), before every sound.
- `src/flashtap/reviewkit.py`: the guide says a speaker round asks for a sound that is only heard, so `heard` is false there (the finding that the aids config did not match was the kit not saying so, for a round with a `hear` sound; where `heard` is true the target is a word or number; setting `heard` on Sounds would swap the prompt). The kit's ck, ff, ss gap was three seeds a step: use `--seeds` for more.
- Tests: `test_phonics.py` (no spelt example, five steps, feedback), `test_voice.py` (the order and exclusion). After deploy: `flashtap voice build` for the reordered example lines (about 340 short sentences, not the 18k).

## 2026-12-16 (Sounds only from what a step has taught)

**The Sounds kind draws only from sounds already taught (0.112.0; Jonathan, from a round review of Sounds).** The reviewer found step 0 asking for /z/ (Phase 3) and steps 2 and 3 offering `ure`, `ng`, `oi` as wrong letters to a learner who had had none of them, a wrong tap that only named the letter, and a kit that showed two targets.
- `src/flashtap/kinds/choose.py` `sounds`: takes `top`, the number of the sequence's correspondences (Phase 2 set 1 first) the sound and the wrong letters come from; a wrong tap says what the letters make ("No, d says /d/.") instead of naming the tile. `src/flashtap/rounds.py`: Sounds is version 3, steps of the first 8 sounds (2 to pick from), the first 12 (3), all of Phase 2 (23, 4), then every sound (6).
- `src/flashtap/reviewkit.py`: `flashtap kinds kit --seeds N` gives each step its own seeds, so a kit shows a spread of targets (the same three seeds at every step showed /z/ and /t/ only).
- Tests: `tests/unit/test_phonics.py` (nothing outside what a step has taught, the new feedback), `tests/unit/test_rounds.py` (Sounds' `top` listed with the others). After deploy run `flashtap voice build` for the new "No, x says" lines.

## 2026-12-16 (round review kit, audio opt-in)

**Each said line in a review kit says where its clip came from (0.111.1).** Jonathan: a pre-recorded sound such as /t/ is known to be correct, so the reviewer should not be asked to listen to it (a speech model mishears a bare sound), and the audio should only be reviewed for kinds that benefit.
- `src/flashtap/reviewkit.py`: each said line has `source`: `recorded` when every clip is a person's recording of the sound, `generated` otherwise, `null` with no clip. strata-agent's reviewer reads it (`Listen` is off by default there; recorded lines and clips under half a second are never listened to).
- `docs/round-review.md`: the field, and that the reviewer reads `notes` (kit-wide, per step, per round) when a kit holds them (Flashtap writes none yet). `tests/unit/test_reviewkit.py`: both sources.

## 2026-12-16 (round review kit)

**A review kit for each kind of round, for a reviewer agent (0.111.0).** Jonathan: a round review agent, "similar to code review but for rounds / kinds", given all the metadata about the game, ways to see a round (what is shown, said, answers, screenshots, audio clips) and to try it, with the curriculum part and levels described; it returns findings.
- `src/flashtap/reviewkit.py` (**new**): `flashtap kinds kit <kind...|all> --out DIR [--seeds N]` writes `kit.json` (guide, the kind with its skills, curriculum text, steps, aids, pathway band and what it waits on; each sampled round as a blind view, a key, its said lines and clips), `audio/` copied from the voice store. `cli.py` gets the command.
- `web/src/screens/ReviewRoundScreen.tsx` (**new**), route `/review/round?mode=&seed=&level=` (`routes.tsx`, `api.roundAt`): one exact round on the board and nothing else, for screenshots. `web/scripts/review-shots.mjs` (**new**) takes a screenshot of each round of a kit with the local Chromium.
- `docs/round-review.md` (**new**). Tests: `tests/unit/test_reviewkit.py` (the blind view holds no answer, the key does, place rounds, determinism, clips), `web/tests/integration/ReviewRoundScreen.test.tsx`.
- Review fixes: the blind view of Mix two paints no longer holds `mixer.mixes` (every pair's result colour, shown by the board only once done), `parse_modes` refuses `mixed`, `--seeds` must be 1 to 8, `before_answer` now covers a run's parts and read-aloud tile words (`reviewkit._asked`), `kits/` is gitignored; tests for each, and the web tests check the mode, step and seed reach the server and that Next does nothing (the 100% coverage gate needed both).
- The reviewer itself is strata-agent's `round-review` task; findings change no kind's status.

## 2026-12-16 (kinds review)

**A Kinds screen to review new kinds before they go live (0.110.0; the owner, 2026-12-16).** Kinds in the web app lists every kind with its state (live or draft), how it is answered, its steps, how often it has been played and answered right, and its note; it filters to drafts or live kinds (`?show=`). A kind opens to its own screen:
- It plays a round of the kind as a learner would (nothing recorded), with a button for each step of difficulty to show one round from it, and Next question for another of the same step.
- Under the round, the round's own parameters (kind and version, seed, step, choices, skills, packs) and everything known of the kind: how it is answered, its skills and their roles, whether it is held out, who chose it (a grown-up or the engine), when it was first and last played, and for each step how often it was played and how it went (right first time, ended right, missed, left, tries).
- Publish and Back to draft, each with a note.
- Review mode (`?review=1`, from "Review drafts" on the list) steps through the drafts only, one after another.

The review of the PR also fixed: a draft kind's "chosen by hand" count (it counted player and offline rounds), and the review count (drafts only). The coin pictures (0.108.1) had a type error that failed pyright and ty on Python 3.13; fixed here.

`GET /api/v1/kinds/{mode}` gives the detail; the list route now also gives `played`, `steps` and `mechanic`.

## 2026-12-16 (draft and live, review round)

**Draft and live: the review's findings (0.109.1).** The automated review of the draft and live PR (#203) found five things, all fixed here:
- Journeys: `journey.config()` never set `live`, so a player's journey could still hold a draft kind; the preview route and the player push now pass `kindstatus.live_modes`.
- The last live kind cannot be drafted, and a seed that would leave none live is refused (a session with nothing live would have crashed on its first decision); the CLI and API say so.
- Right answers that make a kind live skip the ones a grown-up struck out (as every other tally does); the migration's SQL too.
- A choice of two with an unbuildable offer: `sessions._unbuildable` names the offer that fails alone, so the skip also works for choices.
- `flashtap kinds` is tested, and a typo in a kind name is a message, not a traceback.

## 2026-12-15 (draft and live)

**Each kind of round is a draft or live (0.109.0, utility@61).** Jonathan: "a draft / live setting per round, so we only put live new round kinds once reviewed; set all to draft except those where the learner has previously got 5 of them correct."
- `kindstatus.py` (**new**), table `round_status` (migration `7c3e9d1f2a60`): `live` kinds may be chosen for a learner, `draft` kinds can be built and played by hand but never chosen. The migration makes live every kind with 5 or more right answers (48 on this install) and not a story or lesson kind (paused, 2026-12-15); every other kind, and any kind added later, is a draft. An install with no rows decided plays every kind.
- `engine/policy.py`: version 61; `Config.live` is the list marked live when the session started, so a replay uses the same; `SetAside.DRAFT` (hard). Utility@60 and before ignore it. The story and lesson kinds are offered again at 61 but are drafts.
- `flashtap kinds status|publish|draft|seed` and `GET`/`PUT /api/v1/kinds/status`. Sessions already started keep the kinds they began with. A kind picked by hand in Play still plays.
- `tests/`: draft, live, seed, the routes, the replay of 60; the journey fixture, OpenAPI and types regenerated.

## 2026-12-15 (skip a kind that fails)

**A kind that cannot be built or saved is skipped, not the session (0.108.3).** Jonathan, after the lesson rounds that did not fit the `mode` column ended learners' sessions with "No rounds kept on this device": a failing round should be skipped.
- `engine/sessions.py` `next_decision`: the round is built and the decision saved in one try; on any failure it rolls back, logs the kind, session and error, adds the kind to the session's `Config.broken` and decides again (up to 3 kinds for one decision, then the error is raised). The failed decision is never logged.
- `engine/policy.py`: `Config.broken` (utility@59 on) sets those kinds aside as `disabled`; replays of older versions ignore it. A replay uses the session's final list, so a decision made before the kind broke can differ in a replay of that session.
- `web/openapi.json`, `api.generated.ts` regenerated. Test: a kind that fails to build is skipped and the session goes on.

## 2026-12-15 (Run it)

**Will it float: Run it is the green Check button (0.108.2).** Jonathan: for the experiment the Run it button should be the same green button with ticks as the normal rounds'.
- `web/play/Board.tsx` `ExperimentView`: strata-react's `Experiment` has only its own small Run it, so that one is hidden (`[&>button.self-start]:hidden`) and the board draws the Check button's own look under it: a large default `Button` with a tick each side, greyed out until there is a prediction, gone once run. `tests/integration/explore.test.tsx` presses the board's.

## 2026-12-15 (pictures on scales and coins)

**The balance shows its pictures, and the coins are drawn (0.108.1).** Jonathan: "Which is heavier" showed `noto:elephant` text on the scales instead of the pictures, and "Pay exactly" showed only words for the coins.
- `web/play/Board.tsx` `PicturedBalance`: strata-react's `Balance` draws a pan's content as text, so a catalogue name came out as itself; the pans are left empty and each picture is laid over its pan where the text would be (emoji and words go to `Balance` as before). Test: `tests/integration/balance-pictures.test.tsx`.
- `mechanics.py` `CoinsDrawing` (new, several `Money` coins to scale): Pay exactly's tiles and How much are the coins altogether's big picture draw their coins (`kinds/everyday.py`); the words stay for the screen reader and the tests. `DrawingView` `coins` case. Not deliberate before: the first version had text only. OpenAPI and types regenerated.

## 2026-12-15 (stories and lessons paused)

**Stories and lessons are not offered for now (0.108.0, utility@60).** Jonathan: "Disable stories and lessons for now. The content is good, I think the issue is how they are presented and potentially difficulty levels."
- `engine/policy.py`: version 60; `STORY_AND_LESSON_KINDS` (every `story_*` and `lesson_*` kind) is left out of `OFFERS["utility@60"]`; 59 and before replay with them. The packs, the Stories screens, `flashtap stories`/`lessons` and a kind picked by hand are unchanged, so turning them back on is a later version that offers them again (after the presentation and levels are reworked).
- `tests/`: tests that pinned the current version to everything offered name `utility@59`; the kept-version lists and the journey fixture follow; `web/openapi.json` and `api.generated.ts` regenerated.

## 2026-12-15 (mode columns)

**A lesson round could not be saved (0.107.1).** The lesson kinds are named `lesson_<sort>_<skill id>` (up to 60 characters); the `mode` columns of `attempts`, `decisions` and `player_events` held 32, so the insert of a decision for a lesson round failed ("value too long for type character varying(32)") and the learner saw "No rounds kept on this device". Seen at 0.107.0, when the coverage rule began giving lesson kinds every fourth round; the lessons pack had the fault from 0.106.0.
- `learners/models.py`: `MODE_LENGTH = 120` for the three columns; migration `5a1c7e2b9d04` widens them. `tests/unit/test_database.py`: every `Mode` fits.

## 2026-12-16 (picker)

**Variety, coverage and a taste of harder material (0.107.0, utility@59).** Jonathan, after "Same first sound" took 29 of 52 rounds of one learner: the skill sat at about 55% right, counted as "being learnt", and kept `learning_enough` shut, so story, map, chart and music kinds were held back (94 of 156 banded kinds never served; band 1: 19 of 34, band 2: 8 of 27). The frustration guard fired 56 times in about 64,000 checks, as a first try missed and a retry right never made a streak.
- `engine/policy.py`: version 59 (58 is the lessons pack, #193); `learning_enough` no longer applies; a kind with 2 of the last 6 rounds waits while another is open (`kind_full`); every fourth round is a kind the learner has never been given while one is open or held only by a soft rule (`coverage`); a draw of 5 to 25% (by the results on harder kinds) is a taste of the lowest closed band (`taste_of_harder`, `taste_turn`); `Weights.novelty` 0.8 for a never-given kind; `Weights.kind_misses` 0.5 per first-try miss on the kind among its last 8 answers, and only 4 in a row still set it aside. None of the three applies while placing a new learner. Decisions of utility@57 and before replay as made.
- `docs/engine-rules.md` (**new**): every hard rule of the picker with its proposed conversion to a weight.
- `tests/`: the tests that pin a rule of an older version now name it (`utility@57`); new tests for each rule; the journey fixture, OpenAPI and API types follow.

## 2026-12-15 (night, lessons)

**Lessons open: 14 science lessons, 42 kinds of round (0.106.0, utility@58).** Jonathan: look at writing lessons and putting them and their rounds live. The lessons the agent wrote under the stricter judge are in a pack, with a round of four sorts for each.
- `packs/lessons-heard.toml` (**new**, version 1): 14 lessons. `flashtap lessons import` (`lessons.py`, `cli.py`) makes and merges it.
- `lessonmodes.py` (**new**), `mechanics.py`: `lesson_<kind>_<skill>` kinds, one each of detail, true or false, gap and new example for each lesson skill, so a kind keeps its one skill. `kinds/lesson_rounds.py` builds them; `rounds.py` has their templates and pictures.
- `engine/policy.py`: version 58, `OFFERS["utility@58"]`; utility@57 and earlier set them aside. `engine/pathway.py`: they open after the story listening skill.
- `content/`: packs may hold lessons, checked at load. `curriculum/ids.toml` and the bundle: 12 new skills, 120 goals.
- `web/`: the kinds are listed, named by sort; `Listed` and `Made` types keep the hand-written fixtures to the old kinds. `openapi.json` and `api.generated.ts` regenerated.
- strata-python `>=1.0.7,<2` (locked 1.0.8). `docs/lessons.md` (**new**). `voice build` makes the lines after the deploy.

## 2026-12-16 (pronouns)

**Stories pack version 8: every character has a pronoun, and a species where the story names one (0.105.1).** Jonathan, after strata-models learned to read them (#355, #356) and strata-python to use them (1.0.8): "How is she now?" needs the reading to say who is she; the rounds come from strata-python's `change_item`, so no Flashtap code reads the fields.
- `packs/stories-heard.toml`: version 8, all 69 stories read again (a species stays empty where the story names none, as for "Mo" and "Nan"); the two hand fixes of version 7 reapplied (`fix-milk-R` keeps the cloth as a remedy, `change-snowman-2` has no tall to short change).
- `pyproject.toml`, `uv.lock`, `AGENTS.md`: strata-python `>=1.0.8,<2` (locked 1.0.8).

## 2026-12-16

**Two readings in pack version 6 gave weak rounds (pack version 7, 0.104.1).** From the CodeRabbit findings on #191: `fix-milk-R` did not declare getting the cloth (`e2`) as a remedy, so it showed up as the wrong card; `change-snowman-2` keyed tall to short as the answer to "What is it now?" although the story ends with a puddle.
- `packs/stories-heard.toml`: `fix-milk-R` gains a fix link from the spill to the cloth; `change-snowman-2` loses the snowman change (the sky's dark to light stays). The new readings are also stored in the live records, so the next export keeps them. The pack is version 7 and the app 0.104.1, since the rounds derived from these two stories change.

## 2026-12-15 (night)

**What did they do about it, and Then and now (0.105.0, utility@57).** Jonathan (via the stories thread): start the new story kinds while stories are written. Two more kinds over strata-python's `problem_fix_item` and `change_item`, built from the `fix` and `change` links a reading now carries (8 and 8 of the 69 stories build them), each crediting the story skill.
- `kinds/story_structure.py`: `_problem_fix`, `_change` in `DERIVE`, and the board bodies `problem_fix` and `change`.
- `mechanics.py`, `rounds.py`: `STORY_PROBLEM_FIX` and `STORY_CHANGE`, their templates and pictures.
- `engine/policy.py`, `engine/pathway.py`: version 57, `STORY7_KINDS`, `STORY7_MODES`, `STORY7_FROM`; utility@55 and 56 keep their bands and offers, so a replay does not change.
- `web/src/screens/PlayScreen.tsx`: the two kind names; `web/src/api.ts`: the mode list; `web/src/mocks/fixtures.ts`: modes, content and rounds for both; `web/tests/integration/PlayScreen.test.tsx`: the names; `web/openapi.json`, `web/src/api.generated.ts`: regenerated.
- `docs/stories.md`, tests (`test_story_structure.py`, `test_engine.py`, `test_server.py`), journey fixture.
- `pyproject.toml`, `uv.lock`: 0.105.0.

## 2026-12-15 (evening)

**The five held-back story kinds open (0.104.0, utility@56).** Jonathan: do the new stories need a policy update for the engine to use the rounds? The three new kinds were offered from utility@55, but a scene, a cause, a comparison, a sum and a difference were still in `rounds.DISABLED` for every version, though the 69-story pack builds all five (pools: cause 44, scene 32, compare 21, sum 15, difference 13).
- `engine/policy.py`: version 56; `STORY_HELD_KINDS` and `OPENS_HELD_FROM`: utility@30 to @55 still set the five aside, so a replay does not change; `OFFERS["utility@56"]`.
- `rounds.py`: `DISABLED` is empty (a kind no story can build belongs there again). Mixed now draws from the five too.
- `tests/`: the held-back checks read `policy.STORY_HELD_KINDS`; the modes list, the replayed versions and the journey fixture follow; `web/openapi.json` and `api.generated.ts` regenerated.
- Voice lines for the five kinds are now counted by `flashtap voice lines`; `voice build` makes them after the deploy.

## 2026-12-15 (later)

**Stories pack version 6: 69 approved stories (0.103.1).** Jonathan, for more stories behind the new kinds: 24 more stories are in the pack (the 7 of the earlier 12 that passed and 17 of 18 written for feelings, fix, change, sums, routes and differences), and every story's reading was made again with the `describe-story` prompt that now asks for `fix` and `change` links.
- `packs/stories-heard.toml`: version 6, 69 stories, each with a reading.
- `kinds/story_structure.py`: a story's order and route rounds give way to another draw when two cards say the same thing; "what happens next" needs two other events besides the two it asks about, so it always has three cards; a false statement that holds a fact of the story whole ("Only Mo has five socks.") is left out of true or false.
- `tests/unit/test_story_structure.py`: the scene tests name the entity `baby_bear`, as the new reading of goldilocks does.
- `pyproject.toml`, `uv.lock`, `AGENTS.md`: strata-python `>=1.0.6,<2` (locked 1.0.7), the first release that reads `fix` and `change` links; 0.103.1. No template version is raised, as for version 5.

## 2026-12-15

**Each engine decision is copied to the shared recommender's log (0.102.1).** The owner (2026-12-14): bring Flashtap onto the shared decision log, so the tools built on it work on Flashtap's data as on another app's. Nothing a learner meets changes, and the engine's own log stays what a replay reads.
- `engine/shared.py` (**new**): `mirror` turns an engine decision (a round, or a choice of two; breaks and ends choose nothing) into a `strata_python.recommend.Decision` with id `<session>:<seq>`, every candidate (its utility as its own score, its area as its group, its chance) and the offer; `log_decision` and `log_answer` write it, and the answer (`answered`, the attempt's id as key, 1 or 0 for the first answer) once it comes. A failure is logged and never reaches the learner. Only decisions drawn by the shared engine (utility@53 on) are copied.
- `engine/sessions.py` (`next_decision`, `pick`) and `learners/store.py` (`record`, `strike`): call them after the commit. A learner's pick in a choice of two is a `picked` event, and a struck answer a `struck` event (the log is append-only: whatever reads it leaves out answers that were struck).
- A copy that failed is made again when the decision is asked for again or answered (a record is idempotent); an answer sent twice is copied once.
- `learners/models.py`, `migrations/` (**new** revision): the `recommend_*` tables (decisions, events, snapshots), empty until a session is played. Nothing is moved: earlier decisions are not copied.
- `pyproject.toml`, `uv.lock`, `AGENTS.md`: strata-python `>=1.0.3,<2` (the locked release is 1.0.4).
- `tests/unit/test_engine.py`: a played session is copied one decision per round with its answers, the shared engine's `replay` reproduces each copy (the chance of every candidate and the offer, which also checks the draw itself), a choice of two keeps both offers, and a failing log leaves the session alone.
- `learners/store.py` (`delete_learner`): clears the learner from the shared log in the same transaction as their own rows, so a deleted learner is gone from both or from neither.
- Not done: the shared log is not yet read by anything (an offline comparison of policies on it is next).

## 2026-12-14

**How do they feel, not in the story, what happens next: three more story kinds (0.103.0, utility@55).** The owner (2026-12-14) pointed to the 40 story round types in learning-research, of which 15 were built, and asked for more to be built alongside the stories. Composed from the existing readings, no library change.
- `kinds/story_structure.py`: `_feelings`, `_notin`, `_next` and their kinds `feelings`, `notin`, `next_event` (taps over `_tap`, which retries another story when two cards say the same); `FEELING_FAMILIES` keeps a synonym out of the wrong cards. `mechanics.py` three `Mode`s; `rounds.py` three templates (the story-listening skill) and icons.
- `engine/policy.py` `STORY6_KINDS`, `utility@55` (the current version), `utility@54` kept; `engine/pathway.py` `STORY6_FROM = 55`, `STORY6_MODES`, every older band set without them.
- Tests: `test_story_structure.py` (each kind builds one right answer from every seed, the three derivations, the version binding); `test_engine.py`, `test_server.py` for the new counts and policy id; `tests/fixtures/player-journey.json`, `web/openapi.json` and `web/src/api.generated.ts` regenerated.
- `docs/stories.md`. Not done: the other 22 round types (problem and fix, then and now, the science kinds, say it back) are for the next pass; only 4 of the 45 stories carry a feeling, so how do they feel waits on stories written for it.

**The stories pack grows from 22 to 45 stories (pack version 5).** The owner (2026-12-14) asked for the stories the game needs to be written and approved automatically. Fictional stories only.
- `packs/stories-heard.toml` version 5: the 45 approved stories, exported with `flashtap stories export`. 23 are new, across maths (sharing, money, time, length, shapes), science (floating, melting, plants, living things, light), humanities and PSED topics, Reception to Year 2. They were written on the free model group (Ember writes and edits, Iceman judges), then approved by the auto-approve policy (judge score, structure reading, two sanity readers) or by the strata-agent `story` task, where an author agent edits until code checks, a blind judge and a sanity reader pass the exact text.
- One story (`a-journey-on-a-map-12-v2`) had a question of kind `cause`, which a pack cannot hold; it became a `detail` question with skill `cause` (a hand edit kept as a `manual` candidate) so it exports.
- Ran: `flashtap stories export`, `flashtap content check`. Every story carries a structure reading, so all five story kinds (scene, compare, cause, sum, difference) now build from the pack, but they stay in `rounds.DISABLED` (opening them needs a policy version). With real stories a draw could word two cards, causes or places alike, which made invalid rounds (`story_cause` "two places look the same", `story_scene` "pieces that look the same belong in different places", `story_compare` "repeated options"): `kinds/story_structure.py` now retries another story (`_clean`, 40 tries) when a draw does. Tests: the held-back kinds build a valid round on 300 seeds of every step; the tests that said those kinds cannot build now remove the pack's stories first; the voice sweep cuts a story as the round says it (a paragraph ending on a quoted "Hello!" cuts differently alone); the `who` and voice-lines tests no longer name a story that is not there. No template version is raised: a draw that was clean before is built exactly as before (the same draws, the same shuffles), and a draw that gives way is one that made an invalid round (`mechanics.check` refused it), so no recorded round changes. Review round 1: `_clean` also retries when `_pick` finds no story, the scene guard refuses things that look alike only when the story puts them in different places, and the comment on `rounds.DISABLED` says what it holds now.

**Music: a beat, high and low, loud and quiet, a rhythm (0.102.0, utility@54).** The owner (2026-12-14, "yes please" to the music components left over) asked for `BeatTap`, `PitchLadder` and `StepSequencer` to be used. Four practice kinds, each with a held-out form in words, on four skills from the research graph. Details in `docs/music.md`.
- **New** `packs/music.toml` (draft): pack `music`, skills `music.pulse.keep` (research `music.listening.keep_pulse`, L0.3), `music.pitch.high_low` (`music.listening.pitch_high_low`, L0.4), `music.dynamics.loud_quiet` (`music.listening.loud_quiet_fast_slow`, L1.1) and `music.rhythm.make` (`music.performing.play_instruments`, L1.2). `packs/core.toml` version 8 (domain `music`); `curriculum/ids.toml` (4 mappings) and `bundle.json` re-synced from learning-research 6e63e49a (141 skills, 110 objectives).
- **New** `kinds/beats.py`: `tap_beat` (a pulse to tap along to, over `BeatTap`; options are the verdicts steady, early and late) and its held-out `which_steady`. **New** `kinds/tones.py`: `hear_higher` and `hear_louder` (sounds over `PitchLadder`, one thing differing between them) and the held-out `which_higher` and `which_louder`. **New** `kinds/rhythm.py`: `copy_rhythm` (over `StepSequencer`; options are every pattern the board can make, 16, 64 or 64) and the held-out `which_rhythm`.
- `mechanics.py`: eight `Mode`s, `Mechanic.STEP_PATTERN` (a choose round judged as a stamp grid is), `BeatPicture`, `LadderPicture`, `SequencerPicture`, `Round.beat`, `ladder`, `sequencer` and their checks. `distractors.py`: five names (`tapped_early`, `tapped_late`, `lower_sound`, `quieter_sound`, `beat_moved`).
- `engine/pathway.py` `MUSIC_FROM = 53`, `MUSIC_MODES`, `BANDS_BEFORE_MUSIC` and every older band set without them; `engine/policy.py` `MUSIC_KINDS`, `SKILLS_SINCE[53]`, `utility@53` (the current version; `utility@52` still replays); `engine/model.py` counts a pattern's options for the chance of a guess; `voice.py` sweeps `STEP_PATTERN` as a set clock. Said lines stay few: the rhythm is printed, the sounds are heard from their buttons.
- Web: `web/play/Board.tsx` `TapTheBeat`, `StepTheRhythm` and a `PitchLadder` in place of the tiles; `web/play/turns.ts` `beatVerdict`; `PlayScreen` labels, `api.ts` `MODES` (the practice kinds only), mock fixtures, `quickBeat` handler, stories `TapTheBeat`, `WhichSoundIsHigher`, `CopyTheRhythm`, six new baselines; `web/openapi.json` and `api.generated.ts` regenerated.
- **New** `tests/unit/test_music.py`, `web/tests/integration/music.test.tsx` and tests of `beatVerdict`; the existing counts (packs 19, objectives 110, policy `utility@54`, the modes list) and the journey fixture updated.
- **New** `docs/music.md`; `docs/content.md`, `docs/explore.md` and `AGENTS.md` updated.
- Review fixes (CodeRabbit on #185): `kinds/tones.py` `VOLUME_STEP` closes up with the steps, so the gaps shrink as the levels promise; `engine/model.py` `RoundShape.options` counts a beat's three verdicts and a sound round's sounds, so a guess is weighed among the options really offered; `play/Board.tsx` a second pick of a wrong sound is not another try and a finished beat round is inert; `play/turns.ts` `beatVerdict` takes the raw taps so a tap far off still says early or late; `music.test.tsx` steps a fake clock between taps.

**Try it and see: a robot, a mirror, paints and a tank (0.101.0, utility@52).** The owner (2026-12-14: "do all but music in one pr") asked for the rest of the strata-react components after `ChartBuilder`, music apart: `GridWorld`, `StampGrid`, `ColourMixer` and `Experiment` (all in strata-react 2.6.0). Each is a practice kind with a held-out form, ten kinds in all, on five skills from the research graph.
- `src/flashtap/kinds/robot.py`: a run of commands is printed as words ("right, down"), not arrow glyphs, because no bundled face has them and the visual check refuses a system font.
- **New** `packs/explore.toml` (draft): pack `explore`, skills `computing.robot.commands` (research `computing.eyfs.programmable_toy_commands`, L0.4), `computing.robot.predict` (`computing.cs.predict_program_behaviour`, L1.2), `maths.geometry.symmetry` (`maths.geometry.shapes.line_symmetry`, L1.2), `art.colour.mixing` (`art.techniques.colour_mixing`, L0.4) and `science.materials.properties` (`science.materials.everyday_properties`, L0.3), with their ids in `curriculum/ids.toml` and `bundle.json` re-synced from the research repository (137 skills, 108 objectives); `packs/core.toml` (version 7) gains the domains `computing` and `art`.
- **New** `kinds/robot.py`: `steer_robot` (pick the commands that take the robot to the star) and `robot_ends` (pick the square a run of commands ends on), over `GridWorld`, with the held-out `robot_commands` and `robot_where` told in words. A move into a wall or off the grid leaves the robot where it is; every wrong run ends elsewhere, so only one run reaches the star. Slips named: one move short, one past, a move the other way, the square beside the end.
- **New** `kinds/mirror.py`: `make_mirror` (Make it match) over `StampGrid`: at the first step the mirror stamps both sides and a picture is shown to copy, then half a picture is given and the learner stamps the other half; held-out `mirror_side` (which column a mirror puts a square in). **New** `kinds/paints.py`: `mix_colours` over `ColourMixer` (three paints, then four with white; what a pair makes is shown only after Check) and the held-out `mix_makes`. **New** `kinds/floating.py`: `predict_float` over `Experiment` and `SinkFloat` (plain things, then the tricky ones: a boat floats, a paperclip sinks) and the held-out `which_floats`.
- `mechanics.py`: ten `Mode`s, `Mechanic.STAMP_GRID` and `Mechanic.MIX_PAINTS` (both choose rounds whose options are every grid or pair the board can reach, judged as a set clock is), `Round.grid`, `stamps`, `mixer`, `experiment` and their models, `check()` for each (a stamp grid's options are whole grids and mirrored on a mirrored board, a mixer has every pair of paints, an experiment is two things it can do); `distractors.py` nine names for the slips; `kinds/__init__.py` `Body`; `rounds.py` ten templates and their icons.
- `engine/pathway.py` `EXPLORE_FROM = 52`, `EXPLORE_MODES`, `BANDS_BEFORE_EXPLORE` and every older band set without them; `engine/policy.py` `EXPLORE_KINDS`, `SKILLS_SINCE[52]`, `utility@52` (the current version), `utility@51` kept; `engine/model.py` `RoundShape.options` counts a stamp grid's and a mixer's whole answer set; `voice.py` sweeps the two new mechanics as a set clock's.
- What is said stays few: the commands, the squares and the grids are printed and not said (a different line for every seed would be a clip for each), and feedback is one line however many tiles.
- Web: `play/Board.tsx` `GridView`, `ExperimentView` (in `Choose`), `StampTheGrid` and `MixThePaints`; `play/turns.ts` `outcome` ends an experiment on its one run; `PlayScreen.tsx` labels, `api.ts` `MODES` (the held-out kinds stay out), mock fixtures and `finishThePicture`; `openapi.json` and `api.generated.ts` regenerated; stories and baselines for the five practice kinds.
- Tests: **new** `test_explore.py` and `web/tests/integration/explore.test.tsx`; `test_rounds.py`, `test_engine.py`, `test_server.py`, `test_cli.py`, `test_content.py` and the end-to-end pack count updated; the player journey fixture regenerated.
- **New** `docs/explore.md`; `AGENTS.md` updated.

**The engine's draw is the shared engine's (0.101.1, utility@53).** The owner (2026-12-14): move Flashtap onto the shared engine, `strata_python.recommend`, so a change to it benefits every app, not only this one. The chance of every round is the same as under utility@52 (for a given key the draw differs, so a learner meets different rounds, in the same proportions), and a simulation (60 learners, 6 sessions, 6 seeds) learns the same within noise (-0.23 ± 0.23 skills).
- `engine/policy.py`: `_engine_draw` makes the draw (softmax of utility at `policy.tau`, `policy.epsilon` of a uniform share spread over areas and then kinds) through `recommend.decide`, with the chance of every candidate read back from its record; the round's seed and a choice's second offer come from a generator of their own. `ENGINE_FROM = 52`; utility@51 and before keep their own draw and replay.
- `tests/fixtures/player-journey.json`, `web/openapi.json`, `web/src/api.generated.ts`: regenerated (journeys are planned by the engine; the schema carries the current policy id). `tests/unit/test_slow.py` searches 4,000 keys, not 400, for the kind it needs.
- `tests/unit/test_engine.py`: the chances of @52 and @53 agree for every candidate; the version lists; the exploration check draws 300 times, not 60 (a different stream).
- `pyproject.toml`, `uv.lock`: strata-python 1.0.1 (the engine's own score, group-shared slice and chances came in with it; 1.0.0 changed `stories.Story` positional arguments, which this repo does not use).
- Not done: the engine's decision log is not used; this app keeps its own, which is richer.

**Build the chart: Make a tally and Make a pictogram (0.100.0, utility@51).** The owner (2026-12-14: "continue with chartbuilder") asked for the next strata-react component; `ChartBuilder` (strata-react 2.6.0, issue #498) makes a chart a count at a time, the making that Count the tally and Which has the most only read. The research graph's skills already say it ("show them in a one-to-one pictogram", "construct pictograms"), so no new skill or pack: the kinds credit `maths.data.pictogram_one` and `maths.data.pictogram_scaled`, and their held-out forms are the reading kinds that already hold those skills out (Count the pictures, Tally for a number). A chart is answered and judged as a set clock is: the options are every set of counts it can hold, an option's id is the counts in row order, Check sends the one on the screen.
- **New** `kinds/builds.py`: `make_tally` (a tally of a number, to 10, 20, 30; the gates-counted-as-one slip) and `make_pictogram` (two rows to 5, two to 8, three to 4, from the picture catalogue's animals; one row out, rows swapped). `mechanics.py` `Mechanic.BUILD_CHART` (in `CHOOSE`), `ChartPicture`, `ChartCategory`, `Round.chart`, `check` (only a build-chart round has a chart, an option for every set of counts, categories told apart); `distractors.py` `ONE_ROW_OFF`, `ROWS_SWAPPED`; `kinds/charts.py` `things` (the pictogram's rows, shared).
- What is said stays few: the pictogram's counts are printed, not said (a line for every thing and count would be millions of clips); `voice.py` sweeps a build-chart kind with a set clock's seeds (`BUILT`).
- `engine/pathway.py` `BUILD_FROM = 51`, `BUILD_MODES`, `BANDS_BEFORE_BUILD`, every older band set without them; `engine/policy.py` `BUILD_KINDS` (waiting on the numerals; not in `SKILLS_SINCE`, since both skills joined the graph at utility@28 and a replay keeps them), `utility@51` (the current version), `utility@50` kept.
- Web: strata-react raised to ^2.6.0 (the first with `ChartBuilder`); `play/Board.tsx` `BuildTheChart`; `PlayScreen.tsx` labels, `api.ts` `MODES`, mock fixtures (`chart: null` everywhere, two new rounds); `openapi.json` and `api.generated.ts` regenerated; stories `MakeATally`, `MakeAPictogram`, `MakeAPictogramPhone` and their baselines.
- Tests: **new** `test_builds.py` and `web/tests/integration/builds.test.tsx`; `test_rounds.py` (a chart's every set of counts is an option), `test_engine.py`, `test_server.py`, `test_cycles.py` updated; the player journey fixture regenerated.
- **New** `docs/builds.md`; `AGENTS.md` updated.
- Review fixes (CodeRabbit and strata-agent on #181): `mechanics.check` requires a chart round's option ids to be exactly the counts (the web board looks them up), the build kinds' steps say what they ask and not "to pick from" (`rounds._built`), a duplicate `BUILD_MODES` union removed; the chart skills are not in `SKILLS_SINCE[51]` (both joined the graph at utility@28, and a replay would have removed them); `RoundShape.options` counts a chart's whole answer set (`builds.answer_set`), so the engine's, the simulated learners' and the recorded attempts' chance of a guess agree.

**Round the ring: seasons and life cycles (0.99.0, utility@50).** The owner (2026-12-14) asked for more subject kinds on the strata-react components; `CycleWheel` (already exported by the locked strata-react 2.4.9) is the next one after `Hotspots`. A cycle is an anchored sequence judged as any put-in-order round, drawn as a ring.
- **New** `packs/science.toml` (draft): pack `science.cycles`, skills `science.earth.seasons` (band L1.1) and `science.biology.life_cycles` (research ids in `curriculum/ids.toml`, `bundle.json` re-synced: 132 skills, 105 objectives) and five `[[cycles]]` (`cycle.seasons`, `cycle.frog`, `cycle.butterfly`, `cycle.plant`, `cycle.chicken`). `packs/core.toml` 5 to 6 (domain `science`).
- `content/model.py` `PackCycle`, `Pack.cycles`; `content/registry.py` `cycles`, `check_cycles` (skill exists, no card named twice) and the cycle ids in the global id space.
- **New** `kinds/cycles.py`: `ring` (the first card fixed, the places the slots after it), the practice kinds `seasons_ring` and `life_ring`, and the held-out `season_after` and `stage_after` (the card before the answer is offered as the `backwards` slip). `mechanics.py` `RingPicture`, `Round.ring` (checked: a sequence whose slots are its places plus the anchor), four modes; `rounds.py` four templates and pictures.
- `engine/pathway.py` `RING_FROM = 50`, `RING_MODES`, every older band set without them; `engine/policy.py` `RING_KINDS`, `SKILLS_SINCE[50]`, `utility@50` (the current version), `utility@49` kept.
- Web: `play/Board.tsx` `RingBoard` (strata-react `CycleWheel` in `Arrange` when `round.ring`, a Check button greyed until every card is placed); `PlayScreen.tsx` labels, `api.ts` `MODES` (the held-out kinds stay out), mock fixtures; stories `SeasonsInARing`, `SeasonsInARingPhone`, `LifeCycle` and their baselines; `openapi.json`, `api.generated.ts` and `tests/fixtures/player-journey.json` regenerated.
- Tests: **new** `test_cycles.py` and `web/tests/integration/cycles.test.tsx`; `test_engine.py`, `test_server.py`, `test_cli.py`, `test_content.py`, `test_rounds.py` and the end-to-end pack count updated.
- **New** `docs/cycles.md`; `docs/content.md` and `AGENTS.md` updated.
- Review fixes (CodeRabbit on #180): the held-out life question names its life ("In the life of a chicken, which stage comes after egg?"), since "egg" is in every life and another life's answer would have been marked wrong; `card_id` (content/model.py) is the one rule for a card's id, used by `check_cycles` and the round builder, so "red fox" and "red_fox" are refused; `rounds._content` counts a pack that only supplies cycles.

**Find it on the map: the first geography kinds (0.98.0, utility@49).** The owner (2026-12-14) asked for the strata-react components to be used for exercises beyond maths and English; Hotspots (strata-react 2.6.0) was already built, so this is its first use: tap a place on a map. A map is a choose round whose options are its regions, so tries, feedback and reports are the tiles' own.
- **New** `packs/geography.toml` (draft): pack `geography.location`, skills `geography.location.uk_countries` and `geography.location.continents` (research ids from the curriculum bundle, band L1.2) and two hand-drawn schematic `[[maps]]` (`uk`, `world`). `packs/core.toml` 4 to 5 (domain `geography`); `curriculum/ids.toml` and `curriculum/bundle.json` re-synced (130 skills, 103 objectives, nothing else moved).
- `content/model.py` `PackRegion`, `PackMap`, `Pack.maps`; `content/registry.py` `maps` and `check_maps` (skill exists, unique region ids and names, corners inside the picture, every region big enough to tap).
- **New** `kinds/maps.py`: `find` (the practice kinds `find_country`, `find_continent`) and the held-out word sorts `which_country`, `which_continent` (their second form, so a transfer check can tell shapes learnt from names known). `mechanics.py` `MapPicture`, `MapRegion`, `Round.map` (checked against the options), four modes; `rounds.py` four templates and pictures.
- `engine/pathway.py` `MAP_FROM = 49`, `MAP_MODES`, every older band set without them; `engine/policy.py` `MAP_KINDS`, `utility@49` (the current version), `utility@48` kept.
- Web: `play/Board.tsx` `MapView` (the regions drawn as one picture inside strata-react `Hotspots`, each a button named for a screen reader and never named on the map); `PlayScreen.tsx` labels, `api.ts` `MODES`, mock fixtures; `openapi.json`, `api.generated.ts`, `tests/fixtures/player-journey.json` regenerated.
- Tests: **new** `test_maps.py` and `web/tests/integration/maps.test.tsx`; `test_engine.py`, `test_server.py`, `test_cli.py`, `test_content.py`, `test_rounds.py` updated for the new counts and kinds.
- **New** `docs/maps.md`; `docs/content.md` and `AGENTS.md` updated.
- Review fixes (CodeRabbit on #179): a map id joins the one global id space; `SKILLS_SINCE[49]` so a utility@48 replay drops the geography skills; a held-out round's right option keeps its region's id; `RoundShape.options` counts a map's regions (a simulated guess is 1 in 7, not 1 in 4); `rounds._content` records the version of a pack that only supplies maps; the held-out `which_*` forms are out of the web `MODES` (not offered for practice); the map test now checks no point is inside two regions.

**How many more: the difference between a story's counts (0.97.0, utility@48).** The owner (2026-12-14) asked for more slices of round types before the bulk story session. strata-python 0.7.24 added the `difference` round type (`difference_item`: two counts of different things, same owner, whole numbers 1 to 20, a thing counted twice skipped); Flashtap lays it out.
- `kinds/story_structure.py`: `DERIVE["difference"]` and `how_many_more` (tap how many more). `mechanics.py` `Mode.STORY_DIFFERENCE`; `rounds.py` template with subtracting as its primary skill (so it sits in subtracting's band) and the story skill as its secondary, a picture, and `rounds.DISABLED` until a story's reading has two counts of different things (none of the 13 has `quantities`).
- `engine/pathway.py` `STORY5_FROM = 48`, `STORY5_MODES`, `BANDS_BEFORE_STORY5` and every older set without it; `engine/policy.py` `STORY5_KINDS`, `utility@48` (the current version), `utility@47` kept as it was.
- Web: `PlayScreen.tsx` label, mock fixtures (not in the mock mode list: the server does not offer it); `openapi.json`, `api.generated.ts` and `tests/fixtures/player-journey.json` regenerated. No new screen, so no baseline moves.
- `engine/appraisal.py`: a kind in `rounds.DISABLED` is never listed under "Open to them next" (review finding: the learner's page would have offered a kind the engine cannot play; it applied to the sum, scene, compare and cause too).
- Tests: `test_story_structure.py` (the kind's version, band, skills and set-aside; a real round builds from a story with two counts), `test_engine.py`, `test_server.py`. `pyproject.toml`: strata-python `>=0.7.24`, version 0.97.0.

## 2026-12-13

**How many altogether: the sum a story's counts make, and hooks checked against the skills (0.96.0, utility@47).** The owner (2026-12-13) asked for the hooks and round types so stories can be written in bulk later, using common code in strata-python. strata-python 0.7.22 added the `sum` round type and `hook_skills`; 0.7.23 keeps a reading's `hooks` when it is loaded, which the check below needed.
- `kinds/story_structure.py`: `DERIVE["sum"]` over the library's `sum_item`, and `altogether` (tap how many altogether). `rounds.py`: `Mode.STORY_SUM` template, adding as its primary skill (so it sits in adding's band and never waits on a later one) and the story skill as its secondary, with a picture. It is set aside (`rounds.DISABLED`) until a story's reading has two counts of one thing, as scene, compare and cause are; none of the 13 stories has `quantities` yet.
- `engine/pathway.py` `STORY4_FROM = 47`, `STORY4_MODES`, `BANDS_BEFORE_STORY4` and every older set without it; `engine/policy.py` `STORY4_KINDS`, `utility@47` (the current version), `utility@46` kept as it was.
- `content/registry.py` `_structure_problems`: a hook that names a skill the packs do not have is a problem, so a typo cannot quietly drop a story from a subject; `stories.check_pack` checks an export against the packaged skills.
- Web: `PlayScreen.tsx` label, mock fixtures; `openapi.json` and `api.generated.ts`; `tests/fixtures/player-journey.json` regenerated. No new screen: the kind is set aside, so the server does not offer it and there is no new baseline.
- Tests: `tests/unit/test_story_structure.py` (the sum's version, band and skills; a hook with an unknown skill is refused, a known one is not), `test_engine.py` (replay entry for utility@46), `test_server.py`. `pyproject.toml`: strata-python `>=0.7.23` (0.7.22 drops a reading's hooks, so the new check would pass any skill).

**Four more story kinds: fill the gap, fix the story, which sentence said it, second or third (0.95.0, utility@46).** The owner (2026-12-13) asked for the hooks, components and round types to be built so stories can be written in bulk afterwards, and for common code to live in strata-python and strata-react. The four items are strata-python's (`stories.rounds`: `gap_item`, `fix_item`, `clue_item`, `ordinal_item`, PR 236, release 0.7.21); Flashtap only lays them out. All four build from the 13 pack stories as they are, with text alone, so no new component was needed.
- `kinds/story_structure.py`: `DERIVE` and the tap layout take the four new types; a Fix the story round tells the story, says "Now listen again", then tells it with one sentence changed (review finding: with only the changed telling the learner had nothing to compare against); a wrong answer's feedback no longer ends in two full stops. `mechanics.py` four new `Mode`s (`story_gap`, `story_fix`, `story_clue`, `story_ordinal`); `rounds.py` four templates (all credit `language.listening.story`) and pictures.
- `engine/pathway.py` `STORY3_FROM = 46`, `STORY3_MODES`, `BANDS_BEFORE_STORY3` and every older set without them; `engine/policy.py` `STORY3_KINDS`, `utility@46` (the current version), `utility@45` kept as it was.
- Web: `api.ts` modes, `PlayScreen.tsx` labels, mocks (fixtures and handlers), `early.test.tsx`, `PlayScreen.test.tsx`, `play.stories.tsx` (four new stories with light and dark baselines); `openapi.json` and `api.generated.ts` regenerated.
- Tests: `tests/unit/test_story_structure.py` (each kind has one right answer, gap and fix change one word, ordinal asks second or third, versions 45 and 46 hold the right kinds), `tests/unit/test_server.py`. `docs/stories.md`, `AGENTS.md`. `pyproject.toml`, `uv.lock`: 0.95.0 and strata-python 0.7.21.

**Suggest an edit: ask the editor for a change in a few words (0.94.0).** The owner asked for a way to pass a short request to the edit model with the story, with a waiting status that Review skips. strata-python's statuses are fixed (draft, review, approved, retired) and `review` was unused, so `review` now reads **Edit requested** rather than a new status needing a library release; the story goes there when the request is queued and back to `draft` when the job ends, however it ends.
- `stories.py`: `suggest` sends the request to `edit-story` as an `owner_request` issue on the story, applies the patch with the library's checks, judges the result and keeps it as a new attempt with its parent (`add_manual`, so it reads as a hand change on the story page and never moves a person's pick). `jobs.py`: `story_edit` job (reads the structure afterwards, never retries, always hands the story back). `stories_api.py`, `server/app.py`: `POST /api/v1/stories/{id}/edit` (`EditIn`, 3 to 500 characters; refused when an edit is waiting or the story is approved or retired). `web/openapi.json`, `web/src/api.generated.ts`: the new route.
- `web/src/screens/SuggestEdit.tsx` **new**: the box and button, on the review page and the story page. `StoriesScreen.tsx`: `review` is worded Edit requested, and Review (the button and the queue) counts drafts only. `web/src/api.ts`, `web/src/mocks/handlers.ts`: `suggestEdit` and its mock.
- Review findings: the story is claimed with one conditional update (`draft` to `review`) before the job is queued, and given back if queueing fails; a story left in `review` with no queued or running job (cancelled from the jobs page) is moved to `draft` and claimed again, as two conditional updates so two requests cannot both reclaim it; the prompt is trimmed before its length is checked; an edit the judge could not read is not kept; Approve, Reject and the box lock each other while one is being sent; the Status select offers Edit requested only when the story is in it, and `PUT /status` refuses `review`.
- Tests: `tests/unit/test_stories_api.py` (queued, skipped while waiting, comes back as a new attempt, a refused patch and an editor that is away both hand the story back), `tests/unit/test_stories.py`, `web/tests/integration/StoriesScreen.test.tsx`. `docs/stories.md`. `pyproject.toml`, `uv.lock`: 0.94.0. Baselines: the Reviewing and story page screens change for the box.

**Review button: approve or reject stories one after another (0.93.0).** The owner asked for an easier way to decide on stories. The Stories list has a Review button (shown while any story is neither approved nor retired) that opens the first such story by title, with its text, questions and keys. Approve sets `approved`, Reject sets `retired`; the screen then moves to the next story waiting, or back to the list when none is left.
- `web/src/screens/StoryReviewScreen.tsx` **new**, route `stories/review` in `web/src/routes.tsx`. `StoriesScreen.tsx`: the Review button and `needsDecision`. `StoryScreen.tsx`: the text and questions are now the exported `StoryReading`, shared with the review page.
- `web/tests/integration/StoriesScreen.test.tsx`: Review flow tests; `web/stories/stories.stories.tsx`: Reviewing story. `web/tests/visual/baselines/screens-stories--reviewing--light.png` and `--dark.png` **new**; the Stories list, phone and `stories--needing--*` baselines change for the Review button. `docs/stories.md`: the Review flow. `pyproject.toml`, `uv.lock`: 0.93.0.

**Test: a `contains` link in the moved-thing scene (no release).** strata-agent's review of PR 172 (read after it merged) asked whether `contains` is counted by the thing it places. The library's `scene_item` keys every position and contains link by `a` (the thing) to `b` (where it is), so the filter matches it; the test now says so.
- `tests/unit/test_story_structure.py`: a container holding two things keeps both, and a thing in two containers is left out.

**Where things were skips a thing the story moved (0.92.0).** strata-python refuses a scene when any thing is placed in two places, which is why three of the six newest stories could not build it. A thing that moves has no one place to put it, so the board now leaves it out and keeps the things placed once (two are still needed).
- `kinds/story_structure.py`: `_scene` drops position and contains relations of a thing that has more than one. `tests/unit/test_story_structure.py`: a moved thing is left out, and too few remaining still cannot build. `pyproject.toml`, `uv.lock`: 0.92.0.

**Next to on a side: "next to X on the left" (0.91.0).** The owner noticed "Which one is on the left of X?" has many pictures to its left, so it has no one answer. The two prompts that name a side of a named picture now ask "Which one is next to X on the left?" (and right), and the "Yes!" and miss messages name the neighbour and the side too.
- `kinds/position.py`: Left and right's named-neighbour step and Next to's side step reword their prompt and "Yes!" line. `rounds.py`: both templates are version 2, so a stored version-1 round is refused rather than rebuilt with different words. `tests/unit/test_position.py` reads the new wording. The server's voice job makes the new lines.
- `pyproject.toml`, `uv.lock`: version 0.91.0.

**Rounds from a story's structure: nine new kinds (0.90.0, utility@45).** The owner (2026-12-13) asked for all the round mechanics to be built while the readings are made. strata-python's `strata_python.stories.rounds` derives nine round types from a story's structured reading; Flashtap now has a kind for each, over the pack, with the same mechanics it already had (pick one by ear, put in order), so no new component was needed.
- `kinds/story_structure.py` (**new**): `told()` loads each pack story that carries a reading; `DERIVE` maps a kind to its derivation; `pool(kind)` is the stories that can build it; `without_stories()` names the kinds none can. Pick kinds (Which came first, Who did it, True or false story, How many in the story, More in the story) say the story and a prompt and take their answers on hover; Story in order and Where the story went are arrangements of its events and places; Cause and effect and Where things were are the matching and drag-to-place forms.
- `mechanics.py` nine new `Mode`s (`story_order`, `story_first`, `story_route`, `story_scene`, `story_count`, `story_compare`, `story_who`, `story_cause`, `story_truefalse`); `rounds.py` nine templates (all credit `language.listening.story`; the count kind also credits `maths.numerals.recognise` as a secondary skill), pictures, and `DISABLED` now holds the story kinds no pack story can build: today Where things were, More in the story and Cause and effect, because none of the 13 stories has two position relations, two counts of different things or two cause relations. The voice sweep, Mixed, the journey fixture and the API's mode list skip them; adding a story that can build one switches it on (a pack version raise).
- `content/model.py` `PackStory.structure` (the reading as compact JSON); `content/registry.py` checks it loads as a story over the pack's own text; `stories.py` `export_stories` keeps the newest reading scoring 0.9 or more and `render_pack` writes it. `packs/stories-heard.toml` version 3: the 13 stories' readings (all score 0.98 or more), exported on the owner's machine, with a duplicate character removed from two readings. Review fixes: Who did it and the true or false statements are composed in `kinds/story_structure.py` (the library's prompts read badly aloud), the pool retries other stories when one cannot build, Cause and effect needs two distinct pairs, Where the story went has only its three-place step, `DISABLED` is a literal (a test keeps it equal to what the pack can build) so a broken pack still starts `content check`, and utility@45 no longer re-announces the story skill (`SKILLS_SINCE`).
- `engine/pathway.py` `STORY_MORE_MODES`, `STORY2_FROM = 45`, `BANDS_BEFORE_STORY2` and every older set without them; `engine/policy.py` `STORY_MORE_KINDS`, `utility@45` (the current version), `utility@44` kept as it was.
- Web: `api.ts` modes, `PlayScreen.tsx` labels, mocks (fixtures and handlers), `early.test.tsx`, `PlayScreen.test.tsx`, `play.stories.tsx` (six new stories with light and dark baselines); `openapi.json` and `api.generated.ts` regenerated.
- Tests: `test_story_structure.py` (**new**), `test_stories.py` (export keeps a reading), and the version lists in `test_engine.py`, `test_server.py`, `test_mistakes.py`, `test_rounds.py` (the generic checks skip the set-aside kinds), `test_journey.py` with `tests/fixtures/player-journey.json` regenerated.
- `pyproject.toml` 0.90.0; `docs/stories.md`, `AGENTS.md`.

## 2026-12-12

**Stories keep a structure reading (0.89.0).** The owner (2026-12-12) asked to build out the rest of the story work; gap, order and cause rounds need to know who is in a story and what happens in which sentence. strata-models' `describe-story` role gives that reading and strata-python 0.7.19 holds it to the text (`structure_checks`, `structure_supports`); this keeps each reading and asks for one after every story run. No round uses a reading yet.
- `learners/models.py` `StoryStructure` (**new**, table `story_structures`, append-only: the reading as given, its checks' share passed, the round kinds it supports, the problems found) and migration `20261212_82ee63fee9eb`.
- `stories.py` `describe` (reads the candidate in use or one named, keeps the reading) and `structure` (the newest); `jobs.story_run` reads the structure after a run that gave a draft, and a reading that fails is not a failed run.
- `flashtap stories describe <id> [candidate]`; `GET` and `POST /api/v1/stories/{id}/structure` (`StructureOut`; 404 when none, 503 when strata-models gave none); `openapi.json` and `api.generated.ts` regenerated.
- `pyproject.toml`, `uv.lock`, `AGENTS.md`: strata-python `>=0.7.19`; version 0.89.0. Tests in `test_stories.py` and `test_stories_api.py`; `docs/stories.md` has the section.

**Hear a story and answer, and Heard in the story (0.88.0, utility@44).** The owner (2026-12-12) asked for the rest of the story work to be built out, with stories as data and rounds reading them from a reviewed pack. First round kinds over the pack from the previous change: the story is said, then a question about it, and the learner taps the answer (`language.listening.story`, L0.2); its held-out form says the story and asks which sentence was in it.
- `src/flashtap/packs/stories-heard.toml` (**new**, version 1, draft): the 13 research stories (65 questions), written from the research packs through `stories.from_pack` and `render_pack`, the text the Stories screen already holds, because the export reads the live database, which a cloud session cannot reach; the owner's `flashtap stories export` replaces it with the approved ones.
- `src/flashtap/kinds/story_rounds.py` (**new**): `hear_story` (only `detail` questions; a step needing three answers draws a question that has three) and `heard_in_story`; `mechanics.py` `Mode.STORY_ANSWER`, `Mode.STORY_HEARD`; `rounds.py` the templates (the phrases say themselves on hover, never read in turn, which would cut a long story short; a round names the pack it came from, both kinds), pictures and `content_of`.
- `engine/pathway.py` `STORY_FROM = 44`, `BANDS_BEFORE_STORY` and the older band sets without it; `engine/policy.py` version 44, `STORY_KINDS`, `OFFERS`, `SKILLS_SINCE`; utility@43 and before replay without the new kinds.
- Tests: `tests/unit/test_story_rounds.py` (**new**); `test_engine.py`, `test_server.py`, `test_cli.py`, `test_rounds.py` list the new kinds; two tests that sample random play (`test_mistakes.py` probes, `test_engine.py` likes) look at more rounds, and the learned play-off test plays six sessions, because a new open kind moved the random draws; `tests/fixtures/player-journey.json` regenerated.
- Web: `api.ts` `MODES`, `PlayScreen.tsx` labels, mock fixtures and handlers, the two play stories and integration cases, four baselines (`screens-play--hear-a-story-and-answer`, `--heard-in-the-story`, light and dark); `openapi.json` and `api.generated.ts` regenerated.
- `docs/stories.md`, `docs/content.md`, `AGENTS.md`: the round and the pack; `pyproject.toml`: version 0.88.0. Review fixes on #168: `check_pack` (so `flashtap stories export`) refuses a pack with no detail question or fewer than two stories; both kinds are recorded as depending on the pack.

**Stories can be kept in a content pack (0.87.0).** The owner (2026-12-12) asked to build out the rest of the story work: the stories are data, and rounds should get theirs from a reviewed pack, not the live database, so a round replays and the offline player can have it. This is the data half; the round that uses it follows.
- `src/flashtap/content/model.py`: `StoryQuestion` and `PackStory` (**new**) and `Pack.stories`; a story's id is a slug that may hold hyphens, so it is not an `Id` and stays out of the global id space.
- `src/flashtap/content/registry.py`: `Registry.stories` and `_stories`, run by `content check` and at server start: a key must be one of the choices, a sequence's key must put every choice in order, a question needs two different choices, evidence must point at a sentence of the story.
- `src/flashtap/stories.py`: `export_stories` (the approved stories, or the ids named, as the candidate in use has them; one with no candidate in use is an error, never skipped) and `render_pack`; `src/flashtap/cli.py`: `flashtap stories export [ids] [--status] [--out]` writes `packs/stories-heard.toml` and raises its version only when the text changed.
- The export reads the pack back as the server will (`stories.check_pack`) and refuses to replace the file when a story would stop it loading; a sentence that ends inside a quote still counts; U+007F is escaped.
- `tests/unit/test_stories.py`: export, read-back through the content checks, the broken-key and evidence checks, the CLI version rule, the no-candidate error.
- `docs/content.md`, `docs/stories.md`: the pack and the export step. `pyproject.toml`: version 0.87.0.

**Story judging uses strata-python 0.7.17's v5 judge preset (0.86.0).** The owner asked to deploy judge v5. strata-models made it its judge (it caught more held-out faults than v1 on three judge models and flagged no more clean stories than v1), and strata-python 0.7.17 sends it from `judge_story`/`run_story`, so Flashtap only needed the newer library.
- `uv.lock`: strata-python 0.7.6 to 0.7.17 and the floor in `pyproject.toml` and `AGENTS.md` is now `>=0.7.17,<0.8`, so a wheel upgrade cannot keep an older library that still judges with v1.
- `src/flashtap/migrations/20261212_f240192479bb_story_marks_table_and_candidates_.py` (**new**): 0.7.17's story tables also declare a `story_marks` table (review marks) and a nullable `deleted` column on candidates, so the models changed; the revision adds both (nothing existing is rewritten, and the deploy migrates the live database at start). The job test failed without it, which is how it showed.
- `pyproject.toml`: version 0.86.0.
- Stories already judged keep their v1 readings, and the Stories screen's "Judge again" reads one attempt with v5. A story's automatic best compares totals across all its attempts, so a story with some attempts read by v1 and one by v5 compares unlike readings: judge all of a story's attempts again (the live stories are re-judged together after this is deployed) until strata-python's store compares only readings of the same preset (filed as a library issue).

**Long story text fits its tile and the screen (0.85.0, branch `claude/long-text-fit`).** The owner (2026-12-11) asked that story rounds with more text in the question and the answers size to fit the components and the viewport, with unit and visual tests. strata-react released `fitText` for this (2.4.9, its PR 556), so the stand-in this PR first carried is gone.
- `web/play/fit.ts` (**new**): `tileText` (picture, sentence, wrapped, plain) and `promptSize` (normal up to 45 characters, long to 90, longer above).
- `web/play/Board.tsx`: a multi-word answer of 12 or more characters is drawn as text and the grid gets ChoiceGrid's `fitText` when any answer is one: the longest answer sets every tile's size, a word is never broken (the owner, 2026-12-11: breaking a word works against teaching reading), a tile grows taller rather than truncate. A long prompt carries `data-prompt`.
- `web/src/styles/theme.css`: the smaller prompt sizes (a heading is the app's, not a component's).
- `web/package.json`, `web/package-lock.json`: strata-react `^2.4.9`.
- Tests: `web/tests/unit/fit.test.ts` (**new**), `PlayScreen.test.tsx` (story question: whole answers, prompt step), stories `StoryQuestion` and `StoryQuestionPhone` with a msw handler (**new**), their baselines, and every baseline that moved because main added a Stories entry to the sidebar since this branch began.
- `pyproject.toml`, `uv.lock`: version 0.85.0.

**Keep research story packs as stories, and a title for stories kept without one (0.84.0, branch `claude/stories-import-*`).** The owner (2026-12-12) asked why the Stories screen was empty when the research had thirteen finished stories: this is the importer, and a fix for the list showing each id where a title should be.
- `src/flashtap/stories.py`: `from_pack` turns a learning-research pack (`exercises/stories/packs/*.json`: numbered sentences, choice ids, a sequence's key as a list) into the brief and the text the store keeps; `import_pack` keeps it as one `manual` attempt scored by the code checks only, never the automatic best until the judge has read it. Running it twice adds nothing (a check then insert, not one transaction: two imports of the same pack at the same moment could both add an attempt; strata-python's `add_manual` would need an only-if-empty option to close that).
- `src/flashtap/cli.py`: `flashtap stories import <files or folders> [--band]`; the band is given, never read from the pack (a pack's reading level is a school-year label, not a pathway band), so by default the story is kept unbanded.
- `src/flashtap/stories_api.py`: `title_of`: a story whose brief has no title (the first import's shape; a brief cannot change once made) shows its newest attempt's title, then its id, so those stories need no delete and re-import.
- `tests/integration/test_cli_end_to_end.py`: import, list, show and a second import over the real database.
- `tests/unit/test_stories.py`, `tests/unit/test_stories_api.py`: the pack's text and keys, import once, the CLI on a folder and a file, and the title fallback.
- `docs/stories.md`, `pyproject.toml`, `uv.lock`: the importer is listed as built; version 0.84.0.

**The rating faces are strata-react's `FaceScale` (0.83.0, strata-react 2.4.8, branch `claude/face-scale`).** The owner (2026-12-11) said the strata-react requests were done and asked for a start on using them. strata-react #531 (`FaceScale`, built on `FeelingFace`) was written from Flashtap's own rating faces, so the app drops the emoji.
- `web/package.json`, `web/package-lock.json`: strata-react `^2.4.8`.
- `web/play/Board.tsx`: `HowWasIt` is a `FaceScale` over the same three steps (`1` "Liked it", `0` "It was all right", `-1` "Did not like it"), one tap stores, same optional "How was that one?" question; the `ChoiceGrid` of Noto emoji tiles and its `FACES` list are gone. The faces on the Learner screen's counts stay emoji pictures for now.
- `web/tests/integration/PlayScreen.test.tsx`: the faces are radios now (`getByRole('radio', ...)`), not grid rows.
- `docs/implementation-plan.md`, `docs/progress.md`, `pyproject.toml`, `uv.lock`: the faces are no longer listed as ChoiceGrid tiles; version 0.83.0. Review fixes: a test that the sad face stores -1, `pickMarks`' comment no longer names a face, the `rated` faces baselines rewritten.

**The Stories screen, first part (0.81.0, branch `claude/stories-screen-*`).** The owner (2026-12-12) asked to start on the Stories screen while the voice sweep waited for review: this is the list and one story's attempts, build step 4 in `docs/stories.md`; editing by hand, comparing, round preview and weights are still to do.
- `web/src/screens/StoriesScreen.tsx` (**new**): `/stories`, the finding (how many need a look), a status filter in the URL (`?show=`), a sortable table of stories with the band, status, the attempt in use and whether it needs a look; an empty state that names `flashtap stories write`.
- `web/src/screens/StoryScreen.tsx` (**new**): `/stories/:id`, the pick against the best (`chosen`, `auto` and `best` are attempt ids, found in the attempt list), every attempt best first with marks (in use, best, not judged), each row opening to the numbered text, questions and keys, a meter per score category and the checks' issues; **Use this one**, **Judge again**, **More attempts** and the status select, each an `AsyncButton` or action with its failure shown.
- `web/src/api.ts`: the story types and calls (`stories`, `story`, `chooseCandidate`, `setStoryStatus`, `moreAttempts`, `judgeAgain`) and their query keys; `web/src/routes.tsx`, `web/src/screens/Layout.tsx`: the routes and a Stories entry in the navigation.
- `web/src/mocks/stories.ts` (**new**), `web/src/mocks/handlers.ts`: invented stories (a hen with three attempts and a pick that is not the best, a duck's bag with none picked, a boat approved, and a walk whose run has made nothing), handlers for every story route that change what the server holds, and named loading, error and empty states.
- `web/tests/integration/StoriesScreen.test.tsx` (**new**): seventeen tests over the real routes: the finding and rows, the filter in the URL, empty and error states, the navigation entry, reading and choosing an attempt, what the checks found, a story with no attempt yet or none usable automatically, a missing score, a question without choices and an ordering question, judging again, a refresh, more attempts, status, a missing story.
- `web/stories/stories.stories.tsx` (**new**), `web/strata-visual.config.ts`, `web/tests/visual/baselines/` (**new** baselines for the stories and the route states, light and dark; every other page's baseline moved because the sidebar gained a Stories entry, a change of one row in the navigation and nothing else, looked at on a sample): written locally with the machine's Chromium, since the pinned one is not installed here.
- `src/flashtap/stories_api.py`, `tests/unit/test_stories_api.py`, `web/openapi.json`, `web/src/api.generated.ts`: `StoryRow.title`, the spec's title, so the list and the story page say what each story is (from the parallel build of this screen, #164, folded in at the owner's request). The page also has **Clear my pick**, which hands the choice back to the best attempt.
- `web/package-lock.json`: strata-react 2.4.3 to 2.4.8 within its `^2.4.3` range (the newest release, with the story components and the text fit).
- `docs/stories.md`, `AGENTS.md`, `pyproject.toml`, `uv.lock`: what is built (the Stories bullet in `AGENTS.md` now names the two screens), version 0.81.0.
- Review fixes (CodeRabbit): a pick whose attempt is missing from the list shows a dash instead of crashing; attempts exist but none usable automatically is told apart from no attempts; a question without choices is read; an ordering question shows its right order; issues are read from `where`, `note`, `type` and `severity`; a failed status change is shown beside the select; **Use this one** is outline (one filled button per view); a **Refresh** button reads again while a queued run is still going.

## 2026-12-11

**Stories in the voice build (0.82.0, branch `claude/stories-voice-*`).** The owner (2026-12-11) asked to carry on down the build order: the voice build now sweeps chosen stories' sentences (build step 2 in `docs/stories.md`), so a round that reads a story aloud has its clips.
- `src/flashtap/stories.py`: `spoken(store)`, the paragraphs, questions and answers of the candidate in use (`best`) in every story not retired; a story with no candidate in use yet adds nothing.
- `src/flashtap/voice.py`: `wanted(..., spoken=)` cuts that text into lines like talk and prompts.
- `src/flashtap/jobs.py`, `src/flashtap/cli.py`: `story_lines()`; the `voice_build` job and `flashtap voice build` pass it.
- `tests/unit/test_stories.py`: what is spoken, retired and empty stories, the job's lines.
- `docs/stories.md`, `pyproject.toml`, `uv.lock`: the voice sweep is listed as built; version 0.82.0.

**Stories API (0.79.0, branch `claude/project-thread-bdlcvn`).** The owner (2026-12-11) asked to carry on down the build order after the store: this is the API half of step 2 in `docs/stories.md`; the voice sweep and the screen are still to do.
- `src/flashtap/stories_api.py` (**new**): the typed shapes (`StoryRow`, `StoryDetail` with every candidate and its latest score, `Started`) and the functions behind the routes. `needs_review` is true when there is no pick of a person's or it is not the best candidate.
- `src/flashtap/server/app.py`: `add_story_routes`: `GET /api/v1/stories` (filters `status`, `band`), `POST /api/v1/stories` (202, queues the `story_run` job; a changed brief or band is 409), `GET /api/v1/stories/{id}`, `POST .../runs` (more attempts, a fresh draft and `n` edits, queued), `POST .../candidates` (a hand edit kept as a `manual` candidate, code checks scored at once), `POST .../candidates/{cid}/judge` (the judge reads it again, a new score row; 503 when strata-models gives no reading), `PUT .../chosen` and `PUT .../status`. Not yet: a run "from" a chosen candidate, `GET .../rounds/{kind}` and the rescore route, which wait for the structured fields and the round kinds.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated.
- `docs/stories.md`: the API section says what is built (a run `from` a candidate, the rounds route and rescore are deferred; `POST .../runs` takes only `n`).
- `pyproject.toml`, `uv.lock`: version 0.79.0.
- Review fixes: a hand edit with the wrong shape (paragraphs not strings, questions not objects with an id) is a 422, not a server error; the judge call gives up after 180 s (503) instead of holding a worker.
- `tests/unit/test_stories_api.py` (**new**): the routes on a real SQLite store with the job stepped by the test and the three roles answered by `fake_models`.

**Stories on the shared store (0.78.0, branch `claude/project-thread-bdlcvn`).** The owner (2026-12-11) asked for the Flashtap side of stories to start on strata-python's released story modules; this is build step 2 of `docs/stories.md`, without the API and screen.
- `pyproject.toml`: `strata-python[db]>=0.7.6,<0.8` (was `>=0.2.28,<0.3`; none of the 0.3 to 0.7 breaking lines touch Flashtap), version 0.78.0; `uv.lock`.
- `src/flashtap/learners/models.py`: `STORY_TABLES = story_tables(Base.metadata)`, strata-python's four tables (stories, candidates, scores, runs); `migrations/20261211_658475118fa4_...` (**new**) creates them.
- `src/flashtap/stories.py` (**new**): the store over the learner database, the known words (every pack word and its plural, a score and never given to the model), and `write`, which makes the story if new, runs `run_story` with up to n judged edits and keeps every candidate.
- `src/flashtap/jobs.py`: `story_run` job; `src/flashtap/cli.py`: `flashtap stories write|list|show|choose`.
- `tests/unit/test_stories.py` (**new**): the three story roles answered by the plugin's `fake_models`; run, failed writer, choice, CLI and the job.
- Review fixes: `write` calls the idempotent `create` every time, so a changed brief or band is a `Conflict` before any model call; `stories choose` needs a candidate or `--clear`, not both or neither; `_story_store` annotated; `AGENTS.md` names the new strata-python range; `tests/integration/test_cli_end_to_end.py` runs the stories CLI against the strata-models stand-in.
- Second review round: `docs/stories.md` says step 2 is built; the job's no-draft retry and the edit rounds are tested (the fake reading fails a key fact so the loop edits); `summary` documents `best` as a candidate id.
- Folded in from the duplicate PR 158: `stories.best` (a person's choice, else the machine's pick), the weights name and judge role kept with each run, `n` checked, `stories show` marks the candidate in use; `stories write` says so on a changed brief instead of a traceback.
- Third review round: a test that `stories show` marks exactly the candidate in use and follows a choice.
- Not done yet: the `/api/stories` routes, the Stories screen (strata-react 2.4.8), and the voice build sweeping chosen stories' sentences.

**Stories design (docs only, branch `claude/stories-design`).** The owner (2026-12-11) asked to treat story writing as an optimisation (a few edit attempts, keep every candidate, choose the best by a mix of computed and judged scores), to store them all with a Stories screen to review, choose another or edit by hand, and to say what metadata and placeholders a story needs to support rounds.
- `docs/stories.md` (**new**): the optimisation framing and scores, storage (`stories`, immutable `story_candidates`, append-only `story_scores`, `story_runs`), the structured story (sentences, entities, placeholders, facts, subject, words, audio), round support as a function of structure, the Stories screen, the API and the build order. Nothing is built yet.
- `AGENTS.md`: `docs/stories.md` listed.

## 2026-12-10

**Breathy or voiced th (0.77.0, policy utility@43, branch `claude/th-words`).** The owner (2026-12-10) asked for the voiced and unvoiced th with more words, drawn in the same style if no pictures exist; none needed drawing, since the Noto pictures for a tooth, a thumb, a sloth, thread, a feather and the weather were all there (the body and people pictures are in the icon set but not yet in the picture catalogue, which no round reads).
- `src/flashtap/distractors.py`: `OTHER_TH`, the wrong picture whose word has the other th (not `same_vowel`, which the th kinds first used).
- `src/flashtap/kinds/th_sounds.py` (**new**): Breathy or voiced th (the sound /θ/ or /ð/ alone and a picture with it; steps: no other th, one other-sound th, all th) and the held-out Same th. The sound is chosen before the word so /ð/ is as likely as /θ/.
- `src/flashtap/rounds.py`, `mechanics.py` (two new `Mode`s), `engine/pathway.py`, `engine/policy.py`: **utility@43** weighs them; 42 and before decide without (`TH_FROM`, `TH_MODES`, `TH_KINDS`, `OFFERS`, `SKILLS_SINCE`, every older band set).
- `src/flashtap/packs/literacy-early.toml` (version 14): **new** skill `literacy.gpc.th_voiced_unvoiced`; `packs/words.toml` (version 10): sloth, tooth, thumb, thread, weather **new**, feather now segmented; `packs/phonics-letters-and-sounds.toml` (version 4): `ea` (/e/); `curriculum/ids.toml`, `curriculum/bundle.json` re-synced. All new words carry an "unchecked" source for review.
- `AGENTS.md` (120 kinds of round, 114 transfer kinds), `docs/content.md`, `pyproject.toml` (0.77.0), `uv.lock`.
- `web/`: `screens/PlayScreen.tsx` (names), `api.ts`, fixtures, handlers, two stories with four baselines (**new**), integration tests; `openapi.json`, `api.generated.ts`.
- Review fixes: `kinds/spelling.py` `REAL_WORDS` gains slot, toot, wether, father (slips of sloth, tooth, weather, feather); thread moves to level 2 like the other L&S Phase 3 th words; `docs/words.md` recounted from the pack (118 later words); the th_sound step test pins the wrong tiles' th to the other sound.
- Tests: `tests/unit/test_th_sounds.py` (**new**), `test_engine.py`, `test_server.py`, `test_rounds.py`, `test_phase4.py` (feath·er, weath·er), journey fixture regenerated.
- Mother, father and brother (the owner chose to write the sound on every o and a word, not a default per letter): `packs/words.toml` (version 11) writes `o:ɒ` and `a:æ` on the 30 plain o and a words and adds the three at level 3 (pictures woman, man, boy); `packs/phonics-letters-and-sounds.toml` (version 5) gains /ʌ/ for o and /ɑː/ for a. `lexicon.py` keeps one sound per letter for the letter rounds (o is /ɒ/ there). Same th now has five voiced words, not two.
- Opposite of and Opposite from the word (version 2): each tile says its word under the picture and on hover for the first two steps (an elephant beside a rabbit named nothing). `kinds/opposites.py`, `rounds.py`.
- What part: halves and quarters (version 2): no tile says "not halves"; "unequal parts" is the right answer on an uneven shape and a wrong tile beside every equal one (the owner's wording, 2026-12-10); `kinds/fractions.py`, `tests/unit/test_fractions.py`.
- Not done: the story kinds, which the book-scene thread owns.

**Read the er word and the cluster skills (0.76.0, policy utility@42, branch `claude/project-thread-loeh7n`).** The owner (2026-12-10) asked for the schwa -er ending and the cluster skills from the earliest bands' remaining gaps, and asked whether the voice build would say new sounds (it does: it voices any `/IPA/` line, and the fetched recordings include /ə/, /θ/ and /ð/).
- `src/flashtap/kinds/er_words.py` (**new**): Read the er word and the held-out Er word for the picture, over the segmented words that end in er. `kinds/phase4.py` (`apart`): a double letter is shared between syllables (but·ter, not butt·er).
- `src/flashtap/rounds.py`, `mechanics.py` (two new `Mode`s), `engine/pathway.py`, `engine/policy.py`: **utility@42** weighs them; 41 and before decide without (`ER_FROM`, `ER_MODES`, `ER_KINDS`, `OFFERS`, `SKILLS_SINCE`, every older band set). The two new cluster skills have no kind yet (a round credits one set of skills to every answer, which would be wrong for a word with a cluster at one end only).
- `src/flashtap/packs/literacy-early.toml` (version 13): **new** skills `literacy.gpc.schwa_er`, `initial_clusters`, `final_clusters`; `packs/words.toml` (version 9): scooter **new**, ladder, hammer and butter now segmented (source note "unchecked" on the new ones); `packs/phonics-letters-and-sounds.toml` (version 3): dd, mm, tt; `curriculum/ids.toml`, `curriculum/bundle.json` re-synced.
- `AGENTS.md` (122 kinds of round, 113 transfer kinds).
- `web/`: `screens/PlayScreen.tsx` (the two kinds' names), `api.ts`, fixtures, handlers, two stories with baselines (**new**), integration test; `openapi.json`, `api.generated.ts`. `docs/content.md`, `pyproject.toml` (0.76.0), `uv.lock`.
- Tests: `tests/unit/test_er_words.py` (**new**), `test_phase4.py`, `test_engine.py`, `test_server.py`, journey fixture regenerated.
- Not done: voiced and unvoiced th (one picture for /ð/).

**Odd one out by start and Long or short oo (0.75.0, policy utility@41, branch `claude/project-thread-loeh7n`).** Second batch of the owner's early-level rounds (2026-12-10): the next two earliest skills with no round, both heard and tapped over pictures. `literacy.phonological.alliteration` (L0.3) was in the packs with no kind; `literacy.gpc.oo_two_sounds` (L0.4) comes from the research bundle and is new here.
- `src/flashtap/kinds/start_sounds.py` (**new**): Odd one out by start (the wrong tiles share a first sound; the top step's odd one starts with a close sound; with two to pick from one of the pair is shown as the word to compare with, as Odd one out does), Long or short oo (the sound alone; the right picture has that oo; steps add a picture with the other oo, then all oo), and the held-out Same start and Same oo.
- `src/flashtap/rounds.py`, `mechanics.py` (four new `Mode`s), `engine/pathway.py`, `engine/policy.py`: **utility@41** weighs the four kinds; 40 and before decide without them (`STARTS_FROM`, `STARTS_MODES`, `STARTS_KINDS`, `OFFERS`, `SKILLS_SINCE`).
- `src/flashtap/packs/literacy-early.toml` (version 12): **new** skill `literacy.gpc.oo_two_sounds`; `packs/words.toml` (version 8): `boot` marks its oo, **new** words broom and hook (source "L&S p3 (unchecked)"); `curriculum/ids.toml`, `curriculum/bundle.json` re-synced. `docs/content.md`, `AGENTS.md` (120 kinds of round, 112 transfer kinds).
- `web/src/api.ts`, `api.generated.ts`, `openapi.json`, `mocks/fixtures.ts`, `mocks/handlers.ts`, `screens/PlayScreen.tsx`, `stories/play.stories.tsx`, `tests/integration/early.test.tsx`, `PlayScreen.test.tsx`, four stories with light and dark baselines (**new**).
- Tests: `tests/unit/test_start_sounds.py` (**new**), `test_engine.py`, `test_rounds.py`, `test_server.py`, `tests/fixtures/player-journey.json` regenerated; `pyproject.toml` (0.75.0), `uv.lock`.
- Review fixes (strata-agent): the utility@30 and @31 replay bands now leave out the quantity and start kinds; Match the number is a hover kind so its top step really removes the tile voice-over; a Which group story and test cover the `GROUP_TILES` fix (two baselines **new**).
- Not done: voiced and unvoiced th, the schwa er ending and the cluster skills (no clean pictures in the catalogue).

**Numerals and quantities, and the ten frame (0.75.0, policy utility@40, in the same release as the entry above, branch `claude/project-thread-loeh7n`).** The owner asked (2026-12-10) for more rounds, easiest and earliest first, taken from the exercises in `learning-research` that Flashtap's own components can already show, with several rounds per skill and a ladder of steps for each. The gap report was a release behind for the early bands; read again against main, the early skills with no round were `maths.numerals.quantity` (L0.2, in the packs and no kind), `maths.composition.ten_frames` (L0.4, in the research and not in Flashtap) and a handful of story and writing skills the other threads own. Both number skills are tap or match over a ten frame or a group of pictures, with nothing to read.
- `src/flashtap/kinds/quantity.py` (**new**): Match the number (a numeral, five steps, groups to tap; the top step reads no tile out), Frames and numbers (`match_pairs`, ten frames put with numerals, 2 to 4 pairs), How many more (make five, make ten, the counters already there as the first wrong tile), and the held-out Frame for this number and Frame that needs more. `kinds/early.py`: `frame_tiles` is public now (it was `_frame_tiles`).
- `src/flashtap/rounds.py`, `mechanics.py` (five new `Mode`s): the templates, each with steps; the two held-out kinds are one per skill, as the checks need.
- `src/flashtap/packs/maths-number.toml` (version 10): **new** skill `maths.composition.ten_frames` after Two parts; `curriculum/ids.toml` and `curriculum/bundle.json` (re-synced from the research at `de34989cc3e4`: the skill, its edge from part-whole, nothing else moved). `docs/content.md`, `AGENTS.md` (116 kinds of round, 110 transfer kinds).
- `src/flashtap/engine/pathway.py`, `engine/policy.py`: **utility@40** weighs the five kinds, and 39 and before decide without them (`QUANTITY_FROM`, `QUANTITY_MODES`, `QUANTITY_KINDS`, `OFFERS`, `SKILLS_SINCE`); the kinds sit in the bands their skills have in the bundle (L0.2 and L0.4).
- `web/play/Board.tsx`: Match the number's tiles, and the held-out Which group's, are drawn as groups of pictures (`GROUP_TILES`). **Correction**: Which group had no group drawing and printed its picture names as text (`noto:banana noto:banana`); it is the same fix.
- `web/src/api.ts`, `api.generated.ts`, `openapi.json`, `mocks/fixtures.ts`, `mocks/handlers.ts`, `screens/PlayScreen.tsx`, `stories/play.stories.tsx`, `tests/integration/early.test.tsx`, `tests/integration/quantity.test.tsx` (**new**), five stories with light and dark baselines (**new**, written locally with the installed Chromium, not the pinned one).
- Tests: `tests/unit/test_quantity.py` (**new**), `test_engine.py`, `test_server.py`, `test_cli.py`, `tests/fixtures/player-journey.json` regenerated; `pyproject.toml` (0.74.0), `uv.lock`.
- Not done: bonds to 20, dragging counters onto a frame ("light the frame"), and the story kinds.

**A book you can turn, and a part you can see (0.74.0).** The owner (2026-12-10) found "Which part of the book is this?" too samey and the ring too faint. The book is now drawn in 3-D (strata-react 2.4.3's `BookScene`): closed books are seen from the front, the front with the spine, the back or the back with the spine; open books show the cover and pages with the dip at the spine. The marked part is a bright yellow pen stroke, not a border, and the questions say "highlighted" instead of "ringed".
- `src/flashtap/mechanics.py`: `BookDrawing.angle` (empty for older rounds).
- `src/flashtap/kinds/print_concepts.py`: wording; `_seen_from` picks an angle that shows the highlighted part, drawn last, so the words, options and answer for an older seed are unchanged (the prompt text and drawing are not, so both templates go to version 2). The server's voice job makes the new lines.
- `src/flashtap/rounds.py`: Parts of a book and Robot book are template version 2.
- `web/package.json` and `web/package-lock.json` (strata-react ^2.4.3), `web/play/Board.tsx` (the angle, with a default that shows the highlighted part for drawings kept without one), `web/src/mocks/handlers.ts` and `fixtures.ts`, `web/tests/integration/print.test.tsx` (wording and angle), `web/openapi.json`, `web/src/api.generated.ts`, `tests/unit/test_print_concepts.py`, `pyproject.toml` (0.74.0), `uv.lock`.

**Counting and Give a number reach 20 (0.73.0, branch `claude/counting-to-20`).** The owner asked (2026-12-10) for the latest `learning-research` changes to be integrated into the existing rounds first. The curriculum bundle is already current (re-exported at the research's newest commit, same content hash `c4f19af5146541f4`, so the audit passes, bands and edges needed nothing); what is new there is the exercise difficulty proposals and the parameter scales. Read against the scales, two rounds stopped a band short: `scale.number_range.count_things` is 10 at L0.2 and **20 at L0.3**, and it applies to counting a set, the last number said and giving N, while Counting and Give a number stopped at 10. Every other scale checked (Bonds, Doubles, Odd or even, Order, Missing number, Number words, halves and quarters of an amount, Find the number) already matches its rounds.
- `src/flashtap/rounds.py`: Counting gets a fifth step, "numbers to 20, 6 to pick from"; Give a number a fifth, "up to 20". Earlier steps are the rounds they were, so no template version is raised.
- `src/flashtap/kinds/choose.py`: `_counted` offers numerals 1 to 20 once a step's pictures pass ten (`TWENTY`), near numbers and the turned-over numeral among them as before.
- `src/flashtap/packs/maths-number.toml` (version 9): the number range of `maths.counting.objects` and `maths.cardinality.give_n` is 1 to 20, and so is `maths.cardinality.last_number`'s (Counting credits it too; the research's scale names it).
- `tests/unit/test_rounds.py` (a new test of the last step and that step 3 stays at ten), `test_server.py`, `tests/fixtures/player-journey.json` regenerated; `pyproject.toml` (0.73.0), `uv.lock`.
- Not done, from the same read: the research's `flashtap-difficulty.md` proposes worked demonstrations before a new mechanic (needs a "watch first" step, not a level) and a Pay exactly kind; counting on to 120 (L1.2) is a one-step extension left for when Count on is next touched.

**Clearer prompt for Five and some more (0.72.1).** The owner found "The top row is full, that is five. How many more?" confusing (2026-12-10): it now reads "The top row is full, that is five. How many more are on the second row?"
- `src/flashtap/kinds/early.py` (`five_and`): the prompt; the server's voice job makes the new line.
- `pyproject.toml` (0.72.1), `uv.lock`.

## 2026-12-09

**A variety override (0.72.0, policy utility@39).** The owner (2026-12-09), after the stranded-skills fix: "an overriding variety rule which always allows new ones to be shown instead of those seen too much too recently".
- `src/flashtap/engine/policy.py`: from **utility@39** `_variety` runs after the pathway. When every kind to learn (introduce, practise, placement) is closed or held back only by the pacing (`learning_enough`, or a band after the furthest reached), the pacing is lifted for those kinds, a later band only if it is the one next after the furthest reached and the kind is not also held back by the frustration guard or missing sounds. `not_yet`, `prerequisite_gap` and held-out kinds stay. Each offer it opened says `variety_override` ("Nothing new was open, so here is something new to try."). A kind to learn that is open, or only waiting a round (just played, an area's share, `familiar_due`), switches it off, so it fires only when a learner has nothing new to meet. 38 and before replay.
- `tests/unit/test_engine.py`, `tests/unit/test_server.py`, the journey fixture, `web/openapi.json`, `web/src/api.generated.ts`, `pyproject.toml`, `uv.lock`.
- Not done: a signal from the recent mix over earlier sessions (the scheduler sees one session's rounds; the override reads what is open now, which is what stranded the live learner).

**Clusters in the middle of a word (0.71.0, branch `claude/clusters3-*`).** The owner asked for the rest of Phase 4's words (2026-12-09: "middle and three-consonant clusters such as strap"). The middle clusters are done; three consonants together are not, for a reason below.
- `src/flashtap/packs/words.toml` (version 7): **new** words with `segments`, all `source = "L&S p4"`: hamster, chipmunk, shrimp, tractor, handbag, printer, ticket (each a Noto picture no other word uses); cactus and lobster now give `segments` in place of their onset. Read a long word draws them from the first step, and Matching, Hear and find and Listen at their level.
- `src/flashtap/kinds/phase4.py`: the dot between syllables for three consonants or more (`_cut`: ham·ster and lob·ster keep a pair that opens a word together, hand·bag keeps the compound's second word whole), tested in `tests/unit/test_phase4.py`; `tests/fixtures/player-journey.json` regenerated; `docs/words.md`, `pyproject.toml` (0.71.0), `uv.lock`.
- `src/flashtap/kinds/spelling.py`: the new segmented words enter the spelling kinds, so `REAL_WORDS` gains actus, tucket, tacket and tactor (a review found them as slips of shrimp, cactus, ticket, tractor).
- `src/flashtap/packs/words.toml`: chipmunk, shrimp and printer are level 2 (the earliest level any source gives them, Phase 4); `docs/words.md` tables recounted (28 at level 2, 110 later words).
- Not done: three consonants at the start of a word (strap, string, splash, spring): the Noto catalogue has no picture for any of them (its only nearby pictures are squid, scroll, thread and strawberry, none a decodable one-vowel word with three single sounds), and a picture is what the rounds ask for. They need pictures from another set, which is the owner's call.

**Stranded skills no longer block new topics (0.70.1, policy utility@38).** On the live learner only 25 kinds, all known, were ever open, for weeks. Five skills were answered but not shown (four time skills answered before the pathway, one waiting on a skill the rule itself held back), so "three skills being learnt" (`LEARNING_MOST`) held for good and every new topic was `learning_enough`; their kinds were closed (later band, `not_yet`, held out), so they could never be finished.
- `src/flashtap/engine/policy.py`: from **utility@38** `_pathway` does not count a skill as being learnt when every kind of it is set aside as `later_on_path`, `not_yet`, `held_out`, `prerequisite_gap`, `sounds_unvoiced` or `disabled` (`STRANDED_FROM`, `CLOSED`); 37 and before count it and replay.
- `tests/unit/test_engine.py`: the stranded state, under 37 and 38; the kept-policy lists; `tests/unit/test_server.py`, the journey fixture, `web/openapi.json`, `web/src/api.generated.ts`, `pyproject.toml`, `uv.lock`.

**Spell the word (0.70.0, policy utility@37, branch `claude/project-thread-u08956`).** The owner asked for spelling the Phase 4 words next (2026-12-09). `literacy.spelling.build_words` ("hear a word, split it into sounds and choose a grapheme for each, in order: selecting, not handwriting") was in the pack and the research bundle with no round; this is its first.
- `src/flashtap/kinds/spelling.py` (**new**): **Spell the word** (`sequence`, practice): the picture shown and the word said, the learner puts the word's graphemes in order, one tile a sound (a digraph is one tile), one place a tile ("first", "second"...). Steps: three sounds, four, then four and five or more with the word only said (`Level.heard`, listening to a word and spelling it being the skill). A word that repeats a grapheme (tent, sunset) is left out, since a place board gives each tile one home. **Spelled right** (`select_one`, held out): a picture and the spelling of its word among wrong ones (two sounds swapped, a letter missing or written twice, a vowel changed), never real words: the pack's words and a reviewed list of the real words a slip can land on (`REAL_WORDS`, read off every slip of every pack word; a test fails if a word has fewer than three slips left). The prompt of Spell the word never prints the word. Words are `Lexicon.segmented`, as Phase 4's.
- `src/flashtap/mechanics.py`, `rounds.py`, `distractors.py`: the modes `spell_word` and `spelled_right`, their templates and icons, the tags `swapped_sounds`, `letter_missing`, `letter_doubled` and `wrong_vowel`.
- `src/flashtap/engine/pathway.py`, `policy.py`: **utility@37** weighs the two kinds (`SPELL_FROM`, `SPELL_MODES`, `SPELL_KINDS`); 36 and before keep their offers and bands.
- `web/src/api.ts`, `PlayScreen.tsx`, mocks, `web/openapi.json`, `api.generated.ts`, `tests/integration/PlayScreen.test.tsx`; `tests/unit/test_spelling.py` (**new**) and the counts and lists in `test_engine.py`, `test_server.py`, `test_rounds.py`; `tests/fixtures/player-journey.json` regenerated; `AGENTS.md`, `pyproject.toml` (0.70.0), `uv.lock`.
- Not done: a spare tile to be tempted by (a place board takes every tile), words that repeat a grapheme in the tile round, and spelling by typing.

**Phase 4: words with two consonants together and words of two syllables (0.69.0, policy utility@36, branch `claude/project-thread-u08956`).** Step 7 of the phonics audit (`/phonics/phase1-3-audit.md`): Phase 4 teaches no new letters, so its new things are the three skills the research graph already had, `decode_clusters`, `segment_clusters_oral` and `decode_polysyllabic`, none yet practised. Three practice kinds and a transfer kind for each.
- `src/flashtap/kinds/phase4.py` (**new**): **Read a cluster word** (`literacy.decoding.clusters`: frog, nest, milk written and never said; wrong pictures include the word less a cluster letter, ten for tent, `dropped_sound`, then a rhyme and a word that starts with the same letter; steps: a cluster at the start, then at the end too), **Count the cluster sounds** (`literacy.phonemic.segment_clusters_oral`: "How many sounds in frog?", the slip is the cluster counted as one, `cluster_as_one`, and the letters counted), **Read a long word** (`literacy.decoding.polysyllabic`: chicken, basket, sunset, first with a dot between the syllables, bas·ket, then plain, beside another long word so length is no clue). Transfer kinds, held out: **Cluster word for the picture**, **Cluster sounds to picture**, **Long word for the picture**.
- `src/flashtap/packs/words.toml` (version 5): seventeen level 1 to 3 words now give `segments` in place of their onset (frog, drum, crab, clock, nest, tent, milk, snail, spoon, truck, train, crown, dress, basket, laptop, sunset, trumpet), so no other kind changes: every kind in `phonics.py` draws from level 0 only (`Lexicon.decodable`), and the new kinds draw from `Lexicon.segmented` (`src/flashtap/lexicon.py`, **new** property). `src/flashtap/content/model.py`: a level word needs an onset **or** segments, not both.
- `src/flashtap/packs/literacy-early.toml` (version 11), `curriculum/ids.toml`, `curriculum/bundle.json`: the three skills, mapped to the research ids; edges and bands are the bundle's (L0.4, after `decode_cvc` and, for the oral skill, `blend_oral`).
- `src/flashtap/mechanics.py`, `rounds.py`, `distractors.py`: six modes, their templates and icons, the tags `dropped_sound` and `cluster_as_one`.
- `src/flashtap/engine/pathway.py`, `policy.py`: **utility@36** weighs the six kinds (`PHASE4_FROM`, `PHASE4_MODES`, `PHASE4_KINDS`); 35 and before keep their offers and bands.
- `src/flashtap/kinds/phonics.py`: `_picture_options` is now `picture_options` (Phase 4 shares it). `docs/words.md`, `AGENTS.md`, `pyproject.toml` (0.69.0), `uv.lock`: segments, the kind count and the version. Review fix: the three held-out kinds are not in `web/src/api.ts` `MODES`; two-choice long-word rounds compare two long words.
- `web/src/api.ts`, `PlayScreen.tsx`, mocks, `web/openapi.json`, `api.generated.ts`, `tests/integration/PlayScreen.test.tsx`; `tests/unit/test_phase4.py` (**new**), and the counts in `test_engine.py`, `test_server.py`, `test_rounds.py`, `test_cli.py`, `test_content.py` (102 curriculum objectives from the bundle), the journey fixture.
- Not done: spelling these words (the audit's later spelling steps), and Phase 4's other words (adjacent consonants in the middle, three-consonant clusters such as strap), which need more picture words.

**Print concepts on strata-react's book scene (0.68.0, branch `claude/project-thread-u08956`).** The owner filed strata-react #516 and it shipped as `BookScene` in 2.4.2; this is the Flashtap round on it, the last of the Phase 1 neighbours in the phonics audit.
- `src/flashtap/kinds/print_concepts.py` (**new**): **Parts of a book** (`literacy.letters.print_concepts`, the research graph's L0.2 "know how print works"): a book with one part ringed, named from tiles read aloud. Steps: the front cover, back cover and spine of a closed book; a word, a letter or a full stop on an open page of invented words; which way the words go (left to right, against right to left). Held-out **Robot book**: a part is ringed and a robot names it, right or wrong.
- `src/flashtap/mechanics.py`: `BookDrawing` (view, invented lines, grain, ringed part), the modes `book_parts` and `robot_book`. `src/flashtap/rounds.py`: both templates and their icons.
- `src/flashtap/packs/literacy-early.toml` (version 10), `curriculum/ids.toml`, `curriculum/bundle.json`: the skill, mapped to `english.word_reading.print_concepts`, band L0.2.
- `src/flashtap/engine/pathway.py`, `policy.py`: **utility@35** weighs the two kinds (`PRINT_FROM`, `PRINT_KINDS`); 34 and before keep their offers and bands.
- `web/play/Board.tsx`: the `book` drawing as `BookScene` (strata-react 2.4.2, `web/package.json`), `inert` since the answer is a tile and its parts are not to be tapped here; `web/src/api.ts`, `PlayScreen.tsx`, mocks, `tests/unit/test_print_concepts.py` (**new**), `web/tests/integration/print.test.tsx` (**new**), journey fixture, counts in `AGENTS.md`.
- Not done: tapping the parts on the scene itself (a mechanic that takes a `BookScene` choice and judges it by part id, with strata-python's `check_hotspot`); the tiles name the part instead.

**Find the number: hear a number, find its numeral (0.67.0, policy utility@34, branch `claude/project-thread-oy9sd2`).** The second half of the owner's aids audit (2026-12-09): no practice kind asked for a numeral from its spoken number, so `maths.numerals.recognise`, which has misconceptions of its own (6 and 9, the teens), was only ever a confound beside Counting, and Same number is matching. This kind practises it.
- `src/flashtap/kinds/choose.py`, `src/flashtap/rounds.py`, `src/flashtap/mechanics.py`: **Find the number** (`find_number`: "Find the number." printed, "Find 7." said; numbers to 3, 5 and 10 (the range the skill is defined over), from 2 to 5 numerals to pick from, near numbers and the turned-over numeral among them). The first two steps show the pictures the number makes, to count against; from the third only the number is said (`Level.heard`, 0.64.0), a speaker where the pictures were. Hovering a numeral says nothing, as hearing it would be the answer. Its held-out transfer kind **Hear a number** (`hear_number`) says the number in other words ("Which one is 7?", "Point to 7.") and shows nothing.
- `src/flashtap/kinds/__init__.py`: `Body.listen`, the noun a heard round says to tap ("Listen, then tap the number."); `heard` now also covers a round with no picture of its own.
- `src/flashtap/engine/policy.py` (**utility@34**), `src/flashtap/engine/pathway.py`: the two kinds join (`FIND_KINDS`, `FIND_MODES`); utility@33 and before weigh neither and their bands are unchanged, so their replays are unchanged. **`maths.numerals.recognise` is not waited on** (`NOT_WAITED_ON`): the graph puts it before Counting and the structured kinds, and waiting on it would move the order of the first steps the owner set for every learner, so this is a skill shown beside them; changing that order is the owner's decision.
- `src/flashtap/mistakes.py`: the 6-and-9 trap is probed by Find the number from its fourth step.
- `web/src/api.ts`, `web/src/screens/PlayScreen.tsx`, `web/src/mocks/fixtures.ts`, `web/src/api.generated.ts`, `web/openapi.json`, `web/stories/play.stories.tsx` (`FindTheNumber`, **new** baselines), `web/tests/integration/PlayScreen.test.tsx`: the kinds in the Play list.
- `tests/unit/test_find_number.py` (**new**): the number is said and never printed or shown, the steps' pictures then speaker, the widening numbers, the 6-9 trap, the twin's wording. `tests/unit/test_engine.py`, `test_learners.py`, `test_server.py`, `tests/fixtures/player-journey.json`: the new version and kinds.
- `pyproject.toml`, `uv.lock`: 0.66.0 to 0.67.0.
- Review findings: `src/flashtap/engine/policy.py` `_pathway` counts `maths.numerals.recognise` among the skills being learnt only from utility@34 (a remade older decision never did; regression in `tests/unit/test_engine.py`); **Hear a number** shows `kinds.SPEAKER`, so the board makes it tappable to hear again (`src/flashtap/kinds/choose.py`, `web/src/mocks/fixtures.ts`); version comments say 0.67.0.

**Letters and Sounds Phase 2 and 3 (0.66.0, branch `claude/project-thread-u08956`).** The owner said to continue the build after Phase 1: the capital letter's sound and double letters read as one sound, then ("continue phases in the same PR") Phase 3 as skills, each with a held-out transfer kind.
- `src/flashtap/kinds/phonics.py`: **Capital sound** (`capital_sound`, `literacy.gpc.sound_from_capital`: hear /b/ and tap B; the wrong capitals come from the sounds that sound like it, and from the second step the capitals that look like it, B for D); **Double letters** (`double_letters`, `literacy.gpc.double_letters`: hear /l/ and tap the two letters, ll; the other doubles are the wrong answers, then sh, ch and th too, so the cue is the sound and not the pair); transfer kinds **Robot capital** (`robot_capital`) and **Double letters to sounds** (`double_count`: how many sounds do ll make, the slip is two, the letters counted).
- From CodeRabbit on the Phase 3 and letter kinds (`src/flashtap/kinds/phonics.py`, `src/flashtap/engine/policy.py`, `tests/unit/test_phonics.py`): the group sounds' first step keeps the group's own letters out of the wrong answers; the group robots never say a wrong sound that the shown letters also make (th is /θ/ and /ð/, oo is /uː/ and /ʊ/); Letter name and its robot no longer wait for sound clips, as they say only letter names.
- **Letter names and the alphabet** (step 6 of the phonics audit; `src/flashtap/kinds/phonics.py`, `rounds.py`, `mechanics.py`, `engine/pathway.py`, `engine/policy.py`, `packs/literacy-early.toml`, `curriculum/ids.toml`, `curriculum/bundle.json`, web fixtures and labels): **Letter name** (`literacy.letters.names`: the name is said, the learner taps the letter; capitals from the third step, look-alikes such as b and d as wrong answers from the last) and **Next letter** (`literacy.letters.alphabet_order`: the letter after, then before, then in the gap of a run, with letters one or two places away as wrong answers), each with a held-out robot form (**Robot letter name**, **Robot alphabet**). Both skills were already in the research graph (`letter_names`, `alphabet_order`, band L0.3), so they only needed mapping. They share utility@32 with Phase 2 and 3. **Print concepts is not built**: it needs drawn book scenes that strata-react does not have yet.
- `src/flashtap/mechanics.py`, `src/flashtap/rounds.py`: four new modes and their templates.
- `src/flashtap/packs/literacy-early.toml` (version 9), `src/flashtap/curriculum/ids.toml`, `src/flashtap/curriculum/bundle.json`: the two skills, mapped to the research graph's `sound_from_capital` and `gpc_double_letters` and the bundle re-synced from learning-research (96 objectives, two more than before: the research pass that added the phonics exercises). The graph's own edges open Capital sound after the sound of a letter and the capitals matched, and Double letters after the letters.
- `src/flashtap/engine/policy.py`, `src/flashtap/engine/pathway.py`: **policy utility@32** weighs the Phase 2 and 3 kinds and places them in the letters-and-sounds band; utility@31 and before keep their offers and bands, so their replays are unchanged. The capital and the robot wait for every sound's clip (`SAYS_SOUNDS`).
- `src/flashtap/engine/pathway.py`, `src/flashtap/kinds/phonics.py`, `tests/unit/test_phonics.py`: from the owner's reviewer: `reached` defaults to the current policy version too, so the voice build's reach and the scheduler's open the same bands; Robot capital and the Phase 3 robots pick the wrong sound they say at random among the near ones, not always the first, and a test checks the robot's claim against the letter.
- `src/flashtap/engine/appraisal.py`: from CodeRabbit: the learner's band is judged by the current policy version's bands, not `reached`'s default of utility@28, so the appraisal and the scheduler agree on when a band opens. A capital taken for its look-alike is not the mirror letters slip, which is about small letters, so `mistakes.py` is unchanged.
- **Phase 3 as skills** (`src/flashtap/kinds/phonics.py`, `rounds.py`, `mechanics.py`): the Sounds question over one group's letters, a kind and a skill for each of Letters and Sounds' groups: **Digraph sounds** (ch sh th ng, `literacy.gpc.consonant_digraphs`), **Long vowel sounds** (ai ee igh oa oo, `long_vowel_digraphs`), **ar or ur sounds** (`r_controlled`), **ow and oi sounds** (`diphthongs`), **ear air ure sounds** (`centring_vowels`); the wrong letters are the other groups' letters nearest in sound, and from step 1 the group's own first. **Letters in a word** (`word_with_letters`, `word_with_grapheme`: the letters shown, the picture whose word has them anywhere in it, the wrong pictures without them in their spelling) and **Two sounds, one letter** (`two_sounds_letters`, `x_qu_two_sounds`: /k/ then /s/ is x, /k/ then /w/ is qu). Each skill has its own robot transfer kind (seven).
- `src/flashtap/packs/literacy-early.toml` (version 9), `src/flashtap/curriculum/ids.toml`, `src/flashtap/curriculum/bundle.json`: the seven Phase 3 skills mapped to the research graph's groups (99 objectives), the bundle re-synced; they open after the sounds of the letters (the graph's edge from `gpc_phase2`), and Letters in a word after the consonant digraphs. Not built: `th_voiced_unvoiced`, `gpc_oo_two_sounds` and `schwa_er_ending` (the two sounds one spelling makes cannot be tapped without a spoken answer or a word for each sound), and the umbrellas `gpc_phase3` and `sound_phase3`, which the Sounds kind already plays.
- `tests/unit/test_engine.py`: a learner who is right every time opens every kind within 900 rounds (it was 650), as the new kinds share the literacy third.
- `web/src/api.ts`, `web/src/screens/PlayScreen.tsx`, `web/src/mocks/fixtures.ts`, `web/openapi.json`, `web/src/api.generated.ts`, `web/tests/integration/PlayScreen.test.tsx`: the nine kinds to practise appear in the Play screen's list.
- `tests/unit/test_phonics.py` (the kinds and what each wrong answer is), `test_rounds.py`, `test_engine.py`, `test_server.py`, `test_cli.py`, `test_content.py`, `tests/fixtures/player-journey.json`: updated for the new kinds, counts and version.
- `AGENTS.md`: counts now a hundred and three kinds to practise and ninety-eight transfer kinds.

**Later review findings on Put in order by length and Sort in two (0.65.1, branch `claude/project-thread-1p67tl`).** Reviews that arrived after 0.65.0 merged.
- `web/src/api.ts`: **correction**: `order_sizes` and `sort_in_two` were missing from `MODES`, so a grown-up could not pick them and a saved default fell back to Mixed; both are in.
- `src/flashtap/distractors.py`, `src/flashtap/kinds/sizes.py`: **Next longer**'s wrong tiles are named `shorter` and `skipped_one` (new), not `other_end` and `not_the_most`, which they were not. `web/src/mocks/fixtures.ts`: that round and the Long or short round (hover reading on, as the server has it) remade.
- `tests/unit/test_sizes.py`: Sort in two by colour or shape now checks each group shares one colour or shape. Version mentions of the kinds say 0.65.0 (`sizes.py`, `engine/policy.py`, `docs/content.md`). `pyproject.toml`, `uv.lock`: 0.65.0 to 0.65.1.

**Review findings on Put in order by length and Sort in two (0.65.0).** Three findings from the review of the PR.
- `src/flashtap/kinds/sizes.py`, `tests/unit/test_rounds.py`: **Long or short** reads its tiles aloud and says them on hover (they are words for a learner not yet reading); **Next longer**'s prompt no longer lists "Not the longest". Left for later: **Sort in two** by colour or shape has no non-reading cue.
- `src/flashtap/kinds/sizes.py`, `tests/unit/test_sizes.py`: **correction**: **Next longer** answered a length two cubes longer and never offered one cube longer, which is what the last step of Put in order by length teaches; the answer is now one cube longer, and the skipped ones (two or more cubes longer) are the wrong tiles. `web/src/mocks/fixtures.ts`: the `next_longer` round remade, and the `name_place` tile id my search-and-replace had renamed is back to `in_the_middle`. `web/tests/visual/baselines/screens-play--next-longer--{light,dark}.png` rewritten.
- `src/flashtap/distractors.py`: the unused `one_of_the_group` removed.

**Put in order by length and Sort in two: the first rounds built on the new strata-react drawings (0.65.0, branch `claude/project-thread-1p67tl`).** The owner asked for new rounds built with the components of strata-react 2.4.0 and strata-python's answer checks, starting with the easiest levels. The gap report of 2026-12-08 was a release behind (0.58.0 had already added patterns, zero, parts and the same number), so the earliest-band skills with no round and a ready component were these two: ordering things by length (L0.4) and sorting into groups by one attribute (L0.3). Hotspots, CycleWheel, GridWorld and the rest start at skills in other subjects or later bands (science, geography, computing, the days and seasons), which Flashtap's packs do not hold yet; they are the next thing, once the pathway has a place for them.
- `src/flashtap/kinds/sizes.py` **new**: **Put in order by length** (`order_sizes`, `sequence`: three to five ribbons or pencils on one ten-cube frame, shortest first, then either end; steps three far apart, three closer, four either way round, five one cube apart), **Sort in two** (`sort_in_two`, `sort`: two groups by colour, by shape, then long against short, then nearer the middle), and the held-out **Next longer** (a length is shown, the tile is the one a cube longer, as the row of the last step lays it out) and **Long or short** (one length, two tiles). No transfer kind asks "which does not belong": it needs three tiles and the generic choices run from two.
- `src/flashtap/mechanics.py`: `Piece.drawing` (a drawing in place of a piece's picture, as an Option's); four new modes. `src/flashtap/rounds.py`: the four templates and their pictures.
- `src/flashtap/packs/measures.toml` (version 4): `maths.measures.order_by_size`. `src/flashtap/packs/maths-structure.toml` (version 2): `maths.data.sort_by_attribute`. `src/flashtap/curriculum/ids.toml`, `bundle.json`: the two research skills mapped and the bundle re-synced from learning-research (same export hash; the research's own edge compare_length to order_by_size opens Put in order after Longer and taller).
- `src/flashtap/engine/policy.py`, `src/flashtap/engine/pathway.py`: **policy utility@32** weighs the four kinds and places them in the pathway by their skills' bands; utility@31 and before keep their offers and bands.
- `web/play/Board.tsx`: a piece with a drawing is drawn by `DrawingView` and the board sets `drawings` (strata-react 2.4.0, #506), so a ribbon fills its tile. `web/package.json`, `package-lock.json`: strata-react 2.3.8 to 2.4.0. `web/openapi.json`, `web/src/api.generated.ts`, `web/src/mocks/fixtures.ts`, `web/src/mocks/handlers.ts`, `web/src/screens/PlayScreen.tsx`: the new modes and shapes.
- Tests: `tests/unit/test_sizes.py` **new** (gaps between lengths, the order the prompt names, a clear long and short, next longer, two tiles), `test_rounds.py`, `test_engine.py`, `test_server.py` and `tests/fixtures/player-journey.json` for the new kinds and version; `web/tests/integration/sizes.test.tsx` **new** (the four rounds played through). `web/stories/play.stories.tsx` and eight **new** baselines (four stories, light and dark), written with the Chromium the machine had, not the pinned one.
- `AGENTS.md`: ninety-six kinds to practise, ninety-one transfer kinds. `docs/content.md`: the kinds and what a teacher checks. `pyproject.toml`, `uv.lock`: 0.64.0 to 0.65.0.

**Aids fade by step: Matching and Shapes are heard from step 3, hover voice-over fades at the top (0.64.0, branch `claude/project-thread-oy9sd2`).** The owner asked for an audit of every kind's aids against the skill it is credited to (audit: the project's `round-aids-audit-2026-12-09` doc and table): where the target is shown exactly as the tiles are, the round tests looking, not the skill, and voice-over on hover makes a text-heavy round far easier to play. A step now names the aids it takes away.
- `src/flashtap/rounds.py`: `Level.heard` (the target is only said: a speaker where the picture was, the printed prompt no longer names it) and `Level.unaided` (nothing read out and nothing said on hover); `Template.hover` (the tiles say their word on hover at the steps that are not unaided); `_aided` sets both by step. **Matching** (version 3) and **Shapes** (version 2) show the picture and say its name at the first two steps and only say it from the third; **Letters**, **Turns**, **Bonds to 5 and 10**, **Doubles**, **Add** and **Take away** (each a version up) gain hover on the tiles at their first steps and lose it at their later ones; the five day and month kinds (version up) lose their reading out and hover at their top step, where the day and month names are for the learner to read. Odd or even keeps its words read at every step (the words are not the skill). A round played by hand keeps every aid.
- `src/flashtap/kinds/__init__.py`: `heard(body)`, the transform.
- `web/play/Board.tsx`: a select-one round whose target is the speaker is drawn as the audio kinds are, a big speaker that says the word when tapped. `web/src/mocks/handlers.ts` (`matchingHeard`), `web/stories/play.stories.tsx` (`MatchingHeard`, **new** baselines), `web/tests/integration/read-aloud.test.tsx`: a speaker target says its word again when tapped.
- `tests/unit/test_rounds.py`: **new** tests that Matching and Shapes show the picture only at their first steps and never name it in print once heard, that the hover kinds lose the aid at their top steps and never get it back, and that a round by hand has it; the date-kind and read-aloud tests follow the top step. `tests/unit/test_cli.py`, `tests/fixtures/player-journey.json`: the new versions.
- **Hear and find** stays the held-out twin of Matching: it says the word in a sentence ("The bear is very sleepy. Find the bear.", 511 of 544 words have one), while Matching's heard steps say it alone, so the two are different forms.
- Still to come in later versions: a **Find the number** kind (hear a number, find its numeral), the one skill no kind practises; the hover aid on the sum and pair kinds' text tiles.
- `pyproject.toml`, `uv.lock`: 0.63.1 to 0.64.0.

**Review findings on Last and middle sound and Beats (0.63.1, branch `claude/project-thread-u08956`).** The owner's reviewer found three small gaps after 0.63.0 merged.
- `src/flashtap/kinds/phonics.py`: **correction**: the last-sound branch of `sound_position` now asks of three-sound words only, as the skill's cvc word shape says (it took any word of two sounds or more); `BEATS` notes that it holds later levels' words ahead of the lexicon.
- `src/flashtap/kinds/phonics.py` (`_three_sounds`), `src/flashtap/rounds.py`: from CodeRabbit: the three-sound pool is now consonant, vowel, consonant words of three spoken sounds (no tree, no fox, whose x says two), for all four kinds that use it; **Last and middle sound** is template version 2, so a stored version-1 round is refused rather than rebuilt with a different answer.
- `tests/unit/test_phonics.py`: the last-sound test now asserts the starts-with-the-sound trap appears and that every picture has three sounds; the beats test checks against every word the rounds can ask (`everything`) and names what `BEATS` may lack (coloured shapes).
- `pyproject.toml`, `uv.lock`: 0.63.1.

**The rest of Letters and Sounds Phase 1 (0.63.0, branch `claude/project-thread-u08956`).** The owner said to continue Phase 1 after the blending ladder: the last and middle sound of a word, the beats in a word, and changing a sound, each with a held-out transfer kind. Saying a rhyme and adding or deleting a sound are not here: a spoken answer cannot be judged, and a deleted sound leaves most of the time a word with no picture.
- `src/flashtap/kinds/phonics.py`: **Last and middle sound** (`sound_position`, `literacy.phonemic.sound_positions`: "Which word ends with /t/?" then "has /æ/ in the middle?", the middle asked of three-sound words only, a picture starting with the sound beside the answer as the trap); **Beats** (`beats`, `literacy.phonological.syllables`: how many beats in elephant, one or two, then three, then four, from `BEATS`, a hand-written count because a spelling rule gets police car, flower and lion wrong); **Change a sound** (`change_sound`, `literacy.phonemic.phoneme_manipulation`: "Say cat. Now change the /k/ to /h/", three-sound words only as the skill's word shape says (cow to car is two sounds), the first sound, then any one, the word as it was among the pictures); transfer kinds **Robot ending** (`robot_end`), **Beats to picture** (`beats_picture`) and **Robot change** (`robot_change`).
- `src/flashtap/mechanics.py`, `src/flashtap/rounds.py`: six new modes, their templates (steps, cue pictures).
- `src/flashtap/packs/literacy-early.toml` (version 8): the skills `sound_positions`, `phoneme_manipulation` and `syllables`. `src/flashtap/curriculum/ids.toml`, `src/flashtap/curriculum/bundle.json`: the three research skills mapped and the bundle re-synced (105 skills, 94 objectives); the research graph's own edges open Last and middle sound after the first sound of a word and Change a sound after counting the sounds.
- `src/flashtap/engine/policy.py`, `src/flashtap/engine/pathway.py`: **policy utility@31** weighs the six kinds and places them in the pathway's early reading band; utility@30 and before keep their offers and bands, so their replays are unchanged. The sound kinds wait for every sound's clip (`SAYS_SOUNDS`).
- `web/src/api.ts`, `web/src/screens/PlayScreen.tsx`, `web/src/mocks/fixtures.ts`, `web/openapi.json`, `web/src/api.generated.ts`, `web/tests/integration/PlayScreen.test.tsx`: the three kinds to practise appear in the Play screen's list.
- `tests/unit/test_phonics.py` (the kinds and what each wrong answer is), `test_rounds.py`, `test_engine.py`, `test_server.py`, `test_cli.py`, `test_content.py`, `test_learned.py` (the play-off test now needs `switch` pushed to an extreme to teach less: of every weight pushed either way it is the only one that still does), `tests/fixtures/player-journey.json`: updated for the new kinds, counts and version.
- `AGENTS.md`: **correction** to the counts, now ninety-four kinds to practise and eighty-nine transfer kinds (the earlier numbers were already out of date).
- `pyproject.toml`, `uv.lock`: 0.62.1 to 0.63.0.

**Fetched sound clips go to the player (0.62.1, branch `claude/project-thread-u08956`).** The owner said the fetched phoneme clips may be used for personal use as here, so a journey for the Flashtap player no longer waits on them.
- `src/flashtap/player/journey.py`: `clips` counts a clip fetched by `soundclips` (source `recorded`, voice `phoneme_audio`) as exportable; a recording made on the Sounds screen is still withheld as a person's voice.
- `tests/unit/test_journey.py`: a fetched sound goes out, a Sounds-screen recording does not.
- `CHANGELOG.md`: **correction** to the 0.62.0 entries that say journeys with sound rounds are withheld because fetched clips count as recorded: that no longer holds from 0.62.1.
- `docs/player.md`: **correction** — the Clips section said the player ships generated clips only; it now says generated or fetched ones.
- `pyproject.toml`, `uv.lock`: 0.62.0 to 0.62.1.

## 2026-12-08

**Blend the sounds and Robot blend (0.62.0, branch `claude/project-thread-u08956`).** The sounds of a word said run together ("sssaaat"), the step before Sound talk's separate sounds. The owner listened to the overlap methods (the owner's side-by-side listening pages, `blend-overlap.html`), chose overlapping each sound with the one before, found 70% about right, and asked for the overlap to be the difficulty: 60% to begin, rising past 100%.
- `src/flashtap/blend.py` (**new**): a blend is a line like a sound's, `/k.æ.t@70/` (phonemes joined by dots, then the percentage), so every player already looks it up in the clips; `make` mixes the sounds' own clips, each starting when that share of the one before has played (over 100 leaves a gap).
- `src/flashtap/blend_lines.txt` (**new**) and `voice.py`: the blend lines the blend kinds can say are read from this file instead of swept on the first request (about nine seconds, which timed a Windows integration test out); `sweep_blend_lines` makes it and `tests/unit/test_voice.py` checks they agree (`UPDATE_FIXTURES=1` rewrites it). `voice build` and `--only sounds` make the sounds before the blends that join them.
- `src/flashtap/voice.py`: `build` makes a blend line from the sounds' clips, never from the speech service; a sound with no clip yet fails that line and the next build retries it.
- `src/flashtap/kinds/phonics.py`: `blend_continuous` (**Blend the sounds**, `literacy.phonemic.blend_continuous`; steps 60, 70, 85 (a picture starting the same), 100 (two letters for a sound) and 120 (a gap, any word)) and `robot_blend` (its held-out form: a robot runs its sounds together, right or with one changed).
- `mechanics.py`, `rounds.py`, `engine/policy.py` (both kinds wait for every sound's clip, as Sound talk does), `engine/pathway.py` (after Which word), `packs/literacy-early.toml` (version 7), the web app's modes and labels, `web/openapi.json`, the player journey fixture.
- `engine/policy.py`, `engine/pathway.py`: **policy utility@30** weighs the six new kinds and plays the spoken-sound kinds again (`SPOKEN`, `rounds.DISABLED` now empty); utility@29 and before keep their offers, bands (`BANDS_BEFORE_PHONICS`) and the six kinds set aside, so logged decisions replay as they were. The blend kinds (and Two bits) wait for their blend clips as well as the sounds (`_unvoiced`, `voice.blend_lines`).
- `kinds/phonics.py`: Two bits and Robot bits say the end of the word (`/æ.t@70/`) as one run-together clip, not as separate sounds.
- `voice.py` `Store.put(replaces=)` and `soundclips.py`: a person's recording saved while the sounds download is kept.
- `web/src/api.ts`, `PlayScreen.tsx`, `SettingsScreen.tsx`: a saved default that is a held-out kind plays as Mixed (`activeMode`).
- `pyproject.toml`, `uv.lock`: the version, 0.58.0 (as this branch first wrote it) to 0.62.0.
- `voice.py` `_is_sound`: a blend line is swept and built with the kind that says it, not as a sound of every build; Robot blend changes a sound to its first neighbour, so its wrong blends are a few clips, not hundreds.
- `tests/unit/test_blend.py` (**new**, a real ffmpeg), `test_phonics.py`, `test_server.py`, the Play screen's kind list.

**Which word and Same or different (0.61.0, branch `claude/project-thread-u08956`).** More Phase 1 rounds: hearing the difference between words a sound apart (`literacy.phonemic.minimal_pairs`, in the pack since 0.59.0 with no round).
- `src/flashtap/kinds/phonics.py`: `which_word` (**Which word**: a word said whole and found beside pictures one sound apart, first at the first sound, then at any; no recorded sound needed) and `same_different` (its held-out form: two words said, the same twice or a sound apart). Wrong pictures are named `phonological_neighbour`.
- `mechanics.py`, `rounds.py`, `engine/policy.py`, `engine/pathway.py`, the web app's modes, labels and mock data, `web/openapi.json`: the two modes, Which word first in the pathway's early reading band. `packs/literacy-early.toml` version 6.
- Tests: `tests/unit/test_phonics.py` (pairs differ by one sound; the answers cover both), `test_engine.py` (the run that opens every kind is 650 rounds, not 500, with the spoken-sound kinds back on and two more phonics kinds), `test_server.py`, the player journey fixture, the Play screen's kind list.
- Not done: Blend continuous has no round, as the recordings are one clip per sound and cannot be run together without gaps.
- `pyproject.toml`, `uv.lock`: the version, 0.60.0 to 0.61.0.

**Spoken-sound rounds back on (0.60.0, branch `claude/project-thread-u08956`).** The owner chose the phoneme_audio recordings, so the kinds held back since 0.47.1 while recordings were prepared are playable again.
- `src/flashtap/rounds.py`: `DISABLED` is empty (Sounds, Sound talk, Two bits, Robot talk, Robot bits, Same first sound, Count the sounds, Sounds to picture). `web/src/api.ts`: `DISABLED_MODES` empty to match.
- The engine still waits until every sound a kind says has a clip (`SetAside.UNVOICED`), whether it was fetched, made or recorded; `flashtap voice sounds` fetches them.
- The tests that loop over `rounds.DISABLED` now check nothing while it is empty; the set-aside path itself is still covered by the `SetAside.UNVOICED` tests.
- `pyproject.toml`, `uv.lock`: the version, 0.59.0 to 0.60.0.

**Blending ladder: Two bits and Robot bits (0.59.0, branch `claude/project-thread-u08956`).** The owner asked for Phases 1 to 3 of Letters and Sounds to be implemented in full, new rounds first and skills grouped. The first step of the ladder: hear a word in two bits, its first sound and then the rest, before Sound talk's three separate sounds.
- `src/flashtap/kinds/phonics.py`: `onset_rime` (**Two bits**, `literacy.phonemic.blend_onset_rime`: "/k/, then /æ/ /t/", steps with no other picture sharing a start or end, then one that rhymes (hat for cat), then one that starts the same too) and `robot_bits` (its held-out form: a robot says the two bits, right or with the first sound changed).
- `src/flashtap/mechanics.py`, `rounds.py`, `engine/policy.py`, `engine/pathway.py`: modes `onset_rime` and `robot_bits`, in the phonics kinds, the sound-saying kinds and the pathway just before Sound talk. Both are in `rounds.DISABLED` with the other spoken-sound kinds until the phoneme_audio clips are in use.
- `src/flashtap/packs/literacy-early.toml` (version 5): skills `blend_continuous` (no round yet), `blend_onset_rime` and `minimal_pairs` (no round yet). `curriculum/ids.toml` and `bundle.json`: re-synced from learning-research #71 (95 skills, 92 objectives; titles for the new framework `england-letters-and-sounds` and the reference sources).
- `web/openapi.json`, `web/src/api.generated.ts`, `web/src/api.ts`, `web/src/screens/PlayScreen.tsx`: the two modes. `tests/fixtures/player-journey.json` regenerated.
- `tests/unit/test_phonics.py`, `test_engine.py`, `test_content.py`, `test_cli.py`, `test_server.py`: the new rounds' tests and the new counts.
- Not done yet: Blend continuous and Minimal pairs rounds, the rest of Phase 1, Phase 2 and 3 groups (the audit of Phases 1 to 3 is in the research notes).
- `pyproject.toml`, `uv.lock`: the version, 0.58.0 to 0.59.0.

**Phonics sounds are fetched recordings, not made clips (written as 0.58.0, released with 0.62.0; branch `claude/project-thread-u08956`).** The owner found the made sounds terrible and chose the clips of phoneme_audio (British English, one per sound) over PhonicsFun's text-to-speech and learn-letters' smaller set, after a side-by-side comparison. Each deploy now fetches them when a sound has none.
- `src/flashtap/soundclips.py` (**new**): downloads `audio/<ipa>_isolation.mp3` from the pinned commit for every sound of the inventory with no recording, trims the silence at both ends, makes it mono at 24 kHz, levels every clip to one peak, and keeps it as a `recorded` clip (voice `phoneme_audio`). /ks/ and /kw/ are two clips joined. A person's recording is never replaced; a made clip is. `FLASHTAP_SOUNDS_URL` overrides the host.
- `src/flashtap/jobs.py`: job `sounds_fetch`, queued at every start before the voice build; a sound that cannot be fetched is retried in 15 minutes.
- `src/flashtap/cli.py`: `flashtap voice sounds [--missing]`.
- `tests/unit/test_soundclips.py` (**new**), `tests/unit/test_jobs.py`: real ffmpeg and a local HTTP server; the start-up job list now includes `sounds_fetch`.
- `.github/workflows/unit.yml`: installs ffmpeg on each runner. `docs/deploying.md`, `docs/phonics-clips.md` (**new**): the comparison and the licence caveat.
- Licence: the clips are Oxford dictionary recordings with no licence stated. They are fetched onto the server and never committed; the server serves them to the owner's own browser and the player export leaves them out (a fetched clip counts as a recording there).
- Not changed: the voice build still makes sounds for any phoneme the set lacks; consonants recorded earlier on the Sounds screen are kept as they were.
- `pyproject.toml`, `uv.lock`: the version, 0.57.1 to 0.58.0 as this branch first wrote it (main took 0.58.0 for number sentences; this work is released as 0.62.0).

**Easier rounds: zero, two parts, five and some more, the same number (0.58.0, branch `claude/project-thread-d7o9of`, same PR).** Asked for (the owner): "look at adding more rounds, particularly at easier levels". Phonics and spoken sounds stay out. Four skills the research places in its first bands (L0.2 and L0.3) were in the packs with no round; each now has a practice kind and a held-out form, all on drawings Flashtap already has (a ten frame, a number bond, groups of pictures), so no strata-react change. They ship in the same `utility@29`, which has not been released.
- `src/flashtap/kinds/early.py`: **new**. How many, even none (zero is the answer two times in five), Two parts, Five and some more, Same number (the right group is spread out, the wrong ones are bunched like the shown group: `LOOKS_THE_SAME`, the `longer_is_more` trap); held out: Find the empty one, Which bond, Which frame, Same, or more.
- **Patterns and paying** (second half of the same entry): `src/flashtap/kinds/everyday.py` **new**: What comes next (AB, then AAB and ABB, then ABC; the wrong tile is the picture just shown, `REPEATED_LAST`) with Missing in a pattern held out, and Pay exactly (1p, 2p, 5p, 10p, to 5p then 10p) with How much are the coins held out (`COINS_COUNTED`). `src/flashtap/packs/maths-early.toml` **new** (`maths.patterns.repeating`, `maths.money.pay`); `curriculum/ids.toml` and `bundle.json` re-synced for `object_patterns` and `pay_to_10p` (98 skills, 84 objectives, 14 packs). Pay exactly waits on recognising coins. Lines are the same for every pattern (the pictures are never named in speech), so the voice sweep stays small. `tests/unit/test_everyday.py` **new**; integration cases, four stories and eight baselines.
- **Opposites** (the owner: "opposites could be done with pictures or words that are spoken"): `src/flashtap/kinds/opposites.py` **new**: Opposite of (the word spoken, its picture shown, pictures to pick from; the word itself is a named wrong tile, `SAME_AS_SHOWN`) and Opposite from the word (held out, no picture shown). Six pairs have pictures (hot and cold, big and small, fast and slow, day and night, wet and dry, open and closed on an umbrella and a book); a wrong tile is never the other open-and-closed thing. `packs/language.toml` version 3 adds `language.vocabulary.opposites` (research `word_categories_opposites`; the sorting-into-groups half of that skill is not played); waits on the first words. `tests/unit/test_opposites.py` **new**, two stories, two integration cases, four baselines, `tests/fixtures/player-journey.json` regenerated.
- Review fixes (CodeRabbit on 17a15d7): `engine/policy.py` `UNASSESSED_BEFORE_29` keeps zero, part_whole, subitising.conceptual and conservation out of `SKILLS_SINCE[29]` and out of the version-28 `needs` taught set, so a utility@28 replay keeps the chains through them (part_whole leads to the bonds) and waits on none of them; Five and some more now shows the whole as a tile (`WHOLE_FOR_PART`, kept whatever the range) and its baselines changed for that; README counts and kinds; the signs are the one mapped later form.
- `src/flashtap/distractors.py`: `LOOKS_THE_SAME`, `REPEATED_LAST`, `COINS_COUNTED`. `mechanics.py`, `rounds.py`: eight modes and templates (steps, icons). `engine/pathway.py`, `engine/policy.py`: the four practice kinds join `EQUATION_MODES`/`EQUATION_KINDS` (so utility@28's bands and candidates replay as logged); Zero, Two parts and Five and some more wait on the numerals to five (`NUMERALS_SHOWN`); Same number waits on nothing (its band is the first one it can be in).
- Pathway effect, on purpose: two of the new kinds sit in the second band, which now needs eight of its eleven skills shown, not six of nine, before the third band opens. `tests/unit/test_mistakes.py` tells the replay learner about the three new skills so Listen still opens.
- `web/play/Board.tsx`: Same number's tiles draw as More or fewer's do (`GROUP_TILES`), and Same, or more uses the two-row layout of More or same. `PlayScreen.tsx` labels, mocks, fixtures, eight stories, `web/tests/integration/early.test.tsx` (**new**), sixteen visual baselines (**new**, Chromium 158 here as CI's 159 is not installed).
- `tests/unit/test_early.py`: **new**, arithmetic checks (the pair adds up, each bond adds up, the frame counts, the trap is bunched). `AGENTS.md`: eighty-five practice kinds and eighty transfer kinds.

**Number sentences: signs, equals, the missing number and ten more or less (0.58.0, branch `claude/project-thread-d7o9of`).** Asked for: build the exercises the gap report lists as templates only, leaving out anything that depends on spoken sounds, phonics or syllables (the owner: "we dont currently have a good way of saying those"). This is the first wave, the number operations, on the re-synced graph (PR 129): four skills the research placed at L1.1 and L1.2 and Flashtap did not play. `utility@29` weighs them.
- `src/flashtap/kinds/equations.py`: **new**, four practice kinds (`sign`, `which_true`, `sum_gap`, `ten_more`) and four held-out forms (`sign_words`, `make_balance`, `gap_filled`, `ten_apart`), all text and numerals; the wrong options are named (`distractors.py`: `REVERSED_SIGN`, `SAME_TAKEN`, `ONE_NOT_TEN`).
- `src/flashtap/packs/maths-equations.toml`: **new**, version 1, four skills; `curriculum/ids.toml` and `bundle.json` keep the four research skills (96 skills, 132 edges).
- `src/flashtap/mechanics.py`, `rounds.py`: eight modes and templates with steps, icons.
- `src/flashtap/engine/policy.py`: `utility@29` (`EQUATION_KINDS`, `EQUATION_WAITS`, `SKILLS_SINCE[29]`); `engine/pathway.py`: the kinds join their bands from 29, and `BANDS_BEFORE_EQUATIONS` keeps utility@28's bands as logged.
- `web/`: labels, mock rounds, stories, `api.generated.ts` and `openapi.json` regenerated; **new** `tests/integration/equations.test.tsx`; eight new stories with light and dark baselines (additions only, nothing existing changed; Chromium 158 from the machine, not the pinned build). A number sentence on a tile ("4 + 2 = 6 + 0", "34 and 44") is one line sized to the tile (`web/play/Board.tsx` `pictureNode`, `fit-line` in `web/src/styles/theme.css`: `clamp(1.25rem, 100cqi / characters * 1.6, the picture size)` from ChoiceGrid's own size container; no script measuring). The full visual run matched every existing baseline (466 of 470, the other four were these two stories, rewritten).
- Spoken lines: Which is true and Make it balance say "Both sides make 10." and not the four numbers, so the voice sweep's reach (two million rounds) holds; CI's full-sweep step caught the first version, which said every sentence.
- `tests/unit/test_equations.py`: **new**, every step of every kind over 200 seeds checked by doing the arithmetic; `test_engine.py` (the loop that opens every kind runs 600 rounds, not 500, as four more number kinds share the number area), `test_rounds.py`, `test_server.py`, `test_cli.py`, `tests/fixtures/player-journey.json` (policy id) follow.
- `README.md`, `AGENTS.md`, `docs/content.md`: counts and the new section.
- Left for later waves from the gap report: spelling by building, grammar, measures and money leftovers, tap-based comprehension, and the strata-react components; the phonics and syllable kinds are set aside.

**Curriculum bundle re-synced from learning-research at 938d5477ab91 (branch `claude/project-thread-d7o9of`).** The research's graph audit (passes 3-15) added and split many skills; Flashtap keeps the 92 it plays. `flashtap content sync` on a fresh export: nothing Flashtap plays moves band and no id changes, but seven research skills Flashtap plays were narrowed (the letter for a sound and the sound for a letter, Phase 2 only; lower-case letter formation; one-syllable decoding; comparing without the signs <, > and =; straight-line position; many-to-one pictograms), so their later forms are now separate research skills with no entry in `ids.toml` (unmapped, listed in the gap report). That is a mapping gap, not a content one: Sounds still draws the Phase 3 digraphs under the Phase 2 skill's id, and the tally rounds still play under `maths.data.pictogram_scaled`. One exception: the comparison signs (`inequality_signs`) are mapped in `ids.toml` and played by Which sign (0.58.0).
- `src/flashtap/curriculum/bundle.json`: re-synced (hash `ee16d73ac7e4badf`); 83 objectives (was 78), the five new ones from the research's `flashtap-own` framework (matching before naming).
- `src/flashtap/curriculum/ids.toml`: `[frameworks]` gains `flashtap-own`.
- `tests/unit/test_cli.py`, `test_content.py`, `test_server.py`: objective count 78 to 83.

**Next round no longer slows as a learner plays (0.57.1, branch `claude/project-thread-xdxwbl`).** The owner found each round slower to load. Measured on a simulated learner through the real API: the time to decide the next round grew from 70 ms at 50 rounds to 350 ms at 200 (and on, linearly) while making the round itself takes about 1 ms and recording an answer 10 ms flat. The cause was reading the learner's preferences, which rebuilt every decision they had ever been dealt, each with its candidates, to find the few choices between two activities they had answered. Now 33 ms at 50 rounds and 44 ms at 300.
- `src/flashtap/learners/store.py`: `picks_of` reads only the offers, pick and pick time of the answered choices; `decisions` stays for exports and replays.
- `src/flashtap/engine/replay.py`: `likes_from` is `likes_as_of` from picks already read. `src/flashtap/engine/sessions.py` and `src/flashtap/player/journey.py` use both.
- `tests/unit/test_engine.py`: `picks_of` equals `replay.picks` of the full log.
- Not changed: a session's own decisions are still read whole (one session, bounded), and the events fold is linear but 6 ms at this size.

**Word levels redone from the fetched lists (branch `claude/word-levels`).** The owner asked for the picture-vocabulary sources to be fetched and the levels redone from them.
- `src/flashtap/packs/words.toml`: version 4. Five words move earlier (dress, television and bottle to level 1, butter and scissors to level 2), and `source` now records the British CDI share and the NHS first 100 words where they have the word. No word is added or moved later. Now 60 words at level 1, 21 at level 2, 22 at level 3.
- `docs/words.md`: the new sources and limits. **Corrects** the entry below: Dolch's noun list is now read, and every word marked with it is on it.

**The first sentences for the words (branch `claude/word-sentences`).** The owner asked for the writer to be run on a machine that reaches strata-models, and the file committed.
- `src/flashtap/packs/sentences.toml`: version 2, 466 sentences from `flashtap words sentences`, read through; Hear and find now says one before it asks.
- `src/flashtap/sentences.py`: asks for up to 4000 tokens (36 sentences overran the default and the batch was lost) at high priority (a lower one goes through the model's batch queue, minutes a call).
- Review: the three `bat` sentences described a cricket bat for the picture of the animal, and some sentences named a colour or taste the picture does not have (flower, shoe, leaf, grapes, shirt, cap, crayon, pepper); rewritten by hand. `sentences.py` and `cli.py` now tell the model what category a word's picture is in.
- `src/flashtap/rounds.py`: Hear and find is at version 3 (the same seed now says a sentence); only it records `words.sentences`. **Corrects** the entry below: every kind recorded the pack once it had a sentence, so each new sentence would have refused the rebuild of rounds that never say one.
- `tests/unit/test_sentences.py`, `docs/words.md`.

**Words by level: Matching, Hear and find and Listen draw from 174 words, not 71 (branch `claude/project-thread-juxfyq`).** The owner found that "listen to a word and tap it" kept repeating a very small set. The three kinds drew from three category pools of 17, 10 and 12 pictures. The research repo holds no vocabulary list for England, so levels come from the lists it does hold (Letters and Sounds, the national curriculum's spelling appendix) and Dolch's noun list from memory; the sources and limits are in `docs/words.md`.

- `src/flashtap/packs/words.toml`: version 3. 103 later words, each with `level` 1 to 3 and `source` (57 at level 1, 19 at level 2, 27 at level 3; no generic bird, bug or shark, which would mark a right tap on a parrot, ant or fish as wrong), in the old categories and five new ones (home, clothes, nature, places, play).
- `src/flashtap/content/model.py`: `Word.level` and `Word.source`; a later word needs a source, a picture and an onset, and no segments.
- `src/flashtap/lexicon.py`: `Lexicon.everything` stays the level 0 words, so no other kind changes; `later`, `all`, `at(level)`, `pools(level, choices)` and `sound_words_at(level)` are new.
- `src/flashtap/kinds/choose.py`, `src/flashtap/rounds.py`: Matching, Hear and find and Listen take the step's `top` as the latest word level, so a harder step opens more words; the three kinds are at version 2 because the same seed gives another round.
- `src/flashtap/voice.py`: the closing-noun pattern reads every word, so the new nouns are split into clips like the old ones.
- `tests/unit/test_rounds.py` (a later word is met only from its step, and only by those kinds), `test_content.py`, `tests/fixtures/player-journey.json` (regenerated: the steps' `top` changed).
- `docs/words.md` (**new**), `docs/content.md`.

**Sentences for the words: Hear and find says one before it asks (same branch).** The owner asked for the language model, through strata-models, to write sentences that use the target words. The model is not reachable from a cloud session, so this adds the writer and the check and leaves `sentences.toml` empty; the first run on a machine that reaches strata-models fills it.
- `src/flashtap/sentences.py` (**new**): `check` (plain, short, says the word, no other picture word of the lexicon, none of a short unsuitable list), `write` (the write role, 12 words a call, only words that need more), `render` and `read` of the pack file.
- `src/flashtap/packs/sentences.toml` (**new**, empty, version 1), `content/model.py` (`Sentence`, `Pack.sentences`), `content/registry.py` (`Registry.sentences`; the pack check runs `sentences.check` on every sentence), `lexicon.py` (`Thing.sentences`), `rounds.py` (`content_of` names the pack once it has a sentence).
- `src/flashtap/kinds/choose.py`: Hear and find says "<sentence> Find the <word>." when the word has sentences, picked by the seed (the round's version is raised when the first sentences are written, with the pack).
- `src/flashtap/cli.py`: `flashtap words sentences [word ...] [--per N]`.
- `tests/unit/test_sentences.py` (**new**), `docs/words.md`, `docs/content.md`.

**Tally, pictogram, tens and ones, number line and equal groups rounds (0.57.0, `utility@28`, branch `claude/project-thread-saeh0h`)**
Asked for: more rounds for the gaps in the research's exercises, starting with those that already have a strata-react picture. The research's `place_value_magnitude_line`, `equal_groups_arrays_builder` and `pictogram_and_tally_builder` had pictures in strata-react (`BaseTenBlocks`, `NumberLine`, `EqualGroups`, `TallyMarks`, `Pictogram`) and no round. Six practice kinds and five held-out forms on five skills the bundle already placed (re-synced from the research at e5f529783d9c: `ids.toml` gains five entries, nothing else in the graph moves but the objectives that map to them, 72 to 78).
- `src/flashtap/packs/maths-structure.toml` (**new**): the five skills (`maths.data.pictogram_one`, `maths.data.pictogram_scaled`, `maths.place_value.tens_ones`, `maths.place_value.number_line`, `maths.groups.times_2_5_10`), their strands and ranges.
- `src/flashtap/curriculum/ids.toml`, `bundle.json`: the five research skills kept; bands L0.4 (one-to-one pictogram), L1.2 (tens and ones, number line) and L1.3 (scaled pictogram and tally, 2, 5 and 10 times).
- `src/flashtap/kinds/charts.py` (**new**): Count the tally (to 10, 20, 30), Which has the most (two to four rows, "the most" then "the fewest", rows named by one-word animal titles from the picture catalogue), Read the pictogram (each picture one, two, five, ten; the key is drawn and said), and the held-out How many pictures.
- `src/flashtap/kinds/structured.py`: Tens and ones (blocks to 20, 50, 99), Number line (every tick numbered to 10, every fifth to 20, every tenth to 100 with the dot on a five), Groups of (pairs to 10, fives to 25, tens to 50), and the held-out Blocks for a number, Tally for a number, Line for a number (tiles are drawings told apart by their place) and Add the groups (the same total as a sum); `numeral_tiles` is the shared tile builder.
- `src/flashtap/distractors.py`: `GATES_COUNTED`, `PICTURES_COUNTED`, `OTHER_ROW`, `ONES_DROPPED`, `NEAREST_LABEL`, `GROUP_SIZE`; no misconception in the packs predicts them yet, so none is probed.
- `src/flashtap/mechanics.py`: eleven modes; drawings `TallyDrawing`, `PictogramDrawing`, `BaseTenDrawing`, `NumberLineDrawing`, `GroupsDrawing`.
- `src/flashtap/rounds.py`: eleven templates, icons; `src/flashtap/engine/pathway.py`: the kinds in `ORDER`.
- `src/flashtap/engine/policy.py`: `utility@28` weighs the eleven kinds (`CHART_KINDS`); `@27` and before weigh none of them and are remade without their skills (`SKILLS_SINCE[28]`). Every kind whose tiles are numerals waits on the numerals to five and Which has the most on comparing groups (`CHART_WAITS`, the scheduler's order, as the structured kinds); the bundle's edges hold the rest.
- `web/play/Board.tsx`: draws the five drawings with strata-react's `TallyMarks`, `Pictogram`, `BaseTenBlocks`, `NumberLine` and `EqualGroups`, named for what they are, never what they show; `web/openapi.json`, `web/src/api.generated.ts`, `web/src/screens/PlayScreen.tsx`, `web/src/mocks/fixtures.ts` and `handlers.ts` (rounds made by the server, one handler each), `web/stories/play.stories.tsx` (nine stories), `web/tests/integration/charts.test.tsx` (**new**).
- `web/package.json`, `package-lock.json`, `web/play/Board.tsx`: strata-react 2.3.8 (its `BaseTenBlocks` `room`, added for this); the blocks on answer tiles are drawn on one shared scale (room of nine tens and nine ones), so "Which blocks show 28?" is not answered by size. `web/tests/visual/baselines/screens-play--blocks-for-a-number--{light,dark}.png` rewritten (looked at: one scale across the four tiles).
- Review fixes: `engine/pathway.py` keeps the bundle's bands without the chart kinds for `utility@25` to `@27` (`BANDS_BEFORE_CHARTS`, so a replay's three-of-four band threshold and candidates are what was logged; the current bands are from 28); `engine/policy.py` the chart kinds wait on `maths.numerals.same`, a skill `needs` keeps (`maths.numerals.recognise` is no kind's primary, so the first wait closed nothing; utility@26's ten frame wait keeps that flaw for replay), tested through `needs`; `kinds/charts.py` rows are "The cats row" in feedback, the tally's bundle slip counts loose strokes (`n // 5 + n % 5`), and the pictures-counted slip now shows at every scale (`structured.numeral_tiles(anywhere=)`); tests follow.
- `web/tests/visual/baselines/screens-play--{tally-count,which-has-the-most,read-the-pictogram,tens-and-ones,number-line,groups-of,blocks-for-a-number,line-for-a-number,tally-for-a-number}--{light,dark}.png` (**new**, 18; written with the local Chromium 158, the pinned build is not installed here; looked at before committing; every existing baseline still matches).
- `tests/unit/test_charts.py` (**new**): the answer is what the drawing shows, the key is said for a scaled pictogram, each slip is the number it names, a drawn tile holds the number it draws, and the group sizes a step allows (a first version let tens in at 25: found by these tests). `tests/unit/test_engine.py`, `test_rounds.py`, `test_server.py`, `test_cli.py`, `test_content.py`: the lists, counts and the 0.57.0 replay set; `tests/fixtures/player-journey.json`: regenerated.
- `README.md`, `AGENTS.md` (77 practice kinds, 72 transfer kinds), `docs/content.md` (a new section: skills, kinds, what each asks, what is not asked yet), `pyproject.toml`, `uv.lock`: 0.56.0 to 0.57.0.
- **Not done, and why**: arrays and the rotation (`arrays_commutativity_2_5_10`) and `DotArrangement` (which needs the layout from strata-python's `arrange`) wait for a drawing in the round; "how many more" from a chart (`compare_categorical`) and scaled bar charts have no component; the position scenes (in, on, under), standard measures and the English gaps (word endings, alphabet order, stories) are other work. `Pictogram` draws rows' names as text, so a learner who cannot read yet needs a grown-up for them; a row picture would be a strata-react change.

## 2026-12-07

**Every picture has a title: a singular and a plural that belong together.** The owner asked for `title_singular` and `title_plural` fields. Accepting a better plural had left the singular behind ("game die" with "dice"), so rounds now say the title and the picture's `name` stays the set's own label.

- `src/flashtap/pictures/catalogue.json`: format version 2. `plural` is renamed `title_plural`, and `title_singular` is new. All 902 pictures have a pair and `plural_checked: true`: 877 from the rules below, and 25 take the owner's choice (9 with no model agreement, and 16 whose agreed pair read oddly, such as "pair of glasses"; `title_by: owner`, which a rerun keeps).
- `src/flashtap/pictures/titles.py` (**new**): where the accepted plural is the one the "+s" rule makes from the name, the singular is the name. Where it is not (229 pictures), two models must give the same singular for the plural. Where the name is not a noun (21 pictures), two models must give the same pair from the picture.
- `tools/run_title_checks.py` (**new**): makes those calls (qwen and gemma first, Gemini Flash and Haiku to settle), records every answer in `plural_checks.json` and writes the catalogue.
- Earlier rows left unchecked as "not a noun" included real nouns whose plural had not been recorded ("slice of cake"). A name is now a noun where two models' name answers agree it is.
- `src/flashtap/pictures/__init__.py`, `src/flashtap/lexicon.py`: `Picture` has `title_singular` and `title_plural`, and the picture pool's words are the title.
- `tools/build_pictures.py`, `tools/add_lucide_pictures.py`: a rebuild keeps accepted titles while the name is unchanged. `tools/check_plurals.py`: a saved row is still current after its plural has been accepted.
- Removed as not things to count (the owner): `noto:bell-with-slash`, `noto:nazar-amulet`. `tools/build_pictures.py` leaves them out of a rebuild.
- Review fixes (CodeRabbit, PR 118): saved check rows are matched to the catalogue by id and name, so a renamed picture starts again and a new one gets a row; the first check never drops a row's later answers or the owner's title; a noun with no plural is not a vote; the picture stage waits for the name stage's missing answers; singular answers count only for the current plural; answers are saved as each job lands; a rebuild keeps the Lucide entries and redraws a changed emoji.
- `src/flashtap/rounds.py`: the seven kinds that draw from the picture pool are at version 3, because the same seed now gives a different picture or word.
- `tests/unit/test_titles.py` (**new**), `tests/unit/test_pictures.py`, `tests/unit/test_check_plurals.py`.

**Plural checks as app code, in stages, accepted on agreement.** The owner asked for the plural checks to live in the app, not in a one-off script, and to support more checks later. Models are now a second and third opinion: a plural is accepted when at least two models give the same answer. Checks run in stages (a name check, then a picture check of the object drawn), and a row an earlier stage accepts is not asked again.

- `src/flashtap/pictures/plurals.py` (**new**): the rules, not the calls. `Answer`, `agree` (two models must agree on the kind and, for a noun, the plural; a tie is no agreement), `decide`, `pending`, `record`, the `STAGES` (name, picture), and `migrate_legacy`, which reads the first check's fields so nothing already asked is asked again. Fully typed, passes `pyright` strict and `ty`.
- `tools/run_plural_checks.py` (**new**): the runner. Calls strata-models per stage (bulk batches for text, one image per picture for vision), renders each emoji with the local Chromium, and writes every answer and decision to `plural_checks.json` as it lands. Pictures render into `.plural-pictures/`, which is ignored by git.
- `tools/run_plural_checks.py`: `--import-answers STAGE MODEL JSON` records answers a model already gave, so the picture answers from qwen and gemma (run earlier, kept in scratch) are now on all 262 disagreements. Accepted rows are not changed by an import.
- `src/flashtap/pictures/plurals.py` `prefer` and `tools/run_plural_checks.py --prefer picture`: where the picture stage agrees, the picture's object plural replaces an earlier name acceptance. The name's acceptance is kept as `name_accepted_plural`, and a rerun changes nothing. 193 rows now use the object. Example: "game die" is accepted as "dice", not "game dice".
- `src/flashtap/pictures/plural_checks.json`: the 642 names that Haiku's answer matched the catalogue on are accepted as checked (`accepted_basis: name`, `accepted_by` names Haiku and the owner's decision). Done by a one-off edit of the file, not a runner option; the catalogue's `plural_checked` flags are unchanged.
- `src/flashtap/pictures/catalogue.json`: every accepted noun now has its accepted plural in `plural` and `plural_checked: true`, so a round that needs a checked plural can use it (836 pictures). The 65 that are not nouns stay unchecked. Plural rounds themselves are not switched on by this change. Owner decision, 2026-12-07.
- `tests/unit/test_pictures.py`: two tests assumed no plural was checked. They now check that only accepted nouns are marked, and that a round needing a checked plural picks one. Updated for the owner's decision, not weakened.
- `tests/unit/test_plurals.py` (**new**): 16 tests of the rules (agreement, ties, migration, pending, stage order, the object override).
- `src/flashtap/pictures/plural_checks.json`: format version 2. Each row keeps its answers under `answers`, keyed by stage and model, and records `accepted`, `accepted_plural`, `accepted_kind`, `accepted_by` and `accepted_basis` (`name` or `object`). A picture's plural is for the object drawn, which may not be the catalogue name.
- `.gitignore`: `.plural-pictures/`.

**Models used:** `claude-haiku-5-5-api` (from the first check), `qwen3.5-9b-vl` and `gemma-4-12b-vl` (local), `gemini-3.5-flash-lite-api` (Gemini Flash, as the owner asked). Gemini 4 Argon was the first pass's paid model; the owner then asked for Flash, so no new Argon calls were made. Cloud Claude calls were blocked by the budget until 2026-12-08.

**Caveat:** the picture stage accepts two agreeing models, so some object plurals are weak (for example "fish cake with swirl" to "swirls", "cityscape at dusk" to "buildings"). A teacher should read the object-basis rows before they are used.

**Fit Share fairly pictures to their plates (branch `claude/project-thread-fmflkr`).** Pictures overflowed their plates once rounds drew Noto icons: a `scale()` and a type step do not size an `<img>`, which kept its 128px icon size. No arbitrary values (Codex on PR 115).

- `web/play/Board.tsx`: a plate's things are grid cells (`grid-cols-N`, `minmax(0, 1fr)`) whose pictures fill the cell width, in a grid as wide as a square that fits the circle for its rows; `pictureNode` takes a `className`.
- `web/tests/visual/baselines/screens-play--share-fairly*.png` (4): pictures now sit inside their plates; looked at before updating.

**Compare ways of choosing the next round on simulated learners who can refuse one (branch `claude/engine-compare`).** The owner asked for the adaptive recommender's proposed picker to be tried in simulation before anything is built. Nothing a learner sees changes.

- `src/flashtap/engine/compare.py` (**new**): learners with a hidden willingness (falls with misses and time; two refusals end the session; a rest restores it), under three assumptions about what an easy round does and once with the learner model wrong. Six pickers over the engine's own candidates: the engine's draw, uniform, ZPDES, acceptance × desirability with Thompson sampling and a nightly refit (with and without a look ahead), and that with a floor on predicted success.
- `src/flashtap/cli.py`: `flashtap engine compare`.
- `docs/choosers.md` (**new**): the run and what it says. `README.md`, `AGENTS.md`: point to it.
- `pyproject.toml`: the seeded-random lint exception covers `compare.py`.
- `tests/unit/test_engine.py`, `tests/unit/test_cli.py`, `tests/integration/test_server_api.py`: tests for the above.
- Review fixes (CodeRabbit, PR 117): the look ahead now counts a change of mechanic from the round it is scoring, and gives nothing for a refusal that would end the session; counts below 1 are refused. The two pickers that look ahead were run again and `docs/choosers.md` updated: **correction**, `value` is no longer within noise of the engine under "nothing" (+0.52 ± 0.50 skills).

## 2026-12-06

**Visual cases for the picture-only rounds, in Noto (branch `claude/project-thread-joviw9`).** The owner asked for visual tests of the picture-only kinds. The first cases used Lucide line icons; they were hard to see in dark mode (their strokes are black, not themed), and the owner asked for Noto first. So the cases now use Noto: a game die for Add and a light bulb for Odd or even. The picture-only kinds never mix the two sets in one round (one picture per round, numeral answers), so each case is one set.

- `web/src/mocks/handlers.ts`: `addGameDie` (Add, 1 + 3, with `noto:game-die`) and `oddEvenLightBulbs` (Odd or even, five `noto:light-bulb`).
- `web/stories/play.stories.tsx`: `AddWithGameDice` and `OddOrEvenWithLightBulbs`, each in light and dark.
- `web/tests/visual/baselines/screens-play--add-with-game-dice--{light,dark}.png` and `screens-play--odd-or-even-with-light-bulbs--{light,dark}.png` (**new**): looked at; the bulbs read clearly in dark mode. The earlier Lucide baselines are removed.
- The owner chose (decision card, 2026-12-06) that rounds draw Noto only: `lexicon.picture_pool()` now takes the `noto:` entries, and the Lucide entries stay in the catalogue. A test checks that no round shows a `lucide:` picture.
- `tools/check_plurals.py`: each answer now has a `kind` (`noun`, `not_a_noun` or `unknown`) as well as a plural, so the model may say a name is not a noun or that it cannot tell, instead of being forced to give a plural. Only `noun` can agree; rows carry `model_kind`. Rows written before this change have no `model_kind`, so delete `plural_checks.json` before rerunning.
- `src/flashtap/pictures/catalogue.json`: the 🏸 picture is named "badminton set" (plural "badminton sets"), not "badminton": the emoji is a racquet and shuttlecock, and the owner chose the name.
- Review fixes (CodeRabbit, PR 114): `tools/check_plurals.py` writes the checkpoint through a temporary file, so a failed write keeps the last good one; a saved row is reused only while its name and plural match the catalogue, so a changed picture is checked again. `tools/build_pictures.py` keeps the owner-chosen name for `noto:badminton` (`OVERRIDES`), so regenerating the catalogue does not bring back "badminton".
- `tools/check_plurals.py`: all remaining chunks go in one bulk call (`submit_many`, batch API) and are polled until each finishes, so a run no longer stops at its 25-minute limit; rows are still written as each chunk finishes.
- Review fixes (CodeRabbit, PR 116): `tools/check_plurals.py` reads a bulk job with the locked client's `request` (strata-python 0.2.29 has no `poll`; the run would have stopped on the first job). A chunk that fails or gives a bad answer is named and left out, and the other chunks are still written; the run then exits 1, and a rerun checks only the names still missing. `tests/unit/test_check_plurals.py` now checks the calls the locked client has.
- `tools/check_plurals.py` (**new**) and `tests/unit/test_check_plurals.py` (**new**): asks strata-models' `text` role (`claude-haiku-5-5`, low priority, a JSON schema) for each catalogue picture's plural and writes `src/flashtap/pictures/plural_checks.json` with the disagreements. A model check is not a person's read: `plural_checked` stays false, so plural rounds still wait for a teacher. It sends 25 names per call, refuses an answer that misses, repeats or adds a name, writes each chunk as it comes and skips the ones already there. (The first run stopped at `japanese-dolls` with an empty reply at 60 tokens, and `badminton` at 200: the model's reasoning uses the budget, so it allows 4000. The batch id is `claude-haiku-5-5-api`.) The catalogue's `badminton` (🏸, a racquet and shuttlecock) names the game, so its plural "badmintons" needs an owner's or teacher's look. The catalogue's plural for japanese dolls, "Japanese dollses", is wrong and needs a teacher's look.
- Not done: the pinned Chromium (Playwright 1.65.1, build 1255) could not be installed here. The official download is blocked, and a copy from the allowed bucket was refused when run, so it was removed. These four baselines were written with the local Chromium 158, which the run reported as not the pinned build. CI's run is the check. All other baselines were reverted to their committed versions, since the local browser moved some of them.
- Review fixes (CodeRabbit on PR 113): `lucide:dices` removed from the catalogue (the icon draws two dice, so a count would disagree with its answer); the bridge entry uses Lucide's `bridge` icon instead of `landmark`, which draws a columned building; `tests/unit/test_calculation.py` reads the More or fewer pictures from the options, where they are; the entries name no person.

## 2026-12-05

**Pictures: 40 Lucide line icons join the catalogue, and six picture-only kinds draw from it (branch `claude/project-thread-joviw9`).** Asked for by the owner: widen the picture pool now that strata-react draws Lucide icons as well as Noto. The owner chose (decision card, 2026-12-05) to start with the picture-only kinds, so six kinds now draw from the catalogue; the sound and reading kinds and the plural rounds keep their checked words.

- `tools/add_lucide_pictures.py` (**new**): appends a curated list of 40 Lucide icons (`lucide:<icon>`, ISC) to the catalogue, each with a name a child says, a category and an explicit plural (`plural_checked` false). It refuses an icon the pinned Lucide set lacks and a name a Noto picture already gives, so a round never shows two "cat"s. Run twice, it writes the same file.
- `src/flashtap/pictures/catalogue.json`: 905 pictures (865 Noto, 40 Lucide); a `sources` block names the Noto (Apache-2.0, emojibase MIT) and Lucide (ISC) licences. The Lucide entries have `emoji: ""`.
- `src/flashtap/pictures/__init__.py`: the docstring and `Picture.emoji` say a Lucide icon has no glyph.
- `tests/unit/test_pictures.py`: the id prefixes; Lucide entries are at least 30, have no emoji, never repeat a Noto name and have unchecked plurals; the licences are named.
- `src/flashtap/lexicon.py`: `picture_pool()`, every Noto catalogue picture as a `Thing` (**correction 2026-12-06:** Lucide pictures are excluded, see that entry) (its id is the picture id, its word the catalogue name, its plural the catalogue plural). Kept apart from `words()`: a catalogue picture has no phonics segments, no voice clips and no checked plural.
- `src/flashtap/kinds/calculation.py`: `_picture_thing` draws from that pool in Bonds to 5 and 10, Doubles, Double what?, Odd or even, Add and Take away. Their prompts never say a plural and never speak the picture's name, so no voice clip is needed. More or fewer and More, fewer or the same keep `_thing` (the checked words), because "more cats" needs a plural a teacher has read. Pairs and Missing number do not draw pictures and are unchanged.
- `src/flashtap/rounds.py`: the six templates that now draw from the catalogue (Bonds to 5, Bonds to 10, Doubles, Odd or even, Add, Take away) and Double what? are version 2. A round at version 1 is no longer rebuilt, as the template rule says; a learner's answers are kept.
- `tests/unit/test_calculation.py`: the picture-name pattern also matches `lucide:` names; a new test checks that the six kinds show catalogue pictures, More or fewer shows only checked-word pictures, and a Lucide icon is reached.
- Checked: `scripts/check --fast` passes; `uv run pytest tests/unit -n auto` 5873 passed, 2 skipped (the two-million-round voice sweep, `RUN_FULL_SWEEP=1`, not run here); `uv run pytest tests/integration -n auto` 13 passed.
- Not done: the web app needed no change (`Board.tsx` already accepts `lucide:` names). Plurals stay unchecked, and sound kinds still use the 71 words.

Newest first, grouped by day. One entry per change, in the same commit or PR as the change.

## 2026-12-04

**Pictures by name: a catalogue of 865 pictures, drawn by strata-react's Picture (0.56.0, branch `claude/project-thread-tr5iy5`)**
Asked for: a large, varied set of pictures that exercises can pick from at random, with singular and plural names and categories, built on our own data and drawn from Noto and Lucide rather than emoji. strata-react 2.3.4 carries `Picture` and the icon folder.
- `src/flashtap/pictures/` (**new**): `catalogue.json` (865 pictures: id `noto:<name>`, emoji, singular and plural, category, tags, and `plural_checked`, false for all until a person reads it); `__init__.py` `pick(rng, category, avoid=...)`.
- `tools/build_pictures.py` (**new**): compiles the catalogue once from emojibase-data (MIT) and the Noto icon map; the game reads only the output. Skin tones, gender forms, groups not yet covered and emoji with no Noto icon are left out; a label or tag the repository's privacy patterns refuse is left out, except Noto labels (owner's choice, 2026-12-04) which are excluded from the scan by path in `pyproject.toml`.
- `tests/unit/test_pictures.py` (**new**): the catalogue's fields, unique ids, the picker's category and avoid, the refusal of an empty pool, and the version check.
- `src/flashtap/kinds/position.py`, `measures.py`, `timekeeping.py`, `place.py`, `fractions.py`: picture names in place of emoji (the catalogue ids); the sign marks stay text.
- `src/flashtap/kinds/calculation.py`: picture names in a group are separated by a space, so they do not run together; a pair of odd or even pictures is spaced the same way.
- `src/flashtap/packs/words.toml` (version 2): animals, food, vehicles and things send names; the coloured shape tiles and the keycap stay emoji (they are not nouns).
- `web/play/Board.tsx`: a picture name is drawn by strata-react's `Picture` (any other text as before); `web/package.json` strata-react 2.3.4; `web/scripts/copy-pictures.mjs` (**new**) copies the icon folder into `public/pictures` at build and dev (gitignored).
- Tests: `tests/unit/test_calculation.py`, `test_cli.py`, `test_content.py`, `test_rounds.py` updated for names; `tests/fixtures/player-journey.json` regenerated.
- `web/tests/integration/pictures.test.tsx` (**new**): a tile with a catalogue name draws its icon file, hidden from a screen reader; this keeps the web coverage gate at 100% (the picture-name branch had no test).
- `web/src/mocks/fixtures.ts`: the sample animal and food tiles send picture names (pig, cow, duck, lion, apple, monkey, dog), so the screens and the baselines show the real icons; the coloured shapes and numerals stay as they were.
- Every picture is a name now (owner, 2026-12-05: "all pics should be the new ones everywhere"): the server's per-mode offer icons (`rounds.py` `PICTURES`), the months (`kinds/dates.py` `MONTH_PICTURES`), the animal, food, shape and group pictures in the packs and kinds, and the mock rounds; each is the Noto icon of the same emoji. The signs (⚖️, ❌, the taken-away cross) stay text.
- `web/play/Board.tsx`: a round's `show`, a row, a group, a take-away, a piece and a place are drawn as icon files (`showNode`, `pictureNode`); a group of names is split on its spaces, not by grapheme. **Correction:** the 0.56.0 group and take-away views drew `noto:…` names as text; they draw icon files now.
- `web/src/screens/PlayScreen.tsx`: the offer choice draws its icon through `pictureNode`.
- Visual baselines: all 432 shots rewritten with Chromium 159.0.8154.6, the build CI's visual job runs (`.strata-visual.json` records it). Each changed shot was checked by eye: an icon where the emoji was, a size change in a tile, the bundled Noto Sans in the phonics IPA, or the faces column. A fresh run of `npm run test:visual` matches all 432 (428 identical, 4 within tolerance).
- CI fix (same PR): `uv.lock` was regenerated for 0.56.0 (the `--locked` sync failed on 138270a), and `ruff format` now passes for `kinds/fractions.py`, `kinds/timekeeping.py` and `tools/build_pictures.py` (layout only, no behaviour change). The failing jobs were these two, not the tests.
- Theme and fonts (owner, 2026-12-05: "fonts should be fixed from strata react not relying on defaults / fallback" and "use strata-react theming by default with only deviations where exceptional reasons"): `web/src/styles/theme.css` now names only the picture sizes and the classroom palette lives in `theme.generated.css`; the status overrides, the Andika title face and the font `@theme` block are gone, so strata-react's own faces and status colours apply. `web/package.json` drops `@fontsource/andika` and `twemoji-colr-font` and adds `@fontsource-variable/noto-sans`, imported in `web/src/main.tsx` and `web/.storybook/preview.tsx`. The one deviation is `--font-sans`, which names Noto Sans as the second face after Instrument Sans: phonics writes sounds in IPA (ɪ ɡ ɒ ə), which Instrument Sans lacks; Noto Sans's latin-ext subset covers all four.
- Emoji text left in the screens: the faces column of the learner's engagement table (`web/src/screens/LearnerScreen.tsx`) draws the three Noto faces as icons; `web/play/Board.tsx`'s `showNode` draws only picture names as icons, so an operator such as `+` stays text (it was drawn as a picture and failed to render); the balance sign in `src/flashtap/kinds/measures.py` is `noto:balance-scale`, a picture like the others; the mock rounds in `web/src/mocks/fixtures.ts` send names for every picture they show.
- Tests: `web/tests/integration/fractions.test.tsx` checks each plate's pigs as icon files, not emoji text.
- `web/package.json`: `build:visual` copies the icon folder first, as `build` does. The visual job ran a bare build, so CI had no icon files and 134 of 432 shots differed; the local copy hid it. A fresh copy now matches all 432.
- `web/player/main.tsx`: the player's page imported Andika and Twemoji, which the theme change removed, so its build failed in CI; it now imports the same Noto Sans as the app.

**Position and direction rounds: next to, left and right, hops (0.55.0, `utility@27`, branch `claude/project-thread-cq1vce`)**
Asked for: "do all" of the follow-ups left open after the bundle work; this is the position and direction one. The research has skills for position words (L0.3), left and right (L0.4) and moves along a path (L1.1) that Flashtap did not play; the days-of-the-week follow-up needed nothing, since Days in order already sits in the same band. Rows of pictures need no new drawing, so the first rounds use the row as the big picture (in, on and under need scenes and wait for a strata-react drawing). The three new skills come from the research, so Flashtap stays a subset of it (87 of 87).
- `src/flashtap/kinds/position.py`: **new** `next_to` (between, then next to, then just left or right of one), `left_right` (the ends of a row, then a named picture's side), `hop` (a frog hops one to three places, then either way) and their held-out forms `true_sentence`, `name_place`, `hop_back`; a wrong tile is the other side's picture, a neighbour or a random one, and a named picture or the other neighbour is never offered when it would also be right.
- `src/flashtap/packs/measures.toml` (version 3): **new** skills `maths.geometry.position_words`, `left_right` and `directed_moves` in the shapes, position and turns strand; edges come from the bundle (position words, then left and right, then moves, then turns).
- `src/flashtap/curriculum/ids.toml`, `bundle.json`: the three research ids; `[frameworks]` gains the Australian v9 mathematics title (a position-words objective maps to it); the bundle is re-synced (87 skills, 126 edges, 72 objectives).
- `src/flashtap/mechanics.py`, `rounds.py`: six modes, six templates, icons; `engine/pathway.py` places the three practice kinds by their skills' bands; `engine/policy.py`: **new** `utility@27` weighs them (`POSITION_KINDS`); `utility@26` and before replay unchanged.
- `web/play/Board.tsx`: **new** `PictureRow` draws the row on one line, never wrapped; `web/src/screens/PlayScreen.tsx`, `mocks/`, `openapi.json`, `api.generated.ts`: labels, sample rounds, handlers and types.
- Tests: `tests/unit/test_position.py` (**new**: every seed's answer sits where the prompt says, exactly one true sentence), `test_rounds.py`, `test_engine.py`, `test_server.py`, `test_cli.py`, `test_content.py` (counts and the new kinds), `web/tests/integration/position.test.tsx` (**new**); `tests/fixtures/player-journey.json` regenerated.
- Review fixes: the three skills are registered at `utility@27` in `SKILLS_SINCE`, so a `utility@26` replay is remade without them and the edge they add into Turns; `_TO_21` no longer carries the position kinds (the structured ones stay as they were); a wrong sentence in Which is true is never one with the subject anywhere between the two pictures; the row is no longer hidden from screen readers; README's transfer count; the Which is true sample round.
- Not done: no stories or visual baselines for the row yet; moves up and down, a grid, and left and right from another person's side (`left_right_other`) are later skills.

**Curriculum objectives come from the bundle, not the packs (0.54.0, branch `claude/project-thread-cq1vce`)**
Asked for: "clean up objectives". The packs held 49 curriculum statements of their own beside the 71 the bundle maps to the same skills; now there is one copy, the research's.
- `src/flashtap/content/bundle.py`: **new** `imported_objectives` reads the bundle's objectives (wording, framework, stage label, skills turned into the packs' ids) and each framework's title; `BundleObjective` carries `stage`, `area`, `text`; the objective aliases and the objective half of `drift` are gone, `Ids` holds `frameworks` in place of the old objective codes.
- `src/flashtap/content/model.py`, `registry.py`: `Objective` is the imported record (`framework`, `stage`, `area`, `text`, `skills`; no `goal`, `out_of_scope` or `note`); `Pack` no longer takes `curriculum` or `objectives` (an unknown key, refused); `Registry.curricula` and `objective_curriculum` become `Registry.frameworks`; `build` takes an `objectives` hook beside `edges`; `check` names a framework with no title.
- **Removed** `packs/curriculum-uk-eyfs.toml`, `curriculum-uk-ks1.toml`, `curriculum-uk-lks2.toml` (they held only sources, a curriculum and objectives); `core.toml` version 4 drops `src.eyfs_2026`, which only they cited.
- `src/flashtap/curriculum/ids.toml`: `[objectives]` (17 old codes) replaced by `[frameworks]` (seven titles); `bundle.json` loses the objective aliases.
- `src/flashtap/content/summary.py`, `cli.py`, `web/openapi.json`, `web/src/api.generated.ts`, `web/src/screens/ContentScreen.tsx`, `web/src/mocks/content.ts`: `ObjectiveRow` loses `goal`, `out_of_scope`, `note`; the Curriculum tab shows area, framework, stage and skills; `content check` prints "71 objectives from the bundle". Stage labels are the frameworks' own (`EYFS`, `KS1`, `Early level`), so a skill's stages read in that case.
- **What is lost, on purpose:** the packs' reasons for setting a statement aside (handwriting, retelling a story) and the idea that every statement is mapped or set aside; the research maps what it maps, and a statement that touches no skill Flashtap has is not shown. The 17 older objective codes (`uk_eyfs.elg.number.1`...) are gone; the research's codes replace them.
- Review fixes: `sync` refuses an objective whose framework has no title in `ids.toml` (not only `check`); the Skills tab shows stage labels as given (no upper-casing); the Curriculum goals metric says what it counts (goals in the bundle that name a skill) instead of claiming coverage; the web mock drops the removed `curriculum.uk_eyfs` pack; `docs/implementation-plan.md` notes the move.
- Docs: `docs/content.md`, `docs/overview.md`, `README.md`, `tests/unit/README.md`, comments in `kinds/` and `measures.toml`; tests in `test_bundle.py`, `test_content.py`, `test_cli.py`, `test_server.py`, web tests and visual baselines.

**Ten frame, rekenrek and number bond rounds (0.53.0, `utility@26`, branch `claude/project-thread-9bqduy`)**
Asked for: add the new exercises to Flashtap with the strata-react pictures that meet the exported curriculum's requirements (first slice, chosen by the owner: number bonds, ten frames and rekenrek). Each new round shows its picture as the big picture, with numerals to pick from, as the other number kinds. A ten frame shows counters up to 20 (a second frame from 11), a rekenrek up to 20 beads, a number bond a whole and one part with the other left as an empty box. The owner also asked for each number in a missing-number run to sit in its own box (strata-react `ReadAlong`, released with this change).
- `src/flashtap/kinds/structured.py`: **new** `ten_frame_count`, `rekenrek_count`, `number_bond`; numerals as the tiles' words and pictures, one right answer, near numbers as the wrong ones.
- `src/flashtap/mechanics.py`: modes `ten_frame`, `rekenrek`, `number_bond`; drawings `TenFrameDrawing`, `RekenrekDrawing`, `BondDrawing` (a `None` part is the gap).
- `src/flashtap/rounds.py`: three templates (practice, not held out) on existing skills: ten frame on `maths.counting.objects`, rekenrek on `maths.composition.bonds_to_10` (ten as five and five), number bond on `maths.composition.bonds_to_10`; icons.
- `src/flashtap/engine/policy.py`: **new** `utility@26` weighs the three kinds (`STRUCTURED_KINDS`); `utility@22` to `@25` weigh every kind but these, so they replay unchanged. The structured kinds wait on the numerals to five (`STRUCTURED_WAITS`, from `STRUCTURED_FROM = 26`), so the first rounds stay the first steps.
- `src/flashtap/engine/pathway.py`: the three kinds added to `ORDER`, so they sit in the band of their skill in the bundle.
- `web/play/Board.tsx`: draws the three drawings with strata-react's `TenFrame`, `Rekenrek` and `NumberBond`; screen-reader names say what the picture is, never the answer.
- `web/openapi.json`, `web/src/api.generated.ts`: the three drawing shapes.
- `web/package.json`, `web/package-lock.json`: strata-react `^2.3.2` (the release with `TenFrame`, `Rekenrek`, `NumberBond` and the boxed `ReadAlong`).
- `web/src/screens/PlayScreen.tsx`: the three mode labels; `web/src/mocks/fixtures.ts`, `web/src/mocks/handlers.ts`: the rounds and their handlers.
- `web/tests/integration/structured.test.tsx` (**new**): each picture named by what it is, and the right numeral taken.
- `web/tests/visual/baselines/screens-play--{missing,missing-day,count-on,count-in-steps}--{light,dark}.png`: moved by the boxed `ReadAlong` gap (the owner's request, 2026-12-04), regenerated with the local Chromium 158.0.8127.88 (the pinned build is not installed here; CI checks them with the pinned one).
- `README.md`, `AGENTS.md`: the count of practice kinds, 65 to 68, and the new kinds in the README's list.
- `tests/unit/test_structured.py` (**new**): each picture shows its answer; a bond has one gap; tiles are numerals with one right answer; the drawing models refuse out-of-range input; the kinds are utility@26.
- `tests/unit/test_engine.py`, `test_server.py`, `test_content.py`, `test_cli.py`: the expectations for the new kinds, the `utility@25` replay and the skill-to-kind lists.
- `tests/fixtures/player-journey.json`: regenerated with `UPDATE_FIXTURES=1` (a journey changed).
- `pyproject.toml`: 0.52.0 to 0.53.0.

**Flashtap keeps what it plays of a neutral research export (0.52.0, branch `claude/project-thread-cq1vce`)**
Asked for: the research should not know what Flashtap supports; it exports everything and Flashtap filters on import, and every Flashtap skill must exist in the research so no exercise is lost (all 84 do). Done with learning-research #51 (schema 2.0.0: whole graph, no ids of any app).
- `src/flashtap/content/bundle.py`: `filtered` and `sync` keep the skills in `ids.toml`, join prerequisite chains across dropped skills (weakest link's confidence), keep the misconceptions, objectives and scales that touch them and add the `flashtap` alias; schema major 2; an `ids.toml` skill the export lacks fails; `drift` fails a pack skill with no `ids.toml` entry. `SCHEMA_MAJOR = 2`.
- **New** `src/flashtap/curriculum/ids.toml` (the 84 skill ids and the 17 objective codes that used to sit in the research as aliases), **new** `src/flashtap/curriculum/templates.json` (the research's item-template record, unread by code), `bundle.json` re-synced (84 skills, 123 edges, 71 objectives).
- `bundle.json` re-synced from research `d585858` (#50 and #51, schema 2.0.0).
- The nine skills no round plays are in the bundle now, so 11 pack edges on them that the bundle states were removed (`language` v2, `literacy-early` v4, `maths-number` v8); `curriculum-uk-eyfs` v3 maps two objectives (`uk_eyfs.elg.comprehension.1`, `uk_eyfs.elg.writing.1`) to the skills the bundle gives them instead of setting them aside.
- `src/flashtap/cli.py`, `docs/content.md`, `tests/unit/test_bundle.py` (a research-shaped export, chain joining, idempotent sync), `test_content.py`, `test_server.py`, `test_cli.py`, `tests/fixtures/player-journey.json`; `pyproject.toml`/`uv.lock` 0.52.0.

**The pathway's bands come from the curriculum bundle (0.51.0, `utility@25`, branch `claude/project-thread-cq1vce`)**
Asked for: use the bundle instead of a band table of Flashtap's own (step 3 of 3). The owner chose to follow the bundle where it differs, then asked why shapes sat in the fifth band; the research had banded some skills by the later programme alone, and learning-research #49 (earliest band wins, early forms split off) fixed that before this re-export. Fourteen kinds change band; no kind opens earlier than its skills allow.
- `src/flashtap/engine/pathway.py`: `BANDS` derived from the bundle (a kind is in the band of its primary skill; `TITLES` names the eight), `LEGACY_BANDS` is the old hand table for `utility@23` and `@24`, `bands_for`, `band_of`, `skills_of`, `reached(shown, version)`.
- `src/flashtap/engine/policy.py`: **new** `utility@25` (all kinds, the bundle's bands); older versions replay by their own bands; a scheduler wait (first words, letters, clock) is dropped when its skill is in a later band than the kind, so no kind waits on a later one.
- Moved earlier: Same coin (find_coin), heavier, fuller, longer, halves and 3-D shapes (L1.1 to L0.4), Months (to L0.3, the research's new months-in-order skill); Missing month (to L1.1 from L1.2). Moved later: clock digits, clock minutes, Roman clock and 24-hour (to the last band); The day in order and Missing day (to L1.1; their primary skills are L1.1, the days-of-the-week skill itself has no kind of its own yet).
- `src/flashtap/curriculum/bundle.json` re-synced (research `c8da77f`, #50: months in order and half of a shape split off at their early bands); `docs/content.md`; `web/openapi.json`, `web/src/api.generated.ts` (default policy); `tests/fixtures/player-journey.json` regenerated; tests updated. Simulator, seed 1, 60 learners x 6 sessions: 19.48 skills known before and after.

## 2026-12-03

**The skill graph's edges now come from the curriculum bundle (0.50.0, branch `claude/project-thread-cq1vce`)**
Asked for: use the bundle instead of keeping a skill, edge and link map of Flashtap's own (step 2 of 3; the engine's bands are next). The registry now takes every edge the bundle states between two skills the packs have, so an edge is written in one place; the packs keep only the skills the engine reads and the edges the bundle has no word for.

- `src/flashtap/content/bundle.py`: `imported_edges` (the bundle's `prerequisite-strong`, `facilitates` and `confounded-by` edges as Flashtap's, source `src.curriculum_bundle`, the bundle's confidence), `build` (the packs with those edges); `drift` now fails a pack edge on a pair the bundle states (a duplicate, or a conflict unless the pair is in `DELIBERATE`, which keeps the pack's edge; a `DELIBERATE` pair with no pack edge is stale) and the edge notes are only the packs' own edges.
- `src/flashtap/content/registry.py`: `Registry.imported`, `pack_edges`, and `edges` as both; `build` takes the importer and `load` passes the bundle's for the packaged packs.
- `src/flashtap/cli.py`: `content check` builds with the bundle's edges; a bad bundle is read before the packs.
- `src/flashtap/packs/`: the 102 edges the bundle also states are deleted from `fractions.toml`, `literacy-early.toml`, `maths-number.toml`, `measures.toml`, `starter.toml` and `time.toml` (each version raised), and `core.toml` (version 3) gains the source `src.curriculum_bundle`. The notes and confidences that were on them live in the research graph now.
- Four edges the bundle states and the packs did not now exist: Bonds to 10 is a strong prerequisite of Add and of Take away; equal sharing is a strong prerequisite of half of a shape; and the time facts facilitate durations. On the simulator (`engine simulate --learners 60 --sessions 6 --seed 1`) skills known under the engine's policy went from 19.20 to 19.48 after the sessions (random policy 20.98 to 20.08).
- `tests/unit/test_bundle.py`, `tests/unit/test_content.py`: the edge tests use the bundle's build; new tests for importing, duplicates, conflicts and `DELIBERATE`.
- `docs/content.md`, `pyproject.toml` and `uv.lock` (0.50.0).

**The curriculum bundle comes in, and the packs are checked against it (0.49.0, branch `claude/project-thread-cq1vce`)**
Asked for: Flashtap should import and use the bundle `learning-research` exports instead of keeping a skill and edge map of its own. This is the first step: a committed copy, a command to refresh it, and a check that fails when the packs and the bundle disagree, so neither can move alone. Taking the skills and edges from the bundle, and the engine's bands, are the next ones.

- `src/flashtap/curriculum/bundle.json` **new**: the exported bundle (schema 1.2.0, 91 skills, 111 edges, 74 objectives, 8 bands).
- `src/flashtap/content/bundle.py` **new**: reads and checks a bundle (`parse`, `load`, refusing another schema major version or another implementation), `sync` copies one over the committed copy byte for byte, and `drift` compares it with the packs (missing skills, relations that differ, objectives not listed; one-sided edges as notes; `DELIBERATE` for a difference kept on purpose).
- `src/flashtap/cli.py`: `flashtap content sync <file>` **new**; `content check` runs the drift check on the packaged packs and prints the notes after its `ok:` line.
- Review fixes: `drift` also compares each objective's skills with the bundle's (found five differences; `curriculum-uk-eyfs.toml` version 2 and `curriculum-uk-ks1.toml` version 9 drop `comparison.order`, `bonds_to_5` and `decades` from three objectives, add `numerals.zero` to counting to 100, and mark `measurement.measure` out of scope, as the research maps them); `content check` reports an unreadable bundle as an error and exit 1, not a traceback; `starter.toml` header says the picture to receptive vocabulary edge only facilitates; `docs/content.md` says `--packs` checks validity only. Tests: `test_bundle.py` (objective skill sets), `test_cli.py` (unreadable bundle; 44 mapped, 5 out of scope).
- Four differences the owner settled in favour of the research graph, so the packs change: `fractions.toml` (version 2) half of an amount is only helped by half of a shape; `starter.toml` (version 3) Matching by word is only helped by matching a picture, so a new learner can be offered it from the first session once the pathway opens its band; `time.toml` (version 5) the minute and five minutes are `related_to`; `maths-number.toml` (version 6) numeral to quantity no longer waits on recognising numerals (it still waits on the last number counted). Rounds and decisions made from the earlier versions are not rebuilt.
- `tests/unit/test_engine.py`: three tests that pinned the old gates now say what holds Matching back at the start (its place on the pathway) and that half of an amount needs only giving a number; the replay test uses the colour words' edge, which is still strong. `tests/fixtures/player-journey.json` regenerated with `UPDATE_FIXTURES=1` (journeys move with the graph).
- `tests/unit/test_bundle.py` **new**: the committed bundle is readable; packs and bundle agree; `sync` refuses an unreadable, wrong-schema or wrong-implementation bundle and copies the bytes; a changed relation and an unlisted objective are each found; a stale `DELIBERATE` entry is an error.
- Review fixes (CodeRabbit on #104), in `content/bundle.py` and `tests/unit/test_bundle.py`: a relation the bundle states that Flashtap has no word for is a problem, not a dropped edge; the relations on a pair are compared as sets, so the order of the bundle's records cannot hide a conflict; `sync` reads the bytes once and checks and writes that same buffer, through a temporary file beside the destination, so a failed write keeps the committed bundle; invalid UTF-8 is a `BundleError`; and an objective code the bundle gives as an alias that no pack lists is a problem (a pack deleting an objective). The initial-letter skill's title said the opposite of its description: fixed at the source in learning-research#48, synced here (bundle hash a6ac573f7fa138c2).
- `docs/content.md`: "The curriculum bundle". `pyproject.toml`, `uv.lock`: 0.49.0.
- Simulated learners (`flashtap engine simulate --learners 60 --sessions 6 --seed 1`), packs of main against these: skills known after six sessions under the engine's policy 17.88 against 19.20; the held-out log loss 0.5430 against 0.5314. One seed of simulated learners, so a direction and not a measurement.

**The board waits for the prompt, and the last move waits for what is being said (0.48.0, branch `claude/project-thread-dxv5t5`)**
Asked for: the game board should not be clickable until the instructions have been read; once a finishing move is made (a piece tapped as the answer, or Check) nothing on the board should speak on mouse-over any more, and any speech in progress should finish before the finishing move's own speech, not be cut off.

- `web/play/Board.tsx`: every round's board (the tiles, the arrangement's pile and places with its Check, the set clock with its Check) is `inert` (`data-waiting`) and does not beckon until the prompt has been said, so a tap or a mouse passing over it cannot cut the prompt off or answer a question not yet heard. The unlock comes however the saying ends: at once where nothing can be said, and after `PROMPT_AT_MOST` (20 s) where a voice starts but never ends. Once the round is over, a mouse over the tiles says nothing (`useReading` `over`). A move that ends the round (the right tap, the last wrong tap, a Check that finishes) is said with `sayAfter`; a move that does not still cuts in as before.
- Review fixes (Greptile on #103): the 20 s escape now runs from the round's start, not from the voice being ready, so a clips request that hangs cannot leave the board locked; a result still queued is dropped when the play screen goes (`dropQueued`).
- `web/play/voice.ts`: `Voice.sayAfter(text)` says a line once the speech before it has ended, returning a cancel; a newer `say` or `sayAfter` drops a line still waiting, so a cheer is never said over the next round's prompt. strata-react's `speak` has no queue, only `isSpeaking`, so this polls it (40 ms); it could move into strata-react as a `speak` option.
- `web/tests/integration/PlayScreen.test.tsx`: the board is inert until the prompt ends; the last move's speech is queued behind a prompt still being said (new); the existing spoken tests end what is being said before their finishing move.

## 2026-12-01

**Disable spoken-phoneme phonics rounds while better recordings are prepared (0.47.1)**
Asked for: anything relying on spoken syllables (e.g. sound talk, phonics) doesn't work yet, while starts-with-letter kinds are fine; disable them while better recordings are prepared and deploy immediately.

- `src/flashtap/rounds.py`, `src/flashtap/kinds/starter.py`: `DISABLED` (`Mode.SOUNDS`, `Mode.SOUND_TALK`, `Mode.ROBOT_TALK`, `Mode.SAME_SOUND`, `Mode.COUNT_SOUNDS`, `Mode.SOUNDS_PICTURE`) and `ENABLED_PRACTICE`; `Mode.MIXED` picks from `ENABLED_PRACTICE` while templates remain in `TEMPLATES` and `MODE_NAMES` so historical attempts still rebuild and display. `Mode.SAME_LETTER` (version 3) says the letter name only while isolated-phoneme recordings are prepared.
- `src/flashtap/engine/policy.py`, `src/flashtap/engine/simulate.py`: `utility@24`, `SetAside.DISABLED`, `DISABLED_FROM = 24`. Disabled kinds are always set aside (never opened even by the never-stuck fallback) in both adaptive sessions and player journeys; `utility@23` and earlier replay unchanged; the simulation's Mixed baseline also draws from `rounds.ENABLED_PRACTICE`. Starts-with-letter kinds (`LETTERS`, `LISTEN`, `SORT_SOUNDS`) stay enabled.
- `src/flashtap/server/app.py`: `GET /api/modes` omits `rounds.DISABLED`.
- `web/src/api.ts`, `web/src/screens/PlayScreen.tsx`, `web/src/screens/SettingsScreen.tsx`: `DISABLED_MODES`, `PLAYABLE_MODES`, and `activeMode` hide disabled kinds from the mode pickers and normalize a previously saved disabled default to `mixed`, while direct URLs (`?mode=...`) still work for testing recordings.
- `web/openapi.json`, `web/src/api.generated.ts`, `tests/fixtures/player-journey.json` regenerated; `pyproject.toml`, `uv.lock` at 0.47.1.
- Tests: `tests/unit/test_rounds.py`, `tests/unit/test_engine.py`, `tests/unit/test_server.py`, `tests/unit/test_mistakes.py`, `web/tests/integration/PlayScreen.test.tsx`.

**The Learners page is an overview, and a learner's page opens on their appraisal (0.47.0, branch `claude/project-thread-52kraw`)**
Asked for (the third part, then the owner's follow-up: "we already have a learners page, so extend / update that (currently is a bit confusing as mostly a log?)"): a per learner page with recent activity and an appraisal of their skills, built into the existing Learners and Learner screens.

- `src/flashtap/engine/appraisal.py`: `standing_of` (the summary the learner's page opens with, now one function); `Placed` carries `standing` and `looks` (the "to look at" and "to watch" lines in their appraisal), so the Learners list and the learner's page never count differently. `web/openapi.json`, `web/src/api.generated.ts` regenerated.
- `web/src/screens/LearnersScreen.tsx`: each row now says where the learner is on the pathway, skills shown, how steady they are lately, rounds this week and lines to look at, then last played and Play as. The rounds-recorded count (a log figure) is gone. The summaries load after the names and wait as en dashes, so the list is never held up.
- `web/src/screens/AppraisalViews.tsx` (**new**), `LearnerScreen.tsx`: two new tabs, **Appraisal** (now the opening tab: where they stand, then strengths, working on, to look at, to watch, open next, each with a link to an example round on the Pathway page) and **Recent** (days played and the latest rounds with the step each was played at). The old tabs follow, their address now `?show=seen`.
- `web/src/api.ts`, `mocks/pathway.ts`, `mocks/handlers.ts`, `stories/learner.stories.tsx`, `web/strata-visual.config.ts`; tests in `tests/unit/test_teacher.py` and the two screens' integration tests. Baselines of the Learners and Learner screens changed on purpose.
- Docs: `AGENTS.md`, `docs/implementation-plan.md`.

**Parts of the day asks only about what happens at one time for everyone (0.45.2, branch `claude/project-thread-buqv4i`)**
Asked for: '"when do you have a bath" Q is bad. you can have a bath anytime, where did this come from?' It came from Parts of the day (0.34.0), which took every event of a day as belonging to one part of it.

- `src/flashtap/kinds/timekeeping.py`: the bath is gone from a day's events. "When do you ...?" (`_PART_EVENTS`) asks only about waking, breakfast, going to school, going home from school, sleeping, an owl hooting and the stars; dinner (lunch in many homes and schools), a bedtime story and the evening as an answer are left out, as each varies by home. What might you be doing asks about the morning or the night, with at most 5 tiles.
- `src/flashtap/rounds.py`: Parts of the day, The day in order, What might you be doing and First in the day at version 2.
- `web/src/mocks/fixtures.ts`: the Parts of the day, The day in order and What might you be doing rounds remade at version 2; baselines `screens-play--parts-of-the-day` and `screens-play--the-day-in-order` (light and dark) show them ("When do you see the stars?", a bedtime story in place of the bath), each looked at.
- `tests/unit/test_timekeeping.py`: no question about a bath, dinner, a bedtime story or the evening. `pyproject.toml`, `uv.lock`: 0.45.2.

**Learners laid over the pathway (0.46.0, branch `claude/project-thread-52kraw`)**
Asked for: "a multi select for learners to see where they are on pathways" (the second of three parts; the first is #96).

- `web/src/screens/PathwayScreen.tsx`: a checkbox per learner (`?learners=` holds the chosen ids, so a view can be linked); each chosen learner gets a column in every band with how the kind's skill stands for them, in the Learner screen's own words (`stateWords`), and the step they play it at once they have played it; a band's heading says who has reached it (the engine's `pathway.reached`). Nobody chosen asks the server for nothing. The learner list has its own loading, failed (Try again) and empty states, and a failed overlay read has Try again (Codex on #99). `web/src/api.ts` (`overlay`, `Overlay`, `Placed`).
- `web/src/mocks/pathway.ts` (`placed`, `overlayOf`), `handlers.ts` (the overlay route, `overlayLoading`, `overlayError`), `web/stories/pathway.stories.tsx`, `web/strata-visual.config.ts`; baselines for the new stories and route state (new, looked at). `web/tests/integration/PathwayScreen.test.tsx`: seven more tests.

**The teacher's Pathway page: every kind of round in the engine's order, with a real example of each (0.45.0, branch `claude/project-thread-52kraw`)**
Asked for: "a teacher / admin backend page ... show the overall curriculum - how it all fits together with viewable example questions at every stage, then a multi select for learners to see where they are on pathways. Then a per learner page showing their recent activity and appraisal of their skills / deficiences". Three parts, one pull request each; this is the first (the pathway), with the data endpoints for the other two.

- `src/flashtap/engine/outline.py` (**new**): `GET /api/v1/pathway`, the bands of `engine/pathway.py` in order, each kind with the skill it assesses, what the engine waits on before offering it (`policy.needs`, so the page cannot disagree with the engine), its steps of difficulty in words and the held-out kind that checks the skill carries over.
- `src/flashtap/engine/appraisal.py` (**new**): `GET /api/v1/pathway/learners?ids=` (each learner's band reached, step per kind and each skill's state, for the picker in the next PR) and `GET /api/v1/learners/{id}/appraisal` (standing, recent rounds, days played, strengths, what they are working on, gaps, things to watch and what is open to them next, all worded from the numbers the Learner screen and the engine already hold; for the third PR). No new estimate: a wrong answer held back while a skill it needs is unseen is said as such, not as "not mastered".
- `src/flashtap/server/app.py`: `add_teacher_routes`; the module docstring lists the three routes. `web/openapi.json`, `web/src/api.generated.ts` regenerated.
- `web/src/screens/PathwayScreen.tsx` (**new**), route `/pathway` and a Pathway item in the nav (`routes.tsx`, `Layout.tsx`): a table per band; a row opens in place (`?open=`) to a real round of that kind at the chosen step, drawn by the shared play UI, with "Another one" for a fresh seed. Nothing played there is recorded. The step looked at is in the URL (`?step.counting=2`, one per kind), as Codex asked on #96. `web/src/api.ts` (`pathway`, `example`).
- `web/src/mocks/pathway.ts` (**new**), `handlers.ts` (pathway, `pathwayLoading`, `pathwayError`, `pathwayEmpty`; the round handler records the step and seed asked for), `web/stories/pathway.stories.tsx` (**new**), `web/strata-visual.config.ts`; baselines for the pathway stories and routes (new, looked at).
- Tests: `tests/unit/test_teacher.py` (**new**: the outline is the pathway, the three routes over a real database with invented learners), `web/tests/integration/PathwayScreen.test.tsx` (**new**).
- Docs: `AGENTS.md`, `docs/implementation-plan.md`.
**The next clip is fetched while one plays (0.45.1, branch `claude/project-thread-buqv4i`)**
strata-react 2.1.18 (#448) makes each part's audio element while the part before plays, so a sentence made as two clips (0.45.0) joins without a fetch in the middle.

- `web/package.json`, `web/package-lock.json`: strata-react ^2.1.18. `pyproject.toml`, `uv.lock`: 0.45.1.

**A sentence that ends in a noun is made as two clips (0.45.0, branch `claude/project-thread-buqv4i`)**
Asked for: "perhaps some can be templated? Sure "that's N ducks" is an example of one where fine to swap in the number", then "i'm hoping by only allowing nouns to be substituted then it avoids the choppiness, especially if we tweak the generation to optimise gap length". Same PR as the as-needed build (#95).

- `src/flashtap/voice.py`: `split(line)` cuts a sentence that ends in a noun phrase (a picture's word with its article or number, a number or an amount, a time, a kind's name) into its head and that phrase: "No, that’s" + "twenty to nine.", "Counting or" + "Listen?". One cut, never inside the phrase; a head with a number in it, a lone phrase and a list's last item stay whole. `clip_edges`, `made`: what the build makes, and `PART_EDGE` (0.02 s, the speak role's `edge`; its default is 0.05 s) of silence at both ends of a part, so the join is a word gap. `parts(line, have)`: the clips a line is said with, its own first, else the last space where both sides have one, so a line voiced whole before keeps its clip. `Clip.edge` is kept, and a clip made with other ends is made again. `build` takes the lines as said and makes their clips.
- On the real sweep this makes the 33,391 lines into 12,654 clips (16,879 round sentences and 16,512 choices of two, which are now a head and a tail per kind).
- `web/play/voice.ts`: `joined(line, clips)`, the twin of `parts`; `partsOf` plays a head and a tail as two parts. `web/tests/fixtures/voice-segments.json`: `joins`, walked by both.
- `src/flashtap/player/journey.py`: `clips` sends a joined line's two clips under their own text. `src/flashtap/jobs.py`: the build's progress and messages count clips. `src/flashtap/cli.py`: `voice lines` says `joined`, `voice status` counts sentences voiced either way.
- strata-react #448 fetches the next clip while one plays, so the join is not held up by a fetch; Flashtap picks it up with its release.
- Tests: `tests/unit/test_voice.py` (`split`, `clip_edges`, the joins fixture, a build of two clips and a remade part), `test_journey.py` (a line sent as two clips), `test_jobs.py`; `web/tests/unit/voice.test.ts`.

**The voice is made for the kinds learners can reach (0.45.0, branch `claude/project-thread-buqv4i`)**
Asked for: "i thought it was made on an as needed basis - ie within a suitable distance of current learners only". The server's voice build made every one of about 33,000 lines, which took hours after each release that added kinds and held back the nightly deploy while it ran.

- `src/flashtap/engine/policy.py`: `within_reach(k)`, the practice kinds in the pathway's bands up to one past the learner's furthest open band (`AHEAD`), with the transfer kind of each one's skill.
- `src/flashtap/jobs.py`: `reachable()`, every learner's reach from their log (a new learner's with none); the voice build makes `voice.lines_for` those kinds, or every line with the option `all`. `src/flashtap/server/app.py`: a session start queues one more build (deduped; it makes nothing when every reachable line has its clip). A player sync that pulls answers queues one too, since play on the player moves a learner along with no session started here (Codex review on #95).
- `src/flashtap/voice.py`: the kept sweep (`Swept`) also holds each kind's sentences (`kinds`), `sweep_kinds`, `swept()` (was `swept_lines`), `kept()`, `lines_for(modes)` (their sentences, a choice of two among them, the app's own sentences and every sound), `choices_of_two`; `wanted(nicknames, modes)`. `flashtap voice build` by hand still makes every line.
- On the real sweep a learner at the start needs about 2,400 lines (26 kinds), one with the first two bands shown about 10,600, against 33,400 for every kind; a choice of two between any two kinds is half of all the lines, so it is limited to the kinds in reach too.
- Tests: `tests/unit/test_engine.py` (the voice one band ahead), `test_voice.py` (`lines_for`, `kept_or_made` on a `Swept`), `test_jobs.py` (a new learner's reach), `test_player_sync.py` (pulled answers queue a build), `tests/conftest.py` (`voice.swept`).
- `pyproject.toml`, `uv.lock`: 0.45.0. AGENTS.md: the voice paragraph.

## 2026-11-30

**Tests check the voice sweep on a small sample; the full sweep runs on one CI leg (branch `claude/project-thread-buqv4i`)**
Asked for: "Surely it can test the mechanism not all 2m cases which surely will only grow?" After #93 the Windows unit job still spent about three minutes on one full sweep.

- `src/flashtap/voice.py`: `swept_lines(seeds, step_seeds)`, so a sweep can be small; a Set the clock kind sweeps at most as many seeds as its steps (1,500 of the real sweep's 6,000, as before), so a small sweep is small for every kind.
- `tests/conftest.py`: `SMALL_SWEEP` (30 seeds a kind, choice count and step: about a second) behind `swept` / `voice_lines`, and `full_sweep` for the reach tests, each made once a run and shared by the xdist workers (`_shared`).
- `tests/unit/test_voice.py`: `FULL_SWEEP`, a skip with its reason and switch (`RUN_FULL_SWEEP=1`) on the two tests of the full sweep's reach (seeds beyond it and every step say nothing new); the lines test checks the app's sentences and every line of a few rounds rather than lines only a full sweep reaches.
- `.github/workflows/unit.yml`: the reach tests run once, on the Linux 3.13 leg, with `RUN_FULL_SWEEP=1`. `tests/README.md`: how the sweep is tested.
- Locally: the unit suite with coverage 2 min 9 s (was 3 min 6 s; 2 skipped by design, coverage 99.31%), the integration suite 28 s (was 74 s), the two reach tests 66 s with `RUN_FULL_SWEEP=1`.

**Faster unit tests: one voice sweep a run, in parallel on CI (branch `claude/project-thread-buqv4i`)**
Asked for: "tests still slow tho - ie 10 mins for windows unit tests". The unit job ran serially, and four tests each swept every template for the voice's lines in their own process (about four minutes of one core a sweep).

- `tests/conftest.py`: the `swept` and `voice_lines` fixtures moved here from `tests/integration/conftest.py`, so both suites sweep once a run, shared by every xdist worker. `tests/unit/test_voice.py`, `test_cli.py`, `test_jobs.py`, `test_talk.py`: the tests that read the lines take `voice_lines` (test_talk reads them before it moves the voice's home).
- `src/flashtap/voice.py`: `kept_or_made`, the kept file's read-or-make, so the case of a changed key is tested on a tiny list (`test_kept_lines_are_made_again_only_when_their_key_changes`) rather than a second sweep.
- `.github/workflows/unit.yml`: the unit tests run with `-n auto` and print the 15 slowest. Locally the unit suite with coverage went from 4 min 43 s to 3 min 6 s on four cores; coverage 99.31%, unchanged.

**A pathway through every topic, known topics mixed in, and questions in stages (0.44.0, policy `utility@23`, branch `claude/project-thread-buqv4i`)**
Asked for, on trying the new key stage 1 kinds: "need to have a sense of where everything fits on an overall pathway and only introduce new topics after their prerequisites not all at once"; "the learner should still be getting the old topics and Qs mixed in, even if thought ready for newer stuff, dont go full on"; Same first sound "too confusing ... explain the premise in a couple of steps, then reveal choices"; Sound talk said "first sound in bus, main sound in sun"; the sharing plates "too small ... ideally plates be circular or square"; and "pretend today is" for the day questions. Same PR as the measures (#92).

- `src/flashtap/engine/pathway.py` (**new**): every practice kind in one of seven ordered bands (first steps; first words and counting; letters, sounds and number to 10; early reading and number patterns; number to 20, measures, shapes and time; quarters, money, turns and the clock; telling the time in full), following the order the EYFS and key stage 1 programmes set things out in, titled by content, never by age. A band opens once two thirds of the band before it is shown. A simulated strong learner on `utility@22` met coins at its 40th round and no letters in 120; it now meets the kinds in band order (a test).
- `src/flashtap/engine/policy.py`, version 23: a kind further along the pathway is set aside (`later_on_path`); while three or more taught skills are being learnt, no new kind is brought in (`learning_enough`); when two of the last three rounds were on topics not yet shown, the next is on one that is (`familiar_due`); Sound talk, Robot talk and Same first sound wait until every sound has a clip (`sounds_unvoiced`, `Config.unvoiced`), since without one a sound was said through an example word ("first sound in bus") that gave away a different answer. The never-stuck fallback opens none of these. Mixing old topics in costs learning on simulated learners (skills learnt in six sessions of 60 learners: 3.27 on `utility@22`, 2.28 with the bands alone, 1.93 with one round in three on a known topic, 1.30 with one in two), so it is one in three: the owner's call. `utility@22` and before replay unchanged.
- `src/flashtap/voice.py`: `unvoiced(manifest)`, the sounds with no clip. `server/app.py` (`POST /api/v1/sessions`) and `player/journey.py` pass it to the engine.
- `src/flashtap/mechanics.py`: `Round.lead`, sentences shown and said before the choices appear. `kinds/__init__.py` (`Body.lead`), `rounds.py`. `kinds/choose.py`: Same first sound (version 3) leads with "This is a fork. Listen to how fork starts.", then says the sound on its own and asks for the picture that starts with it.
- `web/play/Board.tsx`: a round with a lead shows it as the heading and keeps its tiles hidden and inert until it has been said (`data-staged`); `ShareView` draws each plate round and large, two to a row with a third centred under them, the things on it in a grid and bigger the fewer there are.
- `src/flashtap/kinds/dates.py`: "Pretend today is Sunday. What day was yesterday?", "Pretend yesterday was Monday." and the cheers "Tomorrow would be ..." (Tomorrow and Today version 2).
- `web/src/mocks/fixtures.ts` (`lead` on every round; Tomorrow, Today, Same first sound and the measures rows made again), `handlers.ts` (`sameSound`), `web/stories/play.stories.tsx` (`ShareFairlyPhone`, `SameFirstSound`). Baselines: share-fairly and tomorrow (light, dark, phone) changed; same-first-sound and share-fairly-phone new; all looked at. `web/openapi.json`, `api.generated.ts` regenerated.
- Tests: `tests/unit/test_engine.py` (six new: the pathway places each kind after what it waits on, a band opens at two thirds, a later topic waits, a run mixes known topics in and brings few in at once, a strong simulated learner goes in band order, sound talk waits for clips; the needs-rule tests decide with `utility@22`), `test_mistakes.py` (the first steps told, so Counting is open), `test_rounds.py`, `test_server.py`; `tests/fixtures/player-journey.json` written again; `web/tests/integration/staged.test.tsx` (**new**), `fractions.test.tsx`, `read-aloud.test.tsx`, `PlayScreen.test.tsx`.
- Docs: `docs/content.md` (the pathway; Same first sound staged; "Pretend"), `docs/implementation-plan.md` item 23, `docs/progress.md`, AGENTS.md.
- More or fewer's groups (the owner: "tiny items in each group - it should work out the biggest each item can be and still fit all in the biggest group then size others to match"): `web/play/Board.tsx` `groupBox` tries every width and takes the smallest square that holds every group of the round, and `GroupView` draws each group in that square as an SVG, one cell a thing, packed or spread a cell apart, so the biggest group fills its tile and a thing is the same size in every tile. `web/tests/integration/calculation.test.tsx`: one square for the round. Baselines: more-or-fewer (light, dark, phone) changed, looked at; `docs/content.md`.
- The voice sweep kept (the owner: "why are tests so slow?"): `voice.lines()` is about four minutes of one core, run at every server start and by three integration tests at once, which with this PR's kinds went past CI's 300 s limit on Windows (the runner killed the workers, "node down"). `src/flashtap/voice.py`: `fingerprint()` (a hash of the package's Python and packs), `Swept`, `swept_lines()`; `lines()` reads `lines.json` beside the clips when its hash matches and sweeps and writes it otherwise. `tests/integration/conftest.py`: `swept` (once per run, shared by every xdist worker under a lock) and `voice_lines`, used by the three voice-build tests in `test_cli_end_to_end.py` and `test_jobs.py`; the integration suite went from three sweeps at once to one (70 s locally). `tests/unit/test_voice.py`: the kept lines are read back.
- `web/package.json`, `web/package-lock.json`: strata-react 2.1.17, the release with #445's six picture components; no baseline moved.

**Measures, money, 3-D shapes and turns (0.44.0, policy `utility@22`, branch `claude/project-thread-buqv4i`)**
Asked for: "check the curriculum generally to ensure we have everything up to and including year 1 - for the later stuff then ensure we have enough easy lead ins but need to let learners go at own pace on full expanse of material", one PR per strand of the audit (`docs/curriculum-year1.md`); this is the fifth strand: comparing lengths, mass and capacity, coins and notes, 3-D shapes and turns. The pictures are new strata-react components (#445), so this waits on its release.

- `src/flashtap/packs/measures.toml` (**new**): strands `maths.measures`, `maths.money`, `maths.shape_space`; seven skills with their edges; `bigger_is_heavier`, `bigger_coin_more` and `turn_wrong_way`. `packs/curriculum-uk-ks1.toml` version 8: five Year 1 statements (compare, measure, money, 3-D shapes, turns).
- `src/flashtap/kinds/measures.py` (**new**): Longer and taller, Heavier, Full and empty, Find the coin, Worth more, 3-D shapes and Turns, and their transfer kinds How many cubes, Which balance, How full, Name the coin, More pence, Name the shape and Name the turn; coin sizes and metals, the things weighed, each 3-D shape's look-alike and face.
- `src/flashtap/mechanics.py`: fourteen modes; `MoneyDrawing`, `SolidDrawing`, `FillDrawing`, `BalanceDrawing`, `LengthDrawing`, `TurnDrawing`, one `Drawing` told apart by `kind`, on `Option.drawing` and `Round.drawing`. `kinds/__init__.py`: `Body.drawing`. `src/flashtap/rounds.py`: the templates, their steps and icons.
- `src/flashtap/distractors.py`: twelve wrong-answer tags (`other_end`, `bigger_looks`, `bigger_coin`, `other_way_round`, ...). `src/flashtap/mistakes.py`: the three misconceptions named and probed (Heavier, Worth more and Turns from their third step).
- `src/flashtap/engine/policy.py`: version 22 weighs the measures kinds (`MEASURE_KINDS`, `OFFERS`, `SKILLS_SINCE[22]`); 21 and before are remade on the graph without their skills.
- `web/play/Board.tsx`: `DrawingView` draws a round's or a tile's drawing with strata-react's `LengthBar`, `Balance`, `FillLevel`, `Money`, `Solid` and `TurnArrow`; the big picture is named only by what it is ("A balance"), as reading it is the answer. `web/src/screens/PlayScreen.tsx`: the kinds' names. `web/src/api.ts`: the seven practice kinds in `MODES`. `web/src/mocks/fixtures.ts` (every round gains `drawing`; the fourteen rounds at a step that shows each, pack versions), `handlers.ts` (`howManyCubes`, `whichBalance`, `howFull`, `nameCoin`, `morePence`, `nameShape3d`, `nameTurn`). `web/stories/play.stories.tsx`: seventeen stories; their 34 baselines are new, looked at, and no other baseline moved. `web/openapi.json`, `web/src/api.generated.ts` regenerated.
- Tests: `tests/unit/test_measures.py` (**new**, 11 tests); `test_engine.py`, `test_rounds.py` (the kinds that read their tiles), `test_cli.py` (49 objectives), `test_server.py` (modes, `utility@22`), `tests/integration/test_cli_end_to_end.py` (13 packs); `web/tests/integration/measures.test.tsx` (**new**, 10 tests), `PlayScreen.test.tsx` (the kinds list).
- Docs: `docs/content.md` (the pack, the strand's table and edges), `docs/curriculum-year1.md` (rows now played), `docs/implementation-plan.md` item 23 (and 0.42.0 no longer in review), `docs/progress.md`; README and AGENTS: sixty-five practice kinds, sixty-four transfer kinds.
- `pyproject.toml`, `uv.lock`: 0.44.0. `tests/fixtures/player-journey.json` written again, as `utility@22` plans journeys with the new kinds.

**The Flashtap player's sync (0.43.0, branch `claude/project-thread-fwzct5`)**
Asked for: merge the player and carry on; this is milestone 5's sync (docs/player.md). Tried end to end against the Worker under `wrangler dev`: a full sync pushed a learner, a clip and a journey, two rounds were played on the Worker, and the next pull logged both answers and both moves and left the Worker empty.

- `src/flashtap/player/sync.py` (**new**): the Worker's admin routes through strata-python's `Http` (a bearer token, writes never replayed); `pull` (activity a page at a time from the Worker's cursor into the log, the ids taken posted back, a refused record left on the Worker and named), `push` (learners, the clips the Worker lacks, then each journey whose every line has a generated clip; the rest keep yesterday's), `sync`, `clear_password`, `describe`; address and token from `FLASHTAP_PLAYER_URL` and `FLASHTAP_PLAYER_TOKEN` only.
- `src/flashtap/cli.py`: `flashtap player sync [--full] [--json]` (exit 1 when something needs a person, 2 when the player is not configured or does not answer) and `flashtap player clear-password <nickname>`; `player journey` builds through `sync.build_journey`.
- `src/flashtap/jobs.py`: the `player_sync` job (a pull, or with `full` the push; tried again in 15 minutes while the player is away or a journey waits for its clips), `queue_player_sync`, and when a full sync is due (`full_sync_due`: none for 20 hours and it is 1 to 6 in the morning, or none for 36 hours), kept in `player-sync.json` beside the settings.
- `player/src/worker.ts`: `GET /admin/activity` pages from a cursor (`attempts_after`, `events_after`) and says where the page ended (`after`), so a page of records Flashtap refused, which stay on the Worker, no longer hides the records behind them (Codex on #88). `player/tests/worker.test.ts`: a page at a time.
- `src/flashtap/server/app.py`: `run_jobs` starts an hourly ticker that queues the sync, only when the player is configured.
- `tests/unit/test_player_sync.py` (**new**, 10 tests) against a scripted Worker (`http_server`).
- `.gitignore`: `player/.dev.vars`, where `wrangler dev` reads local secrets.
- `pyproject.toml`: 0.43.0. `uv.lock`.
- `docs/player.md` ("Sync" written as built, milestone 5), `docs/deploying.md` (step 8, the player's address and token), README, AGENTS.md, `docs/implementation-plan.md` item 24, `docs/progress.md`, `tests/unit/README.md`.

**Hearing and reading words (0.42.0, policy `utility@21`, branch `claude/project-thread-buqv4i`)**
Asked for: "check the curriculum generally to ensure we have everything up to and including year 1 - for the later stuff then ensure we have enough easy lead ins but need to let learners go at own pace on full expanse of material", one PR per strand of the audit (`docs/curriculum-year1.md`); this is the fourth strand: oral blending, rhyme and segmenting, reading words and exception words.

- `src/flashtap/kinds/phonics.py` (**new**): Sound talk (sounds heard, picture found), Rhyme, Count the sounds, Read the word (written, never said) and Tricky words, and their transfer kinds Robot talk, Odd one out, Sounds to picture, Word for the picture and Missing word. The tricky words and Missing word's sentences are here, drafts until checked. Rhyme, Odd one out and Sounds to picture read their tiles aloud; each word's rhymes and mates are cached, as the voice sweep builds tens of thousands of rounds a kind.
- `src/flashtap/lexicon.py`: a `Thing` carries its sounds when the pack segments it; `Lexicon.decodable`. No word was added, so no other kind's rounds change.
- `src/flashtap/mechanics.py`: ten modes. `src/flashtap/rounds.py`: their templates, steps and icons.
- `src/flashtap/distractors.py`: `same_start`, `same_rime`, `same_vowel`, `letters_counted`, `wrong_sound`, `spelt_alike`. `src/flashtap/mistakes.py`: `rhyme_start`, `letters_for_sounds` and `first_letter_guess` named and probed (Rhyme from its third step, Count the sounds from its third, Read the word from its second).
- `src/flashtap/packs/literacy-early.toml` version 2: strong edges into rhyme (from the first words), sound talk (from a word's first sound, was facilitates), counting sounds (from sound talk, was related to), reading words and tricky words (from Sounds); `literacy.misconception.rhyme_start` and `letters_for_sounds` (**new**). `packs/curriculum-uk-ks1.toml` version 7: the English programme as a source and five Year 1 word-reading objectives.
- `src/flashtap/engine/policy.py`: version 21 weighs the phonics kinds (`PHONICS_KINDS`, `OFFERS`, `SKILLS_SINCE[21]`); 20 and before are remade on the graph without their skills.
- `web/play/Board.tsx` (in `PlayScreen.tsx` until #86 moved the board): Missing word shows its sentence at title size. `web/src/screens/PlayScreen.tsx`: the kinds' names. `web/src/api.ts`: the five practice kinds in `MODES`. `web/src/mocks/fixtures.ts`, `handlers.ts` (`robotTalk`, `oddRhyme`, `soundsPicture`, `wordForPicture`, `missingWord`): the ten rounds, pack versions. `web/stories/play.stories.tsx`: twelve stories; their baselines are new, no other baseline moved. `web/openapi.json`, `web/src/api.generated.ts` regenerated.
- Tests: `tests/unit/test_phonics.py` (**new**); `test_engine.py` (versions; Rhyme opens with the first words), `test_rounds.py` (the kinds that read their tiles), `test_cli.py` (44 objectives), `test_server.py` (modes, `utility@21`); `web/tests/integration/phonics.test.tsx` (**new**), `PlayScreen.test.tsx` (the kinds list).
- Docs: `docs/content.md` (the strand's table and edges), `docs/curriculum-year1.md` (rows now played), `docs/implementation-plan.md` item 23 (and 0.37.0 no longer in review), `docs/progress.md`; README and AGENTS: fifty-eight practice kinds, fifty-seven transfer kinds.
- `pyproject.toml`, `uv.lock`: 0.42.0 (the player's #82, #84 and #86 took 0.38.0 to 0.40.0, and #87 0.41.0; main merged in).
- `tests/fixtures/player-journey.json`: written again (`UPDATE_FIXTURES=1`), as `utility@21` plans the journeys with the new kinds.

**The player's review fixes (0.41.0, branch `claude/project-thread-fwzct5`, PR #87)**
Asked for: the three points Codex raised on #87. Each has a test that fails on the code before it.

- `player/src/worker.ts`: an answer's `presented_at` and `answered_at` must carry an offset (`Z` or `+01:00`), as Flashtap's `AwareDatetime` does, so one bad time can no longer refuse a whole import. `next` and `answer` write the learner's walk only if it is still the one they read, with a fresh `rev`, and insert the attempt and moves only if that write was theirs, in one D1 batch; the request that loses answers with what the winner kept (the same round, the same verdict) or a 409, so a doubled request is logged once.
- `web/player/source.ts`: the source has `flush`. `web/player/PlayerScreen.tsx`: the source lives above the board; Sign out takes the board down first (a half-played round is reported as left), sends every answer held, then clears the cookie, and stays signed in with a sentence when they cannot be sent. `web/player/mocks.ts`: an answer with no one signed in is refused.
- `player/tests/worker.test.ts`: times without an offset, two requests at once, and a request that loses the race for the walk (a SQLite trigger stands in for the other request, since Miniflare serves one at a time). `web/tests/integration/PlayerScreen.test.tsx`: signing out mid-round and while offline (8 tests).
- `docs/player.md`: the route table says the above.

**The Flashtap player: its Worker and page (0.41.0, branch `claude/project-thread-fwzct5`)**
Asked for: carry on through the player plan (docs/player.md) without waiting for each merge; this is milestone 4, the player itself. It corrects one claim of the plan: a round's answers do reach the learner's page, as on Flashtap, because the shared board says at once whether a tap was right; the Worker judges again from its own copy.

- `player/` (**new**): the Cloudflare Worker. `src/worker.ts` (sign-in with first claim and a limit of 5 wrong passwords per name in 15 minutes, a signed cookie undone by a cleared password, the next round by the step rule and the same round when asked again, answers judged and logged once, clips from R2, the sync's `/admin/*` routes behind a bearer token), `src/rule.ts` (the step rule, step for step as `src/flashtap/player/rule.py`), `src/auth.ts` (PBKDF2-SHA-256 at 50,000 iterations, HMAC cookies), `src/journey.ts` (Flashtap's generated types, a journey split into rows, `judge` reusing `web/play/turns.ts`), `migrations/0001_learners_and_activity.sql`, `wrangler.toml` (no account, ids or hostname), `package.json` with pinned wrangler, miniflare, esbuild, vitest and TypeScript 7, `tests/` (rule, auth, journey, and the Worker in workerd through Miniflare with a local D1 and R2: 24 tests).
- `web/player/` (**new**): the player's page, a second build of `web/` (`vite.player.config.ts`, `npm run build:player`, `npm run dev:player`) into `player/public/`: `PlayerScreen.tsx` (name, then a chosen or typed password, then the journey on the shared board), `source.ts` (the round source: answers in order, resent before the next round, a refused one let go), `api.ts`, `routes.tsx`, `main.tsx`, `index.html`, `app.css`, `mocks.ts` (MSW).
- `src/flashtap/server/app.py`: `GET /api/v1/learners/{id}/journey` (the journey the player would be sent now) and `POST /api/v1/player/activity` (an import over HTTP), which put `Journey` and `Activity` in the schema the Worker's types come from. `web/openapi.json`, `web/src/api.generated.ts`.
- `src/flashtap/player/journey.py`: the docstring says the page gets the answers.
- `tests/fixtures/player-journey.json` (**new**): two journeys and Flashtap's verdicts on a right, a wrong and an impossible answer to a round of every mechanic, written by `tests/unit/test_journey.py` with `UPDATE_FIXTURES=1` and checked by it. `tests/unit/test_server.py`: the two routes.
- `web/tests/integration/PlayerScreen.test.tsx` (**new**, 6 tests), `web/stories/player.stories.tsx` (**new**) and 8 new baselines (`screens-player--*`); `web/vitest.config.ts` (`player/` in the coverage gate, its mocks out), `web/tsconfig.json`, `web/package.json`.
- `.github/workflows/unit.yml`: a `player` job (typecheck, tests) and the player's page built in the `web` job. `.github/dependabot.yml`: `player/`. `.gitignore`: `player/node_modules/`, `public/`, `.wrangler/`.
- `pyproject.toml`: 0.41.0. `uv.lock`.
- `docs/player.md` ("The Worker", milestone 4 done, the rounds' answers corrected), README (commands, routes, docs table), AGENTS.md, `docs/implementation-plan.md` item 24, `docs/progress.md`, `tests/unit/README.md`, `web/tests/README.md`.

**The shared play UI in `web/play/` (0.40.0, branch `claude/project-thread-fwzct5`)**
Asked for: carry on through the player plan (docs/player.md) after milestone 2 merged; this is milestone 3, the play UI both players draw rounds with. The plan said a top-level `play/`; it is `web/play/` instead, so the server's deploy, which rebuilds `web/`, needs no change (recommended on a decision card, plan updated).

- `web/play/round.ts` (**new**): the round's types (`Round`, `Option`, `Piece`, `Place`, `FirstAnswer`, `Answered`, `Face`, `PLACE_MECHANICS`) from the generated schema, so `web/play/` needs nothing from `web/src/api.ts`.
- `web/play/turns.ts`: was `web/src/play.ts` (moved, imports only).
- `web/play/Board.tsx` (**new**, moved from `PlayScreen.tsx`): the board for every mechanic, the faces, the countdown, the round's header and skeleton; it no longer clears the query cache itself.
- `web/play/Rounds.tsx` (**new**): the run of rounds over a `RoundSource` (`next`, `answer`, `rate`, `rateEvery`), keyed by the caller's visit; Flashtap's `Game` is now this over its own API.
- `web/play/voice.ts`, `web/play/talk.ts` (**new**, moved from `web/src/`): the sentence cutting, `useVoice` and `ProvideVoice` (clips passed in); the talk pools' rotation and `ProvideTalk` (pools passed in). `web/play/index.ts` (**new**): what the folder exports.
- `web/src/voice.ts`, `web/src/talk.ts`: only Flashtap's loading now (`VoiceProvider`, `TalkProvider`), over the play providers.
- `web/src/screens/PlayScreen.tsx`: choices, the learner, the planned session, picks, breaks and kept rounds; the board and loop come from `web/play/`. `web/src/api.ts`: re-exports the round types; `keys.round` takes the visit. `web/src/screens/BreakScreen.tsx`, `web/stories/play.stories.tsx`, `web/tests/unit/{logic,talk,voice}.test.ts`, `web/tests/utils/setup.ts`: imports.
- `web/tsconfig.json`, `web/vitest.config.ts`: `play/` typechecked and in the coverage gate.
- `src/flashtap/mechanics.py`, `talk.py`, `voice.py`: comments name the moved files. `tests/unit/test_voice.py`: reads the app's sentences from `web/play/` and `PlayScreen.tsx`.
- `tests/unit/test_learned.py`: CI on #86 failed once (1 run in 30 locally) where the last fitted row was one the hand-set weights weigh within 1e-4 of the fit (a kind's floor and the explore share carry nearly all of it); every fitted row is now checked against the fit, and at least one must differ under the hand-set weights.
- `pyproject.toml`: 0.40.0. `uv.lock`.
- `docs/player.md` (three parts and milestone 3 as built), `docs/implementation-plan.md` item 24 and the talk item's path, `docs/progress.md`, AGENTS.md, `web/tests/README.md` (the `play/` row, the turns path).

**Journeys for the Flashtap player (0.39.0, branch `claude/project-thread-fwzct5`)**
Asked for: "Continue" with the player plan (docs/player.md), after milestone 1 merged; this is milestone 2, the journeys Flashtap makes for the player and the step rule it walks them with. Milestone 3, the shared play UI, follows in its own PR.

- `src/flashtap/player/journey.py` (**new**): `Journey` (`flashtap-journey@1`: topics and reviews with rounds made at every step, the rule's numbers, the talk with the nickname, the clips), `plan` (the engine's candidates for a fresh session, split into topics and reviews, areas alternating, at most two new skills), `rule_for` (up after 1 right for a new learner, 2 after 40 counted answers, more while struggling, at most 3), `said` and `clips` (every line, its generated clip or why none), `make` and `build`.
- Review on #84 (Codex): a journey is planned with the learned fit a new Flashtap session would take (`journey.config`, `learned.serving`), not always the hand-set weights, so both players rank kinds the same way.
- `src/flashtap/player/rule.py` (**new**): the step rule's Python twin (`Rule`, `Walk`: steps up and down by runs, topic done, skip at the lowest step, reviews, restarts a step higher, repeats) and its portable shuffle (mulberry32, Fisher-Yates).
- `src/flashtap/player/rehearse.py` (**new**): simulated learners play a few sessions on Flashtap, then their journey through the twin; a report by ability band.
- `src/flashtap/engine/simulate.py`: `answers` and `learns` split out of `play`, unchanged, so the rehearsal answers as the engine's simulations do.
- `src/flashtap/voice.py`: `round_lines` (was `_round_lines`) and `swept_seeds`, the seeds the sweep voices, which a journey's rounds are drawn from.
- `src/flashtap/cli.py`: `flashtap player journey <learner> [--out] [--per-step]` (exit 1 while a clip is missing, 2 for no such learner) and `flashtap player rehearse`.
- `tests/fixtures/step-rule.json` (**new**): the twin's walks through fixed answers and its shuffle, for the Worker's tests to read too.
- `tests/unit/test_journey.py`, `tests/unit/test_step_rule.py` (**new**); `tests/integration/test_cli_end_to_end.py`: a journey made as a process, its first round answered with its key and imported, judged right.
- `pyproject.toml`: 0.39.0; `S311` allowed in the two player modules that draw from seeds. `uv.lock`.
- `docs/player.md` (journeys and the step rule as built; `flashtap journey build` is `flashtap player journey`), `docs/implementation-plan.md` item 24, `docs/progress.md`, `tests/unit/README.md` (the `player/` row, missing since 0.38.0), README and AGENTS.

**One log for two players: the Flashtap player's answers and moves (0.38.0, branch `claude/project-thread-fwzct5`)**
Asked for: split Flashtap into a light "Flashtap player" on Cloudflare "with own storage and db - it has learning journeys by user, enough content for them to use and records all activity", with "a nightly sync process from existing flashtap which reads activity and updates learning journey and generates more content", so people outside the owner's network can use it; and "keep flashtap working alongside it as a player - ie both players should feed into same log so a learner on both still works", with "little duplicated code". The owner chose one repo in three parts (server, shared play UI, player) and answered the plan's questions (first-claim sign-in, generated clips only, nightly sync plus an hourly pull, step rule numbers set per learner from the engine's confidence with new learners ramping fast). This is the plan's milestones 0 (a timing spike) and 1 (one log).

- `docs/player.md` (**new**): the design, the owner's decisions, the spike's result (PBKDF2-SHA-256 about 8 ms at 50,000 iterations, 15 to 18 ms at 100,000, against about 10 ms of CPU a request on the free plan) and the milestones.
- `src/flashtap/player/__init__.py`, `src/flashtap/player/activity.py` (**new**): `Activity` (`flashtap-player-activity@1`: the player's answers, each with its own judgement, and its moves), `import_activity` (answers through `store.record` as `asked = "player"` and judged again; moves into `player_events`; idempotent by the player's ids; a bad record refused alone and named; answers the player judged otherwise named, Flashtap's judgement standing).
- Review on #82 (Codex): an answer the player judged otherwise is logged as the round would have gone under Flashtap's verdict (one try, "right" or "missed"), not refused for tries and an outcome that followed the player's wrong key (`activity._as_flashtap_saw_it`, `store.first_right` split out of `_judge`); and `flashtap player import` reads a file loosely (`activity.Records`), so one malformed record is refused alone and named instead of stopping the whole file.
- `src/flashtap/learners/models.py`: `PlayerEvent`, the `player_events` table (eight tables now). `src/flashtap/migrations/20261130_4a40d51c67b7_player_events_from_the_flashtap_player.py` (**new**): makes it.
- `src/flashtap/learners/store.py`: `AttemptIn.asked` takes `"player"`, which answers no engine decision, like `"offline"`; `Move`, `PathRow` and `path_of`; the export is `flashtap-learner@8` with the learner's `path` (older files read with none).
- `src/flashtap/cli.py`: `flashtap player import <activity.json> [--json]`, exit 1 when anything was refused or judged otherwise.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated (`asked` gains `"player"`; the export's `path`).
- `pyproject.toml`, `uv.lock`: 0.38.0 (#81 took 0.36.0, #83 0.37.0).
- `tests/unit/test_player.py` (**new**, 8 tests): answers and moves land, a file twice lands once, the player's disagreements both ways, a malformed record, refusals one by one, delete, an older export, the command. `tests/integration/test_cli_end_to_end.py`: the command as a process. `test_server.py`, `test_engine.py`, `test_learners.py`: the export is `@8`.
- `docs/implementation-plan.md` item 24, `docs/progress.md`, README and AGENTS: the player.

**Counting on to 100, in 2s, 5s and 10s, and number words (0.37.0, policy `utility@20`, branch `claude/project-thread-buqv4i`)**
Asked for: "check the curriculum generally to ensure we have everything up to and including year 1 - for the later stuff then ensure we have enough easy lead ins but need to let learners go at own pace on full expanse of material", one PR per strand of the audit (`docs/curriculum-year1.md`); this is the third strand.

- `src/flashtap/kinds/counting.py` (**new**): Count on (a run across a ten, to 30, to 100, back, the ten missing), Count in steps (10s, 2s, 5s, then any, forwards or back), Number words (the word for a numeral, the -ty word beside each -teen at the last step), and their transfer kinds What comes next, Count the groups and Word to number.
- `src/flashtap/mechanics.py`: six modes. `src/flashtap/rounds.py`: their templates, steps and icons.
- `src/flashtap/distractors.py`: `wrong_ten`, `wrong_way`, `in_ones`, `groups_counted`, `teen_ty`, `look_alike`. `src/flashtap/mistakes.py`: `teen_ty` (sixty for sixteen) named and probed at Number words' last step; teen reversal is offered by Count on but still probed by none, as the comment there says.
- `src/flashtap/packs/maths-number.toml` version 5: `maths.verbal_count.steps` and `maths.numerals.words` (**new** skills); counting across a decade waits on one more and one less; `maths.misconception.teen_ty`. `packs/core.toml` version 2: the `steps` dimension, `words` as a representation. `packs/curriculum-uk-ks1.toml` version 6: four Year 1 objectives (count to and across 100, count in multiples of 2, 5 and 10, one more and one less, numbers to 20 in words).
- `src/flashtap/engine/policy.py`: version 20 weighs the counting kinds (`COUNTING_KINDS`, `OFFERS`, `SKILLS_SINCE[20]`); 19 and before are remade on the graph without their skills.
- `web/src/screens/PlayScreen.tsx`: Count the groups draws each group in a box of its own, ten as two rows of five (`GroupsView`). `web/src/api.ts`: the three practice kinds in `MODES`. `web/src/mocks/fixtures.ts`, `handlers.ts` (`countGroups`, `wordToNumber`): the six rounds, pack versions. `web/stories/play.stories.tsx`: seven stories; their baselines are new, no other baseline moved. `web/openapi.json`, `web/src/api.generated.ts` regenerated.
- Tests: `tests/unit/test_counting.py` (**new**); `test_engine.py` (versions), `test_rounds.py`, `test_cli.py` (39 objectives; the unplayed skill the list shows is now Match a numeral to a quantity), `test_server.py` (modes, `utility@20`); `web/tests/integration/counting.test.tsx` (**new**), `PlayScreen.test.tsx` (the kinds list).
- Docs: `docs/content.md`, `docs/curriculum-year1.md` (rows now played), `docs/implementation-plan.md` item 23, `docs/progress.md`; README and AGENTS: fifty-three practice kinds, fifty-two transfer kinds.
- `pyproject.toml`, `uv.lock`: 0.37.0.

**More and fewer, bonds, doubles, odd and even, adding and taking away (0.36.0, policy `utility@19`, branch `claude/project-thread-buqv4i`)**
Asked for: "check the curriculum generally to ensure we have everything up to and including year 1 - for the later stuff then ensure we have enough easy lead ins but need to let learners go at own pace on full expanse of material", one PR per strand of the audit (`docs/curriculum-year1.md`); this is the second strand.

- `src/flashtap/kinds/calculation.py` (**new**): More or fewer, Bonds to 5, Bonds to 10, Doubles, Odd or even, Add, Take away, and their transfer kinds (More, fewer or the same; Pairs to 5 and to 10; Double what?; Find the even number; Missing number: add and take away). Pictures first, then numerals; four tiles at most.
- `src/flashtap/mechanics.py`: fourteen modes. `src/flashtap/rounds.py`: their templates, steps and icons; Odd or even and More, fewer or the same read their tiles aloud.
- `src/flashtap/distractors.py`: `spread_out`, `wrong_operation`, `not_doubled`, `other_parity`. `src/flashtap/mistakes.py`: `longer_is_more` (more things where they take more room) named and probed at More or fewer's last step.
- `src/flashtap/packs/maths-number.toml` version 4: strand `maths.calculation` with `add` and `subtract` (**new** skills); strong edges from counting to more and fewer and to doubles, from doubles to odd and even (was facilitates), from giving a number to two parts of a number. Doubles go to 20, odd and even to 20. `packs/curriculum-uk-ks1.toml` version 5: six Year 1 objectives (comparing, +/− and = statements, bonds within 20, adding and taking away to 20, missing numbers, doubling).
- `src/flashtap/engine/policy.py`: version 19 weighs the number kinds (`NUMBER_KINDS`, `OFFERS`, `SKILLS_SINCE[19]`); 18 and before are remade on the graph without their skills.
- `web/src/screens/PlayScreen.tsx`: a More or fewer tile draws its group at title size, packed or spread (`GroupView`); Take away draws every picture with those taken away faded under a cross (`TakeAwayView`); More, fewer or the same puts each kind in a row of its own (`RowsView`). `web/src/api.ts`: the seven practice kinds in `MODES`. `web/src/mocks/fixtures.ts`, `handlers.ts` (`moreOrSame`, `addMissing`): the fourteen rounds, pack versions. `web/stories/play.stories.tsx`: ten stories; their baselines are new, no other baseline moved. `web/openapi.json`, `web/src/api.generated.ts` regenerated.
- Tests: `tests/unit/test_calculation.py` (**new**, 15 tests); `test_engine.py` (what each waits on, versions, the transfer probe over 1,000 seeds and the step-up and opening runs longer, as more kinds now share the chances); `test_rounds.py`, `test_cli.py` (35 objectives), `test_server.py` (modes, `utility@19`); `web/tests/integration/calculation.test.tsx` (**new**), `PlayScreen.test.tsx` (the kinds list).
- Docs: `docs/content.md` (the strand's table and edges), `docs/curriculum-year1.md` (rows now played; also corrects the fractions row, still "missing" after 0.35.0), `docs/implementation-plan.md` item 23, `docs/progress.md`; README and AGENTS: fifty practice kinds, forty-nine transfer kinds.
- Review on #81: asked for fewer among three groups, the trap tagged `spread_out` is the next smallest after the answer, bunched up and so the shortest, not the one with most; a tap on the largest was being counted as `longer_is_more` though it does not look shortest (Codex).
- `pyproject.toml`, `uv.lock`: 0.36.0.

## 2026-11-29

**Halves and quarters, and a Year 1 audit (0.35.0, policy `utility@18`, branch `claude/project-thread-buqv4i`)**
Asked for: "you asking about quarter to and quarter past but no other fractions are covered. surely should do halves and quarters of shapes etc as well / first?" (as its own PR, straight after 0.34.0), and "check the curriculum generally to ensure we have everything up to and including year 1 - for the later stuff then ensure we have enough easy lead ins but need to let learners go at own pace on full expanse of material". The audit came first; fractions are its first strand, the rest follow a PR per strand.

- Review on #80: `engine/model.py` `Graph` keeps the content graph's own strong edges (`direct`) and `without` closes the graph again with no chain through the skills it leaves out. Before, it only dropped them from the closed graph, so on a `utility@17` replay the clock's quarters and the time kinds after them still needed Shapes through a quarter of a shape (Codex). `tests/unit/test_engine.py`: the older graph is checked against one closed with no fraction skills or edges.
- CI on #80: `tests/unit/test_learned.py` checks a fitted row's chances on a row of the fitted session with more than one kind open. The last row could be from the first session with one kind open, whose chance is 1 under any weights, so "the hand-set weights would not have picked as it did" failed in about 7 runs in 30 with the session's random ids (0 in 30 now).
- `web/package.json`, `web/package-lock.json`: strata-react `^2.1.15`, the release with `FractionShape` (strata-react #439).
- `docs/curriculum-year1.md` (**new**): every EYFS goal and Year 1 statement (maths; English reading and spelling) against what is played, the gaps, and the order they come in. `docs/implementation-plan.md` item 23, `docs/progress.md`, `docs/content.md` ("Halves and quarters"), README and AGENTS: forty-three practice kinds, forty-two transfer kinds.
- `pyproject.toml`, `uv.lock`: 0.35.0.
- `src/flashtap/packs/fractions.toml` (**new**): half and quarter of a shape and of an amount, and `maths.misconception.unequal_parts`. `packs/time.toml` version 4: quarter past and to have a strong edge from a quarter of a shape, half past a weak one from a half. `packs/maths-number.toml` version 3: sharing fairly has a strong edge from giving a number. `packs/curriculum-uk-ks1.toml` version 4: Year 1's two fraction statements.
- `src/flashtap/mechanics.py`: ten modes; `Fraction` (outline, parts, the parts shaded, the cut) on `Option` and `Round`. `kinds/__init__.py`: `Body.fraction`.
- `src/flashtap/kinds/fractions.py` (**new**): Find the half, Find the quarter, Half of, A quarter of, Share fairly, and their transfer kinds (What part: halves and quarters, Half of / A quarter of / Fair share: how many). Four tiles at most.
- `src/flashtap/rounds.py`: the ten templates with their steps, icons, `fraction` passed through. `distractors.py`: `unequal_parts`, `other_fraction`, `whole_amount`, `unequal_share`, `left_over`. `mistakes.py`: `unequal_parts` named and probed in Find the half and Find the quarter.
- `src/flashtap/engine/policy.py`: version 18 weighs the fraction kinds (`FRACTION_KINDS`, `OFFERS`, `SKILLS_SINCE[18]`); 17 and before are remade on the graph without their skills, and so without the quarter clock's new edge. Fractions count in the number area.
- `web/src/screens/PlayScreen.tsx`: a tile with a `fraction` draws strata-react's `FractionShape` (hidden, the tile named in words); a round's `fraction` is the big picture, named "A shape"; a Share fairly tile draws each plate's share in a box of its own (`ShareView`), side by side. What part is shaded writes parts not equal short on its tile ("not halves") and says them in full. `web/src/api.ts`: the five practice kinds in Play's list. `web/src/mocks/`: fixtures for the ten kinds (and the new pack versions), `nameHalf`, `halfCount`. `web/stories/play.stories.tsx`: seven stories. `web/tests/integration/fractions.test.tsx` (**new**); `PlayScreen.test.tsx`: the kinds list. Web types and `web/openapi.json` regenerated.
- Tests: `tests/unit/test_fractions.py` (**new**, 12 tests); `test_engine.py` (what each waits on, the clock's quarters held back, versions); `test_rounds.py`, `test_cli.py` (12 packs, 29 objectives), `test_server.py` (modes, `utility@18`); `tests/integration/test_cli_end_to_end.py`.
- Needs strata-react with `FractionShape` (after #438): the web build uses a local build of it until that release.

**Telling the time in full: setting a clock's hands, every face, twelve kinds and twelve transfer kinds; and a balance of areas (0.34.0, policy `utility@17`, branch `claude/project-thread-buqv4i`)**
Asked for: "do Drawing the hands, and showing digital times beside the clocks and anything else related - this should be extensive", and "a configurable clock component with variety of face options - digital vs analogue, different hands and markings, swiss railway, all the classics". The clocks are strata-react's `Clock`, `DigitalClock` and `SetClock` (strata-react #438), which this needs released before its web build passes CI. While it was being built the owner found play "only or mostly only" time and date questions on `utility@16`; the same version now balances areas and spaces new skills out.

- `web/package.json`, `web/package-lock.json`: strata-react `^2.1.14`, the release with `Clock`, `DigitalClock` and `SetClock` (strata-react #438).
- `pyproject.toml`, `uv.lock`: 0.34.0.
- Review on #79: `engine/model.py` `RoundShape.options(choices, level)` counts a Set the clock round's whole grid of times (24, 48 or 144) as its options, not its `choices`, so the engine's chance of a guess and the simulated learners' match the recorded attempts (Codex); `engine/policy.py` `_second` takes a kind of another mechanic for a choice of two from the open kinds, then from the ones the balance set aside, before another kind of the same mechanic (CI found two matching kinds offered together). `tests/unit/test_mistakes.py`: the probe test fixes its learner's and sessions' ids, which seed the engine's draws; with random ones about 1 in 30 runs drew no probe once the balance shared rounds between areas. `tests/unit/test_engine.py`: the grid test.
- `src/flashtap/mechanics.py`: 24 modes; `Mechanic.SET_CLOCK` (in the choose family: every time on the hand's grid is an option, so a set clock is judged as a tap); `Clock` gains `face` (seven analogue faces and three digital), `hour12`, `period`, `minute_numbers`, `digits` and `step`, and hours 0 to 23; `Round.until`, the clock How long ends at.
- `src/flashtap/kinds/timekeeping.py` (**new**): the twelve practice and twelve transfer kinds (docs/content.md, "Telling the time in full"). `kinds/clocks.py`: any minute said in words ("seven minutes past three"); `past_to` and `wrong_times` made public for it. `kinds/__init__.py`: `Body.until`.
- `src/flashtap/distractors.py`: `end_time`, `decimal`, `kept_twelve`, `roman_mirror`. `src/flashtap/mistakes.py`: `decimal_time`, `am_pm` and `roman_order` named and probed; clock hands probed in Set the clock too.
- `src/flashtap/rounds.py`: the 24 templates with their steps (`_timed`, `_setting`), icons, and `until` passed through. Parts of the day lays out four tiles at most, What might you be doing seven.
- `src/flashtap/packs/time.toml` (version 3): twelve skills, three misconceptions. `curriculum-uk-ks1.toml` (version 3): every time statement mapped. `curriculum-uk-lks2.toml` (**new**): Years 3 and 4 on time.
- `src/flashtap/engine/policy.py`: version 17 weighs the new kinds (`FULL_TIME_KINDS`, `SKILLS_SINCE[17]`, `OFFERS["utility@17"]`; `@16` keeps its own set). And the balance (`AREAS`, `area`, `_balance`, `AREA_FULL`, `NEW_LATELY`): an area with two of the last six rounds waits while another is open, a new skill waits while the one introduced in the last three rounds is still new, the uniform share is spread by area, and a choice of two takes its second from the kinds the balance set aside when nothing else is open. Simulated strong learners: time 51% to 29% of rounds after it opened, the longest run of one area 32 to 4 (docs/progress.md). `engine/learned.py`: a row keeps each candidate's area, so a fit's chances spread the uniform share as `decide` does.
- `src/flashtap/voice.py`: Set the clock kinds swept at one number of choices with 1,500 seeds, the other new kinds at their most choices: the same lines in 143 s, not over 200. That was still 271 s of the tests' 300 s limit under coverage, so `sweep` now shares the kinds out between spawned processes (`_sweep_kind`, one kind each) and caches each sentence's cut (`_cut`): 29 s on four cores, 16,180 lines as before. `tests/unit/test_voice.py`: the one-process sweep says the same as the shared-out one.
- `tests/unit/test_timekeeping.py` (**new**); `test_engine.py` (the new kinds' waits, versions, the balance), `test_rounds.py` (set clock rounds, the new time kinds), `test_server.py`, `test_cli.py`, `test_slow.py`, `test_learned.py` (a play-off of three sessions, which the balance needs to tell a worse fit), `tests/integration/test_cli_end_to_end.py`: counts and the balance.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated. `web/src/api.ts`: the new practice modes. `web/src/screens/PlayScreen.tsx`: every clock through strata-react's `Clock` in its face (`ClockView`), with digits under it when the round asks and under every tile's clock once the round is over; How long's two clocks side by side; `SetTheClock`, a `SetClock` with Check that judges the option the hands show and, when missed, sets them to the answer.
- `web/src/mocks/fixtures.ts`: the new rounds and the full `Clock` shape; `handlers.ts` (`stationClock`, `howLongDigits`, `twentyFourWords`); `web/stories/play.stories.tsx` (fifteen new stories); `web/tests/integration/set-clock.test.tsx` (**new**); `PlayScreen.test.tsx` (the kinds list).
- `web/tests/visual/baselines/`: thirty new shots (each story light and dark). No existing shot changed.
- `README.md`, `AGENTS.md` (38 practice and 37 transfer kinds, nine mechanics), `docs/content.md` ("Telling the time in full", the transfer table), `docs/implementation-plan.md` (item 22), `docs/progress.md`.

**Telling the time on a clock: three clock kinds and three transfer kinds (0.33.0, policy `utility@16`, branch `claude/project-thread-buqv4i`)**
The plan agreed with the days and months: a clock face in strata-react, then clock rounds for o'clock and half past, quarter past and to, and five minutes. The clock is strata-react's `ClockFace` (strata-react #434), which this needs released before the web app builds in CI.

- `pyproject.toml`, `uv.lock`: 0.33.0.
- `src/flashtap/mechanics.py`: `Clock` (hours 1 to 12, minutes, which numbers are drawn), on an `Option` (a tile drawn as a clock) and on a `Round` (the big picture); six new modes.
- `src/flashtap/kinds/clocks.py` (**new**): the times in words (as strata-react's `clockWords`), the wrong clocks named for their slip, the three practice kinds ("Find half past three."), the three transfer kinds ("What time does the clock say?", words read aloud) and `cue`, which takes the numbers off every clock of a round at once.
- `src/flashtap/kinds/__init__.py`: `Body.clock`.
- `src/flashtap/distractors.py`: `swapped_hands`, `past_to`, `near_hour`, `near_minutes`.
- `src/flashtap/rounds.py`: the six templates with their steps (`_clocks`), icons, and the round's clock passed through.
- `src/flashtap/mistakes.py`: `maths.time.misconception.clock_hands`, shown by tapping the clock with its hands read the other way round, probed at each practice kind's first step.
- `src/flashtap/packs/time.toml` (version 2): three clock skills and the misconception. `packs/curriculum-uk-ks1.toml` (version 2): the clock statements mapped, each with a note of what is not asked yet.
- `src/flashtap/engine/policy.py`: version 16 weighs the clock kinds (`CLOCK_KINDS`, `SKILLS_SINCE[16]`); they wait on `TIME_WAITS` like the days; `utility@15` and before replay without them.
- `src/flashtap/voice.py`: the comment on why the clock kinds keep every seed in the sweep.
- `tests/unit/test_clocks.py` (**new**); `test_rounds.py`, `test_engine.py`, `test_server.py`, `tests/integration/test_cli.py`: the new kinds, steps, waits, policy and objective counts.
- `web/package.json`, `web/package-lock.json`: strata-react `^2.1.12`, the release with `ClockFace`.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated. `web/src/api.ts`: the clock modes. `web/src/screens/PlayScreen.tsx`: a tile with a clock is drawn with `ClockFace`, and so is a round's big clock (named "A clock", so its name does not give the answer).
- `web/src/mocks/fixtures.ts`, `handlers.ts` (`readClock`), `web/stories/play.stories.tsx` (Clock hours, on a phone, What time), `web/tests/integration/clocks.test.tsx` (**new**), `PlayScreen.test.tsx`.
- `web/tests/visual/baselines/`: six new shots (Clock hours, Clock hours on a phone, What time; light and dark). No existing shot changed.
- `README.md`, `AGENTS.md` (26 practice and 25 transfer kinds), `docs/content.md` ("Telling the time", the transfer table), `docs/implementation-plan.md` (item 21), `docs/progress.md`.

**Next waits for the answer to be said (0.32.1, branch `claude/project-thread-o5ape5`)**
Asked for: "the voice after a question is cut off - i think the countdown is taking priority but the delay should be greatest of countdown and time to say post question speach". Next's 3-2-1 moved on when it ran out, and the next round's prompt cut off the cheer, a letter's name and sound, or the miss reveal. Now the round moves on when both the count and the speech have ended. Needs strata-react 2.1.11 (`useSpeaking`, `useCountdown`'s `hold`).

- `web/src/screens/PlayScreen.tsx`: `RoundHeader` passes `hold: useSpeaking()` to `useCountdown`, so the count stays on 1 while anything is being said; a tap on Next still moves on at once.
- `web/tests/integration/PlayScreen.test.tsx`: the count runs out while the cheer is still being said, waits on 1, and plays the next round once it ends.
- `web/package.json`, `web/package-lock.json`: strata-react `^2.1.11`.
- `pyproject.toml`, `uv.lock`: 0.32.1.
- `docs/implementation-plan.md`: item 14 says so.

**Days and months merged with main: 0.32.0 and policy `utility@15` (branch `claude/project-thread-buqv4i`)**
Main took 0.30.0 and 0.31.0 (slow answers and breathers, `utility@13`; learned weights, `utility@14`) while this work was in review, keeping 0.29.0 and `utility@12` for it. Both have shipped without the days and months kinds, so those kinds come with the next numbers instead. No decision was ever made by `utility@12`.

- `pyproject.toml`, `uv.lock`: 0.32.0.
- `src/flashtap/engine/policy.py`: version 15 adds the days and months kinds (`TIME_FROM`, `SKILLS_SINCE[15]`, `OFFERS["utility@15"]`, docstring item 15); `utility@7` to `@14` weigh none of them (`_TO_14`, was `_TO_11`); the note on 13 says 12 was never used.
- `tests/unit/test_engine.py`, `test_server.py`, `test_learned.py`: the kept versions, the session's policy and the skills each version is remade without, for 15.
- `AGENTS.md`, `docs/implementation-plan.md` (item 20, after main's 18 and 19), `docs/progress.md`, `docs/content.md` and the code comments: 0.32.0 and `utility@15` where they said 0.29.0 and `utility@12`.

**strata-react 2.1.10, and steady screenshots for rounds read aloud (0.32.0, branch `claude/project-thread-buqv4i`)**
The reading-aloud work needed strata-react's `ReadAlong`, `useReadAloud` and the grids' captions, hover and `reading` (strata-react #429), now released as 2.1.10. Against it, some Play screenshots showed the first tile lit on one run and not on the next: the reading starts when the prompt has been said, and a silent clip or the browser's voice ends at a different moment on every run.

- `web/package.json`, `web/package-lock.json`: strata-react `^2.1.10`, which replaces the local build these changes were tested on.
- `web/.storybook/preview.tsx`: under Playwright (`navigator.webdriver`), clips never finish playing and the browser's voice says nothing, so every shot is the round as it opens. This is a stand-in until strata-visual does it (strata-react#431). Storybook in a person's browser still speaks.
- `web/tests/visual/baselines/`: Missing number (light, dark), Missing day (light, dark) and Days in order on a phone (light) redrawn without a tile or gap lit for reading. The earlier baselines had caught the reading mid-way.
- `docs/implementation-plan.md`: names the stand-in.

**The voice sweep back under CI's timeout (0.32.0, branch `claude/project-thread-buqv4i`)**
The new cue steps made `voice.lines()`, swept once cold in each test process, run past the 300 s per-test timeout on the Windows unit job with coverage (`test_jobs.py`). The lines it finds are unchanged (4,971, compared before and after).

- `src/flashtap/voice.py`: `sweep` sweeps steps that share a number of choices and `top` once, since a step's cue and timing change what is drawn, never what is said; the day and month kinds use `DATE_SEEDS` (300) in place of 1,200 and 6,000 seeds, as each says every line within 50. Locally the sweep takes 100 s, down from 122 s (106 s before the cue steps).

**Rounds a learner who cannot read can play: day and month cues, tiles read aloud, runs read a part at a time, first-sound words (0.32.0, branch `claude/project-thread-buqv4i`)**

Asked: can months have their number and a picture of the season or a holiday as well as the name, taken away as the steps get harder; the same for a day with its number; and since speaking the names means reading is not needed, say each answer on mouse over and once at the start in turn, lit as it is said, and do the same wherever reading may be needed. Then: read Missing number's run as part of the question, each part lit in turn, "missing" for the question mark, which stays lit and pulsing; and for the first-sound pictures, the word under each picture and the words said at first, falling away with difficulty (the owner chose: the printed word goes first, the speech last). Only the day and month tiles are words to read: every other tile is a picture, a numeral or a letter, and where a letter is the tile (Sounds, First sounds) hearing it would give the answer away. Needs strata-react's `renderCaption`, `onHover`, `reading` and `useReadAloud` (the release after 2.1.8).

- `src/flashtap/mechanics.py`: `caption` on `Option` and `Piece` (a line under the picture, empty for none); `read_aloud` on `Round`.
- `src/flashtap/kinds/dates.py`: `MONTH_PICTURES` (one each, all different), `CUE_NONE`, `CUE_NUMBER`, `CUE_PICTURE` and `cue(body, level)`, which draws each tile with its cue (None, a round by hand: every cue); a missed day or month says "The right one was Monday." (the general sentence made "the Monday" of it).
- `src/flashtap/rounds.py`: `Level.cue`; `Template.cue` (applied after the build) and `Template.read_aloud`; `_dates` names a step's cue ("Monday to Friday, with numbers"). The practice kinds' steps gain cue steps first (Days in order 6 steps, Missing day 5, Tomorrow 5, Months in order 7, Missing month 6); every day and month kind is `read_aloud`. Versions stay 1: 0.32.0 is not released.
- `src/flashtap/kinds/__init__.py`, `src/flashtap/mechanics.py`: `run` on `Body` and `Round` (`show`'s parts, "?" the gap); `read_aloud` and `say_on_hover` on `Body`; `say_on_hover` on `Round`; `WORDS_ON_HOVER`, `WORDS_SAID`, `WORDS_SHOWN` and `words(body, level)`, the first-sound pictures' word cues.
- `src/flashtap/kinds/choose.py`: Missing number gives its `run`. `src/flashtap/kinds/dates.py`: Missing day and month give theirs, and their `say` is the question alone (the run had been said in it with "something" for the gap; Play now reads it).
- `src/flashtap/rounds.py`: Same first sound version 2 (steps 2 and 3 with words shown and said, 3 with words said, 4 said on hover) and Sort by sound version 3 (4 shown and said, 4 and 5 said, 6 on hover), each with `cue=kinds.words`.
- `src/flashtap/voice.py`: `RUN_GAP_SAID` ("missing"); a run's parts and the words of a round read aloud or said on hover are lines, so the voice build makes "missing", "Monday" and "second".
- `web/src/screens/PlayScreen.tsx`: `Board` notes when the prompt has been said; `useTileReading` reads the tiles once in turn after it (strata-react's `useReadAloud`), says a tile on hover from then on (so a resting mouse cannot cut the prompt off), and stops for good at the first tap, move or hover; `Choose` and `Arrange` pass captions, hover and the tile being read to `ChoiceGrid` and `PlaceBoard`.
- `web/src/screens/PlayScreen.tsx` (later the same day): `useTileReading` became `useReading`, one `useReadAloud` through the run and then the tiles; `Show` draws a run as strata-react's `ReadAlong` (the part being said lit, then the gap lit and pulsing until the answer, a tap to hear it again); hover follows `say_on_hover`; a place drawn as a letter is not said on hover (a letter's name is not its sound). `web/src/play.ts`: `RUN_GAP_SAID`, `runSaid`.
- `web/src/voice.ts`: `say(text, onEnd)`.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated. `web/src/mocks/fixtures.ts`: `caption` and `read_aloud` on every round; the ten day and month rounds printed again.
- Tests: `tests/unit/test_rounds.py` (cues by step and never back, by hand and transfer, month pictures all different, only word and first-sound tiles read, the reveal, Missing's run, first-sound word cues by step); `tests/unit/test_voice.py` (the words read are lines, "missing" the same in play.ts); `web/tests/integration/read-aloud.test.tsx` (**new**: read in turn and stopped by a tap, hover after the prompt and never a touch, a day's number, a month's picture and "1 January", places on hover, a picture round never read, Missing number's run part by part with the gap left lit, Sort by sound's words read and its letters not); `web/tests/integration/PlayScreen.test.tsx`: the runs are now buttons named as they are said.
- `docs/content.md`: the steps and the cues.

**Days of the week and months of the year (0.32.0, branch `claude/project-thread-buqv4i`)**

Asked: are there rounds on the days of the week, the months, yesterday and tomorrow, and the time and clocks? There were none. The owner chose days and months first, then a clock face in strata-react and clock rounds after it. Policy `utility@15`.

- `src/flashtap/packs/time.toml` (**new**, `maths.time` version 1): strand `maths.time`, five skills (days in order, the day before and after, yesterday and tomorrow, months in order, the month before and after), their `src.flashtap_judgement` edges, and the misconception `maths.time.misconception.yesterday_tomorrow`.
- `src/flashtap/packs/curriculum-uk-ks1.toml` (**new**, `curriculum.uk_ks1` version 1): source `src.nc_maths_2013` (the mathematics programme of study, September 2013), stage `ks1`, six key stage 1 statements on time; the two on days and months mapped, the four on clocks set aside until the clock rounds.
- `src/flashtap/kinds/dates.py` (**new**): Days in order, Missing day, Tomorrow, Months in order and Missing month, and the transfer kinds First day, Day after, Today, First month and Month after. A step's `top` is where a run may start (Monday or January first, then anywhere, round the end); Tomorrow asks only for tomorrow at its first two steps. No round reads the real date.
- `src/flashtap/mechanics.py`: the ten new `Mode`s. `src/flashtap/rounds.py`: their templates, steps and pictures; `Template.most`, the most options a choose kind can lay out (7 for a day kind, since the week has seven days); `Level.top`'s meaning for the date kinds.
- `src/flashtap/distractors.py`: `near_in_order`, `other_side`, `given`. `src/flashtap/mistakes.py`: the other side of today in Tomorrow or Today shows `yesterday_tomorrow`; Tomorrow probes it from step 0.
- `src/flashtap/engine/policy.py`: version 12 weighs the new kinds (`TIME_KINDS`, `OFFERS`) and keeps each until the first words and Missing number are shown (`TIME_WAITS`), a scheduler rule like `FIRST_WORDS`, not an edge; `SKILLS_SINCE[12]`, so a decision of `utility@11` or before is remade on the graph without the new skills and replays exactly.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated (the new modes). `web/src/mocks/fixtures.ts`: a round of each new kind, from `flashtap round --mode <kind> --choices 4 --seed 2 --json`, and their modes and content. `web/src/api.ts`: the five practice kinds join `MODES` (Play's list). `web/src/screens/PlayScreen.tsx`: their names; a run of words shown above the tiles (Missing day's "Friday, Saturday, ?, Monday") is drawn as a title, as at the picture step it filled the screen three lines deep (`web/src/play.ts` `isWordRun`). Day and month names on tiles fit their tile from strata-react 2.1.8 (word pictures made smaller by their length; strata-react PR, linked in the PR). `web/stories/play.stories.tsx`: Days in order (wide and phone), Missing day, Tomorrow (wide and phone).
- Tests: `tests/unit/test_rounds.py` (runs start where the step says and go round the end; the gap's neighbours offered; Tomorrow asks only tomorrow first and always offers yesterday as the trap; Today, Day after, Month after, First day and month; seven tiles at most), `tests/unit/test_engine.py` (each version's kinds; the time kinds wait on the first words, Missing number and each other; open after Missing number for an all-right learner, the week before the year), `tests/unit/test_server.py`, `tests/unit/test_cli.py`, `tests/integration/test_cli_end_to_end.py` (the counts of modes, packs and objectives; `utility@15`).
- Web tests: `tests/integration/PlayScreen.test.tsx` (Play's list; a Tomorrow round answered; a Missing day run drawn as a title), `tests/unit/logic.test.ts` (`isWordRun`).
- Baselines: the five new Play stories, light and dark.
- `pyproject.toml`, `uv.lock`: 0.32.0 (0.28.0 is the open Check-waits PR). `README.md`, `AGENTS.md` (the counts of kinds), `docs/content.md` ("Days and months", the transfer table, the files), `docs/implementation-plan.md` (item 18), `docs/progress.md`.
**A learned model for which round comes next (0.31.0, branch `claude/project-thread-k08okr`, on #75)**
Asked for: "Need a model basically for which Qs get asked each time taking loads of features into account and predicting what's best for overall learning progress." Real answers are still few, so the model starts from the hand-set weights, moves from them only as far as the evidence says, and is served only once an offline check and a play-off on simulated learners both say it does better; until then every session plays the hand-set weights, as `utility@13` did. Design and results: `docs/learned-policy.md`. Built on #75 (`utility@13`), so it merges after it.

- `src/flashtap/engine/features.py` (**new**): the 28 features of a candidate (`HAND`, the hand-set learning terms; `EXTRA`, 21 more; `STATE`, the ones every candidate of a decision shares), `Learned` (a fit's id and weights, as a session carries it), `prior`, `score`.
- `src/flashtap/engine/learned.py` (**new**): progress (the sum of every skill's estimate, from the learner's own answers, over the round and the 9 answers after it); `rows_of`/`rows_from` read every decision the engine made (remade by `replay.remake` for its features, left out unless it remakes exactly); `fit` (ridge towards the hand-set weights scaled to progress, the hand-set learning terms held, features centred within each decision); `check` (doubly robust, IPS and SNIPS on the latest 30%, a bootstrap lower bound by session, effective decisions); `make` (fit, check, refit on all if passed, with a reason either way); `write`, `read`, `serving` (`engine-fit.json` beside the settings).
- `src/flashtap/engine/policy.py`: version 14; `Config.fit`; with a fit the learning terms are its weights times the features, enjoyment, frustration and repetition as set; `decide(seen=)` hands back every candidate's features and changes nothing; with no fit the sum is the same expression as before, so 13 replays to the last digit; item 14 in the docstring.
- `src/flashtap/engine/replay.py`: `remake(seen=)`.
- `src/flashtap/engine/simulate.py`: `play(fit=, trace=)`; `Trace` (each round's candidates, features and the skills truly known); `learned_report` (fit from one group, the offline check, a play-off on a fresh group; `proxy=False` fits to the skills truly learnt); `playoff`; `guard` (a fit that passed its check is refused if simulated learners learn less with it).
- `src/flashtap/server/app.py`: a new engine session takes the served fit into its settings.
- `src/flashtap/jobs.py`: `engine_fit`, queued at every server start, writes the fit and returns whether it is served and why.
- `src/flashtap/cli.py`: `flashtap engine fit [--horizon] [--strength] [--write] [--json]`, `flashtap engine learn [--learners] [--sessions] [--seed] [--horizon] [--strength] [--truth] [--json]`.
- `pyproject.toml`, `uv.lock`: 0.31.0; `learned.py` may use a seeded `random.Random` (S311), as policy and simulate do. `web/openapi.json`, `web/src/api.generated.ts`: regenerated (`Config.fit`, `Learned`, `utility@14`).
- `docs/learned-policy.md` (**new**): what is predicted, the model, the two checks, where it runs, and the simulated results (the default fit learns 0.1 to 0.25 skills more than the hand-set weights of about 4 learnt; the lower-bound check refused it, the gain check passes it on one seed of two; fits that passed the check with a one-answer horizon learnt less, which is why the play-off is there). `docs/implementation-plan.md`: item 19; item 18's "not started" now points at it. `AGENTS.md`, `README.md`, `docs/overview.md`: the new commands and module.
- Codex on #76: a row keeps each candidate's utility less the learning terms its own decision weighed (`Row.rests`: the hand-set ones, or its session's fit), so a check on decisions made under an earlier fit swaps that fit out for the new one as the live policy would, instead of adding the new one on top of it; and a decision is read only if it remakes exactly in every field and candidate (`replay.remade_exactly`, the comparison `replay` makes), not just its kind, seed and step, so a pack change that moved its chances leaves it out.
- The owner chose (2026-11-29) to use a fit on its likely gain: the offline check passes when the estimated gain is above zero, not its bootstrap lower bound, which is still reported; the play-off still follows. `docs/learned-policy.md`'s table says which simulated fits that serves.
- Tests: `tests/unit/test_learned.py` (**new**, ledger row in `tests/unit/README.md`). `tests/unit/test_engine.py`: 14 among the kept policies. `tests/unit/test_server.py`: the policy id and `fit` in the session's settings. `tests/unit/test_jobs.py`: the fit is queued at start.

**Slow answers ease the step, and every run mixes in easier rounds (0.30.0, branch `claude/project-thread-yts352`)**
Asked for: "time taken to answer is strongest clue I think, so use that to ease back on those where very slow (although consider data - if similar ones answered quick before then maybe more a clue of lazy!). Each round should have a mixture of difficulties, important to avoid scenario where all feel challenging"; then that "why this round" should say so ("say user had some hard ones and this is know easier to balance out"), not just that it was picked at random. A "round" in the owner's words is the run of questions. Policy `utility@13`: 12 is the open days-and-months change (#74), so whichever lands second keeps its own number and no decision is ever logged under a number that means two things.

- `src/flashtap/engine/model.py`: `Knowledge.pace` judges a right first answer at a step against the learner's own median on the kind (the same step's times once there are `TIMED` = 3, else the easier steps'): under 1.75× climbs, 1.75× holds, 2.5× eases a step as a miss does, unless they have `PROVEN` = 2 quick right answers at that step or harder (held once as attention; a second very slow one in a row eases); a pause (over `fluency.AWAY`) holds and is not kept. `Knowledge.times` keeps the latest 12 per kind. An eased answer counts as hard in the struggle window. `Stair.climb` takes the pace; `Stair.dawdled`, `Stair.slowed`; `Params.slow`, `very_slow`; `CALM_STAIR` (and `SLOW_STAIR`, `QUICK_STAIR`) turn timing off for replays, typed as `StairParams`. The docstring says speed moves the step, never an estimate.
- `src/flashtap/engine/policy.py`: `Past.eased` and `Past.breather`: the session's first round (`warm_up`) and any round after `MIX` = 2 stretches in a row (`breather`) is laid out a step below every stair, without the `ahead` bonus; `Logged.eased` (a breather, eased, a known skill, or the easiest step); `Why.SLOWER` (`eased_after_slow`), `Why.BREATHER`, `Why.WARM_UP` with their sentences ("The last two rounds were hard ones, so this one is a step easier, to balance them out: ..."), which take the place of "Not the top pick" on a breather; `Candidate.breather`, `slowed`; `MIX_FROM`; version 13.
- `src/flashtap/engine/replay.py`: `past_of` gives each decision which earlier rounds were easy; `remake` folds with the decision's `Policy.params` (decisions of 10 to 12 with `CALM_STAIR`).
- `src/flashtap/engine/simulate.py`: simulated sessions are mixed as real ones are, and each policy is scored with its own staircase (`Policy.params`, which replay uses too; Codex on #75 found `utility@11` had been scored with timing on). Over 3 seeds of 120 learners and 6 sessions, skills learnt 13.71 against `utility@11`'s 13.76, share right 65.1% against 64.7%. Simulated times are a random 3 to 14 s, so a 14 s answer after quick ones can be held or eased there too.
- `pyproject.toml`, `uv.lock`: 0.30.0. `web/openapi.json`, `web/src/api.generated.ts`: regenerated (the new codes and candidate fields, `utility@13`).
- Tests: `tests/unit/test_slow.py` (**new**: each pace and its reference, attention once then difficulty, pauses, misses, timing off before 13, the stair at another step; the eased round's words; each version's staircase; breathers' cadence, step, words and missing bonus, none at the bottom step or after misses, none before 13; a real-database session with slow answers that is never three stretches running and replays exactly). `tests/unit/test_engine.py`: three stair tests start a session one easy round in (`going`), the kept policies. `tests/unit/test_server.py`: the policy id. `tests/unit/README.md`: the ledger row.

## 2026-11-28

**Check waits for every piece where the answer count is set (0.28.0, branch `claude/project-thread-ykwfvs`)**
Asked for: "where a set number of answers are needed (ie match each X to their Y) then grey out the check button until all are done. Only show the check button as green and enabled from the start where the number of matches / clicks is unknown / part of the challenge." The rule is the round's own: when the places hold exactly as many as there are pieces (order, capitals, twins, first sounds, sort sounds) every piece has a place, so the Check is greyed until the pile is empty; where some pieces stay out (give a number, number card, colour, shape and letter boxes) how many is the challenge, so the Check is ready from the start, empty basket included. Before, every placing round greyed it only until the first piece was placed. The greying is strata-react's (`PlaceBoard` `check.untilPlaced`, strata-react #422).

- `web/src/screens/PlayScreen.tsx`: `everyPiece` (the places' `holds` add up to the pieces) passed as `check.untilPlaced`; `disabled: !placed` gone; the opening comment says when the Check waits.
- `web/package.json`, `web/package-lock.json`: strata-react ^2.1.7 (`check.untilPlaced`).
- `pyproject.toml`, `uv.lock`: 0.28.0.
- `web/tests/integration/PlayScreen.test.tsx`: an order's Check stays greyed until the fourth number is in, and again when a number is bumped back to the pile; a basket's is ready from the start; the order, capitals, first-check and score tests place every piece before checking.
- `web/strata-visual.config.ts`: the order's checked state places all four numbers (first and fourth right), then picks 4 up again.
- Baselines: `order--checked--*` (all four placed and marked), `give--default--*` and `screens-play--give-a-number--*` (the Check green from the start); nothing else moved.

**Take strata-python 0.2.28's bounded Postgres pool (branch `claude/project-thread-vxhse0`)**
strata-python 0.2.28 (PR #97) bounds every Postgres pool (2 idle, 30 at most, a 10 s wait) and has the shared server end a session left idle in a transaction for 2 min, after the reels People tab ran the server out of connections. The owner asked for every app on the shared database to take the same pool and the same database-free file links. Audited for a transaction held across slow work or a file route that looks each file up: none here, as every route reads and writes in one short request and nothing calls a service while a session is open.

- `pyproject.toml`, `uv.lock`: `strata-python[db]>=0.2.28,<0.3` (locked at 0.2.29).
**Longer runs when going well (0.27.0, branch `claude/project-thread-l80air`)**

Asked for: variable-length rounds: if the player gets most right and quickly, extend the round (up to 2×), else keep its length; self-adjusting, from the median time per answer and the average correctness per round. A round in the code is one question, so what stretches is the run of them: to the next regular break and to the session's end. Policy `utility@11`.

- `src/flashtap/engine/pace.py` (**new**): `usual` (the learner's median time to a first answer over their latest 60, and the average share right of their latest 10 earlier sessions; none before 3), `stretch` (1 to 2: the two ratios multiplied, only when neither is worse), `length`.
- `src/flashtap/engine/policy.py`: `Past.seconds`, `Past.usual`, `Past.stretch`; `decide` plays a run past `break_every` and `max_rounds` while it stays better than usual, up to twice, rechecked every round; `Why.LONGER` (`longer_run`) on those rounds and on the break or end that stops them, with its sentence; the end's sentence names the set length ("A session is 20 rounds at most."). Version 11; `utility@10` replays unchanged.
- `src/flashtap/engine/replay.py`: `past_of` gives each decision the answers' times and the usual from the log as it stood, so sessions and replays see the same.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated (`longer_run`, `utility@11`).
- Tests: `tests/unit/test_pace.py` (**new**: the usual, its windows and what it leaves out; stretching both ways; the policy's breaks and end, the frustration break and minutes untouched, `utility@10` unchanged; a session on a real database that runs twice as long and replays exactly). `tests/unit/test_engine.py`, `tests/unit/test_server.py`: the new policy id.
- Baselines: the Settings › Sessions shots (`screens-settings--sessions--*`, `settings--sessions--{wide,phone}--*`, light and dark) show the two longer hints; nothing else moved.
- `pyproject.toml`, `uv.lock`: 0.27.0. `src/flashtap/settings.py`, `web/src/screens/SettingsScreen.tsx`: the session settings say they are set lengths that a run going well can stretch. `docs/implementation-plan.md`, `docs/progress.md`, `tests/unit/README.md`.

**Placing rounds never start in the answer's order (0.26.0, branch `claude/project-thread-2x82zc`)**

Asked for: for "put X on its twin" or "put in the right order", anything with N pieces and N places, the pile must not already be in the order of the answer; a random shuffle can land there, so roll again when it does. Measured before the change over every step of every placing kind: a two-pair round (Animal, Colour, Shape, Letter and Number twins, Capitals, First sounds) started solved half the time, and about a quarter of all twins rounds did. Fixed on the server, where the pile's order is made, so it holds for every kind at once and stays a function of the seed.

- `src/flashtap/mechanics.py`: `looks_solved(pieces, places)`, whether the pile read across already goes to the places in their order (each piece read as its place's index, a piece no place takes after them all; a single place, a basket or a box, has no order to give away). `unsolved(rng, pieces, places)` reshuffles until it does not, and draws nothing from `rng` for a pile that was fine. `check` refuses a round that looks solved, so the 1,000-seed suite guards it.
- `src/flashtap/rounds.py`: `generate` passes every round's pieces through `unsolved` with the round's own generator. Only seeds that gave the answer away change, but those do, so Order, Capitals, Sort by sound, First sounds, Colour, Shape, Letter and Number twins are template version 2 and Animal twins version 3; rounds made at the earlier versions are no longer rebuilt. Give a number, Number card and the three boxes never change (one place).
- `web/src/mocks/fixtures.ts`: those rounds at their new versions; the Sort by sound and Shape twins fixtures, which were themselves laid out solved, in the order the server now gives. Baselines: `screens-play--sort-by-sound` (the pile's order).
- Tests: `tests/unit/test_rounds.py` (what looks solved, for pairs, order, groups, stray pieces and one place; `unsolved` leaves a fine pile and its generator alone; every step of every placing kind over 300 seeds; the check refuses a solved pile).
- `pyproject.toml`, `uv.lock`: 0.26.0. `docs/progress.md`.

**The board stays still in every round (0.25.0, branch `claude/project-thread-2pu7aw`)**

Asked for: for all rounds and kinds, the board should stay constant and only the pieces move. Measured tap by tap over every kind (rectangles of every tile, gap, pile and place, iPad and phone viewports, the real server): the pile and places were already still. What moved was "That’s right." and Next appearing above the board when a round ended (about 86 px down, every kind), the "Picked up" word making a held piece 9 px taller, and the Check going at the end of a placing round; the last two are fixed in strata-react #419 (2.1.6). Re-measured with this: only the pieces move.

- `web/src/screens/PlayScreen.tsx`: `RoundHeader` always passes its finding, `hidden` while the round is played (strata-react's `PageHeader` holds its room, invisible and inert), so the board no longer drops when a round ends; Next is keyed by the outcome so it mounts, and takes focus, only then.
- `web/package.json`, `web/package-lock.json`: strata-react `^2.1.6`.
- `web/tests/integration/PlayScreen.test.tsx`: the finding's room is held while playing and shown once right; the Quick look test asks for no Next instead of no "That’s right." text (the text is there, hidden).
- Baselines: every play screen and route caught while a round is being played (`screens-play--*` stories, `play--ready`, `play--wrong`, `break--ready`, `counting--default`, `give--default`, `order--checked`, wide and phone, light and dark) now show the empty room under the title where "That’s right." and Next will go, so the tiles sit lower by that much; the states after a round ends are unchanged.
- `pyproject.toml`, `uv.lock`: 0.25.0. `docs/progress.md`.

**Placing rounds: a tap lands at once (0.24.0, branch `claude/project-thread-2pu7aw`)**

Asked for: "click to put in basket" waited a good couple of seconds, so learners doubted they had tapped; it must be instantly responsive. Measured in Chromium against the real server (iPad viewport): the tap changed state at once, but the place board then took 1-4 s to lay out after every tap, and up to a second on every beckon pulse, growing as the basket filled; not the animations, audio or network. The cause was in strata-react's `PlaceBoard` (each piece is a size container and square, in grids that stretched it; every stretch re-ran its container query, once more per grid around the board, and the play screen has five), fixed there in #418 (2.1.5). After it a tap lands in 20-40 ms with the CPU slowed 4×. The one-tap rounds (`ChoiceGrid`) were never affected: under 5 ms a layout.

- `web/package.json`, `web/package-lock.json`: strata-react `^2.1.5`.
- `pyproject.toml`, `uv.lock`: 0.24.0. `docs/progress.md`.

**Sounds: the sound three times, in three words, and again on the big speaker (0.23.0, branch `claude/project-thread-i4drfo`)**

Asked for: on "match the sound to letters", tapping the big speaker should replay the sound, and the prompt should use the sound in a word ("find the sound ooo as in smooth, click the sound oooo"). Then: a consonant on its own is very quick and hard to catch from text to speech, and recording them all is too much, so repeat it, use it in words, and play just the sound on demand; a sound means more inside a word, so give a few examples for each. The tappable picture is strata-react's new `SayPicture` (strata-react #416, released as 2.1.4).

- `src/flashtap/kinds/choose.py`: `sounds` says "Find the sound /b/ /b/ /b/, as in bus, bat and bed. Tap the sound /b/." and sets `hear` to the sound alone. Sounds is template version 2.
- `src/flashtap/content/model.py`: `GPC.examples`, more words a sound is heard in, and `GPC.words` (the example first); every word must be spelt with the GPC's letters. `src/flashtap/packs/phonics-letters-and-sounds.toml`: two more words for each of the 51 GPCs (three in all), version 2. Every round carries this pack's version, so rounds made before are no longer rebuilt (docs/content.md).
- `src/flashtap/mechanics.py`: `Round.hear`, what the big picture of a heard round says when tapped (empty: `say` again). `src/flashtap/kinds/__init__.py`, `src/flashtap/rounds.py`: carried through. `web/openapi.json`, `web/src/api.generated.ts`: regenerated.
- `web/src/screens/PlayScreen.tsx`: the big picture of every heard round (Listen, Sounds, Hear and find) is a `SayPicture` named "Hear: …": Sounds says just its sound on each tap, the others their prompt again.
- `web/src/voice.ts`: `partsOf` plays a sound said again at once from its clip each time, but when the browser has to say the sentence (a line has no clip) it describes the sound once, not three times.
- `web/src/mocks/fixtures.ts`: every round has `hear`; the phonics pack at version 2; the Sounds round at version 2 with its new words. `web/tests/fixtures/voice-segments.json`: the new sentence.
- Tests: `tests/unit/test_voice.py` (the sound three times, its three words, once more, and `hear`; the letters still never said), `tests/unit/test_content.py` (three words per sound, each spelt with its letters), `web/tests/unit/voice.test.ts` (a repeated sound), `web/tests/integration/PlayScreen.test.tsx` (every clip in order, the speaker plays the sound alone on each tap, the browser's sentence).
- `web/package.json`, `web/package-lock.json`: strata-react ^2.1.4 (`SayPicture`).
- `pyproject.toml`, `uv.lock`: 0.23.0. `docs/content.md`, `docs/progress.md`.

**Same letter says the letter's name and sound in the question and the answer (0.22.0, branch `claude/project-thread-v5edv6`)**

Asked for: for "pick the matching letter" it should say the letter, both name and sound, in the question and in the answer or confirmation. The letter is written as itself, since Kokoro's spelling-to-sound step (espeak-ng) reads a lone letter as its name, "a" included (docs/progress.md).

- `src/flashtap/kinds/starter.py`: `same_letter` says "Find the same letter: b, /b/.", "Yes! That's b, /b/." on the right tile, "No, that's d, /d/." on a wrong one, and "The right one was b, /b/." on a miss; `_sound`, a letter's sound from the phonics inventory. What is printed ("Find the same letter.") does not change.
- `src/flashtap/rounds.py`: Same letter is template version 2 (the same seed says other words); version 1 is no longer kept.
- `src/flashtap/mechanics.py`: `Option.reveal`, the sentence said on a miss to say where the answer was; empty keeps "The right one was the cow.". `web/openapi.json`, `web/src/api.generated.ts`: regenerated.
- `web/src/play.ts`: `feedback` says the right option's `reveal` on a miss when it has one. `src/flashtap/voice.py`: the clips made for a round include its `reveal`.
- `web/src/mocks/fixtures.ts`: the Same letter round at version 2; every option carries `reveal` (empty but there).
- `tests/integration/test_jobs.py`: waits up to 300 s for the voice build's first clips (was 120 s). The build first sweeps every template for its lines, which takes about 120 s on CI's Windows runner, and the 98 new lines pushed it over.
- Tests: `tests/unit/test_rounds.py` (Same letter says the name and the sound when asked, answered, tapped wrong and missed, and the voice cuts it into the letter's line and its sound), `web/tests/unit/logic.test.ts` (a missed Same letter says where the answer was in its own words).
- `pyproject.toml`, `uv.lock`: 0.22.0. `docs/content.md` (First steps), `docs/progress.md`.

**Quick look: a 3-2-1, a timer, the pictures again after a miss, and a look again; the climb slows while a learner is struggling (0.21.0, branch `claude/project-thread-i0c2vh`)**

Asked for: on "How many did you see?", count down 3 2 1 before the pictures, show a timer until they disappear, show them again (timed) after every wrong answer, and offer a one-tap "free retry" that disappears once used, with the time shown and the retries as difficulty the engine sets from success. Then: difficulty ramps up slightly too fast; take an overall failure rate into account, so struggling in one area slows the increase in the others. The countdown and timer are strata-react's new `Glimpse` (strata-react #411); this waits on its release.

- `src/flashtap/rounds.py`: `Level.exposure_ms` and `Level.peeks`; `QUICK_LOOK_STEPS`, six steps from (numbers to 3, 3 tiles, 3 seconds, 2 looks again) to (numbers to 5, 6 tiles, 1 second, none), said in the engine's reasons; Quick look and Quick dots are version 2 (rounds made at version 1 are no longer rebuilt). `generate` takes a step's time and looks again over the body's.
- `src/flashtap/mechanics.py`: `Round.peeks` (looks again; 0 by default), refused on anything but a brief exposure. `src/flashtap/kinds/__init__.py`: `Body.peeks`. `src/flashtap/kinds/choose.py`: a quick look played by hand allows one look again (`QUICK_LOOK_PEEKS`) and still shows 1.5 s.
- `src/flashtap/engine/model.py`: `Params.calm` (8) and `Knowledge.recent`, the last eight first answers at a step over every kind; `Knowledge.struggling` is 1 once a quarter were missed and 2 once half were (after at least four), and `Knowledge.up` adds it to the right answers in a row a stair needs to step up. A miss still steps down at once. `QUICK_STAIR` is `utility@9`'s rule, and `SLOW_STAIR` now turns it off too.
- `src/flashtap/engine/policy.py`: `utility@10` (`CALM_FROM`). `src/flashtap/engine/replay.py`: decisions of `utility@9` are remade with `QUICK_STAIR`; the list of kept policies sorts by version number (`utility@10` after `utility@9`).
- `web/src/screens/PlayScreen.tsx`: a quick look is a `Glimpse`: 3, 2, 1, the pictures for the round's time with a bar emptying under them, then gone with their room kept; shown again after each wrong tap while the round is playing (`again`), and the round's `peeks` on a Look again button that goes once used and is taken away when the round ends. `LookCount` (3) lets a story leave the count out. `useCountdown` comes from strata-react (it was here).
- `web/package.json`, `web/package-lock.json`: strata-react `^2.1.3` (Glimpse, useCountdown). `web/openapi.json`, `web/src/api.generated.ts`: `Round.peeks`, the policy id. `web/src/mocks/fixtures.ts`: every round has `peeks`; Quick look and Quick dots are version 2. `web/stories/play.stories.tsx`: the Quick look stories show no count. Baselines: `screens-play--quick-look*` (the pictures with the time bar; a large Look again where they were).
- Tests: `tests/unit/test_rounds.py` (each step's time and looks again, the hand-played default, `check` refuses looks again elsewhere), `tests/unit/test_engine.py` (struggling in Missing slows Counting's climb and it speeds up again as right answers come; `utility@9` replays without it; the kept list), `tests/unit/test_server.py` (policy id); `web/tests/integration/PlayScreen.test.tsx` (the count, the pictures gone with their room kept, shown again after a wrong tap, Look again once).
- Review of #64 (Codex): a quick look takes no answer until its pictures have shown once (a tap in the first 3-2-1 was a guess counted as a first answer), and its tiles do not pulse until then (`PlayScreen.tsx`, `onLook`). Replay reports a decision that served or offered a round of a template version no longer kept (Quick look version 1) instead of remaking it (`engine/replay.py`); one that only weighed it among its candidates is remade and differs in its candidates. `replay.py`: a local name no longer shadows `policy.kept`.
- `pyproject.toml`, `uv.lock`: 0.21.0 (0.20.0 is the placing-round change, #65). `docs/implementation-plan.md` (item 16), `docs/progress.md`, `docs/overview.md`.

**Placing rounds: drag, one tap for the basket, a blue "picked up", nothing moving, a big Check (0.20.0, branch `claude/project-thread-vijkfa`)**

Asked for: on the "do X then check" rounds a much bigger Check with a tick either side; drag and drop as well as taps; "picked up" far more visible, a blue border on the piece and the same on where it can go; for the basket, a tap to put a picture in and a tap to take it out (a big X on hover); pictures keep their places in the pile with a gap where one is missing, so nothing reorders or resizes; in an order, a number put on top of another sends that one back; all of it in strata-react where it can be. Built there (strata-react PR #409, released as 2.1.2: `PlaceBoard` `limit`, `check`, drag, gaps, room for all a place can hold, a lone basket across the row; `Button size="lg"`); Flashtap passes props.

- `web/src/screens/PlayScreen.tsx`: `Arrange` gives `PlaceBoard` its `check` (the big Check, in place of the Button under the board) and a `limit` of each place's `holds` for orders and capitals (a basket or a sound group takes any number, since too many is an answer to check); the opening comment says how a placing round is answered now.
- `web/package.json`, `web/package-lock.json`: strata-react ^2.1.2.
- `web/tests/integration/PlayScreen.test.tsx`: the basket rounds tap a duck in and out; **new** test of a number put on top of another in an order.
- `web/tests/visual/baselines/`: the placing rounds' shots moved (`screens-play--{give-a-number,order,capitals,sort-by-sound}`, `give--default`, `order--checked`, light and dark): the gaps, the big Check, the room in each place, the blue held ring. Written with Chromium build 1243 here (Playwright 1.65 wants 1254); every other shot matched on it.
- `pyproject.toml`, `uv.lock`: 0.20.0. `docs/implementation-plan.md`: the board takes a drag as well as taps.

## 2026-11-27

**Ramping up on every right answer (0.19.0, branch `claude/project-thread-85zcg6`)**

Asked for: difficulty should "ramp far more aggressively", stepping up every time an answer is right, so it quickly finds a learner's current level.

- `src/flashtap/engine/model.py`: the stair's thresholds move into `Params` (`up`, `down`), now 1 and 1: every right first answer steps a kind up, every miss steps it down. `SLOW_STAIR` (3 up, 2 down) is the old rule; `UP`, `DOWN` removed.
- `src/flashtap/engine/policy.py`: `utility@9` (`QUICK_FROM`). `Weights.ahead`: an open kind whose skill is not yet known gets 0.6, so the next thing to learn comes before more of what is known. An all-right learner opens every practice kind in about 60 rounds (was about 250).
- `src/flashtap/engine/replay.py`: decisions before `utility@9` are remade on a log folded with `SLOW_STAIR`.
- `web/openapi.json`, `web/src/api.generated.ts`: the default policy id.
- Tests: `tests/unit/test_engine.py` (a stair moves on every answer; the old rule under `SLOW_STAIR`; a learner who can reaches a first step's top step one round at a time; every practice kind open within 100 all-right rounds), `test_mistakes.py` (the utility@4 sessions fold with the old stair), `test_server.py`.
- `pyproject.toml`, `uv.lock`: 0.19.0. `docs/content.md`, `docs/implementation-plan.md` (item 15), `docs/progress.md`.

**Screenshots of Play no longer depend on when they are taken (strata-react 2.0.1, branch `claude/project-thread-fwkjyk`)**

CI's visual check failed at random on the phone Play shots: the pulse is frozen in a screenshot, but the lit tile's border was not, and a shot that took longer than one beat caught a random tile lit (rewriting the baselines on the runner did not help; the next run differed again). strata-react 2.0.1 (#403) lights nothing under reduced motion, which the screenshots use; 2.0.0 is only a test dependency bump there.

- `web/package.json`, `web/package-lock.json`: strata-react `^2.0.1`.
- Visual baselines: the six phone Play, Counting and Give shots show no lit tile; `screens-play--sort-by-sound--dark` and `sounds--record--wide--dark` rewritten on the merged code. Three runs in a row match all 216.

**The Play screen fills the window, its tiles take turns to pulse, and the picture to match is larger (branch `claude/project-thread-fwkjyk`)**

Asked for: "arrange screen better - grow with viewport to fill (tho with extra padding). Centre content. Pulse randomly alternately the answer buttons to make clearer which to press, with item to match slightly larger", and "Add and improve components to strata react as required". The stretching and the pulse are strata-react's (#400, 1.3.28: `ChoiceGrid` and `PlaceBoard` `stretch` and `beckon`, tile pictures sized to the tile), not built here.

- `web/package.json`, `web/package-lock.json`: strata-react `^1.3.28` (the lockfile gains the Fontsource faces strata-react depends on since 1.3.x; Flashtap adds no dependency).
- `web/src/screens/Layout.tsx`: Play (the `/` route) is not held to the grown-up screens' `max-w-5xl`. `web/src/screens/PlayScreen.tsx`: `PLAY_AREA`, a centred column up to `max-w-7xl` with wider side padding as the window grows; the tile grids `stretch` to fill their row; Choose and the pile of an arrangement `beckon`, one tile at a time at random, until the round is answered; the shown picture is a step larger (`picture-lead`). `web/src/screens/BreakScreen.tsx`: the same area.
- `web/src/styles/theme.css`: `--type-picture-size` grows with the window (3 to 8 rem), and `picture-lead` for the picture to match (4 to 10.75 rem).
- `web/tests/integration/PlayScreen.test.tsx`: the tiles fill the row and one at a time pulses until the round is answered.
- Visual baselines: every Play and Break shot (wider tiles, larger pictures, centred); the grown-up screens move by a few dozen pixels on control corners, from the strata-react update.

**Review fix (Codex on #61): play waits for the learner's total before the first round (branch `claude/project-thread-fwkjyk`)**

Codex found that an answer given while the total was still being read could be counted by the server's total and by this visit's count, for the rest of the visit.

- `web/src/score.tsx`: `ScoreRead` shows the round's skeleton until the total is read or could not be; `web/src/screens/PlayScreen.tsx`, `BreakScreen.tsx` wrap the game in it. `web/tests/integration/PlayScreen.test.tsx`: no round is fetched while the total is on its way.

**On to the next round by itself, and a running score in green and red (0.18.0, branch `claude/project-thread-fwkjyk`)**

Asked for: "Once a question done then it should do next automatically after a short pause (count down on button from 3). Store a running score per user and display at all times - green correct and red wrong counts". Read as: the score is per learner and all time (not per sitting), and counts answers given offline. It goes against the spec's "no streak pressure" (§11, §17), which Play followed with no score at all; there is still no streak.

- `src/flashtap/learners/store.py`: `RunningScore` and `score()`, the learner's attempts counted in the database by `first_correct`, struck ones left out. `src/flashtap/server/app.py`: **`GET /api/learners/{id}/score`**. `src/flashtap/settings.py`: `next_after`, 0 to 10 seconds, default 3.
- `web/src/score.tsx` (**new**): `Scored` keeps a learner's score for the screen inside (read once per visit, under its own query key so the shell's refresh on every send does not count this visit twice), `useTally` counts each kept answer by its event id at once, and an answer the outbox lists as refused comes off; `RunningScore` draws two big pills in the success and danger roles, with a tick and a cross ("12 right", "3 wrong").
- `web/src/screens/PlayScreen.tsx`: the score beside the selects for a recorded learner; each round reports whether its first answer was right; `useCountdown` and `NextAfter`: once a round is over Next shows the seconds left (drawn, not part of its name) and plays the next round, holding until a face is tapped when the faces are asked. The opening comment no longer says there is no score. `web/src/screens/BreakScreen.tsx`: the same pace and score. `web/src/screens/SettingsScreen.tsx`: "Next round after" on the Play tab.
- `web/src/api.ts`: `Score`, `api.score`, `keys.score`, `limits.maxNextAfter`. `web/openapi.json`, `web/src/api.generated.ts` regenerated. `web/src/mocks/handlers.ts`: the score route (Fox 12 and 3), `scoreLoading`, `scoreError`; `web/src/mocks/fixtures.ts`: `next_after: 0`, so a finished round waits in tests, stories and screenshots.
- Tests: `tests/unit/test_server.py` (the score: first answers, all time, a retry once, struck left out, 404), `tests/unit/test_settings.py`; `web/tests/integration/PlayScreen.test.tsx` (the score from the server, each answer at once, an arrangement, offline and refused, another learner and nobody, an unreadable total; the countdown, a tap, the faces), `BreakScreen.test.tsx`, `SettingsScreen.test.tsx`.
- `pyproject.toml`, `uv.lock`: 0.18.0 (numbered after the talk PR, which merged first as 0.17.0). `README.md`, `docs/overview.md`, `docs/implementation-plan.md` (item 14), `docs/progress.md`.
- Visual baselines (`web/tests/visual/baselines/`): every Play and Break shot with Fox playing shows the score (Fox 12 and 3, 13 after the right tap); the Settings Play tab has the new field. Shots with nobody playing are unchanged. Written in Chromium 158.0.8127.36 (`.strata-visual.json`).
**Review fixes (Codex on #62): short pools are written again, and a visit reads the clips list afresh (branch `claude/project-thread-had1h8`)**

- `src/flashtap/talk.py`: `Wrote.short`, the moments answered with too few lines that pass to fill their pool. `src/flashtap/jobs.py`: `talk_write` runs again later for them (up to the queue's retries), instead of ending done with empty pools.
- `web/src/talk.ts`: each visit invalidates the clips list, so a learner added in this page hears their name lines once a build has made them, without a reload.
- `tests/unit/test_talk.py`, `tests/unit/test_jobs.py`: the short pool, and the job asking again.

**A more engaging voice: varied lines with the learner's name, written ahead by a language model, and every phonics sound made pure (0.17.0, branch `claude/project-thread-had1h8`)**

Asked for: "use llm calls to write better dialogue perhaps using the player name ... more engaging and less repetitive ... do in advance so ready"; and why consonants still needed recording when strata-models can now say a single sound. Every right answer opened "Yes!" and every miss ended "Try again.". The engine chooses each round from the answer before it, so no session is known ahead: instead every moment and every kind of round has its lines written and voiced before it is needed. Corrects the earlier claim (0.10.0, README, `voice.py`, Sounds screen) that consonants must be recorded by a person: strata-models #112 says them pure.

- **new** `src/flashtap/talk.py`: moments (`right` in place of "Yes!", `retry` in place of "Try again.", `missed`, `start`, `pick`, `break`, and `intro.<kind>` for every kind), `check` (at most 9 words, no digits, no word that judges, compares, promises or guesses a gender, a question only where the moment asks one, `{name}` at most once), `write` (strata-models' `write` role through `clients.models.ask` with a JSON schema; one call per moment that needs lines; struck lines never kept again), the store `~/.flashtap/voice/talk.json`, `pools` (the nickname filled in on the server; the model only ever sees `{name}`), `said` (every line for the voice build).
- `src/flashtap/voice.py`: a sound line goes to `speak` as `sound` (a consonant cut from a carrier syllable, with no vowel after it), so `build` makes every sound and no longer lists consonants to record (`Built.to_record` is gone); a recording still wins. `wanted(nicknames)`: the rounds' lines, then every talk line for each learner, cut into lines as the web app cuts them.
- `src/flashtap/jobs.py`: **talk write** (`talk_write`), queued at every start before the voice build, tried again every 15 minutes for moments not yet written, and queueing a build for what it wrote; the voice build makes `voice.wanted` for every learner's nickname (read from the learner records); `queue_learner_build`, one more build behind a running one. The build's result no longer has `to_record`.
- `src/flashtap/server/app.py`: `GET /api/v1/learners/{id}/talk`; adding or renaming a learner queues a voice build so their name is said before they play. `src/flashtap/cli.py`: `talk write [moment...]`, `talk list`, `talk strike "<line>"`; `voice status` lists the sounds not made yet and those recorded; `voice build` makes the talk lines too.
- **new** `web/src/talk.ts`: `TalkProvider` (one read per learner per visit, never drawn, like the clips list) and `useTalk`; each pool gone round from a random start, carried on across rounds and visits for the page's life; a visit says hello and introduces its first kind; without a learner or the pools, the fixed lines. `web/src/play.ts`: `feedback` and `placeFeedback` take the `Words` to say (`PLAIN` by default, what was said before). `web/src/screens/PlayScreen.tsx`: Game and a planned session wrap their rounds in `TalkProvider`; a round's prompt follows the talk's opening; the choice of two and the break offer say a pool line. `web/src/screens/SoundsScreen.tsx`: every sound is made; the finding counts the sounds not made yet, else asks the grown-up to listen and record any that is not right. `web/src/api.ts`: `TalkOut`, `api.talk`, `keys.talk`. `web/src/mocks/handlers.ts`: the talk route (`talkFixed` by default, `talkWritten`, `talkError`) and `voiceAllMade` in place of `voiceAllRecorded`. `web/stories/sounds.stories.tsx`: All made in place of All recorded. `web/openapi.json`, `web/src/api.generated.ts` regenerated.
- Tests: **new** `tests/unit/test_talk.py`; `test_jobs.py` (the talk written through the service's stand-in, no nickname sent, a build queued; the served app queues both), `test_server.py` (the talk route, a new name queues one build), `test_cli.py` (talk list, strike, write with no service), `test_voice.py` (every sound through `sound`); `tests/integration/test_cli_end_to_end.py`, `test_jobs.py`. **new** `web/tests/unit/talk.test.ts`; `web/tests/integration/PlayScreen.test.tsx` (hello, intro on a new kind, a cheer with the name; the fixed lines when the talk cannot be read), `SoundsScreen.test.tsx`; `web/tests/utils/setup.ts` resets the talk between tests.
- `pyproject.toml`, `uv.lock`: 0.17.0 (0.16.0 is the open auto-next PR). `README.md`, `AGENTS.md`, `docs/deploying.md` (the write role needs strata-models' cloud key; strike a line), `docs/implementation-plan.md` (item 13, Decisions), `docs/progress.md`, `tests/unit/README.md`.

**The very first rounds are numbers to five, colours, shapes and animals; letters and sounds wait (0.15.0, branch `claude/project-thread-85zcg6`)**

Asked for: new learners still met rounds that were too hard ("what starts with letter H"); the first rounds should be "like numbers 1-5, colours, shapes, animals, really basic stuff". The deployed server turned out to be on 0.13.0, before the first steps, and Play starts on Mixed, which draws from every kind; both are covered here or by the next deploy.

- `src/flashtap/kinds/starter.py`: Same picture and its twins show animals only; **Same shape** (from three tiles the right tile is the shape in another colour, beside a wrong one in the shown colour) and **Shape twins** (each shape onto the same shape in another colour). `src/flashtap/mechanics.py`: `SAME_SHAPE`, `SHAPE_TWINS`. `src/flashtap/rounds.py`: their templates and pictures; Same picture and Picture twins are version 2, named Same animal and Animal twins.
- `src/flashtap/packs/starter.toml`: version 2. `maths.geometry.same_shape`, a strong prerequisite (judgement) of naming shapes; the picture skill is the animal one. Rounds and decisions made from version 1 are no longer rebuilt.
- `src/flashtap/engine/policy.py`: `utility@8`. Every kind naming a literacy skill also waits on `FIRST_WORDS` (the words for pictures, colour words, shape names, counting a set), and every kind naming a sound on `LETTERS_KNOWN` (Capitals), so Same letter leaves the first steps (`STARTER` is now what a new learner can play). A known skill's reach is 0, so a known Same letter no longer outweighs Capitals for the closed kinds behind it. `SKILLS_SINCE`, `later_skills`: the skills each version added, for replay. `utility@7` weighs neither new kind nor rule, and replays. `src/flashtap/engine/replay.py`: a decision is remade on the graph without the skills added after its version.
- `web/src/screens/PlayScreen.tsx`: with a learner chosen and the saved kind Mixed, Play starts on "Chosen for them" (Mixed is still in the list); the new names. `web/src/api.ts` (`MODES`), `web/src/mocks/fixtures.ts` (the new kinds, rounds and packs), `web/openapi.json`, `web/src/api.generated.ts` regenerated. `web/stories/play.stories.tsx`: "Playing as Fox" names Mixed, as it showed. `web/tests/integration/PlayScreen.test.tsx`: the list, an animal round, the new default; tests of the grown-up's kind name Mixed.
- Tests: `tests/unit/test_engine.py` (letters wait on every first word and sounds on Capitals too; an all-right learner opens Same letter after the first words and Letters last, within 300 rounds; utility@7's offer), `test_rounds.py` (animals only; Same shape asks for the shape; Shape twins), `test_mistakes.py` (the probe sessions start from a grown-up's "can do it" on the first words and letters), `test_server.py`.
- `pyproject.toml`, `uv.lock`: 0.15.0. `README.md`, `AGENTS.md`, `docs/content.md` ("First steps", transfer table), `docs/implementation-plan.md` (item 12), `docs/progress.md`.

## 2026-11-26

**Review fix (Codex on #59): decisions from before the first steps are remade on the graph they were made on (branch `claude/project-thread-xk3y90`)**

Codex found that leaving the starter kinds out of an older policy's offer was not enough: the starter skills' edges also change the readiness and reach of the kinds they open, so an older decision replayed on today's graph differed.

- `src/flashtap/engine/model.py`: `Graph.without(gone)`, the graph with those skills and their links left out. `engine/policy.py`: `STARTER_SKILLS`. `engine/replay.py`: a decision made before `utility@7` is remade on `g.without(STARTER_SKILLS)`; `maths.number` version 2's two new edges are a pack change and show as differences, as any pack change does.
- `tests/unit/test_engine.py`: a decision from before the first steps is remade exactly on its own graph; the utility@1 replay test plays its old sessions on that graph, as an old database was made. `tests/unit/test_mistakes.py`: the same for the utility@4 sessions.

**The voice is built by the server itself, on strata-python's job queue (0.14.0, branch `claude/project-thread-xk3y90`)**

Asked for: "voice build should happen automatically using strata-python job queue". Before this, someone had to run `flashtap voice build` on the server after any release that added sentences (the first steps did).

- `src/flashtap/jobs.py` **new**: the `voice_build` job (every line missing or stale, or the first `limit`; `RetryLater` after 15 minutes while lines are left unmade, up to 8 tries; stopped between clips, the rest queued again at once); `queue`, `start` (queue one build, deduped, holding the `voice` resource, and start a worker at idle priority).
- `src/flashtap/learners/models.py`: `JOBS`, the queue's table in the learner schema. `src/flashtap/migrations/20261126_c6263d1db252_jobs_queue_for_background_work.py` **new**.
- `src/flashtap/server/app.py`: `add_jobs` routes (`GET /api/jobs`, counts, one, cancel, retry); `job_queue(app)`; `run_jobs(app)` wraps the lifespan to start the worker and stop it with the server. Only `main` (`flashtap serve`) runs it, so an app made in a test or by `openapi` starts nothing. A served app now opens its database at start.
- `src/flashtap/voice.py`: `build(stop=)`, asked before each line, and `Built.left`; `speak_settings` moved here from `cli.py` so the job and the command share it.
- `pyproject.toml`, `uv.lock`: strata-python 0.2.22 (`tasks.web.add_jobs`), floor raised to it. `web/openapi.json`, `web/src/api.generated.ts` regenerated.
- Tests: `tests/unit/test_jobs.py` **new** (a short build makes and then keeps; lines left unmade run again later; a stop leaves the rest; the served app queues a build and stops its worker), `tests/integration/test_jobs.py` **new** (a served app starts a build through the strata-models stand-in over HTTP; a restart finds it queued).
- `README.md`, `AGENTS.md`, `docs/deploying.md`.

**First steps: the easiest rounds, where a new learner begins, and every other kind opened by success (0.14.0, branch `claude/project-thread-xk3y90`)**

Asked for: the owner wants to start using Flashtap, but it needs to begin with far simpler rounds, as easy as possible, and progress only gradually and on success. Before this a new learner was probed across every kind (Order and Sounds included) from the first round.

- `src/flashtap/packs/starter.toml` **new** (pack `starter`, version 1, draft): four skills, find the same picture, colour, letter and number, each a strong prerequisite (Flashtap's judgement) of a skill a practice kind assesses; strand `language.matching`.
- `src/flashtap/packs/maths-number.toml`: version 2. Two judgement edges: counting a set is a strong prerequisite of one more and one less, and of putting numbers in order, so Missing number and Order open after Counting. Rounds and decisions made from version 1 are no longer rebuilt.
- `src/flashtap/kinds/starter.py` **new**: Same picture (among other kinds of thing), Same colour (from three tiles the right one is another shape of that colour), Same letter (no look-alikes), Same number (one to three, then to five), and their transfer kinds Picture, Colour, Letter and Number twins (`match_pairs`). `src/flashtap/mechanics.py`: the eight kinds. `src/flashtap/rounds.py`: their templates, first in every list, two tiles at the first step and at most four; pictures for the choice tiles. No existing template changed.
- `src/flashtap/engine/policy.py`: `utility@7`. A kind is set aside `not_yet` until every taught skill it waits on (`needs`: the strong prerequisites of each skill it names, and its secondary and confound skills that a practice kind teaches) is shown, rated known on the learner's own answers or a grown-up's "can do it" (`_shown`); a known gap is named first. The never-stuck fallback opens a `not_yet` kind only when nothing else can be played. `STARTER`, `TAUGHT`, `OPENS_FROM`; `utility@6` and before weigh neither the new kinds nor the rule, and replay.
- `web/src/api.ts` (`MODES`: the first steps first), `web/src/screens/PlayScreen.tsx` (names), `web/src/mocks/fixtures.ts` (the new kinds, their rounds, every kind's packs), `web/openapi.json` and `web/src/api.generated.ts` regenerated; `web/tests/integration/PlayScreen.test.tsx` (the list, a Same picture round).
- Tests: `tests/unit/test_rounds.py` (each first step's rules over hundreds of seeds; Number twins in the step check), `test_engine.py` (a new learner gets only first steps at two tiles; kinds open one shown skill at a time and never on misses or the graph; a grown-up's "can do it" opens; a learner right every time opens every practice kind, in order; older policies unchanged; tests of other behaviour now start from the first steps told), `test_mistakes.py`, `test_server.py`, `test_cli.py`, `tests/integration/test_cli_end_to_end.py` (eight packs).
- `pyproject.toml`, `uv.lock`: 0.14.0. `README.md`, `AGENTS.md`, `docs/content.md` ("First steps", transfer table, files), `docs/implementation-plan.md` (item 11), `docs/progress.md`.

## 2026-11-24

**A Break screen: Play inside another app's frame, ending by telling the page around it (branch `claude/project-thread-r8f3oj`)**

Asked for: a page of just the current learner's game, the size of a video, for Tubes to show over a paused video every so often (Tubes' breaks: a link, an interval, and a `{ type: 'tubes:done' }` message back). Flashtap knows only that message, not Tubes.

- `web/src/screens/BreakScreen.tsx` **new**: `/break?learner=<id>&rounds=3` plays the engine's rounds for the learner (or `mode=<kind>` rounds, recorded for the learner named or for nobody), with no nav or choices on screen; after `rounds` rounds (default 3, counted on Next), or when the engine offers a break or ends the session, it posts `{ type: 'tubes:done' }` to its parent window and says the break is over. A learner the link names that Flashtap does not have is said, not played unrecorded.
- `web/src/screens/PlayScreen.tsx`: `Game`, `Planned` and `RoundSkeleton` exported; `Game` and `Planned` take `embedded` (`onPlayed` on each round's Next, kept rounds played away included; `onOver` instead of the engine's break offer or session end).
- `web/src/screens/Layout.tsx`: `Bare`, the shell of a framed page (the voice and the answers' queue, no nav); the queue's start shared as `useAnswers`. `web/src/routes.tsx`: `/break` under `Bare`.
- `web/tests/integration/BreakScreen.test.tsx`, `web/tests/unit/break.test.ts` **new**. `web/stories/play.stories.tsx`: `Break`. `web/strata-visual.config.ts`: the `break` route, ready and over; ten new baselines, no others changed.
- Nothing on the server: it already answers `/break` with the app and sends no header that stops it being framed.

**Transfer rounds: a second, held-out form of every skill, which Generalised now needs passed (0.13.0, branch `claude/project-thread-o6fp99`)**

Asked for: the next spec gap, transfer probes (§9 "holdout families for transfer evaluation", §13 "progress when ... transfer probes pass"). Corrects an earlier rule: Generalised was "right in at least two mechanics, in any role", which no skill could meet as the assessed skill (none was primary in two mechanics) and Listen plus Sounds never could.

- `src/flashtap/mechanics.py`: twelve new kinds. `src/flashtap/rounds.py`: their templates, `Template.held_out`, `HELD_OUT` and `TRANSFER` (one transfer kind per skill a practice kind assesses), `PRACTICE` (Mixed now picks only from it), pictures. `src/flashtap/kinds/choose.py`: Hear and find, Which group, Quick dots, One more one less, Biggest number, Small letters, Same first sound. `kinds/place.py`: Colour box, Shape box, Letter box (a box that takes every piece that fits), First sounds (pictures onto the letters of their first sound, a two-letter sound always among them), Number card (Give with the number shown, never said). No existing template changed, so every older round rebuilds.
- `src/flashtap/learners/transfer.py` **new**: transfer answers (counted, primary, in the skill's transfer kind), passing (the latest two right), `Transfer` for the report. `learners/report.py`: Generalised needs independent, passed, and a right primary answer in a practice kind; `SkillReport.transfer`. `learners/store.py`: export `flashtap-learner@7`.
- `src/flashtap/engine/model.py`: `Knowledge.practised` and `transfers`, `transferred()`. `engine/policy.py`: `utility@6`: a transfer kind is a `transfer_probe` (weight 0.3) for a skill rated known with 3 right in practice and not yet passed, else set aside `held_out`, which the never-stuck fallback never opens; its sentence. `utility@5` and before weigh only the practice kinds and replay. `engine/simulate.py`: the uniform comparison picks practice kinds, as Mixed does.
- `web/openapi.json`, `web/src/api.generated.ts` regenerated. `web/src/transfer.ts` **new** (`transferNote`); `web/src/screens/LearnerScreen.tsx`: the check's progress under each state. `web/src/screens/PlayScreen.tsx`: names for the new kinds; a placing round shows its `show` (the Number card). `web/src/api.ts`: `MODES` stays the hand-picked list (transfer kinds left out), `isMode` typed for it. `web/src/mocks/fixtures.ts`, `handlers.ts` (`roundFor` answers any fixture kind), `learners.ts`; `web/tests/unit/logic.test.ts`, `web/tests/integration/LearnerScreen.test.tsx`, `PlayScreen.test.tsx`.
- `web/tests/visual/baselines/`: the 24 Learner screen baselines changed by the "Which group: 1 of 1 right" line under Counting's state. Looked at before updating (written with the container's Chromium 158.0.8127.36; the recorded browser left as CI's).
- Tests: `tests/unit/test_rounds.py` (every practice skill has a transfer kind; each new kind's rules over hundreds of seeds; Mixed never plays one), `test_learners.py`, `test_engine.py` (held out until due, probed until passed, older policies never weigh them), `test_cli.py`, `test_content.py`, `test_mistakes.py`, `test_server.py`, `tests/integration/test_server_api.py`.
- Codex on #56: a transfer answer counts only when the engine chose its round (`asked` "next"), and Play never keeps rounds of a transfer kind for playing away (`Chosen` in `web/src/screens/PlayScreen.tsx`), so offline rounds cannot pass a check as practice. `learners/store.py` `ADDED` and `report.differences(absent=)`: a rebuild of an older export leaves out the per-skill fields its format did not record (told before @4, fluency and suspected before @6, transfer before @7), which it had reported as differences since 0.12.0.
- `pyproject.toml`, `uv.lock`: 0.13.0. `README.md`, `AGENTS.md`, `docs/content.md` ("Transfer kinds", with the table for review), `docs/implementation-plan.md` (item 10), `docs/progress.md`.

**Voice build remakes a clip when the speak model or its settings change; shared atomic writes (0.12.1, branch `claude/project-thread-8eg5hn`)**

Asked for: a second audit of code that belongs in strata-python or strata-react (raised as strata-python #73, #74 and strata-react #318, #319), plus two fixes found on the way. Corrects an earlier claim: `voice.build`'s docstring said a clip is remade under other model settings, but only the voice was compared.

- `src/flashtap/voice.py`: `build(now=...)` takes the speak role's model and `settings_hash` as the service reports them (`strata_python.clients.models.RoleSettings`) and remakes a made clip whose model or settings differ (`_stale`; a hash only one side knows compares the model alone); never a recording. `Store` writes the manifest and clips with `strata_python.files.write_text_atomic`/`write_bytes_atomic` instead of its own `mkstemp` + `os.replace`.
- `src/flashtap/cli.py`: `voice build` reads `role_settings("speak")` (or the model `--model` names) and passes it as `now`; with the service out of reach it passes nothing and each line fails on its own, as before.
- `tests/unit/test_voice.py`: a new model or settings remakes, the same or an unknown hash keeps, a recording is never remade. `tests/integration/test_cli_end_to_end.py`: changing the stand-in service's speak model remakes every made clip.
- `pyproject.toml`, `uv.lock`: 0.12.1.

**Fluency and misconceptions: how quickly right answers come, and which wrong answers are a mix-up (0.12.0, branch `claude/project-thread-azpq19`)**

Asked for: the next work on Flashtap. The spec check's next gap after steps of difficulty was the learner state's fluency and active misconceptions (§10, §16). Speed is reported and kept out of mastery and the engine (§10: never speed as mastery); misconceptions hold a skill's reporting state back and the engine checks them.

- `src/flashtap/mistakes.py` **new**: which misconception a wrong option shows (`shows`, `traps`): a reversed 6 or 9, two digits turned round, b d p q for each other, a count one or two out in Counting; `PROBES`, the kinds and lowest steps that can offer each.
- `src/flashtap/learners/models.py`: `attempts.distractor` and `attempts.traps`, `decisions.probe`; `src/flashtap/migrations/20261124_937000175eca_first_answers_distractor_and_traps_.py` **new** (nullable, no backfill: older attempts give no misconception evidence). `learners/store.py` stores them when it judges an attempt; profile carries `misconceptions`; export `flashtap-learner@6`. `learners/evidence.py`: `Event.distractor`, `traps`, `seconds`, `showed()`.
- `src/flashtap/learners/misconceptions.py` **new**: the tally per misconception (offered, wrong, shown, what luck gives, a Poisson binomial tail), its status (not seen, unclear, suspected, cleared) and the report. `learners/fluency.py` **new**: the typical time to a right first answer per skill, its spread and its trend against the learner's own earlier answers on the same kind and step, from fresh, unpaused rounds.
- `src/flashtap/learners/report.py`: `SkillReport.fluency` and `suspected` (now an `ApiModel`, so every field is sent and typed); a suspected misconception holds a skill at emerging; `EvidenceRow.seconds` and `mistake` (a wrong answer in words).
- `src/flashtap/engine/model.py`: `Knowledge.mistakes`, folded with the attempts. `engine/policy.py`: `utility@5` (a probe bonus for rounds that can offer an open misconception's trap, a seed from a generator of its own whose round offers it, `misconception_probe` and its sentence); `utility@4` and before ignore it and replay. `engine/sessions.py` stores the probe.
- `web/openapi.json`, `web/src/api.generated.ts` regenerated; `web/src/api.ts` (`Fluency`, `MisconceptionReport`); `web/src/screens/LearnerScreen.tsx`: a Speed column, "Held back" under a state, each wrong answer in words and every answer's time in the evidence, a Mix-ups tab. `web/src/mocks/learners.ts`, `handlers.ts` (`profileUnchecked`); `web/stories/learner.stories.tsx` (Mixups, MixupsNothingYet); `web/tests/integration/LearnerScreen.test.tsx`.
- `web/tests/visual/baselines/`: 4 **new** (the Mix-ups stories); the 30 Learner baselines changed by the new tab, Speed column and footnote. Looked at before updating (written with the container's Chromium 158.0.8127.36; the recorded browser left as CI's).
- Tests: `tests/unit/test_mistakes.py` **new**; `test_engine.py`, `test_learners.py`, `test_server.py` (policy and export versions).
- `pyproject.toml`, `uv.lock`: 0.12.0. `README.md`, `AGENTS.md`, `docs/implementation-plan.md` (item 9), `docs/overview.md`, `docs/content.md`, `docs/progress.md`, `tests/unit/README.md`.
- Review fix (Codex on #53): an export from before `flashtap-learner@6` carried no fluency, so its rebuild must leave fluency out (done for every field by `ADDED` in `learners/store.py`, from #56); `tests/unit/test_learners.py` adds a log with a timed answer, checks an `@5` export of it rebuilds exactly, and replays the shuffled log in sessions of the same shape, since fluency reads session starts.

**Steps of difficulty: the engine sets how many choices and how big the numbers (0.11.0, branch `claude/project-thread-v04dav`)**

Asked for: what is next after the plan's PRs. The spec check's first gap was that the engine chose the kind of round but the number of choices and the number range stayed the grown-up's settings (§6, §13). Fluency and misconceptions were left for the next PR (they report on answers; this changes what is played).

- `src/flashtap/rounds.py`: `Level` (choices, a grown-up's words, and `top`, the largest number) and each template's `levels`, easiest first; `generate(..., level=)` refuses a step out of range, other choices than the step's, or a step for Mixed; `at_level`. A round with no step is built as before, so no template version was raised.
- `src/flashtap/kinds/choose.py`, `kinds/place.py`: Counting, Quick look, Missing, Give and Order take `top` (None: their fixed ranges as before).
- `src/flashtap/mechanics.py`: `Round.level`. `src/flashtap/learners/evidence.py`: `Event.level`. `src/flashtap/learners/models.py`: a `level` column on `attempts` and `decisions`; `src/flashtap/migrations/20261124_69aa91735931_steps_of_difficulty_on_attempts_and_.py` **new** (nullable: every existing row has no step).
- `src/flashtap/learners/store.py`: an attempt sends its round's `level` back and is judged on the round at that step; a resend with another step is a conflict; a decision's round must match it with its step. Export format `flashtap-learner@5`.
- `src/flashtap/engine/model.py`: `Stair`, a staircase per kind folded from the log (up after 3 right in a row at a step, down after 2 missed; a right answer at a harder step or a miss at an easier one moves it there; struck and hand-picked rounds move none). `engine/policy.py`: `utility@4` sets each candidate's step (the stair's, the easiest for a kind not yet played or halfway up for a known skill, one easier after 2 misses), predicts with the step's options, and says `step_up`/`step_down` with the step in words; `utility@3` and before keep the grown-up's choices, so they replay. `engine/sessions.py` stores and serves the step. `engine/simulate.py`: simulated learners slip more at harder steps.
- `src/flashtap/server/app.py`: `GET /api/round?level=` (instead of `choices`). `src/flashtap/settings.py`: `choices` is for the rounds a grown-up picks.
- `web/openapi.json`, `web/src/api.generated.ts` regenerated; `web/src/screens/PlayScreen.tsx` sends each round's `level` with its answer; `web/src/mocks/fixtures.ts` and `handlers.ts` (rounds by hand have no step, the engine's do; `utility@4`); `web/tests/integration/PlayScreen.test.tsx`.
- Tests: `tests/unit/test_rounds.py` (every step of every template over 300 seeds, numbers within the step, refusals), `test_engine.py` (the stair, steps in decisions and words, `utility@3` unchanged), `test_server.py` (a round and an attempt at a step), `test_learners.py`; `tests/integration/test_server_api.py`.
- `pyproject.toml`, `uv.lock`: 0.11.0. `README.md`, `docs/implementation-plan.md` (item 8), `docs/progress.md`.
- Review fix (Codex on #52): `src/flashtap/voice.py` `sweep` walks every step of every template too (`STEP_SEEDS`, 6,000 per step: the higher steps pair each countable picture with every number to 10), so `flashtap voice build` makes the clips for lines only the engine's steps say ("Put 10 peppers in the basket."); `tests/unit/test_voice.py` checks steps from seeds outside the sweep add nothing.

**Latest strata-python and strata-react; the answer queue from strata-react (0.10.1, branch `claude/project-thread-rx0f3j`)**

Asked for: use the latest strata-python and strata-react. strata-react 1.3.7 carries the answer queue Flashtap had copied (#308), so the copy went.

- `web/src/outbox.tsx` and `web/tests/integration/outbox.test.tsx` removed: `createOutbox`, `OutboxStatus`, `useOutboxStarted`, `isRefusal` and `Delivery` now come from strata-react (`web/src/api.ts`, `screens/Layout.tsx`, `screens/PlayScreen.tsx`). The stored queue's key is the same (`strata:outbox:flashtap-answers`), so answers kept by the copy are sent by the library.
- `web/package.json`, `web/package-lock.json`: strata-react `^1.3.7`. `pyproject.toml`, `uv.lock`: strata-python `>=0.2.12` (nothing in 0.2.7-0.2.12 replaces Flashtap code); version 0.10.1.
- `docs/implementation-plan.md`, `docs/progress.md`, `web/tests/README.md`: the stand-ins are gone.

**Voice clips: one UK voice made by strata-models, consonant sounds recorded, and a Sounds round (0.10.0, branch `claude/project-thread-8d9l62`, PR #50)**
The owner agreed to the plan's Voice decision: pre-generated UK English clips from strata-models with browser speech as the fallback, including isolated phonics sounds so the spec's "hear /sh/, tap sh" round can be played. Measured first: Kokoro, strata-models' `speak` model, says a vowel on its own well but wraps a lone consonant in a vowel (lone /ʃ/ is about 20 ms of hiss and then a vowel, with 87% of its energy under 1 kHz), which is the habit phonics teaching works to undo. So vowels are made from their IPA and consonants are recorded once by a grown-up on a new Sounds screen; until a sound has a clip the browser describes it ("the first sound in ship"), never by its letters.
- `src/flashtap/voice.py`: **new**. `segments` cuts a sentence into lines (each `/IPA/` sound alone, the rest into sentences, a list of numbers into its numbers, so 1,384 sentences cover every round rather than every list); `lines()` sweeps every template over 1,200 seeds (the sweep converges well before; a test checks 150 seeds beyond it add nothing) plus the web app's own sentences (`APP_LINES`) and the 45 phonics sounds; `describe`; `Store` (a manifest and content-named WAVs in `~/.flashtap/voice/`, edited under a file lock, refusing anything but a PCM WAV and a recording over 10 s); `build` (strata-python's `run_with_provenance("speak")`, voice `bf_emma`, seed 0, IPA for a vowel; keeps what it has, remakes on another voice or `--force`, never touches a recording, lists the consonants to record, and goes on past a failed line); `voice_out`.
- `src/flashtap/server/app.py`: `GET /api/v1/voice`, `GET /api/v1/voice/clips/{name}` (cached for good), `PUT` and `DELETE /api/v1/voice/recordings?line=` (a sound's line only). `src/flashtap/cli.py`: `flashtap voice lines [--missing]`, `voice status`, `voice build [--voice --model --force --only --limit]`.
- `src/flashtap/kinds/choose.py`: `sounds`, the Sounds round ("Listen. /ʃ/ Which letters make that sound?"): its options are graphemes, every other grapheme of the same phoneme is left out so the key is one, and look-alike letters and neighbouring sounds come first. `rounds.py`: template `sounds` v1 (audio respond, `literacy.gpc.grapheme_from_sound`), its picture. `mechanics.py`: `Mode.SOUNDS`. `lexicon.py`: every GPC.
- `pyproject.toml`: 0.10.0; `allowed-confusables` for the IPA letters and the curly apostrophe, in place of the `noqa` comments in `distractors.py` and `tests/unit/test_content.py`. `uv.lock`: strata-python 0.2.10 (`run_with_provenance`, `read_wav`, `sine_wav`, `fake_models`).
- `web/src/voice.ts`: **new**: the same `segments` (both tested against `web/tests/fixtures/voice-segments.json`, **new**), `partsOf`, `VoiceProvider`/`useVoice` (the clips list read once a session; `ready` so the first prompt is not in another voice). `web/src/screens/PlayScreen.tsx` says everything through it. `web/src/screens/SoundsScreen.tsx`: **new**: each sound by its letters and a word it is heard in (not IPA: a grown-up does not read /θ/, and Andika is bundled without Greek, which the visual suite caught), where its voice comes from, Hear and Record (strata-react's recorder, keep or take again). `Layout.tsx`, `routes.tsx`: the Sounds nav item and route. `api.ts`: the voice calls; `withdraw` no longer passes `json: undefined` (strata-react#305 is released).
- `web/src/mocks/voice.ts` (**new**), `handlers.ts`, `fixtures.ts`: the clips list, recordings and their failures; a Sounds round. `web/stories/sounds.stories.tsx` (**new**), `play.stories.tsx`; `web/strata-visual.config.ts`: the `sounds` route (list, record).
- `web/tests/visual/baselines/`: 20 **new** (the Sounds stories, route states and the Play Sounds round); 134 changed, every one by the new Sounds nav item. Looked at before updating.
- Tests: `tests/unit/test_voice.py` (**new**), `test_cli.py`, `test_server.py`, `test_database.py`; `tests/integration/test_cli_end_to_end.py` (a build through the `fake_models` service over HTTP), `test_server_api.py`; `web/tests/unit/voice.test.ts`, `web/tests/integration/SoundsScreen.test.tsx`, `voice.test.tsx` (all **new**), `PlayScreen.test.tsx`.
- Merged with the offline answers (0.9.0, #49), so this is 0.10.0: `Layout.tsx` has the voice and the answers' status line; the offline stories' four Play baselines (`chosen-server-away`, `kept-round`) changed by the Sounds nav item. strata-python 0.2.10 is the newest release; strata-react's outbox (#308) is not released yet, so `web/src/outbox.tsx` stays.
- `web/package.json`, `web/package-lock.json`: strata-react 1.3.6, which carries #311 (`speak` with clips, `SayAgain parts`; issue #310) and the recorder. strata-models#110 (`speak` takes IPA) must be deployed for the vowels; until then `voice build` reports them failed and the browser describes them. Issue raised: strata-models#111 (a consonant without the added vowel, which would make the recordings optional).
- Review fixes (Codex on #50): the policy is now `utility@3`, and each version weighs the kinds it had (`engine/policy.py` `OFFERS`, `Policy.shapes`, `kept`; `engine/replay.py` remakes a decision with its own version), so decisions logged by `utility@1` and `@2` still replay exactly with the Sounds round added; `Store.put` checks under the lock that a made clip never replaces a recording, so a sound recorded while `voice build` runs stays recorded; x and qu are described as "the last two sounds in fox" and "the first two sounds in quiz", since "the last sound in fox" names /s/ alone, which an s tile also makes. Tests in `test_engine.py`, `test_server.py`, `test_voice.py`; `web/src/mocks/` follow.
- `README.md`, `AGENTS.md`, `docs/deploying.md` (step 7, the voice), `docs/implementation-plan.md`, `docs/overview.md`, `docs/progress.md`.

## 2026-11-23

**Answers kept on the device while offline (0.9.0, branch `claude/project-thread-rx0f3j`)**
The owner approved offline answer saving (spec §14: "queue events offline; server reconciles idempotently"): an answer the server did not receive was lost ("The last round was not saved"). Answers and faces now wait in the browser until the server takes them, and Play keeps going while it is away on rounds the server made earlier. The append-only log, first-answer-only evidence, pack versions on each attempt and exact replay are unchanged: the server still judges every answer by rebuilding its round.
- `src/flashtap/server/app.py`: `GET /api/rounds?mode=&count=&choices=`, 1 to 20 fresh checked rounds at once (`RESERVE_MOST`), for the browser to keep.
- `src/flashtap/learners/store.py`: `AttemptIn.asked` takes `"offline"` (the device chose the kind from rounds it kept, while the engine could not be reached); such an attempt naming a decision is refused. `models.py`: the `asked` column's comment (no schema change).
- `web/src/outbox.tsx`: **new**, STAND-IN for strata-react#308 (`createOutbox`, `useOutbox`, `useOutboxStarted`, `OutboxStatus`, `isRefusal`), copied until it is released. `web/src/api.ts`: `answers` (the queue, `flashtap-answers`), `keepAttempt`, `keepRating` (a face waits behind the answer it rates), `api.rounds`; `recordAttempt` and `rate` gone. `web/src/screens/Layout.tsx`: starts the queue and shows `OutboxStatus noun="answer"` above every screen.
- `web/src/reserve.ts`: **new**. Eight rounds kept per kind asked for, topped up in one request when fewer than half are left, each played once, dropped when a fresh round shows the template or packs moved on.
- `web/src/screens/PlayScreen.tsx`: answers and faces go through the queue and Play does not wait on them (the engine's next decision waits for the first try only); a round that cannot be fetched (not one refused) is played from those kept, with a line saying so; "Chosen for them", when the engine cannot be reached, plays kept rounds of the kinds it chose that visit in their own sitting (`asked: "offline"`) and asks the engine again after each, with "No rounds kept on this device" and Try the server again when none are left. The "not saved" line is gone (the Layout's status says it).
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated. `web/src/mocks/handlers.ts`: `GET /api/rounds` (seeds from 9000, `mock.keptRequests`), `roundUnreachable`, `attemptUnreachable`, `nextUnreachable`, `attemptRefused`, `ratingRefused`.
- Tests: `tests/unit/test_engine.py` (a session played through an offline stretch, answers landing late and one twice, replays exactly; an offline round naming a decision is refused), `tests/unit/test_server.py` (`/api/rounds` and its limits); `web/tests/integration/PlayScreen.test.tsx` (the four tests of "not saved" lines replaced by the queue's behaviour, and offline play in both modes), `reserve.test.ts` and `outbox.test.tsx` (**new**). `web/tests/utils/setup.ts`: answers in flight land before the mock resets, and storage is emptied after each test (nothing emptied it between tests before: rounds kept in one test were played in the next).
- `web/stories/play.stories.tsx`: `KeptRound` (**new**); `ChosenServerError` is now `ChosenServerAway` (a 503 from the engine is the server away, so it shows the no-rounds-kept state); stories of the server away start with no kept rounds. Baselines: 4 **new** (`screens-play--kept-round--*`, `screens-play--chosen-server-away--*`), 2 removed (`chosen-server-error`), written with this container's Chromium 157 and looked at; the other 178 shots match.
- Review fixes to the queue (Codex on strata-react#308), copied into `web/src/outbox.tsx` and its tests: changes to the stored queue happen under a Web Lock, so two tabs adding at once cannot overwrite each other's answer; an answer added twice answers both callers.
- Review fix (Codex on #49): the learners' records refresh whenever an answer is sent, not only when its first try worked, so one sent on a retry or left by an earlier visit shows in the reports at once: the queue's new `onSent` (also added to strata-react#308) is subscribed in `web/src/screens/Layout.tsx`, and `PlayScreen.tsx` no longer refreshes on its own. Tests in `PlayScreen.test.tsx` and `outbox.test.tsx`.
- Flaky visual shot fixed: `KeptRound` (`web/stories/play.stories.tsx`) failed about one run in three, showing "Failed to fetch". When the learners arrive after the first round was asked for, the change of who is playing remounts the Game and asks again, so the one kept round was taken twice; the story now keeps two copies of it. In the app this costs one kept round on a page opened while the server is away, and never shows a round twice.
- `pyproject.toml`, `uv.lock`: 0.9.0. `README.md` (API table), `AGENTS.md`, `docs/implementation-plan.md` (step 7 and the decisions table), `docs/progress.md`, `web/tests/README.md`.

**P4 light engagement: choice of two, three faces, session settings and a grown-up's overrides (0.8.0, branch `claude/project-thread-q4w4ug`)**
The plan's PR 6: a choice of two activities, the 3-face rating and session caps and breaks as the grown-up's settings; a spec review added a grown-up's overrides of a skill's state with source-labelled evidence (§13, §15), and the hesitation and retry patterns the plan lists for P4 (§11) came with it as an Engagement report. Engagement never reaches the estimates; overrides reach BKT only. Policy `utility@2`, which decides exactly as `utility@1` with the new features off, so logged decisions still replay.
- `src/flashtap/settings.py`: `session_rounds` (1-100, 20), `session_minutes` (1-120, 15), `break_every` (0-100, 10), `choice_every` (0-20, 5), `rate_every` (0-20, 4). `pyproject.toml`: their `FLASHTAP_*` names in `strata_tuning_vars`, so the plugin clears them in tests; 0.8.0 (`uv.lock` too).
- `src/flashtap/learners/models.py`: `ratings` and `overrides` tables; a decision's `offers`, `picked`, `picked_at` and `rate`. `src/flashtap/migrations/20261123_e6f732116499_ratings_overrides_and_choices_of_two.py`: **new**, additions only (`rate` defaults to false with `sa.false()`, which Postgres takes on a boolean).
- `src/flashtap/learners/engagement.py`: **new**. Ratings and picks as of a time, the per-kind preference (shrunk towards nothing), each kind's row (rounds, right first time, typical first answer, tries, left, faces, offered and picked) and the patterns named as hypotheses with what else could explain each.
- `src/flashtap/learners/evidence.py`: `Told` (an override as evidence), `told_as_of`, `standing`, `TOLD_P`. `estimators.py`: BKT takes told points in time order with the answers (`Estimate.told`); the rule ignores them. `report.py`: a skill's standing override, and BKT from an override alone.
- `src/flashtap/learners/store.py`: `rate` (once per round; another face is 409), `tell` and `withdraw` (a withdrawal keeps the row and its first time), each stamped under the learner lock; a decision that is a choice takes an attempt only for its picked offer; the profile's engagement; export `flashtap-learner@4` with ratings and overrides; delete removes both.
- `src/flashtap/engine/model.py`: overrides folded in time order (`Knowledge.tell`); a told skill counts as seen, so the graph does not spread over it. `policy.py`: `utility@2` and `REPLAYS`; a `choice` action with two `Offer`s; `rate` on a round; `Weights.liked`; a "not yet" is a prerequisite gap; `Config` gains `choice_every` and `rate_every` (0, off, by default) and `break_every` may be 0. `replay.py`: ratings, picks and overrides as they stood; any policy in `REPLAYS`; both offers' packs checked. `sessions.py`: `pick`; decisions carry offers, the pick and `rate`; the next decision sees overrides and likes as of its time.
- `src/flashtap/rounds.py`: `PICTURES`, one picture per kind for the choice tiles. `src/flashtap/server/app.py`: `POST /api/attempts/{event_id}/rating`, `POST /api/v1/sessions/{id}/decisions/{seq}/pick`, `POST /api/v1/learners/{id}/overrides` and `.../{override_id}/withdraw`; a session's `Config` from the session settings.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated. `web/src/api.ts`: the new shapes and calls (`withdraw` passes `json: undefined` until strata-react#305). `web/src/screens/PlayScreen.tsx`: "Which one next?" with two tiles, and "How was that one?" with three faces under a finished round when due. `LearnerScreen.tsx`: the "A grown-up says" column with Say (a dialog) and Withdraw (Undo), and the Engagement tab. `SettingsScreen.tsx`: the Sessions tab.
- `web/src/mocks/`: the settings, a told skill each way and an engagement report for Fox; handlers for the new routes and their failures. `web/stories/`: ChoiceOfTwo (and phone), Engagement, EngagementNothingYet, Sessions. `web/strata-visual.config.ts`: route states `rated/faces`, `learner/tell`, `settings/sessions`.
- `web/tests/visual/baselines/`: 22 **new** (the stories and route states above, light and dark); 42 changed: every Learner shot (the new column and the third tab; the phone table is wider) and every Settings shot (the Sessions tab). Looked at before updating.
- `web/tests/utils/setup.ts`: correction: after each test MSW was reset to the handlers the last `server.resetHandlers(...)` call named, so a failure handler leaked into later tests in the file; it now resets to the app's handlers.
- Tests: `tests/unit/test_engagement.py` (**new**), `test_engine.py`, `test_learners.py`, `test_settings.py`, `test_server.py`; `web/tests/integration/PlayScreen.test.tsx`, `LearnerScreen.test.tsx`, `SettingsScreen.test.tsx`.
- Issues raised: strata-react #305, #306.
- Review fixes (Codex on #48): a choice left unpicked no longer counts as offered in the Engagement report, so leaving at the choice screen cannot name both kinds "passed over" (`engagement.py`); `store.withdraw` reads the override under the learner lock, fresh, so a second withdrawal racing the first cannot overwrite its time (`store.py`). Tests in `test_engagement.py` and `test_learners.py`.
- `README.md`, `AGENTS.md`, `docs/implementation-plan.md` (PR 5 done, PR 6's record and what is left), `docs/progress.md`, `tests/unit/README.md`.

**Pack versions recorded on every answer and decision (0.7.0, branch `claude/project-thread-qqzdad`)**
The owner agreed to fix a gap: an attempt stored the round's template version but not the versions of the content packs it drew from, though `docs/content.md` said evidence would record them (spec §14 "source versions", §19). A rebuild after a pack's version was raised would have shown, and could have judged, a different round. Now every round carries `content` (`{pack: version}`), attempts and decisions store it, and rebuilds and replays use it.
- `src/flashtap/rounds.py`: `content_of(mode)`, the packs a kind draws from (the words and phonics packs, and the packs of its skills), read on first use; `generate` takes `content` and refuses any but the current packs, as it refuses an old template version. `src/flashtap/mechanics.py`: `Round.content`.
- `src/flashtap/learners/models.py`: `Attempt.content` (not null) and `Decision.content` (None for a break or an end). `src/flashtap/migrations/20261123_ad08d3806978_content_pack_versions_on_attempts_and_.py`: **new**; fills existing rows with the packs each kind drew from, all at version 1 (no pack has had another), and a decision without a round keeps None.
- `src/flashtap/learners/store.py`: `AttemptIn.content` (optional, the round's as served): the round is rebuilt from it, so an attempt on packs since changed is refused (400) rather than judged against another round; the stored packs are the rebuilt round's; a decision's round must match its attempt's packs too; a retry of a logged event is compared with the log before the round is rebuilt, so it stays a duplicate after the packs move on (a different attempt under a used id is now 409 before it is checked, where an invalid one was 400). Export format `flashtap-learner@3` (older files still read). `src/flashtap/learners/evidence.py`: `Event.content` (empty in an older export: rebuilt from the packs as they are). `src/flashtap/learners/report.py`: an answer from other packs is shown by id, not looked up in today's round.
- `src/flashtap/engine/policy.py`: a decision records its round's packs. `sessions.py`: serves a decision's round from them and stores them. `replay.py`: a decision for a round from packs since changed is reported ("made from ..., which are not kept"), not remade. A decision from an export made before 0.7.0 names no packs and is remade and compared on everything else (review finding: it reported `content was None` for every round, so `learners rebuild` failed on an older export). `simulate.py`: simulated events carry their packs.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated. `web/src/screens/PlayScreen.tsx`: both attempt paths send the round's `content`. `web/src/mocks/fixtures.ts`: every fixture round carries its kind's packs. `web/tests/integration/PlayScreen.test.tsx`: the attempt carries them.
- Tests: `tests/unit/test_rounds.py` (a round names its packs and rebuilds only from them), `test_server.py` (stale packs refused with their names; a retry with the served packs is a duplicate), `test_learners.py` (logged, exported, an answer from other packs shown by id), `test_engine.py` (a decision from other packs reported, not remade), `test_database.py` (the migration fills old rows, and its table equals `rounds.content_of` today).
- `pyproject.toml`, `uv.lock`: 0.7.0. `README.md`, `docs/content.md` (what is recorded and what a rebuild does; corrects "will record"), `docs/overview.md`, `docs/implementation-plan.md`, `docs/progress.md`.

**P3 adaptive engine: what to play next and why (0.6.0, branch `claude/project-thread-6boexe`)**
The plan's PR 5: sessions planned by the server with rationale codes, eligibility filters, utility ranking, seeded exploration, every candidate and chance logged, placement by probes from evidence (never an age), spaced review, diagnostic contrasts, a session cap and offered breaks, and a replay endpoint. Exit criterion met: on held-out simulated learners the engine's model has lower log loss than the rule baseline (0.522 against 0.556 on 60 learners).
- `src/flashtap/engine/`: **new**. `model.py` (BKT over the closed skill graph, a round predicted from all its skills, retention half-lives), `policy.py` (limits, candidates, filters, utility, seeded softmax with an epsilon floor, rationale codes and sentences, `Config`, `Choice`, `Logged`), `sessions.py` (start, numbered idempotent decisions, the replay endpoint's logic), `replay.py` (the log as of a decision; remake and compare), `evaluate.py` (log loss and Brier for the engine, BKT and the rule, fitted by grid search), `simulate.py` (simulated learners, the engine and a uniform policy, the held-out report).
- `src/flashtap/learners/evidence.py`: the counting rules are one function, `judge`, which `uses` and the engine both fold through; `Use` carries its skill; `Event` gains `received_at`, `struck_at` and `decision_id`. `src/flashtap/learners/models.py`: the `decisions` table; a session's `policy` and `config`; an attempt's `decision_id`. `src/flashtap/migrations/20261123_8611114c2acc_adaptive_engine_decisions_session_.py`: **new**, additions only.
- `src/flashtap/learners/store.py`: `hold` takes the learner's row lock before an attempt's receipt time, a strike's time or a decision's read is stamped, so per learner the times follow commit order and a replay sees exactly what each decision saw (review finding: receipt times alone did not); an attempt may name its decision (it must be that decision's round, in its session, answered once); `asked` may be `next`; an engine session keeps its start time; delete removes decisions; the export is `flashtap-learner@2` with each session's policy and settings and every decision (an `@1` file still reads).
- `src/flashtap/server/app.py`: `POST /api/v1/sessions`, `POST /api/v1/sessions/{id}/next`, `POST /api/v1/evaluations/replay`. `src/flashtap/cli.py`: `engine simulate` (exit 1 if the rule wins); `learners rebuild` also remakes an export's decisions.
- `pyproject.toml`, `uv.lock`: 0.6.0; `S311` allowed in the two engine files that seed on purpose, as in `rounds.py`.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated. `web/src/api.ts`: `PlayChoice`, `SessionInfo`, `Next`, `startSession`, `next`. `web/src/screens/PlayScreen.tsx`: "Chosen for them" (`?mode=next`): a session per visit, decisions asked by number once the last answer is saved (review finding), the reason under each round, a break offer (Keep playing, Stop for now) and the session's end with `Done`; it needs a learner. `web/src/mocks/handlers.ts`: the session and next routes with a scripted plan, and states for stories. `web/stories/play.stories.tsx`: five stories; `web/tests/visual/baselines/`: ten **new** baselines for them (written in Chromium 157 here, as before; the other 148 match).
- Tests: `tests/unit/test_engine.py` (**new**), `test_server.py`, `test_cli.py`, `test_learners.py` (export format), `tests/integration/test_server_api.py` (a whole session through a real server, replayed by the server and by a real `flashtap` process; `engine simulate` as a process), `web/tests/integration/PlayScreen.test.tsx`.
- `README.md`, `AGENTS.md`, `docs/overview.md`, `docs/implementation-plan.md` (PR 4 marked done, PR 5's record and what is left), `docs/progress.md`, `tests/unit/README.md`.

**strata-react 1.3.3: the web stand-ins replaced (branch `claude/project-thread-y42azs`)**
The owner asked to check for a newer strata-react. 1.3.3 released all seven issues raised in the audit (#293-#299), so each web stand-in is now the library's.
- `web/package.json`, `web/package-lock.json`: strata-react 1.3.3.
- `web/src/api.ts`: requests go through `createTypedApi<paths>()` (paths, parameters, bodies and answers checked against the generated schema); `BASE`, `withBase`, `send` and `roundUrl` are gone, and `exportUrl` uses strata-react's `withBase`. `web/src/main.tsx`: `appBase()` is the router's basename.
- `web/src/screens/PlayScreen.tsx`: the kind of round and who plays are `NativeSelect param=` read back with `useSearchParam`; prompts are said with `speak`, and Say again is `SayAgain` (named "Say again: <prompt>", hidden without speech). `web/src/speech.ts`: removed.
- `web/src/screens/LearnerScreen.tsx`, `LearnersScreen.tsx`, `NotFoundScreen.tsx`: `ButtonLink` and `TextLink` replace hand-styled links. Seven dark baselines in `web/tests/visual/baselines/` move: the text link's ink is now the theme's `primary-11` step.
- `web/tests/utils/setup.ts`: the localStorage shim is gone (`installLayoutShims` has it). `web/tests/utils/speech.ts`: removed; `web/tests/integration/PlayScreen.test.tsx` uses `installFakeSpeech`. `web/tests/unit/logic.test.ts`: the base and speech cases now live in strata-react; tests `exportUrl`.
- `AGENTS.md`, `docs/implementation-plan.md`, `docs/overview.md`, `docs/progress.md`, `web/tests/README.md`.

**strata-python 0.2.6 and strata-react 1.3.2: the audit's stand-ins replaced by library code (branch `claude/project-thread-y42azs`)**
The owner asked to use the new versions. strata-python 0.2.6 released the six issues raised in the audit (#36-#41); strata-react 1.3.2 has none of Flashtap's seven yet.
- `pyproject.toml`, `uv.lock`: strata-python 0.2.6. `[tool.strata-db]` is now `file = "src/flashtap/strata-db.toml"`; `[tool.strata-public-check] deny` holds the age and birth-date patterns.
- `src/flashtap/strata-db.toml`: **new**, the database declaration inside the package. `src/flashtap/learners/db.py`: `Project.load(__file__)`, `default_url` (`local_url`, still `learners.db`), `open_engine` is `Project.open`. `src/flashtap/server/app.py`: `add_database` and `DbSession` replace `_records` and the engine on `app.state`.
- `src/flashtap/cli.py`: `openapi` is strata-python's `add_openapi` (gains `--check`). `src/flashtap/mechanics.py`: `Round` is a `contracts.ApiModel`. `src/flashtap/settings.py`: `mode` takes `choices` (its own normaliser is gone; the message is now "mode: must be one of ..."), and `numbers=True` sends choices and tries as numbers.
- `web/openapi.json`, `web/src/api.generated.ts`: regenerated. `web/src/api.ts`: `Settings` is the generated type as it is. `web/src/screens/SettingsScreen.tsx`, `web/src/mocks/fixtures.ts`, `web/src/mocks/handlers.ts`: numbers, not strings. `web/package.json`, `web/package-lock.json`: strata-react 1.3.2.
- Tests: `tests/unit/test_privacy.py` (the patterns from pyproject.toml, and strata-public-check's scan of the tree), `test_cli.py` (`assert_openapi_current`, `--check`), `test_learners.py` (the fallback file; the package declaration is the one pyproject names), `test_settings.py`, `test_server.py`, `tests/integration/test_cli_end_to_end.py` (`set` lists the choices), `tests/integration/conftest.py`, `test_server_api.py` (`database(app).close()`), `web/tests/integration/SettingsScreen.test.tsx`. `CHANGELOG.md`: the 0.3.0 entry that quotes what the old scan caught is marked `strata-public-check: ignore`.
- `AGENTS.md`, `docs/implementation-plan.md`, `docs/progress.md`, `tests/unit/README.md`.

**Use strata-python and strata-react's common code: generated API types, strata-public-check (branch `claude/project-thread-y42azs`)**
The owner asked that Flashtap make full use of strata-python and strata-react, with issues raised there for what is missing (a standing rule). The backend already did; the web app's hand-written API shapes are now generated from the server's schema with strata-react's `strata-api-types`, which found three places where the hand copy and the server disagreed.
- `src/flashtap/cli.py`: `flashtap openapi [-o PATH|-]` writes the server's OpenAPI schema with sorted keys (default `web/openapi.json`), a stand-in until strata-python has the shared command (jburnhams/strata-python#36). `tests/unit/test_cli.py`: the command, and that the committed file is current.
- `src/flashtap/mechanics.py`: `Round` marks its defaulted fields required in the schema (`json_schema_serialization_defaults_required`), as the server always sends them. `src/flashtap/learners/report.py`: `EvidenceRow.mode` is a `Mode`, `role` a `QRole` and `outcome` a literal, not any string (correction: the web types claimed these all along).
- `web/openapi.json`, `web/src/api.generated.ts`: **new**, generated; never edited by hand. `web/src/api.ts`: every API shape is a `Schema<...>` from the generated file; hand-narrowed only where the schema cannot say it (a played round's kind is never Mixed, the `mode` setting, a first answer's two forms).
- `web/package.json`, `web/package-lock.json`: `openapi-typescript` (dev); TypeScript installed as strata-react does it, `typescript` = the TypeScript 6 package and `typescript7` for `typecheck` and `build`, because openapi-typescript needs a JS API TypeScript 7 lacks (strata-react#293); script `api-types`.
- `.github/workflows/unit.yml`: `strata-public-check .` on the tree (owner's patterns from the `STRATA_PUBLIC_DENY` secret when set); `npm run api-types -- --check` in the web job.
- Issues raised: strata-python #36-#41, strata-react #293-#299 (listed in `docs/progress.md`). `tests/unit/test_privacy.py` stays until strata-public-check reads web source and repo patterns (strata-python#37, #38).
- `AGENTS.md`, `README.md`, `docs/implementation-plan.md` (decisions: common code), `docs/progress.md`.

**Learner baseline review fixes (PR #42)**
Two findings from review of PR #42.
- `src/flashtap/learners/store.py`: `export` reads the attempt log once and reports on that read (`profile` takes the log), so a round recorded or struck during an export can no longer leave events and estimates that disagree on rebuild. `tests/unit/test_learners.py`: an export rebuilds with no differences.
- `web/src/screens/PlayScreen.tsx`, `web/src/api.ts`: each Game asks for a fresh round (`keys.round` takes a per-visit id), so a half-done round left by changing who plays or the kind of round is not shown again with its answers forgotten, which let a retry be recorded as a new first answer. `web/tests/integration/PlayScreen.test.tsx`: the case.

**Flashtap 0.5.0: the learner baseline, records, estimators and the Learner screen (branch `claude/project-thread-3cx0rj`)**
The owner asked for the next PR of the plan (PR 4, P2): learners, sessions, append-only attempt events and tombstones on `strata_python.db`; rule and BKT estimators behind one interface; derived reporting states with unobserved kept apart; an adult Learner screen with evidence provenance; export and delete. Exit: rebuilding from the event log reproduces identical estimates. Estimates are computed from the log on every read rather than stored, so every profile is a rebuild.

- `src/flashtap/learners/`: **new**. `models.py` (learners: a random id and a nickname only; sessions; attempts keyed by `event_id` with the round's kind, version, choices, seed, skills as played, first answer, tries and outcome; tombstones), `db.py` (the URL from strata_python.db, else a SQLite file beside the settings; migrate on open), `store.py` (learners, attempts judged by the server from the rebuilt round, idempotent by event id with a changed event refused, strike, events, profile, export, rebuild), `evidence.py` (which attempts count for which skill, and why not), `estimators.py` (`Estimator` protocol, `RuleBaseline`, `BKT`), `report.py` (reporting states, skill reports, evidence rows, `differences`).
- `src/flashtap/migrations/`: **new**, the first revision (four tables). `pyproject.toml`: `strata-python[db]`, `[tool.strata-db]`, version 0.5.0; `uv.lock`: SQLAlchemy, Alembic, psycopg.
- `src/flashtap/server/app.py`: `GET`, `POST /api/learners`; `PATCH`, `DELETE /api/learners/{id}`; `GET /api/learners/{id}/profile`, `/skills/{skill}/evidence`, `/export`; `POST /api/attempts`, `/api/attempts/{event_id}/strike`. The database opens on the first request that needs it.
- `src/flashtap/cli.py`: `flashtap learners list` and `flashtap learners rebuild <export> [--current-packs]` (exit 1 naming each difference).
- `tests/conftest.py`: every test gets a fresh migrated learner database (`db_env`, autouse). `tests/unit/test_learners.py`, `tests/unit/test_database.py`: **new**. `tests/unit/test_server.py`, `test_cli.py`, `tests/integration/test_server_api.py` (a learner plays through a real server, is exported and rebuilt exactly by a real `flashtap` process), `tests/integration/conftest.py` (disposes the app's engine).
- `web/src/screens/LearnersScreen.tsx`, `LearnerScreen.tsx`: **new** screens (`/learners`, `/learners/<id>`). `PlayScreen.tsx`: Who is playing (`?learner=`); a round is sent once it ends, or when it is left after a first answer, and a round the server did not take says so. `Layout.tsx`, `routes.tsx`: Learners in the menu. `api.ts`: the learner types, endpoints, keys and `newId`.
- `web/src/mocks/learners.ts`: **new**, printed from the real server for an invented learner. `handlers.ts`: the learner endpoints and their loading, error and empty states.
- `web/tests/integration/LearnersScreen.test.tsx`, `LearnerScreen.test.tsx`: **new**; `PlayScreen.test.tsx`: recording. Web coverage stays 100%.
- `web/stories/learners.stories.tsx`, `learner.stories.tsx`: **new**; `play.stories.tsx`: Playing as Fox. `web/strata-visual.config.ts`: Learners and Learner routes (seen, evidence open, delete confirm). `web/tests/visual/baselines/`: 46 new shots; the 102 others change because the menu gains Learners and Play gains Who is playing. Written here in Chromium 157 (CI's pinned 158 cannot be downloaded in this environment) and looked at; rewrite them with the "Update visual baselines" workflow if CI disagrees.
- `docs/implementation-plan.md`, `docs/progress.md`, `docs/overview.md`, `docs/deploying.md` (where the records go, the Postgres switch), `README.md`, `AGENTS.md`, `tests/README.md`, `tests/unit/README.md`, `web/tests/README.md`, `web/stories/introduction.mdx`.

**Flashtap 0.4.0: the mechanics, seven new kinds of round (branch `claude/project-thread-3qzxl1`)**
The owner asked for the next PR of the plan (PR 3, the mechanics): templates that declare their Q-matrix roles, the eight mechanics and named distractor generators, with every round rebuilt from (template, version, seed) and 1,000 seeds per template checked for an ambiguous key.

- `src/flashtap/mechanics.py`: **new**. `Mode` (now 12 kinds plus Mixed), `Mechanic` (8, in two families), `QRole` and `SkillRole`, `Option` (gains `distractor`), `Piece`, `Place` (`takes`, `holds`), `Round` (gains `version`, `choices`, `mechanic`, `skills`, `say`, `exposure_ms`, `pieces`, `places`, `done_feedback`), `check` for both families, `arranged_right`.
- `src/flashtap/distractors.py`: **new**. Near numbers, reversals (6 and 9, 12 and 21), confusable letters (b d p q, m w, n u), phonological neighbours (one feature apart, from a draft feature table), and `fill`.
- `src/flashtap/kinds/`: **new**. `choose.py` (the five original kinds, now with named distractors, Letters preferring look-alike and near-sound words; Missing number, Quick look, Listen) and `place.py` (Give a number, Order, Capitals, Sort by sound).
- `src/flashtap/rounds.py`: now the template table (kind, version, mechanic, name, description, skills with roles, body), `generate(mode, choices, seed, version)` and `tries_allowed(tries, round)` (checks, on a placing round). **Correction**: a Mixed round's reported kind and seed did not rebuild it (the kind was drawn from the round's own generator first); Mixed now picks the kind and then the round's own seed.
- `src/flashtap/lexicon.py`: `letters` (the one-letter GPCs) and `sound_words`.
- `src/flashtap/server/app.py`: `GET /api/round` takes `version` (another version: 400 with the reason); `GET /api/modes` gives each kind's mechanic. `landing.html`: plays one-tap rounds, hides a quick look's picture after `exposure_ms` (Codex review), and says a placing round needs the web app.
- `src/flashtap/cli.py`: `round --version`; the text output names the version, mechanic, what is said, each wrong option's generator, and where pieces go.
- `tests/unit/test_rounds.py` (rewritten: 1,000 seeds of every template, per-kind rules, `check` refusals for both families), `test_distractors.py` (**new**), `test_cli.py`, `test_server.py`, `tests/integration/test_server_api.py`.
- `web/package.json`, `web/package-lock.json`: strata-react ^1.3.0, for `PlaceBoard` (strata-react PR #285); a checked place's mark is in its name ("first, right"), so `PlayScreen.test.tsx` asks for it there.
- `web/src/screens/PlayScreen.tsx`: a round is answered by `ChoiceGrid` or, for the four placing mechanics, by `PlaceBoard` and a Check button (each place marked Right or Not yet until its contents change; running out of checks shows the arrangement). A quick look hides its picture after `exposure_ms`, keeping its room; the spoken text is the round's `say`.
- `web/src/play.ts`: `placeRight`, `arrangedRight`, `solution`, `placeOutcome`, `placeFeedback` (giving a number says how many were given). `web/src/api.ts`: the new kinds and round fields.
- `web/src/mocks/fixtures.ts`, `handlers.ts`: a round per new kind (from `flashtap round --json`), modes with mechanics, `quickLookGoes` and `quickLookStays`.
- `web/tests/unit/logic.test.ts`, `web/tests/integration/PlayScreen.test.tsx`: the arrangement logic and each new kind on the screen; web coverage stays 100%.
- `web/stories/play.stories.tsx`, `web/strata-visual.config.ts`, `web/tests/visual/baselines/`: **new** shots for the seven new kinds, a checked Order and Give a number (24 baselines); the 78 others are unchanged.
- `pyproject.toml`, `uv.lock`: version 0.4.0.
- `docs/implementation-plan.md`, `docs/progress.md`, `docs/overview.md`, `README.md`, `AGENTS.md`, `tests/unit/README.md`, `web/tests/README.md`, `web/stories/introduction.mdx`: the mechanics, templates and the new kinds.

**Flashtap 0.3.0: content packs, the P0 ontology seed, with an adult Content screen (branch `claude/project-thread-ghe3ix`)**
The owner asked for the next PR of the plan: content packs for the earliest skills (numbers to 10, early phonics) in a structure that grows through every school year, by ability and never by age. YAML became TOML (standard library, no new dependency).

- `src/flashtap/content/`: **new**. `model.py` (pydantic models for sources, domains, strands, parameter dimensions, skills with typed edges carrying confidence and source, misconceptions, phonics sequences, words, curricula and objectives; unknown keys refused), `registry.py` (reads `packs/*.toml`, one id space, edges turned to one direction, GPC resolution and decodability, `check` for dangling references, duplicate ids, `prerequisite_strong` and `part_of` cycles, parameter ranges, word spellings, unmapped objectives; `load()` refuses bad packs at start), `summary.py` (the rows `GET /api/content` returns).
- `src/flashtap/packs/`: **new**, all `status = "draft"`. `core.toml` (sources, domains, dimensions), `maths-number.toml` (22 skills: verbal count, counting, cardinality, subitising, numerals, comparison, part-whole, patterns, 2D shapes; 5 misconceptions), `literacy-early.toml` (19 skills, 4 misconceptions), `language.toml` (3 skills), `phonics-letters-and-sounds.toml` (Phases 2 and 3, 51 GPCs in IPA), `words.toml` (71 words with pictures and sounds), `curriculum-uk-eyfs.toml` (the 15 maths and literacy Early Learning Goal statements, 12 mapped, 3 out of scope with reasons).
- `src/flashtap/lexicon.py`: words now come from `words.toml`; `initial` is replaced by `onset`, the first GPC from the phonics inventory. Matching, Counting and Letters gain the new picture words of their categories.
- Review fixes (Codex on PR #40): `lexicon.words()` reads the packs on first use, not at import, so `flashtap content check` still starts and names the problems when a packaged pack is broken; an empty range (`number_range = []`) is reported instead of raising `IndexError`; `content.load(folder)` takes the folder, so its test reads real files instead of replacing `build`.
- `src/flashtap/rounds.py`: `MODE_SKILLS`, the skills each kind of round practises; `MAX_CHOICES` comment corrected.
- `src/flashtap/cli.py`: `flashtap content check [--packs DIR]` and `flashtap content list [--json]`.
- `src/flashtap/server/app.py`: `GET /api/content`.
- `web/src/screens/ContentScreen.tsx`: **new** Content screen (`/content`): drafts or coverage as the finding, a `MetricStrip`, tabs for Skills (a `DataTable` whose rows open to their edges and misconceptions, open rows and sort in the URL), Curriculum and Phonics. `Layout.tsx`: Content in the menu. `routes.tsx`, `api.ts` (types, path, key): the screen and its endpoint.
- `web/src/mocks/content.ts`: **new** fixture cut down from `flashtap content list --json`; `handlers.ts`: the endpoint plus loading, error, empty and all-reviewed states.
- `web/stories/content.stories.tsx`: **new**, every state. `web/strata-visual.config.ts`: Content route shots. `web/stories/introduction.mdx`: the screen.
- `web/tests/visual/baselines/`: Content shots are new; every other screen's shots change because the menu has a third entry.
- `tests/unit/test_content.py`: **new**. `tests/unit/test_cli.py`, `test_server.py`, `tests/integration/test_cli_end_to_end.py`, `test_server_api.py`, `web/tests/integration/ContentScreen.test.tsx` (**new**): the commands, the endpoint and the screen.
- `pyproject.toml`, `uv.lock`: version 0.3.0; Python coverage floor 95 to 98 (the suite is at 99).
- `docs/content.md`: **new**, the pack format, its rules and what is left to review. `docs/implementation-plan.md`, `docs/progress.md`, `docs/overview.md`, `README.md`, `AGENTS.md`, `tests/unit/README.md`, `web/tests/README.md`: describe the packs, the command, the endpoint and the screen.

**Play screen on strata-react's `ChoiceGrid` (branch `claude/project-thread-fmqqff`)**
The tap tiles were the one part of the Play screen drawn in Flashtap's own CSS until strata-react had a component for them; strata-react 1.1.5 ships `ChoiceGrid` (strata-react PR #281), so the stand-in goes.

- `web/package.json`, `web/package-lock.json`: strata-react ^1.1.5.
- `web/src/screens/PlayScreen.tsx`: the tiles are a `ChoiceGrid` (React Aria grid: arrow keys move across and down, Enter answers; closed tiles cannot be pressed again) and the skeleton a `ChoiceGridSkeleton`; the big picture uses `type-picture`. The answer key and the spoken feedback stay here. The tap handler's own "already tapped or finished" guard is gone, as `ChoiceGrid` no longer delivers those taps.
- `web/src/styles/theme.css`: `--type-picture-size` raised (3rem to 5rem): strata-react's default drew a 35px emoji in a 138px phone tile.
- `web/src/styles/play.css`: **removed**; `web/src/styles/app.css` no longer imports it.
- `web/tests/integration/PlayScreen.test.tsx`: tiles are found as rows of the "Choices" grid, named by their picture and then their mark ("duck, not this one").
- `web/tests/visual/baselines/`: Play and Counting shots rewritten (the tiles' border, gap and mark now come from `ChoiceGrid`).
- `docs/overview.md`, `docs/implementation-plan.md`, `web/stories/introduction.mdx`: no longer mention `play.css`.

**Scope and privacy: every school year, progression by ability, nothing identifying (branch `claude/project-thread-fmqqff`)**
The owner answered the plan's open questions: Flashtap is a personal app for private use in a public repository, so it must hold nothing identifying, above all about children; and it covers every school year and ability, starting with the youngest but not limited to them, progressing by ability rather than age.

- `AGENTS.md`: **new** rule 8, nothing that identifies a person (no names, ages, birth dates, year groups, schools, places, photos, voices or learner data anywhere in the repository; invented learners in tests; the learner model stores no age). "What this is" no longer says early years.
- `tests/unit/test_privacy.py`: **new**. Scans the repository's text files for an age, a birth date or a birthday; it caught `play.css` calling the player "a three-year-old". <!-- strata-public-check: ignore (quotes what the scan caught) -->
- `docs/implementation-plan.md`: decisions recorded with their answers; a Scope paragraph (curriculum stages are labels on skills, never gates; placement by probes; no age stored); PR 2's schema covers every year, PR 4's learner holds only a nickname, PR 5 places by evidence.
- `README.md`, `docs/overview.md`, `pyproject.toml`, `src/flashtap/__init__.py`, `web/stories/introduction.mdx`: describe Flashtap by ability, not by age, and say the repository is public.
- `web/src/speech.ts`, `web/src/styles/play.css`, `web/src/styles/theme.css`, `web/src/styles/theme.generated.css` (header comment only): comments no longer assume a young child.
- `tests/unit/README.md`: ledger row for the privacy test.
- `CHANGELOG.md`, `docs/implementation-plan.md`: the owner is no longer named (Codex review on PR #39); `AGENTS.md` rule 8 says people are never named, `LICENSE`'s copyright line excepted.

## 2026-11-22

**Flashtap 0.2.0: a Python web app on strata-python and strata-react (branch `claude/project-thread-fmqqff`)**
The owner asked to change Flashtap from a React/TypeScript npm library into a Python web app on strata-python and strata-react, then to plan growing it toward his early-years adaptive learning spec. This is PR 1 of that plan (`docs/implementation-plan.md`): the same five kinds of round, now owned by the server, with the old generators' bugs fixed. The entries below this one are python-app-template's history, which Flashtap was built from.

- `src/`, `tests/`, `docs/` (demo site), `package.json`, `package-lock.json`, `tsconfig*.json`, `vite.config.ts`, `vitest*.config.ts`, `playwright.config.ts`, `.github/workflows/{browser-tests,deploy-docs,integration-tests,node.js,npm-publish,release}.yml`: **removed** (the npm library and its CI).
- python-app-template's files copied in, with `src/app` renamed `src/flashtap`, `app`/`app.cmd` renamed `flashtap`/`flashtap.cmd`, port 8361, and the sample greetings, log and status page removed (`greet.py`, `system.py`, their screens, stories and tests). `upgrade-strata-python.yml` removed: strata-python now comes from PyPI (`strata-python>=0.2,<0.3`).
- `pyproject.toml`, `uv.lock`: package `flashtap` 0.2.0, MIT, `hypothesis` for property tests, `FLASHTAP_*` environment.
- `src/flashtap/lexicon.py`: **new**. Every word with its plural and article written down ("sheep", "an elephant", "some grapes") and its first sound for Letters (chicken and cheese left out: "What starts with C?" must not mix two sounds); aeroplane in UK English.
- `src/flashtap/rounds.py`: **new**. Seeded rounds (same mode, choices and seed give the same round) checked for exactly one right answer, no repeats and enough choices. Corrections to the old generators: Colours offered two red shapes for "Which one is red?", Counting looped forever above ten choices, tiles printed their own names (Letters and Colours became reading tasks), and plurals and articles were built by string templates.
- `src/flashtap/settings.py`, `src/flashtap/server/app.py`, `src/flashtap/server/landing.html`, `src/flashtap/cli.py`: **new**. Settings mode, choices (2 to 8) and tries (0 for no limit); `GET /api/modes`, `GET /api/round`; `flashtap round`.
- `web/src/`: **new** Play screen (prompt said aloud, en-GB voice first; a wrong tap greys the tile and says what it was; the right tap or running out of tries shows the answer and Next; no score) and Settings screen; `api.ts`, `play.ts`, `speech.ts`, mocks, routes. `styles/play.css` is the tile layout's stand-in until strata-react has a tap-tile component. Fonts Andika and Twemoji (COLR; Noto's SVG emoji font renders blank in Chromium); palette regenerated from blackboard green and pencil yellow.
- `web/tests/`, `web/stories/`, `web/strata-visual.config.ts`: tests and stories for both screens; coverage floors 100. 52 visual baselines, written here in Chromium 157 because the pinned 158 could not be downloaded and the *Update visual baselines* workflow cannot be dispatched until it is on `main`; strata-react's suite matches CI's 158 within its tolerance on this Chromium for most shots. If CI's run differs, rewrite them with that workflow after merge.
- Review fixes on PR #36: `src/flashtap/cli.py` prints rounds as UTF-8 (Windows' cp1252 console could not print an emoji, failing `python -m flashtap round` there); `SettingsScreen.tsx` reads the list of kinds of round through its own `DataView` (it fell back silently on an error); `PlayScreen.tsx` drops every cached round on Next, the one on screen too, so changing the kind and back asks for a new round rather than replaying the first; `mocks/handlers.ts` counts round requests and gains `modesError`, `modesFew`; tests for each.
- `tests/`: unit and integration suites for the above; `fail_under` 95.
- `README.md`, `AGENTS.md`, `NOTICE`, `docs/{overview,implementation-plan,progress,deploying}.md`, `deploy/flashtap.service`, `tests/**/README.md`, `web/tests/README.md`, `docs/prompts/`: describe Flashtap. `AGENTS.md`: what Strata lacks is now added to strata-react rather than raised as an issue (the owner, 2026-11-22).

## 2026-11-09

**Regenerate visual baselines on the CI runner (branch `claude/project-thread-iw7199`)**
The owner wants every dependency kept current, including Dependabot's playwright and lucide-react bumps. Those change the Chromium or the icons behind every screenshot, and a laptop cannot reproduce the CI Chromium, so the baselines are now written by a manual workflow.

- `.github/workflows/update-visual-baselines.yml`: **new**; manual run on a chosen branch: `test:visual:update`, then `test:visual` to prove stability, then commits `web/tests/visual/baselines` to that branch.
- `AGENTS.md`: CI section mentions it.

**Move onto the strata-python library (branch `claude/project-thread-iw7199`)**
The owner asked for the shared server code to live in a `strata-python` project (like strata-react) so the template stops duplicating it, and for apps to track its latest. This replaces the template's own copies; behaviour is unchanged except where noted.

- `pyproject.toml`, `uv.lock`: depend on `strata-python` as a git source tracking `main` (the lock pins the commit); pytest options `strata_env_prefix`/`strata_tuning_vars` configure the library's plugin.
- `src/app/oslib.py`, `scripts/check.py`, `tests/utils/http_server.py`, `tests/unit/test_oslib.py`, `tests/unit/test_http_server.py`: **removed**, now `strata_python.oslib`, `strata-check` and the plugin's `http_server` fixture (the library tests them, with real processes and sockets).
- `src/app/settings.py`: declares the two settings with `strata_python.settings.Settings`; same files and `APP_*` variables. Corrections: a bad `data_dir` or blank greeting now raises ValueError from `save` (the API answers 400, as it did for a relative path), `~` in `data_dir` is expanded when saved, and a bad stored or environment value falls back to the default instead of crashing.
- `src/app/server/app.py`, `src/app/cli.py`: health, settings and page routes, `serve`, `doctor` and `set` come from the library; the app keeps its own routes and `hello`/`messages`.
- `tests/conftest.py`: hermetic environment, no-network guard and `http_server` fixture removed (plugin). The `fake_*` fixtures stay as last resorts.
- `scripts/check`, `.github/workflows/unit.yml`: run `strata-check`. `.github/workflows/upgrade-strata-python.yml` **new**: weekly lock upgrade that runs the gate and opens a PR.
- `AGENTS.md`, `README.md`: describe the library, the tracking-main rule and the upgrade workflow.

**Testing policy: real code over mocks (branch `claude/project-thread-iw7199`)**
Asked to steer tests away from mocks towards real HTTP, embedded databases and installed tools, and to make skipping deliberate.

- `AGENTS.md`: **new** Testing policy section (real by default; mocks only for true externals in quick many-case unit tests; install ffmpeg and the like instead of mocking; no silent skips, a skip is a marker with a reason and a switch; machine-heavy tests are marked and run where the machine is).
- `tests/utils/http_server.py`, `tests/unit/test_http_server.py`: **new**. A real loopback HTTP server scripted per test (`http_server` fixture in `tests/conftest.py`); a request no route answers fails the test at teardown.
- `tests/utils/fakes.py`: docstring marks the doubles as a last resort. `tests/README.md`: layout notes point to the policy.
- `pyproject.toml`: ruff `TID` rules selected, `pytest.importorskip` banned with the reason.

**AGENTS.md reorganised as the basis for apps made from the template (branch `claude/project-thread-iw7199`)**
Asked to make the agent instructions suitable as the starting point for future apps, and to point database work at the shared database project.

- `AGENTS.md`: regrouped into rules for every change (run `scripts/check`, changelog and docs in the same commit, comment the why, no secrets or machine-specific details, strict types, tests, report what was run), layout, Python tooling, tests, web, CI and a closing checklist. Says which parts to keep unchanged in a derived app. Content of the earlier bullets is kept.
- `AGENTS.md`: **new** Database section. Apps use [jburnhams/database](https://github.com/jburnhams/database) (one shared database, one schema per app, models and migrations in the app repo, `dbtool check` in CI, never one database per app) and link its adoption guide rather than repeating it.

**Generic deployment notes and a systemd unit example (branch `claude/project-thread-iw7199`)**
A Docker image was dropped from the plan because apps are not deployed that way. These files are deliberately free of machine-specific details.

- `deploy/app.service`: **new**. Example systemd user unit running `uv run --locked --no-dev app serve`.
- `docs/deploying.md`: **new**. Build, install, run, reverse-proxy and how to keep a service file in step with the repo.
- `AGENTS.md`: points to them; the stale `setup_env` mention is gone (corrects the earlier line left behind by the uv change).

**Move the Python side to uv, typed strict, one gate (branch `claude/project-thread-iw7199`)**
Asked for an evaluation of this template against current best practice; the tooling gaps it found are closed here. Behaviour of the app is unchanged.

- `pyproject.toml`: now a real project (`[project]`, hatchling build, `app` console script, `[dependency-groups] dev`), with `--strict-markers --strict-config` for pytest, ruff rules `E,F,I,B,UP,SIM,RUF,C4,PT,S` at line length 120, and pyright strict.
- `uv.lock`, `.python-version`: **new**. Builds are reproducible; CI installs with `uv sync --locked`.
- `requirements.txt`, `requirements-test.txt`, `scripts/setup_env.sh`, `scripts/setup_env.ps1`: **removed**; `uv sync` replaces them. `app` and `app.cmd` stay as thin wrappers over `uv run app`.
- `scripts/check`, `scripts/check.py`: **new**. The one gate (lockfile, ruff lint and format, pyright, ty, unit tests with coverage) for git hooks, agents and CI.
- `src/app/`: fully annotated; `__version__` now reads the package metadata. `oslib.py` relaxes pyright for that one file because its Windows branches use APIs the Linux stubs lack. Formatting is `ruff format` (separate commit, no behaviour change).
- `tests/`: new `test_version.py` and a partial-settings test (coverage is 100% again); a few asserts split for ruff's PT018.
- `.github/workflows/unit.yml`, `integration.yml`: uv with cache; lint, format and types run once on Linux 3.13; weekly `uv audit`. `.github/dependabot.yml`: **new** (uv, npm, actions).
- README, AGENTS.md, test READMEs, docs: commands updated to uv and `scripts/check`.
- Not done yet: Dockerfile and systemd unit, copier conversion, release workflow (next phases).
