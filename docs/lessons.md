# Lessons

A lesson is a few sourced true facts, each with wrong versions and examples. It is written by strata-agent's
`lesson` agent (three checks: a code check, the `judge-lesson-v2` role and a sanity reader), kept in
learning-research, and brought into Flashtap as a pack. `strata_python.lessons` derives the rounds.

## From a lesson to rounds

- `packs/lessons-heard.toml` holds the lessons (`[[lessons]]`: id, title, skill, band, the lesson as JSON). Make or extend it
  with `flashtap lessons import LESSONS... [--specs DIR]`: it merges what is there, adds identity skill ids to
  `curriculum/ids.toml`, raises the pack version when anything changed and refuses a pack that does not check.
- The curriculum bundle must hold the lesson skills: `flashtap content sync <export>`.
- `kinds/lesson_rounds.py` builds a round: the lesson is said aloud, then a question of one of four kinds. A
  distractor is a wrong version of the same claim (`lesson_wrong_answer`).

## Kinds, one for each lesson skill

`lessonmodes.py` makes four kinds for each skill: `lesson_<kind>_<skill>` for kind `detail` (which did the lesson say),
`truefalse`, `gap` and `new` (a new example, held out of practice like every transfer kind). Each kind has its own
skill, so the engine's per-kind skills stay fixed. If the list becomes unwieldy the alternative is a round that carries
its own skill (a change to the engine, not made).

## Policy and pathway

- `utility@58` offers the lesson kinds; `utility@57` and earlier do not, so a replay is unchanged.
- The pathway floors a lesson kind at the band of `language.listening.story`, so a new learner meets none of them first.
- Nothing waits on a lesson skill (`TAUGHT` leaves them out).

## Not yet

Diagrams: a lesson has no diagram field. The plan is a brief in the lesson, drawn by strata-agent's diagram task, and a
"label it" round; labels are printed and spoken at easier levels.
