# Stories

Short read-aloud stories with listening questions, written and edited by models, stored with every attempt, reviewed on a Stories screen, and used as the source for many kinds of round. Built so far (build step 2, 0.78.0 and 0.79.0): the tables, store, run job, `flashtap stories` CLI and the API (`/api/v1/stories`); the Stories screen (0.81.0: list, one story's attempts, use this one, judge again, more attempts, status) is built in part and the voice sweep follows in 0.82.0. The scoring and the loop are in strata-python (`strata_python.stories`, jburnhams/strata-python#195); the roles are strata-models' `write-story`, `judge-story` and `edit-story` (jburnhams/strata-models#310); the round catalogue and matrix are in learning-research `exercises/stories/`.

## Optimisation, not convergence

Model output is not deterministic and no story fits every aim at once (a plainer story hides the key fact less and reads less like a story; short sentences fight a natural flow). So a story is not "fixed until it passes". For each brief:

1. Draft once, then at most **N edit attempts** (default 3), each from the **best candidate so far**, told its weakest score categories.
2. Every candidate is **kept**: story, scores by category, the judge's reading, the patch and its parent, and who made it (draft, edit, rejected patch, manual).
3. The **best total is chosen** automatically (a candidate missing a key fact is not eligible while one with every key fact exists; the penalty in the total is a second guard). It is a proposal: a person can pick another candidate or change one by hand, and that choice stays.

Scores (0..1, weights in one place, `strata_python.stories.DEFAULT_SCORING`): half **computed** (key facts in their required words 0.20, length limits 0.08, word-list coverage 0.07 as a score only, required skills 0.08, choices alike in form and not sounding alike 0.05, British English 0.02) and half **judged** by a fixed judge reading (blind answers against the keys 0.10, answer stated outright 0.07, level fit 0.06, brief fidelity 0.07, narrative 0.05, distractor quality 0.06, listening-only 0.05, subject hook 0.04). A category with no value is left out and the rest rescaled. The weights are a decision to revisit with the Stories screen in hand.

## Storage (the app's schema, strata_python.db)

- `stories`: id (random), `slug`, `brief` (text), `band` (the pathway band the story is pitched at, from `engine/pathway.py`: a level of ability, never an age or a school year, so nothing here can gate a person by age), `status` (`draft` | `reviewed` | `adopted` | `retired`), `chosen_candidate_id` (null until picked), `auto_candidate_id` (the best eligible candidate, below; recomputed when scores change: this row and `status` are the only mutable state), `spec` (JSON, below), `created_at`, `updated_at`.
- `story_candidates`: id, `story_id`, `round` (0 = draft), `parent_id`, `source` (`draft` | `edit` | `manual` | `rejected`), `story` (JSON, below), `patch` (JSON), `patch_errors` (JSON), `roles` (JSON: which model and preset made it), `created_at`, `note` (a person's note on a manual change). **Candidate rows are never changed**; a manual change is a new row with `source = manual` and the candidate it started from as its parent.
- `story_scores`: one row per reading of a candidate: `candidate_id`, `weights_version`, `judge` (JSON: the judge-story reading, null when none yet), `judge_roles` (which model and preset read it), `computed` and `judged` (JSON, per category), `total`, `parts`, `issues`, `created_at`. Append-only too: **judge again** and **rescore under new weights** add rows; a candidate's current score is its latest row for the current `weights_version`.
- `story_runs`: id, `story_id`, `n`, `status`, `cost_usd`, `started_at`, `finished_at`, and the candidates it made: a run is one best-of-N call; "more attempts" starts another from the chosen candidate.

A score is always recomputable: `weights_version` says which weights made `total`, and a rescore under new weights reuses the stored judge reading without a model call. **Eligibility for `auto_candidate_id`:** only candidates with a judge reading under the current weights (an unjudged manual edit is never the automatic best, however its computed half scores) and, when any candidate states every key fact, only those: missing a key fact is a hard gate for the pick, as well as the penalty in the total.

## What a story carries so rounds can be made from it

A story is **structured**, so a round never has to parse prose. Beside `title`, `paragraphs` and `questions`, the stored story has:

- `sentences[]`: `n` (1-based, the numbering the judge and the audio use), `text`, `events` (who or what did what: `{actor, action, object, place}` with ids from `entities`), `states` (`{entity, state}` such as the hat is red), `counts` (`{entity, n}` for maths), `time` (an order key, so a sequence round knows the order without reading), `cause_of` / `effect_of` (sentence numbers, for cause rounds), `picturable` (a scene can show it), `voice_line` (null until built: the voice build sweeps the chosen story's sentences (`stories.spoken`, 0.82.0), so a round that reads it aloud is offered once its clips are made).
- `entities[]`: `id`, `name` as said in the story (a fictional character, a thing, a place; never a name from a real person), `kind` (`character` | `thing` | `place`), `picture` (a Flashtap lexicon picture id when one exists, else null with a `scene_prompt`), `plural` (for counts).
- `placeholders`: the slots a round template fills from the story: `{hero}` (the main entity), `{object}`, `{place}`, `{event:n}` (a sentence's event), `{count:entity}` (a stated number), `{blank:n:word}` (a missing-word slot on sentence n, with `answer` and `near` distractors), `{before:a,b}` / `{after:a,b}` (two events to order), `{because:n}` (the effect and its stated cause). A round template names placeholders; the story supplies values and the round is refused when a needed slot is empty. The learner's name is never a placeholder: a story is the same for everyone.
- `facts[]`: the key facts (`id`, `text`, `must_say`, `sentence`), what a comprehension question may rest on.
- `questions[]`: as now (`id`, `kind`, `skill`, `prompt`, `choices`, `key`, `evidence`), each also with `distractor_reasons` (why each wrong choice is wrong: a registered misconception id from the misconception log, `mistakes.py`, or null with a short note, so a wrong tap becomes reproducible learner evidence and not free text) and `rounds` (the round kinds it can serve).
- `subject`: `english` by default, or `maths`, `science`, `humanities`, with the `hook` (what is woven in) and curriculum node ids it gives evidence on (`skills[]`).
- `words[]`: every content word with its word-list status, so the word score and a "new words" list come without recomputing; `new_words` for teaching before a first listen.
- `audio`: estimated seconds said, so a round can be refused when too long for the level; `listening_only` (true when nothing needs a picture or a replay).
- `provenance`: the brief id, the spec version and `weights_version`.

**Round support is computed, not typed.** From the structure a story gets `supports[round_kind] = {ok, reason}`: a gap round needs a `{blank}` slot with two near distractors; a sequence round needs three or more events with distinct `time`; a count round needs a `counts` entry; a picture round needs picturable sentences with entity pictures; a cause round needs a `cause_of` link whose cause is stated outright; and every round kind has a minimum and maximum level band. The matrix in learning-research (`exercises/stories/matrix.md`) is the table of kinds; this makes it a function. The Stories screen shows each story's row.

## The Stories screen

Built so far (`web/src/screens/StoriesScreen.tsx` and `StoryScreen.tsx`, routes `/stories` and `/stories/:id`): the list with its filter (`?show=`, kept in the URL), a story's attempts best first with the pick and the best marked, each row opening to the numbered text, questions and keys, the scores by category and the checks' issues, with **Use this one**, **Judge again** and **More attempts**, and the status select. Still to build: edit by hand (needs a story-JSON editor with live checks), compare two attempts, round preview and the weights panel. The screen reads the API as built (0.79.0), so a run from a chosen attempt and rescore wait for the server side.

- **Review (0.93.0, `StoryReviewScreen.tsx`, route `/stories/review`):** the list's **Review** button opens the first story (by title) that is neither approved nor retired, shown as the attempt in use with its questions and keys. **Approve** sets `approved`, **Reject** sets `retired`; the list is then read again, so the screen moves to the next story waiting and goes back to `/stories` when none is left. Approve is off for a story with no attempt. **Suggest an edit** (also on a story's own page) sends a few words to the `edit-story` role with the attempt in use, as one more issue on the story (`stories.suggest`, the `story_edit` job, `POST /api/v1/stories/{id}/edit`): the patch is held to the same checks as a model's own edit, kept as a new attempt that names its parent (shown as a hand change; the pick is not moved) and judged. Until it is made the story's status is `review`, shown as **Edit requested**, and Review skips it; the job sets it back to `draft` however it ends (with the reason in the job's result), so Review picks it up again. Only a draft can be sent (a story stuck in `review` with no job queued or running, after a cancel, can be sent again). Review shows drafts only.
- **List:** brief, band, subject, status, best total, chosen total, number of candidates, and the round kinds it supports; filter by band, subject, status and "needs review" (chosen differs from best, or no pick yet).
- **A story:** the candidates as a row of scored cards (total and a small bar per category, source, round, parent); click one to read it with the numbered sentences, questions and keys, its issues, the judge's reading and the diff against its parent. Buttons: **use this one** (sets `chosen_candidate_id`), **edit by hand** (a text editor on the story JSON fields with live code checks and score; saved as a `manual` candidate, judged on demand), **more attempts** (a run from this candidate, up to N), **judge again**, **set status**.
- **Compare:** two candidates side by side with a per-category score table and a word-level diff.
- **Round preview:** pick a round kind and see the round built from the chosen candidate, with the picture or voice it would use, or why it is not supported.
- **Weights:** the weights and gate in use, with a button to rescore everything under changed weights (new `weights_version`; old totals stay on their rows).

## API (typed pydantic models, `/api/v1/stories`; built except runs from a chosen candidate, rounds and rescore)

`GET /stories` (list, filters), `POST /stories` (brief, band, subject, key facts: starts a run), `GET /stories/{id}` (story, candidates, runs), `POST /stories/{id}/runs` (more attempts: `n`; the body takes only `n` and starts a fresh draft and edits from the stored brief; a run `from` a chosen candidate is deferred), `POST /stories/{id}/candidates` (a manual change: `parent`, edited story), `POST /stories/{id}/candidates/{cid}/judge` (adds a `story_scores` row), `PUT /stories/{id}/chosen` (`candidate_id`), `PUT /stories/{id}/status`, `GET /stories/{id}/rounds/{kind}` (a built round or why not), `POST /stories/rescore` (new `weights_version`, new `story_scores` rows). Runs go on the job queue (a story run is minutes of model calls) and report progress per candidate.

## Structure readings

Gap, order and cause rounds need more than the story's text and questions: who is in it, what happens in which sentence, what causes what, which numbers are said. strata-models' `describe-story` role (preset `story-structure-v2`) reads that off a finished story; `strata_python.stories.structure_checks` holds the reading to the text, `structure_supports` says which round kinds it can feed (order, scene, feelings, cause, maths, retell) and `structure_story` loads it as a `Story` for `strata_python.stories.rounds`. Flashtap keeps each reading in `story_structures` (append-only, the newest per candidate is in use) after every story run (`flashtap stories describe <id>` or `POST /api/v1/stories/{id}/structure` to read again). A reading is a draft: nothing in a round uses one until the pack carries the structured fields and a person has looked.

## The pack rounds read

Rounds get their stories from `packs/stories-heard.toml`, not the live database (the owner, 2026-12-12): the pack is reviewed, versioned and committed, so a round is a pure function of the pack's version and replays, and the offline player can carry it. `flashtap stories export [ids]` writes it from the approved stories, each as its candidate in use has it, and raises the version only when the text changed; `content check` and server start check every question (key among the choices, a sequence's key in order, evidence a real sentence). The repository is public: only fictional stories go in, and a story names no learner and no age.

### The first round kinds

**Hear a story and answer** (`story_answer`, `kinds/story_rounds.py`): a pack story is said, then one of its `detail` questions, and the learner taps the answer among two or three phrases (read aloud once, so a learner who cannot read yet can play). **Heard in the story** (`story_heard`) is its held-out form: the story and "Which of these was in the story?", with one of its sentences among sentences of other stories. Both credit `language.listening.story`; neither needs the other kinds' skills. The gap, order and sequence questions need their own mechanics and wait for the structured fields (`strata_python.stories.rounds`). The story text and its questions are in the voice build's lines (`stories.spoken` reads the database, so a pack story is voiced when the build sweeps its rounds).

### Kinds from a story's structure (0.90.0)

A pack story that carries a `structure` reading (`flashtap stories describe`, kept in `story_structures`, exported when it scores 0.9 or more) can build the nine round types in `strata_python.stories.rounds`: Which came first (`story_first`), Who did it (`story_who`), True or false story (`story_truefalse`), How many in the story (`story_count`), More in the story (`story_compare`), Story in order (`story_order`), Where the story went (`story_route`), Where things were (`story_scene`) and Cause and effect (`story_cause`). They are practice kinds of `language.listening.story`, the story said aloud and never printed. A kind no pack story can build yet is in `rounds.DISABLED` until one can: today that is Where things were, More in the story and Cause and effect, which need stories with two position relations, two counts of different things and two cause relations. Writing those stories (the write presets ask for the relations) is the next content step; the pack's version is raised when they land.

### The sum a story's counts make (0.96.0)

**How many altogether** (`story_sum`, over strata-python's `sum_item`): two counts of the same thing in one story, added (the larger count alone is a wrong answer). Adding is its primary skill and listening to a story its secondary, so it opens with utility@47 in adding's band. It is set aside until a story's reading carries `quantities` (none of the 13 does), like Where things were. A reading may also carry `hooks` (`{id, subject, skills}`): the subject a story is a way into and the skills it gives evidence on, read by `hook_skills`; the content checks refuse a hook whose skill id is not in the packs.

### The difference between a story's counts (0.97.0)

**How many more** (`story_difference`, over strata-python's `difference_item`): two counts of different things in one story, how many more of the larger (the smaller count alone is a wrong answer). Subtracting is its primary skill and listening to a story its secondary, so it opens with utility@48 in subtracting's band. It is set aside until a story's reading carries `quantities` of two different things with the same owner, like the sum.

### How they feel, not in the story, what happens next (0.103.0)

Three kinds composed in Flashtap from a story's reading (`kinds/story_structure.py`; the library has no item for them), each crediting the one story-listening skill, so they open with utility@55:

- **How do they feel** (`story_feelings`): the reading's `feeling` relation from a character to an event, for a character with just one feeling in the story ("How does Bo feel?"). The wrong cards are feelings of other families (`FEELING_FAMILIES`: glad is not a wrong answer for happy). Only the stories whose reading carries a feeling build it (4 of the 45 in pack version 5), so a story aimed at it says how a character felt in its own sentence.
- **Not in the story** (`story_notin`): one thing or character that the story never names, among ones it says; the odd one comes from another story of the pack, of the same kind, and none of its words is said in this one.
- **What happens next** (`story_next`): the caption of the event that followed the one asked about, among captions of the story's other events.

### What did they do about it, then and now (0.105.0)

Two kinds over strata-python's `problem_fix_item` and `change_item`, each crediting the one story-listening skill, so they open with utility@57 (their links are in the reading from `describe-story`):

- **What did they do about it** (`story_problem_fix`): a `fix` link from a problem event to a later event in another sentence ("Knot is tight. What did they do about it?"); the board shows the event that mended it and one other, never the problem, another remedy for it or a card that reads like the fix.
- **Then and now** (`story_change`): a `change` link from a thing to an event, detail "before>after", two different words that the story itself uses ("Then the sand was wet. What is it now?"); a character is asked after by its pronoun ("How is she now?"), or by name when the reading has none; strata-python 1.0.8 does this, from the pronoun every character of version 8 carries. The cards are the new word, the old one and the words of the story's other changes.

A story aimed at them gives one problem and a later sentence that mends it, or a thing and the sentence in which it turns into another state; 8 and 8 of the pack's 69 stories build them.

### Four text kinds from the same readings (0.95.0)

Built from the same readings with words alone, over strata-python's `gap_item`, `fix_item`, `clue_item` and `ordinal_item`: **Fill the story gap** (`story_gap`: a sentence of the story said with one word as "beep", and the words a fact's wrong answers use), **Fix the story** (`story_fix`: the story told with one sentence changed to a wrong answer's words, tap the changed sentence among true ones), **Which sentence said it** (`story_clue`: a fact, and the sentence that states it among others) and **Second or third** (`story_ordinal`: what happened second or third, only when each event before it is alone in its sentence). All credit `language.listening.story` and open with utility@46. The gap and fix need a fact whose wrong answer differs from it by one or two words that the fact's evidence sentence has, so a story written with `seeds` of that kind feeds them; `matrix` in strata-python says which stories can.

## Build order

1. strata-python `stories` released (PR #195); `Candidate.source` and `score_candidate` cover manual changes.
2. This repo (tables, store, job and CLI done in 0.78.0; the API in 0.79.0, the voice sweep in 0.82.0, `flashtap stories import` for research packs in 0.84.0): tables and migration (`stories`, `story_candidates`, `story_scores`, `story_runs`), the voice build sweeping chosen stories' sentences, a store, the run job (draft, judge, edit through strata-models; the word list from `lexicon`/`words`), CLI `flashtap stories write|list|show|choose`, the API. Unit and integration tests with fake judge and editor callables.
3. Structured fields: extend the write and judge presets to return `sentences`, `entities` and `placeholders` (an eval in strata-models against the current presets), then `supports`.
4. The Stories screen (strata-react components; the issues for the missing ones are #534-#544 in strata-react). The list and story pages are done (0.81.0); edit by hand, compare, round preview and weights remain.
5. Rounds built from a chosen story, one kind at a time, starting with Hear and answer, gap and sequence.

## Pictures

The steps of every tapped story kind up to its first whole story show the story's picture in place of the speaker, and
the steps above take it away. A kind that asks how many never shows it, since the picture shows the number, and the four arranged kinds do not
yet. A story round answered with the picture is credited to `english.oral.listening_story_pictures`, whichever story skill
its kind teaches (`storypictures.UNAIDED`). The
pictures are the ones approved in strata-etch as `story <id>`: the browser fetches them from there, and
`flashtap stories pictures --etch <url>` records which stories have one.

## Steps

A story kind's steps climb in how much is told before they climb in tiles: one or two sentences of a story (the ones
the question rests on), up to four, a whole story from the shortest third its kind can use, from the shortest two
thirds, any (`overlays.PLACES`; the table of which kind has which steps is in story-rounds.md). Fix the story and
Which sentence said it are retired (`rounds.DISABLED`). The review findings this and the other
repairs answer are sorted by cause in [story-rounds.md](story-rounds.md).
