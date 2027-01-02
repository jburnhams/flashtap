# Content packs

What Flashtap can teach is data, not code: TOML files in [`src/flashtap/packs/`](../src/flashtap/packs/), read and checked by [`src/flashtap/content/`](../src/flashtap/content/) (the spec's Ontology Registry, §3 and §14). The server refuses to start on a pack that fails the check, and the unit suite runs the same check, so a bad pack never reaches a learner.

```bash
uv run flashtap content check                    # every rule below; exit 1 naming each problem
uv run flashtap content check --packs some/dir   # check another folder of packs (a draft you are writing)
uv run flashtap content list                     # skills by domain and strand, with stage labels and the rounds that play them
uv run flashtap content list --json              # the shape GET /api/content returns (the Content screen)
```

## Principles

- **Skills, not ages.** A skill is a capability plus the parameter ranges it is defined over (`number_range = [1, 10]`, `gpc_phase = ["phase2", "phase3"]`), never one skill per combination (spec §3). Nothing in a pack holds an age or a year group. A Key Stage 1 or later skill is one more `[[skills]]` entry with edges back to these; `tests/unit/test_content.py` adds one to prove no schema change is needed.
- **Stages are labels.** Each curriculum objective carries its framework's own stage label (`EYFS`, `KS1`, `Early level`...) and the skills it maps to; both are the research's, read from the curriculum bundle, not written in a pack. The Content screen shows which stages name a skill; nothing gates on them. What a learner meets next will come from the prerequisite graph and their evidence (plan PRs 4 and 5).
- **Every edge has provenance.** Relation, confidence (`low`, `medium`, `high`: a judgement in words, not a fake probability) and a source id. `src.flashtap_judgement` marks an edge drafted here rather than read from a source: those are the first to review. Edges between skills the curriculum bundle carries are not written in the packs at all (0.50.0): the registry takes them from the bundle (`content/bundle.py`, `imported_edges`; source `src.curriculum_bundle`, the bundle's own confidence), so there is one place to change one. A pack keeps only the edges the bundle has no word for (`part_of`, `related_to`) or no pair for.
- **Objectives are the research's.** A pack holds no curriculum statement (a `[curriculum]` or `[[objectives]]` table is refused as an unknown key): `content/bundle.py` `imported_objectives` reads every objective that touches a skill Flashtap has from the bundle, in the packs' skill ids, with the framework's title from `ids.toml [frameworks]`. A statement the research maps to no skill Flashtap has is not shown, and Flashtap no longer says why it sets one aside.
- **Phonics order is the programme's.** A sequence is a list of sets of GPCs in IPA (UK English). Another programme is another `[[phonics]]` entry; a learner follows one; its order is never shuffled (spec §5).
- **Drafts say so.** Every pack has `status = "draft"` until someone who teaches it has checked it. The Content screen leads with the count of drafts.

## The files

| File | Holds |
| --- | --- |
| `starter.toml` | The first steps: the same animal, colour, shape and number, where a new learner begins, and the same letter, once the first words are shown ([First steps](#first-steps)) |
| `core.toml` | Sources (with edition and the date someone checked them), domains, parameter dimensions |
| `maths-number.toml` | Number to 10 and the counting system: verbal count, counting, cardinality, subitising, numerals, comparison, part-whole, patterns; the Shapes round's skill; misconceptions |
| `literacy-early.toml` | Phonological and phonemic awareness, letter forms, GPCs, decoding, exception words, spelling, comprehension, handwriting; misconceptions |
| `language.toml` | The vocabulary skills the Matching and Colours rounds lean on |
| `phonics-letters-and-sounds.toml` | The default sequence: Letters and Sounds Phases 2 and 3 (51 GPCs), each with three words it is heard in (`example`, `examples`; version 2, 0.23.0), which a Sounds round says: "Find the sound /b/ /b/ /b/, as in bus, bat and bed. Tap the sound /b/." |
| `measures.toml` | Comparing lengths, mass and capacity, coins and notes and their worth, 3-D shapes and turns; three misconceptions ([Measures, money, 3-D shapes and turns](#measures-money-3-d-shapes-and-turns), 0.44.0) |
| `words.toml` | Every word a round uses (was `lexicon.py`'s tables), with its picture, plural, article and its sounds; later words (levels 1 to 3, 0.57.0) for Matching, Hear and find and Listen only, see [Words by level](words.md) |
| `stories-heard.toml` | Stories kept from the Stories screen by `flashtap stories export` (approved stories, the text in use, with their questions); rounds read them from here, never from the live database ([Stories](stories.md)) |
| `geography.toml` | Where places are (0.98.0): the UK's countries and the continents, with the hand-drawn `[[maps]]` the find-it-on-the-map kinds draw from (regions as polygons in a 0..1 square; [Maps](maps.md)) |
| `science.toml` | Cycles (0.99.0): the seasons and the life cycles of a frog, butterfly, plant and chicken, as `[[cycles]]` (cards in order, `rotates` for a cycle with no first card) the ring kinds draw from. |
| `explore.toml` | Try it and see (0.101.0): five skills from the research graph (steering a robot and saying where a run ends, a picture the same each side of a line, mixing two paints, floating and sinking), with no tables of their own: the robot's grids, the stamps, the paints and the things in the tank are in `kinds/robot.py`, `mirror.py`, `paints.py` and `floating.py` (`docs/explore.md`) |
| `music.toml` | Music (0.102.0): four skills from the research graph (keeping a beat, hearing which sound is higher and which louder, making a rhythm), with no tables of their own: the pulses, sounds and rhythms are in `kinds/beats.py`, `tones.py` and `rhythm.py` (`docs/music.md`) |
| `sentences.toml` | Sentences that use a word, written by `flashtap words sentences` and said before Hear and find's question ([Words by level](words.md)) |
| `time.toml` | The days of the week and the months of the year: their order, the one before and after, yesterday and tomorrow; the misconception of swapping yesterday and tomorrow ([Days and months](#days-and-months)) |

## Writing a pack

One TOML file; every table is optional; ids are global across packs (lower case words joined by dots). Keys a model does not know are refused, so a typo is an error, not a silent default. Raise `version` with every change to a pack's content: every round carries the versions of the packs it drew from (`rounds.content_of`: the words and phonics packs, and the packs of the skills it names), each attempt and engine decision stores them, and only the current packs are kept, so a round made from an earlier version is never rebuilt from today's words. An attempt on such a round is refused (400) rather than judged against another round, the Learner screen shows its answer by id, and an engine replay reports the decision rather than remaking it.

```toml
pack = "maths.place_value"
version = 1
title = "Place value to 100"
status = "draft"

[[strands]]
id = "maths.place_value"
domain = "maths"
title = "Place value"

[[skills]]
id = "maths.place_value.tens_ones"
title = "Know tens and ones in a two-digit number"
strand = "maths.place_value"
dimensions = { number_range = [10, 99] }
edges = [
  # written on either end: `from` (other -> this) or `to` (this -> other)
  { relation = "prerequisite_strong", from = "maths.composition.bonds_to_10", confidence = "medium", source = "src.flashtap_judgement" },
]
```

Relations (spec §3): `prerequisite_strong` (normally necessary first; no cycles), `facilitates`, `part_of` (taxonomy; no cycles), `related_to`, `confounded_by` (the other skill can explain errors on this one, such as numeral recognition in a count-and-tap round). Curriculum mapping is an objective's `skills`; a misconception names its `skills` (a misconception's id is also named in `src/flashtap/mistakes.py` when a round's wrong option can show it: renaming one there means keeping the old id for the attempts that stored it); mechanic relations (`teaches`, `assesses_*`) arrive with the mechanics (plan PR 3).

Words: `segments` splits the spelling into graphemes from the GPC inventory (`"oo:uː"` where a grapheme has two sounds); `onset` gives only the first grapheme when a later one is outside the inventory (horse); neither when the first sound is outside it too (aeroplane), which keeps the word out of sound rounds. Decodability after each set is computed from the segments. Split digraphs (`a_e`) need a field of their own when Phase 5 arrives.

## What the check refuses

An id used twice (across every kind); an edge, strand, domain, source or skill that does not exist; an edge to itself or written twice; a `prerequisite_strong` or `part_of` cycle; a skill parameter outside its dimension (a range outside its bounds or reversed, a value not in the set); a GPC taught twice in one sequence; a word segment that is not exactly one GPC, segments that do not spell the word, an onset that is not how the word starts, two words with one picture; an objective whose framework has no title in `ids.toml` or whose skill does not exist; and anything malformed (bad id, unknown key, unknown relation, a source that is not `https`).

## First steps

`starter.toml` (0.14.0; version 2 in 0.15.0) holds the easiest skills there are: find the same animal, the same colour, the same shape, the same number, and the same letter. Each round shows the thing big, says "Find the same one" (or the same colour, shape, letter, number), and lays out two tiles at its first step, never more than four; the wrong tiles are always unlike the right one (another animal, another colour or shape, no look-alike letters, numbers one to three first), because these rounds teach what a round is, not a mix-up. Nothing has to be named, counted or heard on its own. From three tiles Same colour's right tile is another shape of that colour, and Same shape's is the shape in another colour beside a wrong tile in the shown colour, so the step up asks for the one thing and not the picture. Same letter (template 2, 0.22.0) also says the letter's name and then its sound, in the prompt, on each tap and in the answer on a miss ("Find the same letter: b, /b/.", "Yes! That's b, /b/."), so the letter is heard as well as seen; the sound is the letter's one-letter GPC, said pure like every other sound (`flashtap.voice`).

Each first-steps skill is a strong prerequisite of a skill a practice kind assesses (animal → the words for pictures, colour → the colour words, shape → the shape names, letter → knowing letters by name, number → reading numerals), and from policy `utility@7` the engine opens a kind only once the learner has **shown** every skill it waits on: the strong prerequisites of each skill the kind names, and each of its secondary or confound skills that another practice kind teaches. Shown means rated known on answers of the learner's own (or a grown-up's "can do it"), never inferred from the graph.

From `utility@8` (0.15.0) the owner's list sets the start: the very first rounds are numbers to five, colours, shapes and animals, and letters and sounds wait. Every kind that names a literacy skill (Same letter, Capitals, Sounds, Listen, Sort by sound, Letters) also waits on the **first words** (`policy.FIRST_WORDS`: the words for pictures, the colour words, the shape names and counting a set), and every kind that names a sound (`literacy.gpc.*`, `literacy.phonemic.*`) also waits on the letters matched small to capital (Capitals). This is the scheduler's order, not a graph edge: no source puts colours before letters, and an edge would also move the estimates. So a new learner begins on Same animal, Same colour, Same shape and Same number; then opens Matching, Colours, Counting and Quick look; then Shapes, Missing number, Order and Give; then Same letter, then Capitals; then Sounds and Sort by sound; then Letters and Listen. A learner who gets everything right opens every practice kind in about 60 rounds under `utility@9` (0.19.0: a stair steps up on every right first answer, and an open kind whose skill is not yet known comes before more of what is known), Same letter after about 30 and the sound kinds after about 60 (`tests/unit/test_engine.py`); under `utility@8` it was about 250. Each kind starts at its own easiest step and climbs by its stair.

`maths.number` version 2 adds two `src.flashtap_judgement` edges for that order: counting a set is a strong prerequisite of saying one more (Missing number) and of putting numerals in order (Order). Rounds and decisions made from version 1 are not rebuilt (see "Writing a pack", above, on `version`).

### The pathway (`utility@23`, bands from the bundle since `utility@25`)

What a kind waits on is one or two steps deep, so on its own it let a quick learner open nearly every later kind at once (coins before letters). The pathway (`src/flashtap/engine/pathway.py`) places every practice kind in one of seven ordered bands, following the order the EYFS and key stage 1 programmes set things out in: first steps; first words and counting; letters, sounds and number to 10; early reading and number patterns; number to 20, measures, shapes and time; quarters, money, turns and the clock; telling the time in full. A kind is a candidate only once its band is open, and a band opens once two thirds of the skills of the band before it are shown. The bands are titled by what is in them, never by an age or school year, and like the first words this is the scheduler's order, not a graph edge. Within what is open, no new kind comes in while three topics are being learnt, and when two of the last three rounds were on topics not yet shown, the next is on one that is, so known topics stay mixed in. From `utility@25` the bands are the curriculum bundle's (eight, L0.1 to L2.1, titled in `pathway.TITLES`): a kind is in the band its primary skill has there, so a skill is placed once, in `learning-research`, by the earliest band any source curriculum teaches it. `utility@23` and `@24` keep the hand-placed table (`pathway.LEGACY_BANDS`) so their decisions replay. A kind that waits on something the scheduler adds (first words, the letters, the clock) drops that wait when the thing it waits on is in a later band. **For review**: whether each kind sits in the right band.

## The curriculum bundle

`learning-research` exports the whole skill graph, the same for every app and with no app's ids in it
(`curriculum/tools/export_bundle.py --out <file>`, schema 2.x): bands, skills, prerequisite edges with a confidence,
misconceptions, parameter scales and the objectives of the curricula mapped to them. Flashtap keeps the whole graph,
so a new round can credit any research skill without a step here:
`flashtap content sync <file>` reads an export, adds the `flashtap` alias to each skill (its research id, unless
`src/flashtap/curriculum/ids.toml` renames it; that file holds legacy renames only, plus a title for each curriculum
framework) and writes `src/flashtap/curriculum/bundle.json`. The result is committed, so Flashtap builds and deploys
without reaching the research repo, and syncing it again changes nothing (a test checks that). The packs and the engine
use only the skills they play: prerequisite chains are joined across the others (a chain takes its weakest link's
confidence) and objectives that touch no pack skill are left out. A pack skill the graph lacks fails
`flashtap content check`, and a rename whose skill the export lacks fails the sync. A deployment that has stored a
`curriculum_bundle` input snapshot must store the new one (`templates.save_default_snapshots`) for template
verification to see new skills.
`src/flashtap/curriculum/templates.json` is the research's old record of which round
teaches which skill, with its exercise variants and scale links, moved here when the research stopped holding anything
about Flashtap; no code reads it yet.

**What is covered, and what cannot be** (0.153.0, `content/coverage.py`). `flashtap content coverage [--subject S] [--band L0]
[--missing] [--json]` counts each skill of the graph once, by its best practice round: live, on trial, a draft, or none.
Skills that no round can ask (speech, handwriting, the learner's own writing) are named with their reason in
`src/flashtap/curriculum/cannot_ask.toml` and counted apart, so the "none" column can reach nothing. Only English for
Reception and Key Stage 1 has been read for that list. `flashtap content adopted` prints the skills whose live round has
been played, with at least 12 first answers from one learner and nobody ever stuck on it; learning-research's
`curriculum/tools/adopt.py` takes that list and moves them out of draft. It prints research ids and nothing about a learner.

Objectives (`Registry.objectives`, the Content screen's Curriculum tab, `flashtap content check`'s count) come from the same bundle and are written nowhere else: the packs lost their `curriculum-uk-eyfs`, `-ks1` and `-lks2` files in 0.54.0, so there is one place to change a statement and the skills it maps to, and the other curricula the research maps (Scotland, Australia, Montessori) show with no pack of ours.

The skills' edges come from the bundle (`registry.edges` is the packs' own edges and the bundle's, `imported_edges`; a pair in
`DELIBERATE` keeps the pack's edge instead). The packs still hold the skills the engine reads (parameters, steps, policy), so two
descriptions of the skills and objectives exist, and `flashtap content check` (by default, on the packaged packs; `--packs <dir>` checks a folder's validity only and does not compare) compares them (`content/bundle.py`, `drift`) and fails when they disagree:

- a skill the bundle names that no pack has;
- an edge a pack states on a pair the bundle also has, among `prerequisite_strong`, `facilitates` and
  `confounded_by`: the same relation is a duplicate, a different one a conflict (the packs' `part_of` and `related_to` are not compared; `spirals-into` and `cross-link` read as `related_to`; only
  `prerequisite_strong` gates, `engine/model.py`);
- an objective a pack lists, with skills the bundle carries, that the bundle does not map (under its code or an alias), and the same objective listing different skills than the
  bundle's, and a bundle alias that no pack lists.

A pack edge on a pair the bundle has no edge for is a `note:` under the check's output, for a person to look at: the bundle collapses
chains through skills it does not carry, and the packs hold edges the research has not met. Skills the bundle does not
carry (no round practises them yet: the comprehension goals, converting units) are not drift. A difference decided on
purpose goes in `DELIBERATE` with its reason; an entry whose two sides now agree is an error.

On 2026-12-03 the owner settled four differences in favour of the research graph, and the packs follow it
(`maths.fractions` 2, `starter` 3, `maths.time` 5, `maths.number` 6): half of an amount no longer waits on half of a
shape (the shape `facilitates` it); Matching by word no longer waits on matching a picture, so it can be offered from
the first session (the pathway still holds it back until its band opens); the minute is `related_to` five minutes, not
after it; and reading numerals no longer gates matching a numeral to a quantity.

## Days and months

`time.toml` (0.32.0) holds five skills in strand `maths.time`: the days of the week in order, the day before and after, yesterday and tomorrow, the months in order and the month before and after. Each is a strong prerequisite of the next (days in order, then a day's neighbour, then yesterday and tomorrow; days in order, then months in order, then a month's neighbour), all `src.flashtap_judgement`. Rounds are in `src/flashtap/kinds/dates.py`:

| Kind | Asks | Steps |
| --- | --- | --- |
| Days in order | a run of days into first, second..., the first named | 3 and 5 days from Monday with numbers; 5 and 7 from Monday; then 4 and 7 from any day, round past Sunday |
| Missing day | "Friday, Saturday, ?, Monday": the gap, with the days beside it among the wrong ones | from Monday with 2 and 3 to pick from, never numbered; 3 from a run inside the week; then from any day with 3 and 4 |
| Tomorrow | "Pretend today is Tuesday. What day is tomorrow?" | tomorrow only with 2 and 3 to pick from, with numbers; 3 without; then yesterday or tomorrow with 3 and 4 |
| Months in order | as Days in order, over the year | 3 and 4 from January with pictures and numbers; 4 and 6 with numbers; 6 with names only; then 4 and 6 from any month |
| Missing month | as Missing day | from January with pictures, then names only, never numbered; then from a run inside the year; then from any month |

The names are fixed lists in the code, as numerals are, and a tile shows the word and says it when tapped. At the first steps a tile has a cue for a learner who cannot read the names yet (the owner, 2026-11-29): a day its number under its name (Monday 1), a month a picture of its season or the day it is known for (❄️ January, 💝 February, 🌷 March, 🐣 April, 🌸 May, ☀️ June, 🏖️ July, 🍦 August, 🎒 September, 🎃 October, 🎆 November, 🎄 December) with "12 December" under it. The steps take the picture away, then the number, one lever at a time and before a run may start anywhere (`Level.cue`, `dates.cue`); a round played by hand has every cue, and the transfer kinds none. Missing day and Missing month never show a number (the owner, 2027-01-01): the gap was found by counting to it. Every one of these rounds is `read_aloud`: Play reads its tiles once in turn after the prompt, each lit as it is said, and says a tile's word when a mouse comes over it, so reading is never needed. Missing day and Missing month (and Missing number) give their run as `run`: Play reads it after the question a part at a time, each lit, "missing" for the gap, and leaves the gap lit and pulsing until the round is answered (strata-react's `ReadAlong`).

The first-sound picture kinds (Sort by sound, Same first sound) have word cues by step too (`kinds.words`, the owner, 2026-11-29): at the first steps each picture's word is under it and the pictures are read out; then the word goes and the reading out stays; at the hardest step a picture says its name only when a mouse comes over it (`say_on_hover`). The printed word goes first because its first letter can stand in for hearing the sound (cap and corn share a letter; kite and cap share a sound but not a letter); the speech stays longest because hearing the word is the skill. Same first sound (version 3, 0.44.0) is asked in stages, as the owner found it confusing with the tiles up while the question was said: it first shows and says "This is a fork. Listen to how fork starts.", then says the sound on its own and asks for the picture that starts with it, and only then do the tiles appear (`Round.lead`). It and Sound talk wait until every sound has a clip (`sounds_unvoiced`), as a sound with no clip is described through an example word that may be one of the tiles. Sort by sound is version 3 and Same first sound version 2 for the new steps; earlier rounds of either are not rebuilt. The week starts on Monday, as in UK schools and ISO 8601, so "first in the week" has one answer. No round reads the real date: "today" is a day the round names, so a round rebuilds the same on any day. Tomorrow always offers the day on the other side of today, even at two tiles; tapping it (in Tomorrow, or in the transfer kind Today) is `maths.time.misconception.yesterday_tomorrow` (`flashtap.mistakes`).

From policy `utility@15` every time kind also waits on the first words and on Missing number (`policy.TIME_WAITS`): a day is a word heard and seen, and the day after is the number after on the week. Like the first words before letters this is the scheduler's order, not an edge. An all-right learner opens them after Missing number, the week before the year (`tests/unit/test_engine.py`).

The key stage 1 statements on time are objectives in the curriculum bundle (since 0.54.0; before that `curriculum-uk-ks1.toml` held them). The programme sets them out by year, and the research's objective ids keep it (`uk_ks1.y1...`). Telling the time to the hour, half past and five minutes maps to the clock skills below (0.33.0).

## Telling the time

`time.toml` version 2 (0.33.0) adds three skills: to the hour and half past (`maths.time.hour_half`, a strong prerequisite from reading numerals, facilitated by the days in order), quarter past and to (`maths.time.quarter`), then five minutes (`maths.time.five_minutes`), each on the one before: the order key stage 1 teaches them. Rounds are in `src/flashtap/kinds/clocks.py`, and Play draws each clock with strata-react's `ClockFace`, whose hour hand moves between the numbers as the minutes pass, as on a real clock:

| Kind | Asks | Steps |
| --- | --- | --- |
| O’clock and half past | "Find half past three." among clocks | o’clock with 2 and 3 clocks; then o’clock and half past with 2, 3 and 4; then 4 with only 12, 3, 6 and 9 on the clock |
| Quarter past and to | as above | quarter past and to with 2 and 3; every quarter with 3 and 4; then 4 with the quarters only, then with no numbers |
| Five minutes | as above | five, ten, twenty and twenty-five past with 2 and 3; every five minutes with 3 and 4; then the quarters only, then no numbers |

A time is said in UK English on a 12-hour clock ("quarter to four", "twenty-five past ten"), the same words as strata-react's `clockWords`. The numbers go one step at a time and only after the times have widened, and every clock in a round gets the same, so none points at the answer (`clocks.cue`); a round played by hand and the transfer kinds keep all twelve. The wrong clocks are named for their slip: the hands read the other way round (`swapped_hands`, which comes first whenever it makes another time, and is `maths.time.misconception.clock_hands` in `flashtap.mistakes`), past read as to (`past_to`: quarter past three for quarter to three), the hour either side (`near_hour`) and other minutes on the same hour (`near_minutes`). The clock kinds wait on `TIME_WAITS` like the days (policy `utility@16`).

## Telling the time in full

`time.toml` version 3 (0.34.0, the owner: "do Drawing the hands, and showing digital times beside the clocks and anything else related - this should be extensive") adds twelve skills, each with a practice kind and a transfer kind (`src/flashtap/kinds/timekeeping.py`). Every clock is drawn by strata-react's `Clock` in the face the round names: the classroom clock, a railway clock with no numbers (the transfer kinds of setting), a classic clock with Roman numerals, or a digital clock of seven segments or plain figures. A tile's clock shows its digits under it once the round is over, so every clock answered is also seen written.

| Skill | Practice kind | Asks | Transfer kind |
| --- | --- | --- | --- |
| Set the hands to o’clock and half past | Set the clock: hours | strata-react's `SetClock`: the hands are dragged, pressed or keyed to "Set the clock to half past three.", then Check | Station clock: hours (no numbers) |
| ... to quarter past and to | Set the clock: quarters | as above, the minute hand stopping at quarters | Station clock: quarters |
| ... to five minutes | Set the clock: five minutes | as above, at fives, the minutes round the rim at first | Station clock: five minutes |
| Match a digital time to a clock | Digital clock | a digital clock shown, the analogue clock with the same time picked | Clock to digits (the other way) |
| Tell the time to the minute | To the minute | "Find seven minutes past three." among clocks | What time: to the minute |
| Find a time later or earlier | Later | "It is half past two. What time will it be in a quarter of an hour?" | Earlier |
| Find how long from one time to another | How long | two clocks, the start and the end, and the time between in words | How long: digital |
| Know the facts of time | Time facts | "How many minutes are there in an hour?" | Time facts the other way ("60 of these in an hour") |
| Know the parts of the day | Parts of the day | an event ("eat breakfast") and the part of the day it happens in | What might you be doing |
| Put a day's events in order | The day in order | the events of a day arranged in order | First in the day |
| Read the 24-hour clock | 24-hour clock | a 12-hour time with am or pm, its 24-hour digits picked | 24-hour clock in words |
| Read Roman numerals on a clock | Roman numerals | "Find five past one." among Roman clocks (IIII for four, as a clock writes it) | Roman numbers |

A set clock is judged as a tap: the server sends every time the minute hand can stop at as an option (`Mechanic.SET_CLOCK`, in the choose family), and Play checks the option whose `picture` is the time the hands show, so the traps (hands swapped, past for to, the hour next to it) and the misconceptions read as on a Find the clock round. Its steps take the cues away one by one: the digits under the clock as the hands move, then every number, then the quarters, then none. Three new misconceptions are named and probed: an hour of 100 minutes (`decimal_time`), a 24-hour time kept as the 12-hour one (`am_pm`) and IV read as VI (`roman_order`).

Every key stage 1 statement on time and the Year 3 and 4 ones map to them (0.33.0; now objectives in the curriculum bundle).

From policy `utility@17` the engine also keeps a **balance of areas** (the owner, 2026-11-29: "it's now only showing or mostly only showing time/dates questions ... need to ensure a balance of Qs"): every kind belongs to an area (time, number, shapes, letters and sounds, words; `policy.AREAS`), an area that had two of the last six rounds waits while another has a kind open, a new skill waits while the one introduced in the last three rounds is still new, and the chance share is spread over the areas first. On simulated strong learners, time went from 51% of the rounds after it opened to 29%, and the longest run of one area from 32 rounds to 4; skills learnt over six sessions went from 16.9 to 16.0 (simulated learners do not tire of one area).

## Halves and quarters

`fractions.toml` (**new**, 0.35.0; the owner: "you asking about quarter to and quarter past but no other fractions are covered. surely should do halves and quarters of shapes etc as well / first?") adds Year 1's fractions, each with a practice kind and a transfer kind (`src/flashtap/kinds/fractions.py`); shapes are drawn by strata-react's `FractionShape`. Sharing fairly (`maths.patterns.equal_sharing`, in `maths-number.toml` since 0.1, version 3 gives it an edge from giving a number) gets its first kinds too.

| Skill | Practice kind | Asks | Transfer kind |
| --- | --- | --- | --- |
| Find half of a shape | Find the half | "Find the shape with half shaded." among shapes cut into parts that are not the same size, quarters and thirds; steps go from circles and rectangles in strips to every shape cut every way, then different shapes on one round | What part: halves (a shape shown, "one half" or "two parts, not halves" picked among words) |
| Find a quarter of a shape | Find the quarter | as above, for one of four equal parts | What part: quarters |
| Find half of an amount | Half of | "Put half of the 8 apples on the plate." (any half; the pile is the whole), to 6, 10, then 12 | Half of: how many (numerals) |
| Find a quarter of an amount | A quarter of | as above, of 4 and 8, to 12, then 16 | A quarter of: how many |
| Share fairly | Share fairly | "Which shares the 6 apples fairly between 2 plates?", each tile the plates' shares side by side; then 3 plates. From the second step (version 3) a tile "Can’t be shared equally" is always among the tiles: right for an amount that leaves some over whatever the shares (7 between 2, about one round in three), wrong when it shares fairly (feedback says how many on each plate) | Fair share: how many |

The order is the one Year 1 sets them out in: a half before a quarter, a shape (seen) before an amount (counted). Halves wait on naming shapes, a quarter on a half, an amount on its shape and on giving a number. `time.toml` version 4 gives quarter past and to a strong edge from a quarter of a shape and half past a weaker one from a half, so from policy `utility@18` the quarter clock kinds open only once a quarter of a shape is shown. The shape kinds always offer a shape cut into parts of different sizes, the trap for `maths.misconception.unequal_parts` (calling any one of two parts a half). Thirds and three quarters are Year 2's and are only ever wrong answers. `curriculum-uk-ks1.toml` version 4 maps Year 1's two fraction statements.

## More and fewer, bonds, doubles, adding and taking away

0.36.0, the second strand of the Year 1 audit ([curriculum-year1.md](curriculum-year1.md)): seven practice kinds and seven transfer kinds (`src/flashtap/kinds/calculation.py`), over skills `maths-number.toml` already had, with `maths.calculation.add` and `maths.calculation.subtract` new in version 4.

| Skill | Practice kind | Asks | Transfer kind |
| --- | --- | --- | --- |
| Tell which has more, fewer or the same | More or fewer | "Which has more?" among groups to 5, then more or fewer to 10; at the last step the group with fewest is spread out wide, so it looks longest (asked for fewer, the answer is spread out and the trap is the next smallest, bunched up and so shortest), the trap `longer_is_more`; every group of a round is drawn in one square, worked out so the biggest fills its tile, so a thing is the same size in every tile (0.44.0) | More, fewer or the same (two kinds in rows, one above the other) |
| Recall the pairs that make each number to 5 | Bonds to 5 | "3 and how many make 5?", one part drawn with a spot for each one missing, then no spots | Pairs to 5 ("Which two make 4?") |
| Recall the pairs that make 10 | Bonds to 10 | as above, wholes 6 to 10 | Pairs to 10 |
| Know doubles to 10, then to 20 | Doubles | "Double 3 is how many?", two groups drawn, then "3 + 3", then doubles to 20 | Double what? ("8 is double what?") |
| Tell odd from even | Odd or even | "Is 5 odd or even?", the pictures set out in pairs, then the numeral to 20 | Find the even (or odd) number |
| Add two numbers to 20 | Add | "2 + 3 = ?" with pictures to 5 and to 10, then numerals to 10 and to 20 (a one-digit number to a two-digit one, as Year 1 sets it) | Missing number: add ("3 + ? = 5") |
| Take away to 20 | Take away | "5 − 2 = ?", every picture drawn with those taken away crossed out, then numerals | Missing number: take away ("7 − ? = 4") |

Each waits on the one it stands on (strong edges): More or fewer and Doubles on counting a set, Odd or even on doubles, seeing a number as two parts on giving a number (so Bonds to 5 does not open before a learner can count out), Bonds to 10 on Bonds to 5, Add on Bonds to 5, Take away on Add. The wrong numbers are the ones the slips give: the part already shown (`given`), the whole (`whole_amount`), the other operation (`wrong_operation`), the number not doubled (`not_doubled`), the other parity (`other_parity`). `curriculum-uk-ks1.toml` version 5 maps Year 1's comparing, +/− and = statements, bonds within 20, adding and taking away to 20, missing numbers and doubling.

## Counting on to 100, in 2s, 5s and 10s, and number words

0.37.0, the third strand of the Year 1 audit ([curriculum-year1.md](curriculum-year1.md)): three practice kinds and three transfer kinds (`src/flashtap/kinds/counting.py`). `maths-number.toml` version 5 adds `maths.verbal_count.steps` and `maths.numerals.words`; counting across a decade was there with no round of its own. `core.toml` version 2 adds the `steps` dimension and `words` as a representation.

| Skill | Practice kind | Asks | Transfer kind |
| --- | --- | --- | --- |
| Count across a decade | Count on | "57, 58, 59, ?, 61": a run of five that crosses a ten, to 30, then to 100, then counting back, then the ten itself missing | What comes next ("What comes after 39?") |
| Count in 2s, 5s and 10s | Count in steps | "Count in 2s. 12, ?, 16, 18, 20": 10s, 2s to 20, 5s to 50, then any of them forwards or back, always multiples | Count the groups (groups of 2, 5 or 10 drawn in boxes, ten as two rows of five: how many in all?) |
| Read numbers to 20 in words | Number words | "Find the word for 18." among words, to 10 then to 20; at the last step each -teen beside its -ty word (eighty for 18) | Word to number (the word shown, never said) |

Each waits on the one before (strong edges): counting across a decade on one more and one less (Missing number, the run to 20), counting in steps on counting across a decade, number words on one more and one less and on Letters (`literacy.gpc.initial_letter`), as a word is read, not heard; Number words' tiles are not read aloud for the same reason. The wrong answers: the ten before still said, or the next one (`wrong_ten`: 31 for 41, 50 for 40); counted up in a run that counts back (`wrong_way`); one on in a run of steps (`in_ones`); the number of groups (`groups_counted`); a teen's -ty twin (`teen_ty`, the new `maths.misconception.teen_ty`, probed at Number words' last step); a word that starts the same (`look_alike`); and a teen's digits reversed (`reversal`, `maths.misconception.teen_reversal`, offered by Count on across 10 and 20 but not probed, as its last step's gap is always a ten). `curriculum-uk-ks1.toml` version 6 maps Year 1's counting to and across 100, counting in multiples of 2, 5 and 10, one more and one less, and numbers to 20 in words.

## Hearing and reading words

0.42.0, the fourth strand of the Year 1 audit ([curriculum-year1.md](curriculum-year1.md)): five practice kinds and five transfer kinds (`src/flashtap/kinds/phonics.py`). The skills were in `literacy-early.toml` with no round; version 2 of that pack orders them with strong edges and adds two misconceptions. The words are the decodable pictures already in `words.toml` (each split into its sounds, `segments`), so no picture was added and no other kind's rounds change; the tricky words (Letters and Sounds Phases 2 to 4, then the national curriculum's Year 1 list) and the thirty short sentences Missing word reads are in `kinds/phonics.py`, as drafts like the packs: they will move into a pack with the sentences skill.

| Skill | Practice kind | Asks | Transfer kind |
| --- | --- | --- | --- |
| Blend spoken sounds into a word | Sound talk | "/k/ /æ/ /t/", the sounds alone, never the word, and its picture found: three sounds with every first sound different, then one starting the same (cap beside cat), then two letters for a sound (sh, ee, ar), then any word, two-syllable ones too, beside one that rhymes | Robot talk (a picture, and a robot saying its sounds, half the time with one changed: is it right?) |
| Hear which words rhyme | Rhyme | "Which one rhymes with cat?" with its picture: two, then three pictures; then one that starts like the word (car); then four, with one that has its vowel but not its end (map) | Odd one out (three pictures, two rhyme; with two to pick from, the word to rhyme with is shown big) |
| Split a spoken word into its sounds | Count the sounds | "How many sounds in fish?": words of two and three sounds, then words with two letters for a sound (the letter count offered), then up to five sounds. Words with x are left out, as x writes two sounds | Sounds to picture ("Which picture has 3 sounds?") |
| Read a word by blending its sounds | Read the word | a word written and never said, its picture found; steps as Sound talk, with a picture starting with the same letter from the second | Word for the picture (the picture, its word among written ones that start the same or rhyme) |
| Read common exception words | Tricky words | a word said and found among written ones: Phase 2's six, then Phase 3's, then Phase 4's, then the Year 1 list beside words spelt alike (she for the) | Missing word (a sentence heard in full, shown with a tricky word missing) |

Each waits on what it builds on (strong edges, `literacy-early.toml` version 2): Rhyme on the first words (`language.vocabulary.receptive`), as a rhyme is heard in the pictures' words; Sound talk on hearing a word's first sound (was facilitates); Count the sounds on Sound talk (was related to); Read the word on Sound talk and on Sounds (`literacy.gpc.grapheme_from_sound`, which stands in for saying a letter's sound until a round can hear speech); Tricky words on Sounds. As literacy kinds they also wait on the first words, and the sound ones on Capitals (`engine/policy.py` `needs`). The wrong answers: a word that starts the same (`same_start`: the rhyme slip in Rhyme, `literacy.misconception.rhyme_start`, probed from its third step; the first-letter guess in Read the word, `first_letter_guess`, probed from its second; in Sound talk the skill itself, so it names none); a word that rhymes (`same_rime`). Rhyme, Odd one out and Sounds to picture read their tiles aloud, as hearing the pictures' words is the round; Sound talk, Read the word and Count the sounds do not; one with the same vowel (`same_vowel`); the letters counted (`letters_counted`, `literacy.misconception.letters_for_sounds`, probed from Count the sounds' third step); a robot's word taken for the word (`wrong_sound`); a tricky word spelt alike (`spelt_alike`). `curriculum-uk-ks1.toml` version 7 maps five Year 1 word-reading statements (decoding, sounds for graphemes, blending unfamiliar words, exception words, words of more than one syllable), the first from the English programme.

## Measures, money, 3-D shapes and turns

0.44.0, the fifth strand of the Year 1 audit ([curriculum-year1.md](curriculum-year1.md)): seven practice kinds and seven transfer kinds (`src/flashtap/kinds/measures.py`) over a new pack, `measures.toml` (three strands, seven skills, three misconceptions). Every picture is drawn by strata-react, never a photo: `LengthBar` (a ribbon, a pencil or cubes on a frame every tile shares, so lengths compare by eye), `Balance` (two pans, the heavier side down), `FillLevel` (a glass and its water), `Money` (UK coins to scale with their shapes and metals, and notes), `Solid` (seven 3-D shapes, hidden edges dashed) and `TurnArrow` (an arrow and the turn it makes). A round or option carries the drawing as data (`Round.drawing`, `Option.drawing`, one of six shapes told apart by `kind`), and the board draws it on a tile or as the big picture, named for a screen reader only by what it is.

| Skill | Practice kind | Asks | Transfer kind |
| --- | --- | --- | --- |
| Compare lengths and heights | Longer and taller | "Which is longer?" of two bars far apart, then the longest or shortest of three, then towers (tallest or shortest), then cubes one apart | How many cubes (a row or tower counted) |
| Compare mass | Heavier | a balance read: the heavier, then heavier or lighter, then a big light thing against a small heavy one (a balloon and a stone), then level pans with "the same" as a tile | Which balance ("The melon is heavier than the cherries": the balance with that side down, the other side down and level) |
| Compare capacity | Full and empty | the full or the empty glass, of two then of three, then the half-full one among quarters, then the most or least water | How full (a glass named: empty, nearly empty, a quarter full, half full, ...) |
| Recognise coins and notes | Find the coin | "Find the 5p." among two coins of different metals, then more, then coins alike (the 10p beside the 5p), then the note with the same digits (£5 beside 5p) | Name the coin (a coin or note, its value among words) |
| Which coin is worth more | Worth more | the coin worth more where the bigger is worth more, then any two, then the bigger coin worth less (2p beside 10p), then the most of four | More pence ("Which is worth more: 5p or 20p?", heard and read) |
| Name 3-D shapes | 3-D shapes | the cube, sphere, cone and cylinder, two then three of them, then all seven with a look-alike beside the shape (cube and cuboid), then a face's flat shape among them | Name the shape (a shape drawn, its name among words, a face's flat shape too) |
| Whole, half, quarter and three-quarter turns | Turns | where an arrow points after a half turn, then a half or whole one, then a quarter turn clockwise (the other way round as the trap), then either way, then three quarters too | Name the turn (the turn drawn, its name among words) |

Each waits on what it builds on (strong edges, `measures.toml`): Longer and taller on More or fewer (`maths.comparison.more_fewer`), Heavier and Full and empty on Longer and taller (Full and empty is also helped by a half of a shape), Find the coin on numerals, Worth more on Find the coin, 3-D shapes on Shapes (`maths.geometry.name_2d`), Turns on a quarter of a shape. The wrong answers: the other end (`other_end`), one not the most (`not_the_most`), a level balance (`level`), the bigger thing (`bigger_looks`, `maths.misconception.bigger_is_heavier`, probed from Heavier's third step), another level of water (`other_level`), a coin alike (`looks_alike`), pence for pounds (`pence_pounds`), the bigger coin (`bigger_coin`, `maths.misconception.bigger_coin_more`, from Worth more's third step), a face's flat shape (`flat_face`), the other way round (`other_way_round`, `maths.misconception.turn_wrong_way`, from Turns' third step), no turn (`no_turn`) and another turn (`other_turn`). How full, Name the coin, More pence, Name the shape and Name the turn read their tiles aloud, as their tiles are words. `curriculum-uk-ks1.toml` version 8 maps five Year 1 statements (comparing and measuring lengths, mass and capacity; coins and notes; 3-D shapes; turns).

## Position and direction on a row

0.55.0 (`utility@27`, `src/flashtap/kinds/position.py`, skills in `measures.toml`): three practice kinds and three transfer kinds, taken from the research's position strand. The pictures sit in one row, shown from the front on one line (`PictureRow` in `web/play/Board.tsx`), and the tiles are the same pictures. In, on and under need scenes and are not asked yet; left and right from another person's side (`left_right_other`) and up, down and grids are later skills.

| Skill | Practice kind | Asks | Transfer kind |
| --- | --- | --- | --- |
| Say where something is (`position_words`, L0.3) | Next to | "Which one is between the cat and the dog?", then next to one of five, then just left or right of one (the other side's neighbour is the slip) | Which is true (four sentences about who is between whom, exactly one true) |
| Tell left from right (`left_right`, L0.4) | Left and right | the left or right end of three, then four, then the picture on a named one's left or right | Say where it is (a picture's side in words: left, middle, right) |
| Follow moves along a line (`directed_moves`, L1.1) | Hops along a row | a frog hops one place right, then up to three, then either way: "What does it land on?" | Where did it start (the frog has landed; the picture it left) |

Position words come first, then left and right, then moves, then turns (the bundle's strong edges). A row never offers a picture that is also right (the other neighbour of a named picture), so each round has one answer. Where the question is which side a picture is on, or what is between two of four, the tiles keep the row's order: shuffled, a wrong picture could be the one on the right.

## Tally, pictogram, tens and ones, number line and equal groups

0.57.0 (`utility@28`, `src/flashtap/kinds/charts.py` and `kinds/structured.py`, skills in `packs/maths-structure.toml`): six practice kinds and five transfer kinds, taken from the research's exercises `place_value_magnitude_line`, `equal_groups_arrays_builder` and `pictogram_and_tally_builder`, each drawn by the strata-react picture that was written for it (`BaseTenBlocks`, `NumberLine`, `EqualGroups`, `TallyMarks`, `Pictogram`). The skills are the bundle's (`ids.toml`, re-synced), so each sits in the band the research puts it in. A wrong tile names the slip that chose it (`distractors.py`: bundles of five counted as ones, pictures counted for what they stand for, the other end of "most", the nearest numbered tick, the number in one group for all of them), but no misconception in the packs predicts any of them yet, so none is probed.

| Skill | Practice kind | Asks | Transfer kind |
| --- | --- | --- | --- |
| Pictograms with one picture for each thing (`pictogram_one`, L0.4) | Which has the most | two rows, then three, then "the fewest" as well, then four; the tiles are the rows' names, read aloud | How many pictures (the same graph, how many are in a row) |
| Tally charts (`statistics.tally_charts`); scaled pictograms (`pictogram_scaled`, L1.3, no held-out kind yet) | Count the tally, Read the pictogram | strokes to 10, 20 and 30 in bundles of five; a row's number with each picture one, two, five, then ten (a key on the graph, said in the question) | Tally for a number (find the tally among tallies) |
| Tens and ones in a two-digit number (`tens_ones`, L1.2) | Tens and ones | blocks to 20, 50, then 99; the digits swapped and the tens alone are the slips | Blocks for a number (find the blocks among blocks) |
| A number on a number line (`number_line`, L1.2) | Number line | a dot on a line to 10 with every tick numbered, to 20 with every fifth, to 100 with every tenth (the dot on a five) | Line for a number (find the line among lines) |
| Equal groups of 2, 5 and 10 (`times_2_5_10`, L1.3) | Groups of | equal groups of dots, how many in all, pairs to 10, then fives to 25, then tens to 50 | Add the groups (the same total as a sum, no picture) |

A row of a pictogram is named by an animal in the picture catalogue with a one-word title ("Cats"), and drawn as words: `Pictogram` draws its marks as circles, so a learner who cannot read yet needs a grown-up for the rows (the tiles of Which has the most are read aloud). What waits on what: every numeral kind waits on the numerals to five (`policy.CHART_WAITS`), Which has the most on comparing groups, and the bundle's own edges hold the rest (Groups of on Share fairly, Tens and ones on number words). A tile that is a drawing (the transfer kinds) is told apart by its place ("the first"), never by what it shows; `BaseTenBlocks room` gives the tiles one scale. Not asked yet: arrays and the commutative rotation, tables to 12, scaled bar charts and "how many more" from a chart (`compare_categorical`), number lines with two-digit estimating, and dot patterns by arrangement (`DotArrangement` needs the layout from strata-python's `arrange`).

## Transfer kinds

A skill a learner gets right in the one kind of round that practises it may be that game learnt, not the skill (spec §11, "strong skill in one mechanic only"). So every skill a practice kind assesses has one **transfer kind** (`rounds.TRANSFER`, 0.13.0): the same skill asked another way, held out of practice (Mixed and Play's list never offer it; the engine plays it only to check a skill it rates known; `src/flashtap/learners/transfer.py`). A skill is Generalised only once its latest two answers there are right.

| Skill | Practised in | Checked in | What changes |
| --- | --- | --- | --- |
| Find the picture for a spoken word | Matching | Hear and find | the word is only heard; Matching shows the picture to match |
| Know the colour words | Colours | Colour box | every shape of the colour, of any shape, into a box; not the one shape of it |
| Name flat shapes | Shapes | Shape box | every circle (say), of any colour, into a box; Shapes shows the coloured shape it names |
| Count a set of things | Counting | Which group | a number is said and the group with that many is found; Counting gives a group and asks its numeral |
| See how many without counting | Quick look | Quick dots | dots instead of pictures |
| Say one more and one less | Missing number | One more, one less | asked straight out, not inside a run whose rhythm can carry a learner to the gap |
| Put numbers in order | Order | Biggest number | one end of a set picked, not a row arranged |
| Give a number of things | Give a number | Number card | the number is a numeral on a card, never said |
| Match capital and small letters | Capitals | Small letters | one capital, its small letter picked among look-alikes; pairs can be matched by elimination |
| Find a word that starts with a letter's sound | Letters | Letter box | every picture that starts with the letter into its box; not the one picture |
| Hear the first sound in a word | Sort by sound | Same first sound | no letters at all: a picture that starts like the named one |
| Find the same animal | Same animal | Animal twins | pairs to put together, not one picture to find |
| Find the same colour | Same colour | Colour twins | each circle or diamond onto the square of its colour: only the colour matches |
| Find the same shape | Same shape | Shape twins | each shape onto the same shape in another colour where there is one: only the shape matches |
| Find the same letter | Same letter | Letter twins | pairs to put together |
| Find the same number | Same number | Number twins | pairs to put together |
| Find the letters for a sound | Listen, Sounds | First sounds | the sound inside a word, with two-letter sounds (ship on sh), and the first letter of one (s) as the tempting wrong place |
| Say the days of the week in order | Days in order | First day | the first or last of a few days in the week picked, not a run arranged from its start |
| Know the day before and after a day | Missing day | Day after | asked straight out, not inside a run whose rhythm can carry a learner to the gap |
| Know yesterday, today and tomorrow | Tomorrow | Today | today found from yesterday or tomorrow: the other way round, with the day two away (the wrong way) offered first |
| Say the months of the year in order | Months in order | First month | the first or last of a few months in the year picked |
| Know the month before and after a month | Missing month | Month after | asked straight out |
| Tell the time to the hour and half past | O’clock and half past | What time: hours | one clock shown, its time picked among times in words (read aloud), the other direction |
| Tell the time to quarter past and to | Quarter past and to | What time: quarters | as above |
| Tell the time to five minutes | Five minutes | What time: five minutes | as above |
| Set the hands to o’clock and half past, quarters, five minutes | Set the clock: hours, quarters, five minutes | Station clock: hours, quarters, five minutes | a railway clock, with no numbers |
| Match a digital time to a clock | Digital clock | Clock to digits | the other way: a clock shown, its digits picked |
| Tell the time to the minute | To the minute | What time: to the minute | one clock shown, its time picked in words |
| Find a time later or earlier | Later | Earlier | the other way |
| Find how long from one time to another | How long | How long: digital | both clocks digital |
| Know the facts of time | Time facts | Time facts the other way | the unit picked, not the number |
| Know the parts of the day | Parts of the day | What might you be doing | an event picked for a part of the day |
| Put a day's events in order | The day in order | First in the day | the first of a few picked |
| Read the 24-hour clock | 24-hour clock | 24-hour clock in words | its time in words picked |
| Read Roman numerals on a clock | Roman numerals | Roman numbers | one numeral, its number picked |

These are judgements about what counts as "the same skill in another form", like the `src.flashtap_judgement` edges, and are for the same review.

## Still to review

The packs are drafts written from the sources in `core.toml`. Before treating them as right (and the transfer kinds above, which lean on them): a phonics teacher checks the IPA and word segmentations (spec §9: generated text never supplies unchecked transcriptions); someone who teaches early maths and reading checks the `src.flashtap_judgement` edges and the confidence words; the EYFS goal wording is compared once more with the framework PDF, and the key stage 1 wording with the programme of study.

## Signs, equals, the missing number and ten more or less

0.58.0, opposites (`kinds/opposites.py`, `maths`-free: `language.vocabulary.opposites` in `packs/language.toml` version 3): six pairs drawn with catalogue pictures; the words are spoken, so a teacher checks the pairs and the sentences. Sorting words into groups (the other half of the research skill) has no round yet.

0.58.0, patterns and paying (`kinds/everyday.py`, skills in `packs/maths-early.toml`): `maths.patterns.repeating` (What comes next, Missing in a pattern) and `maths.money.pay` (Pay exactly, How much are the coins). Coins are 1p, 2p, 5p and 10p, amounts to 10p; the content is generated, so a teacher checks only the skill descriptions and the sentences.

0.58.0, the early number kinds (`kinds/early.py`): zero, two parts (`part_whole`), five and some more (`subitising.conceptual`) and the same number however it is laid out (`conservation`) each have a practice kind and a held-out form on the skills already in `packs/maths-number.toml`; the content is generated (a frame, a bond, a group of pictures), so there is nothing new for a teacher to read but the sentences each says.

0.65.0 (`utility@32`, `src/flashtap/kinds/sizes.py`, skills in `packs/measures.toml` and `packs/maths-structure.toml`): **Put in order by length** (`maths.measures.order_by_size`, L0.4) and **Sort in two** (`maths.data.sort_by_attribute`, L0.3), the first rounds whose pieces are drawings (strata-react 2.4.0 `PlaceBoard` `drawings`), each with a held-out form (Next longer, Long or short). Generated from ribbons, pencils and the coloured shapes, so a teacher checks only the skill descriptions and the sentences; Sort in two sorts by colour, then shape, then length, and the research's "how many are in each group" is not asked yet.

0.58.0 (`utility@29`, `src/flashtap/kinds/equations.py`, skills in `packs/maths-equations.toml`): four practice kinds and four transfer kinds on skills the research's graph audit placed at L1.1 and L1.2 (`inequality_signs`, `equals_balance`, `unknown_in_equation`, `ten_more_less`). All are tap-the-answer in text and numerals, so no new picture and nothing spoken that is not already a number or a sentence. Nothing here depends on a spoken sound, a phonics step or a syllable.

| Skill | Practice kind | Asks | Transfer kind |
| --- | --- | --- | --- |
| Write and read <, > and = (`signs`, L1.1) | Which sign | "7 ? 4": more or less to 10 (two signs), then with the same, then to 20; the sign the wrong way round and equals for different numbers are the slips | Sign from words ("4 is less than 9": find the sentence) |
| Equals means the same on both sides (`balance`, L1.1) | Which is true | a sum and its total (either way round), then a sum on each side to 10, then to 20; wrong sentences are off by one or turn the operation | Make it balance ("3 + 2 = 4 + ?") |
| The missing number in a sum (`unknown`, L1.2) | Missing in a sum | the gap last in an addition to 10, anywhere to 20, then take away, then both | Fill the gap (a number given, find the sentence it makes true) |
| Ten more and ten less (`ten_more_less`, L1.1) | Ten more, ten less | ten more to 50, to 100, then ten less as well; one more or one less, and the wrong direction, are the slips | Ten apart (which two numbers are ten apart) |

What waits on what (`policy.EQUATION_WAITS`): Which sign on comparing groups, Which is true and Missing in a sum on Add, Ten more or less on the numerals to five; the research's edges place the rest. The pathway holds them in the bands the bundle gives their skills, and `utility@28` and before decide by the bands without them (`pathway.BANDS_BEFORE_EQUATIONS`), so a replay finds what was logged. Not done from this skill list: `equals_balance` as a drawn balance (strata-react's `Balance` draws masses, not a sum) and the written signs in a longer sentence.

0.77.0 (`utility@43`, `src/flashtap/kinds/th_sounds.py`, skill in `packs/literacy-early.toml` version 14, words in `packs/words.toml` version 11, phonics inventory version 5): **Breathy or voiced th** (`literacy.gpc.th_voiced_unvoiced`, L0.4, **new**, with an edge to the digraph skill): the sound /θ/ (thumb) or /ð/ (feather) alone and a picture whose word has that th (no other th among the tiles; then one with the other th; then all with th); held-out **Same th**. The sound is chosen first, so the voiced th, which has fewer words, is asked as often as the breathy one. Words: sloth, tooth, thumb and thread for /θ/ and feather and weather for /ð/, all drawn from existing Noto pictures (no new drawing). feather, previously given by its first sound only, is now segmented, which needed `ea` (/e/, an existing sound, so no new clip) in the inventory and adds it and weather to the er words. mother, father and brother are left out: their o is /ʌ/, and a second sound for the grapheme o would make every plain o in the pack ambiguous. **Mother, father and brother** (added after review): the voiced th now has five words. Each plain `o` and `a` in the words pack carries its sound (`o:ɒ`, `a:æ`), because the inventory now also has /ʌ/ for `o` and /ɑː/ for `a`; letter rounds keep the first sound of a letter (`lexicon.py`). **For review**: sloth (the o and the vowel in RP), tooth, thumb, thread and weather as Phase 3 th words (sources `L&S p3 th (unchecked)`, weather `NC App 1 (unchecked)`), ea as a Phase 3 sound, and feather's level-3 source `L&S p5`.

0.76.0 (`utility@42`, `src/flashtap/kinds/er_words.py`, skills in `packs/literacy-early.toml` version 13, words in `packs/words.toml` version 9, phonics inventory version 3): **Read the er word** (`literacy.gpc.schwa_er`, L0.4, **new**): a word that ends in er is printed, never said, and the learner taps its picture; every wrong picture is another er word, so the ending is no clue (two, three, four pictures); held-out **Er word for the picture**. The pool is the pack's segmented er words: hamster, lobster, printer, scooter and the **newly segmented** ladder, hammer and butter, which needed three double letters in the inventory (dd, mm, tt, all existing sounds, so no new clip). Read a long word now shares a double letter between its syllables (but·ter). **For review**: scooter, ladder, hammer and butter as Phase 3 er words (recorded sources: scooter `L&S p3 er (unchecked)`, ladder `L&S p3`, hammer `CDI 20%; L&S p3`, butter `CDI 30%; L&S p5`, the last of which is a Phase 5 word). **Cluster skills**: `literacy.gpc.initial_clusters` and `final_clusters` (L0.4, **new**) are in the packs and mapped, with no kind yet: a round credits one set of skills to every answer, and Read a cluster word's words have a cluster at the start only or at both ends, so crediting them there would be wrong for some answers. A kind per position would need either separate kinds or per-word credit. **Not done**: voiced and unvoiced th (`th_voiced_unvoiced`): the catalogue has pictures for /θ/ (thread, bath, sloth) but only feather for /ð/, which would make the voiced answer always the same picture.

0.75.0 (`utility@41`, `src/flashtap/kinds/start_sounds.py`, skills in `packs/literacy-early.toml` version 12, words in `packs/words.toml` version 8): two practice kinds and two transfer kinds for two earliest-band skills, heard and tapped over pictures with nothing to read. **Odd one out by start** (`literacy.phonological.alliteration`, L0.3, in the packs with no kind until now): pictures are said in turn and all but one start with the same sound; the learner taps the odd one (one picture to compare with; three pictures; four, with the odd one starting with a close sound, a /p/ among /b/s); held-out **Same start**. **Long or short oo** (`literacy.gpc.oo_two_sounds`, L0.4, **new**, with an edge from the sound-to-letter skill): the sound /uː/ (moon) or /ʊ/ (book) alone and a picture whose word has it (no other oo among the tiles; then one with the other oo; then all with oo); held-out **Same oo**. The oo words are the ones the lexicon already marks (moon, spoon, boot, book, foot, wood, and others); `boot` now has its oo marked, and **broom** and **hook** were added at level 1 (source `L&S p3 (unchecked)`: **for review**, whether they belong in Letters and Sounds Phase 3). Not done: `th_voiced_unvoiced`, `schwa_er_ending` and the initial and final cluster skills, which need pictures the catalogue lacks.

0.75.0 (`utility@40`, `src/flashtap/kinds/quantity.py`, skills in `packs/maths-number.toml` version 10): three practice kinds and two transfer kinds for two earliest-band skills with no round, taken from the research's exercises `numeral_recognition_and_order`, `early_visual_and_vocab_match` and `firefly_frames`, all over drawings Flashtap already has and none needing a word read. **Match the number** (`maths.numerals.quantity`, L0.2): a numeral is shown big and the learner taps the group with that many (to 3, 5, 5, 8, then to 10 with no tile read out; wrong groups are the nearest numbers first). **Frames and numbers** (the same skill): ten frames, as drawn pieces, put with their numerals (two to four pairs, frames to 5 then to 10). **How many more** (`maths.composition.ten_frames`, L0.4, **new** in the packs and the bundle, after Two parts): a ten frame with some counters and how many more fill the top row (make five) or the frame (make ten); the counters already there are offered first as the slip (`whole_for_part`). Each skill has a held-out form the other way round (Frame for this number, Frame that needs more). **For review**: the five steps of Match the number and whether four tiles at ten is the right last step. Not done from the same read: bonds to 20 (`bonds_20`, the research's L0.4 umbrella over the bonds Flashtap plays), "light the frame" and "trade without changing the total" (drag counters onto a frame, which needs a place board whose places are frame cells), and the story kinds (the book-scene thread owns them).

