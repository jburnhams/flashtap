# The learned scheduler (utility@14, 0.31.0)

The owner asked for "a model for which questions get asked each time, taking loads of features into account and
predicting what's best for overall learning progress". This is how Flashtap does it, why it is shaped this way, and what
the simulated learners say about it. The code is `src/flashtap/engine/features.py` (what it sees),
`src/flashtap/engine/learned.py` (the fit and its check) and `src/flashtap/engine/simulate.py` (`learned_report`,
`playoff`, `guard`).

## In one paragraph

Every candidate round already has its hand-set terms worked out (policy.py item 4). `utility@14` adds 21 more numbers
about it and about the session (`features.EXTRA`: the chance of a right answer and how near three in four, the step and
whether it moved, a breather, what it is for, a change of mechanic, repetition, a preference, misses in a row, how far
into the session, how the learner is doing overall). A fit regresses the learner's progress after each chosen round on
all 28 features, starting from the hand-set weights and moving only as far as the evidence says. A fit is served only
when two checks pass: an offline estimate on the latest decisions says it would have done better, and simulated
learners learn at least as much with it. Otherwise, and before there is enough data, every session plays the hand-set
weights, exactly as `utility@13` did.

## What is predicted

**Progress** after a round: the sum over every skill of the engine's estimate that it is known, from just before the
round to `HORIZON` = 10 answers later (the round and the nine after it). It is folded from the learner's own answers
only; a grown-up's "can do it" is not the learner's progress. The horizon keeps it from rewarding easy rounds: a right
answer to a known skill hardly moves the sum, and an answer that was luck is undone by the misses after it.

It is a proxy, the engine's own estimate. On simulated learners the truth is known (the skills they really came to
know), and the method was tried against both (below).

## The model

Linear in the features, fitted by ridge regression with the hand-set weights as its prior (`learned.fit`):

1. **Scale.** The hand-set terms are in utility units, progress is in skills. One number, `scale`, links them: the
   least-squares slope of progress on the hand-set learning terms. If it is 0 or less there is no sound starting point
   and no fit is made.
2. **Prior.** Each feature is pulled towards `scale × its hand-set weight` (0 for the new features) as hard as
   `STRENGTH` = 200 decisions' worth of evidence at that feature's typical size.
3. **The hand-set learning terms are held** (`HOLD`, a million times firmer). On simulated learners a fit free to move
   them dropped `information` below zero: progress over a few answers cannot see what a placement probe or a transfer
   check is worth later, and that fit learnt less (13.4 skills against 14.0). Held, the fit adds to them.
4. **Centred.** The picked candidate's features are taken less the decision's own mean (by the chances it was picked
   with). Without this the fit credits a round with what the learner brought to it: rounds of known skills come later,
   to learners who learn faster, and an uncentred fit found that consolidating "works" and learnt far less (11.2 skills
   against 13.3). The state features (`features.STATE`) are kept as they are, as the learner's state, never a choice.

The weights are stored in utility units (`Model.weights`: each divided by `scale`), so the policy adds the learned
learning terms to enjoyment, frustration and repetition exactly as before. Limits, guards, set-asides and exploration
(`tau`, `epsilon`) are unchanged: a fit can only reorder what the rules already allow, and the log keeps every
candidate's chance for the next check.

## The checks before it is served

1. **Offline** (`learned.check`, spec §14). Fitted on the earlier 70% of decisions, scored on the latest 30% by doubly
   robust estimation: the model's prediction for every candidate under the new policy's chances, corrected by the
   progress seen for the one picked, weighed by how much likelier the new policy was to pick it. IPS and SNIPS are
   reported beside it. Passed when the estimated gain is above zero (the owner's choice, 2026-11-29: the likely gain,
   not its 5th percentile over 400 bootstrap resamples of sessions, which is still reported), with
   at least `MIN_HELD` = 60 held-out decisions and `MIN_EFFECTIVE` = 20 effective ones. Then the weights fitted on
   every decision are the ones served.
