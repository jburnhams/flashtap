# Story rounds: the review findings by cause

The first part of phase 6 of the rounds plan (learning-research `design/flashtap-way-forward.md`). The 20 story rounds drafted on `flashtap.story_overlay@1` were reviewed on 24 December 2026 and every one came back with a major finding, about a hundred findings in all. They are sorted here by cause. Each cause is fixed once, in the generator (`templates/families/overlays.py`), where it can be; what the generator cannot mend is named with where it belongs.

Story and lesson rounds stay on the night job's hold list (`made_hold`, [night-job.md](night-job.md)) until the owner has looked at the repaired rounds. Nothing here takes them off it.

The numbers below were measured by building 200 rounds of each kind at each step over the 69 approved stories as they were last kept in a pack (version 8). The stories live in the database, never in Git.

## Causes

| Cause | Kinds it was found on | What was done |
| --- | --- | --- |
| **The easiest step told the longest stories**, and steps climbed only in tiles, or not at all | 17 of 20 | A step's place on its ladder now says how much is told (`PLACES`, below): a sentence or two, up to four, a whole story from the shortest third (`_shorter`), from the shortest two thirds, any. Over the 69 stories a first step told up to 14 sentences and tells one or two. A kind that always has two tiles had one step; it has up to four (`Level.top`, the generator's `top`) |
| **No picture of the story** on a skill that is listening with pictures | 17 of 20 | Every tapped kind shows the story's approved picture on its steps up to the first whole story and takes it away above (it was three kinds). A pictured round of a stored template is credited with listening with pictures whichever of the story skills it teaches (`storypictures.UNAIDED`). Not a kind that asks how many: the picture shows the number. Not yet the four arranged kinds (order, route, cause, scene): their board has nowhere to draw it |
| **Right by position** (always the first or second tile) | change, feelings, heard, notin, problem fix | Already mended on 24 and 25 December; measured again here, each position is right as often as another |
| **Right by ear**: the right tile is the only word the story said | feelings, gap, answer, true or false | Feelings: a wrong tile is first a feeling the reading gives to someone else, and the board keeps it. A feeling word the story says that the reading gives to nobody is never a wrong tile, since it may be the same character's at another moment. It helps only where a reading gives feelings to two characters, which few do. Gap, answer and true or false are not mended: their wrong words come from the story's reading, which gives words the story never says |
| **A key that is wrong or arguable** | compare, ordinal, problem fix, route, scene | Compare skips a story that counts one of the two things twice ("now they both have five"). Ordinal counts what a listener hears: no sentence without an event among those counted. Problem fix offers only things a character did, as its answer and as its wrong tiles. Route and scene are not mended: the fault is in single readings ("dunes" in "beach", a story that goes nowhere) |
| **Reading, in a round about listening** | clue, fix, ordinal, scene, answer, true or false | A tile that tells an event is at most six words (first, ordinal, next, problem fix). Clue, fix and heard print whole sentences by design; see below |
| **Five labels ran into each other** | order | Four events at most. The third step climbs in the story. Tiles start with a capital |
| **The steps said more than they laid out** ("4 pairs", two on the board) | cause, scene | Most stories tell two causes and place two or three things, so a step now says "up to". A story with more still gives more |
| **A miss told the answer** | compare, next, fix | Already mended on 24 December: a wrong tap says the question again |
| **The story itself**: padded with lines from other content, a muddled pronoun, tenses that shift, the same formula twice | first, next, route, problem fix, who, scene | Not the generator's. These are faults in stories and their readings, for the story writing work |
| **Too few stories for a kind** | feelings (9), change (10), compare (12), problem fix (6), sum (1) | Not the generator's: few stories have what these kinds need. The stricter checks above took compare from 21 stories to 12, ordinal from 53 to 42 and problem fix from 9 to 6 |

## From a sentence to a story

The rounds a learner meets before a story round say one or two sentences ("tap the three"). A story of five or more is a big step from that, so a story kind starts where they do and adds sentences (the owner, 1 January 2027). A step's place on the ladder is the generator's `top`:

