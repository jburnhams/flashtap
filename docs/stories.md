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

## Build order

1. strata-python `stories` released (PR #195); `Candidate.source` and `score_candidate` cover manual changes.
2. This repo (tables, store, job and CLI done in 0.78.0; the API in 0.79.0, the voice sweep in 0.82.0, `flashtap stories import` for research packs in 0.84.0): tables and migration (`stories`, `story_candidates`, `story_scores`, `story_runs`), the voice build sweeping chosen stories' sentences, a store, the run job (draft, judge, edit through strata-models; the word list from `lexicon`/`words`), CLI `flashtap stories write|list|show|choose`, the API. Unit and integration tests with fake judge and editor callables.
3. Structured fields: extend the write and judge presets to return `sentences`, `entities` and `placeholders` (an eval in strata-models against the current presets), then `supports`.
4. The Stories screen (strata-react components; the issues for the missing ones are #534-#544 in strata-react). The list and story pages are done (0.81.0); edit by hand, compare, round preview and weights remain.
5. Rounds built from a chosen story, one kind at a time, starting with Hear and answer, gap and sequence.
