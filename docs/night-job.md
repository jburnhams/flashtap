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

## Not built yet

In the plan's order. Each is a later change.

- **The picker**: the predicted chance of a right first answer, the scored choice, the two opening rules, the log of
  each choice, and serving play from the set. Until then the set is not used.
- **Which rounds, in full**: ready drafts on watch, the hold list, bands by area with a soft edge, the waves' order,
  ten rounds fit to open with, the limit on negative rounds (which needs the `negative` mark of phase 1).
- **Voice in full**: every line of a made round as one whole clip, heard back by the speech model.
- **Checks**: clips present and of a sensible length; the three layers of instruction; wrong tiles that differ in
  meaning, not only in look.
- **The agent review** of rounds on watch and one in ten of the rest.
- **A first set when a learner is added**, the rebuild in three sizes (withdraw, quick, full) with its button, and a
  failure shown to the grown-up beyond the job's result.
- **Coming off the shared recommender**, the stuck rule, the weekly report and tap tracking.

## Phase 1 beside it: guessing pays less (0.130.0)

Built: a break that ends on right first answers (`/break?right=3`, six rounds at most), `tries` 2 by default (one tap
at two tiles), the board open after 4 seconds at most, and `settle_ms` after a wrong tap. Not built yet, in the plan's
order: the same-kind question straight after a miss, the three layers of instruction with the rules for when a board
opens, the ready light, two right in a row to leave a two-tile step, the `negative` mark, the Letters repair and
holding Clock quarters.
