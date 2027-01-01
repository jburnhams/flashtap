# Story rounds: the review findings by cause

The first part of phase 6 of the rounds plan (learning-research `design/flashtap-way-forward.md`). The 20 story rounds drafted on `flashtap.story_overlay@1` were reviewed on 24 December 2026 and every one came back with a major finding, about a hundred findings in all. They are sorted here by cause. Each cause is fixed once, in the generator (`templates/families/overlays.py`), where it can be; what the generator cannot mend is named with where it belongs.

Story and lesson rounds stay on the night job's hold list (`made_hold`, [night-job.md](night-job.md)) until the owner has looked at the repaired rounds. Nothing here takes them off it.

The numbers below were measured by building 200 rounds of each kind at each step over the 69 approved stories as they were last kept in a pack (version 8). The stories live in the database, never in Git.

## Causes

| Cause | Kinds it was found on | What was done |
| --- | --- | --- |
| **The easiest step told the longest stories**, and steps climbed only in tiles, or not at all | 17 of 20 | A step's place on its ladder now picks the stories (`_shorter`): the first step tells the shortest third, the next the shortest two thirds, the last any, never fewer than six. Over the 69 stories a first step's story was at most 14 sentences and is now at most 7 to 9. A kind that always has two tiles had one step; it has two, the second telling any story (`Level.top`, the generator's `top`) |
| **No picture of the story** on a skill that is listening with pictures | 17 of 20 | Every tapped kind shows the story's approved picture on its first step and takes it away on the next (it was three kinds). Not a kind that asks how many: the picture shows the number. Not yet the four arranged kinds (order, route, cause, scene): their board has nowhere to draw it |
| **Right by position** (always the first or second tile) | change, feelings, heard, notin, problem fix | Already mended on 24 and 25 December; measured again here, each position is right as often as another |
| **Right by ear**: the right tile is the only word the story said | feelings, gap, answer, true or false | Feelings: a wrong tile is first a feeling the story says of someone else. It helps only where a story names two feelings: the right tile was the only feeling heard in 192 rounds of 200 and is in 153. Gap, answer and true or false are not mended: their wrong words come from the story's reading, which gives words the story never says |
| **A key that is wrong or arguable** | compare, ordinal, problem fix, route, scene | Compare skips a story that counts one of the two things twice ("now they both have five"). Ordinal counts what a listener hears: no sentence without an event among those counted. Problem fix offers only things a character did, as its answer and as its wrong tiles. Route and scene are not mended: the fault is in single readings ("dunes" in "beach", a story that goes nowhere) |
| **Reading, in a round about listening** | clue, fix, ordinal, scene, answer, true or false | A tile that tells an event is at most six words (first, ordinal, next, problem fix). Clue, fix and heard print whole sentences by design; see below |
| **Five labels ran into each other** | order | Four events at most. The third step climbs in the story. Tiles start with a capital |
| **The steps said more than they laid out** ("4 pairs", two on the board) | cause, scene | Most stories tell two causes and place two or three things, so a step now says "up to". A story with more still gives more |
| **A miss told the answer** | compare, next, fix | Already mended on 24 December: a wrong tap says the question again |
| **The story itself**: padded with lines from other content, a muddled pronoun, tenses that shift, the same formula twice | first, next, route, problem fix, who, scene | Not the generator's. These are faults in stories and their readings, for the story writing work |
| **Too few stories for a kind** | feelings (9), change (10), compare (12), problem fix (5), sum (1) | Not the generator's: few stories have what these kinds need. The stricter checks above took compare from 21 stories to 12, ordinal from 53 to 42 and problem fix from 9 to 5 |

## Two kinds that should not be repaired

The reviews say of **Fix the story** (hear it twice, tap the changed sentence) that it is a memory test of two tellings and not following a story, and of **Which sentence said it** that it is answered by reading three printed sentences. Both are what the kind is, not a fault in how it is made. They are left as they were, held, with a recommendation to retire them.

## Put what happened in order

The plan says this has no round. It has one, **Story in order** (`story_order`), drafted with the rest and broken by two of the causes above: five labels that overlapped, and long stories at every step. It is repaired here: three events from a short story, then four, then four from any story.

## Skills

The rounds were all credited to listening to a story. The graph now has finer skills, and the edited templates credit them:

| Rounds | Skill |
| --- | --- |
| order, first, ordinal, next, route | `english.comprehension.sequence` |
| who, scene | `english.comprehension.story_elements` |
| feelings | `english.comprehension.character_feelings` |
| problem fix | `english.comprehension.story_problem_solution` |
| cause | `english.comprehension.story_why_how` |
| answer, heard, true or false, gap, not in, change, compare, clue, fix | `english.oral.listening_story`, as before |

## What is left to do on the deployed machine

The templates are database records, so the 19 edited ones are files to load as new draft versions (`flashtap templates save --file`), after this version is deployed and the repaired skill graph is in. Then a new round review of all of them, and the owner's look.
