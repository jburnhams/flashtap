# Tomorrow's rounds, made overnight

The plan is learning-research `design/flashtap-way-forward.md`, phase 2 (the owner, 2026-12-31): a night job makes
each learner's next day of rounds, complete and checked, and during play a picker of Flashtap's own only chooses among
them, so nothing is built while a child waits. This page says what of it is built, and how to run it.

## Built (0.127.0): the set and the job that makes it

Code: `src/flashtap/engine/made.py`; the tables `made_sets` and `made_rounds` (`learners/models.py`); the job
`rounds_make` (`jobs.py`); `flashtap rounds make` and `flashtap rounds made` (`cli.py`).

**Nothing plays from a set yet.** The present engine still chooses and builds every round in play. The sets are made
each night so their counts can be watched before the picker is switched on.

For each learner who has played in the last 14 days, or who has no set yet:

| Step | What happens | Plan step |
| --- | --- | --- |
| How many | `made_factor` (2) times the most rounds answered in one day of the last 30, never under `made_floor` (40). A day runs 04:00 to 04:00 local time | 1 |
| Which rounds | The kinds and steps the present engine would weigh for the learner now (its candidates that are not set aside) | 2, in part |
| Shares | `made_shares`: reading 35, number 30, measures 10, stories 10, world 10, other 5. An area short of rounds passes the rest of its share on; an area with no share is used only when the others run out. Areas are read from the skill id (`made.AREAS`) | 3 |
| Spread | Each kind at the learner's step, one below and one above, where it has them. Two rounds of a kind at a step, or more when few kinds are open | 4 |
| Fixed | Each round is built once and stored as it will be sent, with what rebuilds it | 5 |
| Checks | Tile ids differ; tiles look different; a choose round has one right tile; a prompt and a spoken line; every picture is there (`pictures/ready.py`; where strata-etch is set and does not answer, the round is dropped, not passed). A failed round is dropped, counted against its kind, and its place filled from the rest of the plan | 7, in part |
| Carry over | An unplayed round of the last good set stays when its kind and step are still wanted and it builds exactly as before | 10 |
| Failure | Fewer playable rounds than the floor: the set is kept as a failed record with its reason, and the last good set stays untouched | 11, in part |

The server asks every quarter of an hour whether the job is due: from 03:00 local time, once a night, and at once on
a server that has never run it or was off at 03:00. The job's result (`GET /api/jobs`) gives learners, rounds made,
carried and dropped, and the reason for any set that failed.

By hand:

```
uv run flashtap rounds make                 # every learner who is due a set
uv run flashtap rounds make --learner Fox   # one learner, by nickname or id; exit 1 if the set failed
uv run flashtap rounds made                 # each learner's set in play and what is left, by area
```

A set holds the rounds a learner may be shown, and for each one its kind, skill, area and step, how far that step is
from the learner's own (one easier, the same, one harder), the engine's chance of a right first answer when it was made,
and whether it was played. It is deleted with the learner
(`docs/data-protection.md`) and is not part of an export or of the player's sync.

## Built (0.130.0): every line as one whole clip, checked

Code: `voice.py` (`made_lines`, `build`'s `whole`, `check_whole`, `MadeVoice`); `made.make`'s `voiced`.

The last check on a made round is its voice (plan steps 6 and 7). Every line the round can say (the question, what the
speaker replays, each tile's answer, the reveal after a miss, tile names where they are read out, a run as its replay
says it, a sentence's words as they are picked up), read from the round as it is stored, is made as one clip,
with no head joined to a closing noun. Clips are kept by their text, so a line said on an earlier night, or already
voiced whole by the voice build, is not made again, unless the voice, the speak model or its settings have changed
since, or the clip's file has gone from the store. Both players say a line's own clip before any join, so nothing in
play changes for this.

| Check | A round is dropped when |
| --- | --- |
| There | a line has no clip (strata-models refused it or failed) |
| Length | a made clip is under 0.1 s, or over 3 s plus 1 s for each word |
| Heard back | not yet: see below |

Each new clip of words is played back to strata-models' `transcribe` role once, and what it heard is kept on the clip
(`heard` in the voice manifest). A line heard as other words (capitals and punctuation aside) is counted and the first
ten are named in the job's result and by `flashtap rounds make`. It does **not** drop the round yet
(`voice.HEARD_DROPS`): a recogniser is weakest on one word out of any sentence, which is most of what a reading round
says, and how often it is the clip that is wrong has to be seen on real nights first. A lone sound, a blend and a
person's recording are not played back. A recording is never judged on its length either.

The job's result gains `voice`: `checked`, `lines` (said by the night's rounds), `made` (clips made tonight),
`misheard`, `misheard_first` and `unheard` (the recogniser did not answer: the clip is not asked about again that
night, and is tried the next time a night's round says its line). The recogniser is given two minutes a clip, and after
three clips in a row with no answer no more are played back that night, so a stuck recogniser cannot hold the job.

When strata-models does not answer as the job starts, `voice` is `{"checked": false}`: the rounds are still made and
are said as they are today (a head and a noun joined, or the browser's voice). A set is not failed for it, so one
night without the GPU does not leave a learner on yesterday's rounds.

The voice build's sweep of everything a template could say still runs: the present engine still builds rounds in play
for a learner with no set, and those need its clips.

## Not built yet

In the plan's order. Each is a later change.

- **The picker**: the predicted chance of a right first answer, the scored choice, the two opening rules, the log of
  each choice, and serving play from the set. Until then the set is not used.
- **Which rounds, in full**: ready drafts on watch, the hold list, bands by area with a soft edge, the waves' order,
  ten rounds fit to open with, the limit on negative rounds (which needs the `negative` mark of phase 1).
- **Voice**: a misheard clip dropping its round, once real nights say how to set that check; the voice build's
  sweep retired with the present engine.
- **Checks**: the three layers of instruction; wrong tiles that differ in meaning, not only in look.
- **The agent review** of rounds on watch and one in ten of the rest.
- **A first set when a learner is added**, the rebuild in three sizes (withdraw, quick, full) with its button, and a
  failure shown to the grown-up beyond the job's result.
- **Coming off the shared recommender**, the stuck rule, the weekly report and tap tracking.
