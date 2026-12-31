# Tomorrow's rounds, made overnight

The plan is learning-research `design/flashtap-way-forward.md`, phase 2 (the owner, 2026-12-31): a night job makes
each learner's next day of rounds, complete and checked, and during play a picker of Flashtap's own only chooses among
them, so nothing is built while a child waits. This page says what of it is built, and how to run it.

## Built (0.127.0): the set and the job that makes it

Code: `src/flashtap/engine/made.py`; the tables `made_sets` and `made_rounds` (`learners/models.py`); the job
`rounds_make` (`jobs.py`); `flashtap rounds make` and `flashtap rounds made` (`cli.py`).

Play is served from a set by the picker, below. A learner with no good set is served by the present engine, which
builds each round in play, until their first good set exists.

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

## Built (0.129.0): the picker

Code: `src/flashtap/engine/picker.py`, called from `sessions.next_decision`; the column `decisions.picker`; the
settings `picker` (on or off) and `picker_weights`.

The engine still decides when a session breaks, ends or offers a choice of two, and still plays its own canary
trials. Where it would play a round and the learner has a good set, the picker's round is played in its place, with
the policy `picker@1` and the reason `made_ahead`.

| Part | What happens | Plan |
| --- | --- | --- |
| Predicted chance | The learner's first answers on the kind, each one back counting 0.7 of the one after it and an answer at another step half, pulled towards a starting guess worth three answers. The guess is the engine's chance from the night the round was made (through the kept correction for recent form, `engine/correction.py`, where there is one), averaged with the kind's record at that step across all play once it has 20 answers, and never under a lucky tap. Then 0.1 down for each step above the one last played (up for a step below), and 0.01 down for each day since the kind was seen, 0.1 at most | "The predicted chance" |
| A rushed miss | Counts 0.3 of a considered answer in the chance and in the day's rate, and is not followed by an easier round as a considered miss is | "A rushed wrong answer" |
| The score | Five factors, each between -1 and 1, times its weight (`picker_weights`: learning 1, rate 1, area 0.5, variety 2, miss 1). Learning: new 1, unsteady 0.7, known and away a day 0.4, known and seen today 0.1. Rate: how near the chance is to the one that would bring the day's share of right first answers to 75%. Area: the area's share in `made_shares` less its share of the day so far. Variety: -1 for a kind played in the last three rounds, or over 8% of a day of twelve rounds or more. Miss: after a considered miss, the likelier round | "The choice" |
| The draw | Among the best three by score, by a draw seeded with the session and the decision's number | "draws among the best few" |
| The opener | The first round of a session, and any round after two hours with no answer: the highest chances among kinds the learner knows (five answers, 80% of them right, the latest counting most), and among all kinds when none is known | The first of the two rules |
| Stuck | A kind with 12 or more first answers at its lowest step in 14 days, no better than a lucky tap by two standard errors, is left out for a week from the answer that made it so: the 14 days are counted back from that answer, not from today, and a kind's lowest step is step 0 whatever rounds of it are left in the set | "A stuck rule", in part |
| Shown once | A round picked is marked played. A set played through goes round, least recently played first, leaving out the last five shown, with the reason `seen_again` | 11, in part |
| Still as made | A round is played only if it builds now exactly as it was stored, since an answer is judged by building it again. One that does not is withdrawn and another is picked; after five the engine's own round is played. A kind the engine could not play now (taken back since the night, or set aside as closed: draft, disabled, held out, waiting on a prerequisite or a voice) is not played; one the engine only spaced out may be, since the picker spaces rounds itself | 5 |
| Kept apart from the engine's records | A picked round is not remade by `flashtap learners rebuild` or the replay evaluation (the export does not carry the made set), and is not counted as a difference. Its answer is left out of the fit that corrects the engine's chances (`engine/correction.py`), since the engine's candidate for the kind may be at another step. If the picker fails, only what it did is undone (a savepoint) and the engine's round is played | "Every choice is logged" |
| The log | On the decision: the set and round, the predicted chance, the day's rate and answers so far, the weights, each factor, the score, and every candidate with its chance and score (factors for the best ten) | "Every choice is logged" |
| If it fails | Any error in the picker is logged and the engine's round is played. `flashtap set picker off` turns it off | |