| Place | What is told | Picture |
| --- | --- | --- |
| 0 | One or two sentences: the ones the question rests on (the reading's `evidence`) | yes |
| 1 | Up to four: the same, filled from the sentences before them | yes |
| 2 | A whole story, one of the shortest third | yes |
| 3 | A whole story, one of the shortest two thirds | no |
| 4 | Any story | no |

A part is never told when it would open on a word that points back ("She ran", "Then"): the sentence before is added, or the round is not made. The part is cut from any story, long or short.

| Kinds | Steps (place, tiles) |
| --- | --- |
| who, true or false, gap, compare | 0, 1, 2, 4, two tiles throughout |
| answer, heard, feelings, what happens next | 0, 1, 2 with two tiles, then 4 with three |
| which came first | 1, 2, 4 (two sentences seldom hold both events) |
| how many, how many more | 0, 2, 3, 4 with two, two, three, four tiles |
| second or third, then and now, problem fix, not in the story, how many altogether | whole stories only: the question is about the whole story, or too few stories have it |
| order, route, cause, scene | whole stories only |

Over the 69 stories, place 0 can be made from 41 stories for who, 50 for true or false, 49 for gap, 52 for answer, 51 for what happens next, 24 for how many, 9 for feelings and 7 for compare.

Not mended by this: a part told from the middle of a story can still lean on what came before it in ways the opening-word check does not see ("The wind blew it there"), and "Which happened first?" of two sentences is sometimes asked of two facts, not two happenings. Both show in the sample sheet and want the round review.

A library may hold no story that can be told at an early place: "which came first" needs two events inside the part, and of the 69 stories only three can give that in two sentences. A step then takes the next place up (`_build_story_built`), so a small library still gets a round wherever some place above can build one (a library with no story for the kind at any place still has none) and a stored template can be saved (one could not, 1 January: the deployed library had none for its first step).

## After the second review (1 January)

The repaired drafts were reviewed again on the deployed machine. Two causes, each fixed in the generator:

- **A count the story goes on to change.** Three buns in the basket, then one fell and an ant ate it, and "which are there more of" still keyed buns against two apples. `_compare` refuses a counted thing that a later sentence names beside a word of losing or gaining (`COUNT_CHANGES`); of the 69 stories measured, five are cut and eight kept. The list errs towards refusing ("one hat was dusty" cuts a story it need not).
- **"Right after" across a "because".** The reading lists a sentence's events as they are told, so in "she cried because it sank" the cause was keyed as what happened next. `_next` asks only of two events told in that order in two sentences, neither holding "because", "before" or "after".

The whole review came to 131 findings over the 17 kinds, and every kind had at least one major one, so none went on watch. By cause (the counts are a rough grouping by hand, and add up to 131):

| Cause | Findings (about) | What was done |
|---|---|---|
| Tiles and pieces are printed words or sentences, for a learner who cannot read yet (every arranged kind, and the kinds whose tiles are events or sentences) | 30 | Not fixed. Each tile says its words on mouse over, but the reviewer holds the skill to "with pictures". Things and places have pictures in strata-etch; events and sentences have none. Needs a decision: pictures for events, or these kinds move to a later band. |
| The story is too long for the band: six to twelve sentences at the steps that tell a whole story, with sums in it, and a step that adds a tile and a longer story together | 25 | Not fixed here: it is the stories. The ladder tells one or two sentences first, but the kinds that need the whole story start there, and the shortest third of the live stories is still long. Needs shorter stories written for the first bands. |
| The story's picture says something else: ten seeds drawn for seven, four socks for two, the kite still in the tree | 15 | `change` no longer shows the picture (`UNPICTURED`). The rest are the drawings, which are changed where they are made. |
| Speaker marks on tiles and a "Go" button nobody explains | 12 | The board, not the generator: tile speakers are gone for a mouse in 0.163.0; "Go" is left. |
| How a thing changed: the question named the start, so the other tile was the answer unheard | 2 | `_question` asks only "How is the kite at the end of the story?". |
| "Which was not in the story?" with two tiles | 2 | Three tiles at least (`NOT_IN_LEAST`). That it is a negative question at a first step is left: it is what the kind asks. |
| A statement to judge that is the one sentence told, word for word | 1 | `_statements` leaves out a statement that is a sentence of the story, with its false twin. |
| A wrong tile that is the fix of another problem in the same story | 1 | `_problem_fix` leaves those out. |
| "Tap the missing word" over two-word tiles | 2 | The heading and the question say "words" then. |
| The two wrong answers above | 3 | Fixed above. |
| Wrong-tap feedback only says the question again | 6 | Left: it must not give the answer, and saying the sentence again would. |
| A question in the present of a story told in the past; the same story at two steps; the right tile often second | 10 | Left: small pools and the reading's wording. |
| A route or a first event the story does not settle; a feeling said of two characters at once | 5 | Left: the reading of the story, judged story by story. |
| One of a kind: a word a learner may not know, tiles of uneven height, a last pair found by what is left, and the like | 17 | Left. |

The owner's answers, the same evening: a short tile that is said aloud is fine as it is; stories are made simpler or their rounds start from a later band; a picture is redrawn or its story changed to match. So the drafts were edited (they are data, kept with the project and in the database, not here): the kinds that tell one or two sentences first keep those two steps at their own band and lose the steps that tell a whole story, until there are stories short enough; the kinds that need the whole story (change, first, not in the story, order, second or third, problem and fix, route, scene, cause) are placed a band later, at the start of Year 1 (`scheduling.band_override`).

## Two kinds retired

The reviews say of **Fix the story** (hear it twice, tap the changed sentence) that it is a memory test of two tellings and not following a story, and of **Which sentence said it** that it is answered by reading three printed sentences. Both are what the kind is, not a fault in how it is made. The owner retired them on 1 January 2027: they are in `rounds.DISABLED` (never offered or served, and gone from the web app's list; logged answers still read), and a live stored template of either is set aside (`engine/template_policy.py`). Their two stored drafts are still to be marked retired on the deployed machine.

## Put what happened in order

The plan says this has no round. It has one, **Story in order** (`story_order`), drafted with the rest and broken by two of the causes above: five labels that overlapped, and long stories at every step. It is repaired here: three events from a short story, then four, then four from any story. A route still lays out up to five places: its labels are a word or two.

## Skills

The rounds were all credited to listening to a story. The graph now has finer skills, and the edited templates credit them:

| Rounds | Skill |
| --- | --- |
| order, first, ordinal, next, route | `english.comprehension.sequence` |
| who, scene | `english.comprehension.story_elements` |
| feelings | `english.comprehension.character_feelings` |
| problem fix | `english.comprehension.story_problem_solution` |
| cause | `english.comprehension.story_why_how` |
| answer, heard, true or false, gap, not in, change, compare | `english.oral.listening_story`, as before |

## What is left to do on the deployed machine

The templates are database records, so the 17 edited ones are files to load as new draft versions (`flashtap templates save --file`), after this version is deployed and the repaired skill graph is in. Then a new round review of all of them, and the owner's look.

## The generator keeps its version

The repairs change what `flashtap.story_overlay@1` builds for a seed, and a stored round is judged by building it again. The generator's version was not raised, because no stored template on it has ever been played: all of them are drafts, and story kinds are on the hold list. The built-in kinds, which learners did play, each have a new version. A story template made live before this version is deployed would need the old generator kept beside the new.