2. **Play-off** (`simulate.guard`). The served weights and the hand-set ones each play the same 100 simulated learners
   for 6 sessions; the fit is refused if they end knowing fewer skills. The offline check only sees the next ten
   answers, and a fit can do better there and teach less over weeks: with progress over one answer, a fit passed its
   offline check and learnt less (13.9 against 14.0). Simulated learners are a model, so this catches a fit that is
   wrong in a way the model shares, not every way.

## Where it runs

- `flashtap engine fit` prints the fit and its checks; `--write` saves it as `engine-fit.json` beside the settings.
- The server queues the same as a job at every start (`jobs.ENGINE_FIT`), so the nightly rebuild refits from the day's
  play. `GET /api/jobs` shows its result.
- Each new engine session snapshots the latest fit that passed into its settings (`Config.fit`: its id and weights),
  so a replay decides with the same weights and an export carries them. A choice of two is left out of the fit and the
  check: the learner picked its round, not the draw.
- `flashtap engine learn` runs the whole study on simulated learners (`--truth` to fit to the skills truly learnt).

## What simulated learners say (200 learners, 6 sessions; fresh learners for the play-off)

| Fitted to | Hand-set learning terms | Offline gain (its lower bound) | Skills at the end, hand-set → learned | Served now? |
| --- | --- | --- | --- | --- |
| truly learnt, 10 answers, not centred | free | +0.10 (-0.10) | 13.3 → 11.2 (60 learners, 4 sessions) | no: play-off |
| truly learnt, 1 answer | free | +0.011 (+0.004) | 14.0 → 13.4 | no: play-off |
| truly learnt, 1 answer | held | +0.006 (+0.001) | 14.0 → 13.9 | no: play-off |
| truly learnt, 10 answers | held | +0.027 (-0.042) | 14.0 → 11.9 | no: play-off |
| estimate, 3 answers | held | +0.018 (-0.022) | 14.0 → 14.2 | yes |
| estimate, 10 answers (the default), seed 1 | held | +0.008 (-0.042) | 13.9 → 14.2 | yes |
| estimate, 10 answers, seed 2 | held | -0.035 (-0.100) | 14.1 → 14.2 | no: check |
| estimate, 20 answers | held | +0.012 (-0.054) | 14.0 → 14.2 | yes |

What that means:

- With the defaults the learned weights teach simulated learners a little more than the hand-set ones (about 0.1 to
  0.25 skills more of about 4 learnt), mostly by preferring rounds with a lower chance of a right answer (a harder
  step, `p_right` about -6 to -7) near three in four (`sweet` +2). The hand-set weights were tuned on these same
  simulated learners, so a small gain is what to expect here; real children differ in ways the simulation does not have.
- The offline check passes on the estimated gain (the owner chose this over its lower bound, 2026-11-29). On the
  lower bound it refused every default fit, the ones that helped too, and with real answers it would have kept the
  hand-set weights for weeks. On the gain it lets through the default fits that helped here, and one that did too
  (seed 2) is refused: the estimate is noisy either way, which is why the play-off follows it. On made-up decisions with nothing to find, the gain came out above zero on 9
  seeds of 14, so with this rule it is the play-off, not the offline check, that does most of the refusing.
- A check alone is not enough: fits that passed it learnt less, and the play-off refused every one of them.
- Weights on the state features (`stage`, `struggling`, `position`) come out large: they explain how much progress a
  session makes, not which round to pick, and they never change a choice.

## Next, when there are real answers

- Look at `flashtap engine fit` after each week of play: the rows, the check's numbers and what moved.
- Interactions (a hard step late in a session, a new skill while struggling) are where a linear model cannot reach and
  where real children likely differ most from simulated ones; they are the next features, with their own prior of 0.
- A fit per learner, shrunk to the pooled one, once there are two learners with enough rounds.
- A longer-horizon value (what a placement probe is worth a week later) would let the fit move the held terms too.

## The correction to `p_right`

`engine/correction.py` corrects the chance of a right first answer by recent form. The `engine_fit` job fits it, writes
`p-right-correction.json` beside the settings when it predicts the latest 30% of answers better than the engine and than
the one kept. The picker starts its guess of a made round from it (`correction.form_at`) and logs that guess on the
decision; the engine's own choice does not read it. (Until 0.153.0 it was also logged for every candidate of the engine's,
in the shared recommender's log.)