## Built (0.130.0): some rounds are reviewed before play

The reviewer is strata-agent's round review (its `docs/round-review.md`), the one that reviews drafts: it sees the
board as drawn, tries each round before it is shown the key, and puts rounds to a second model blind. Flashtap
builds no reader of its own (the owner, 2026-12-31); it says which rounds wait and acts on what comes back.

Code: `src/flashtap/engine/madereview.py`; the columns `made_rounds.review`, `review_notes` and `reviewed_at`;
`reviewkit.make_template(exact=)` and `flashtap kinds kit --template ID@V --rounds`; `GET /api/v1/made/reviews/due`
and `POST /api/v1/made/reviews`, with `flashtap rounds due` and `rounds reviewed` for the same by hand.

| Part | What happens | Plan step |
| --- | --- | --- |
| Which rounds | Every made round of a template nobody has answered yet, and one in ten of the rest, drawn at random when the set is made. A carried round keeps the review it had. The plan's "template on watch" is not a mark yet; "never played" is its smaller point of 2026-12-31. Only a round of a stored template is drawn | 8 |
| What is asked | The rounds waiting, by template and version, each as its step and seed. The same round made for two learners is asked for once, and nothing of a learner is sent | 8 |
| The kit | `flashtap kinds kit --template ID@V --rounds 0:123,1:456` writes a review kit holding exactly those rounds in place of a sample, so the reviewer sees what a learner will | 8 |
| What comes back | For each round the kit held: `clean`, `minor` or `major`, with the findings, the reviewer's run and whether the blind solver disagreed. A blocker, a major or a doubt about the keyed answer withdraws the round for every learner it was made for; such a finding on the whole kind withdraws every waiting round of the template. Nits are kept and the round is clean | 8 |
| The next night | A template with a withdrawn round is not made the next night, one night only | 8 |
| Until it comes back | The rounds stay `due` and stay in play. A round played before it was reviewed keeps `due`, which is how the weekly report will count it | |

```
uv run flashtap rounds due [--json]        # the rounds waiting, by template
uv run flashtap rounds reviewed FILE       # take in a JSON list of reviews
uv run flashtap rounds made                # also says how each set's reviews stand
```

## Not built yet

In the plan's order. Each is a later change.

- **The rest of the picker**: a rushed miss weighing less in the skill estimates (it does in the picker's own chance
  and the day's rate; the estimates the appraisal shows are unchanged); a missed round with no second try coming back
  once the same day; an answer to a round seen before counting for less, and not towards making a template live;
  negative rounds kept apart and rounds on watch never first (neither mark exists yet); the stuck rule in the night
  job (it still makes a stuck kind, and makes nothing in its place); one session a day; known kinds made only when a
  review is due; the next-sitting first answer and the weekly report that scores the predicted chance against what
  happened. The engine's own choice is still worked out for every decision, so the time a choice takes has not
  fallen yet.
- **Which rounds, in full**: ready drafts on watch, the hold list, bands by area with a soft edge, the waves' order,
  ten rounds fit to open with, the limit on negative rounds (which needs the `negative` mark of phase 1).
- **Voice in full**: every line of a made round as one whole clip, heard back by the speech model.
- **Checks**: clips present and of a sensible length; the three layers of instruction; wrong tiles that differ in
  meaning, not only in look.
- **The agent review, in full**: every round of a template on watch for as long as it is on watch (the mark is not
  built; a template stops being reviewed in full after its first answer); holding an unreviewed round out of play;
  rounds of the kinds that are no stored template.
- **A first set when a learner is added**, the rebuild in three sizes (withdraw, quick, full) with its button, and a
  failure shown to the grown-up beyond the job's result.
- **Coming off the shared recommender** for the engine's own decisions (the picker's are not copied to it), the
  learned fit, and the tap measures beyond the summary of 0.128.0.
