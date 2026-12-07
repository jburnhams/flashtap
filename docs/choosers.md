# Ways of choosing the next round, on learners who can say no

**In one line**: on simulated learners who can refuse a round, a "chance they accept × how much it is wanted" picker
does about as well as the engine's own draw, its look-ahead adds nothing measurable, and a floor on the predicted
chance of success keeps many more sessions going but teaches less. Nothing here changes what a learner is shown.

`flashtap engine compare` (`src/flashtap/engine/compare.py`) runs it; its docstring says what each picker does and what
the simulated willingness assumes. `engine simulate` asks how much a policy teaches a learner who plays everything;
this asks what happens when they need not.

## What was run

2026-12-07: 100 learners, 12 sessions each, seeds 1 to 8, every picker under every setting
(`flashtap engine compare --learners 100 --sessions 12 --seeds 8`, several hours on one core, so the cells were run in
parallel). All pickers share the engine's eligibility, steps, breaks and session limits. `gain` is skills truly known
at the end less at the start (about 17 at the start; forgetting takes some back, so it can be negative), `hard` the
share of rounds played with under a 0.6 chance of a right first answer, `stopped` the share of sessions the learner
ended by refusing twice.

| What an easy round does | Picker | Gain | Rounds a session | Hard | Stopped |
| --- | --- | ---: | ---: | ---: | ---: |
| restores willingness | engine | 0.75 | 14.8 | 30% | 37% |
| | uniform | 0.08 | 16.2 | 21% | 27% |
| | zpdes | 0.09 | 16.0 | 22% | 29% |
| | value | 0.93 | 14.8 | 31% | 37% |
| | value-myopic | 1.10 | 14.7 | 31% | 37% |
| | value-floor | -2.28 | 17.1 | 6% | 21% |
| nothing | engine | -0.51 | 10.4 | 31% | 75% |
| | uniform | -0.41 | 11.9 | 21% | 65% |
| | zpdes | -0.53 | 11.6 | 23% | 67% |
| | value | 0.02 | 10.6 | 31% | 74% |
| | value-myopic | -0.12 | 10.3 | 32% | 76% |
| | value-floor | -2.25 | 13.5 | 7% | 51% |
| bores | engine | -1.42 | 6.1 | 32% | 99% |
| | uniform | -1.69 | 6.3 | 24% | 99% |
| | zpdes | -1.57 | 6.3 | 25% | 99% |
| | value | -1.23 | 6.4 | 33% | 98% |
| | value-myopic | -1.37 | 6.1 | 33% | 99% |
| | value-floor | -2.41 | 6.8 | 12% | 97% |
| restores, learner model wrong | engine | -2.21 | 8.7 | 40% | 86% |
| | uniform | -2.40 | 9.3 | 35% | 83% |
| | zpdes | -2.29 | 9.1 | 36% | 84% |
| | value | -2.10 | 8.9 | 42% | 85% |
| | value-myopic | -2.13 | 8.7 | 41% | 86% |
| | value-floor | -2.65 | 9.6 | 28% | 80% |

## Reading it

Differences below are paired by seed, with a 95% interval over the eight.

- **`value` against the engine**: gain differs by +0.12 to +0.52 skills. Only under "nothing" is the interval clear of
  zero, and only just (+0.52 ± 0.50). It takes little from the learner: willingness depends mostly on the session so
  far, which is the same whatever round is offered, so the choice still rests on desirability, which comes from the
  engine's own terms.
- **The look-ahead** (`value` against `value-myopic`): -0.17 to +0.15, no interval clear of zero. A rest of its own was
  offered in 4% to 23% of sessions.
- **Uniform and ZPDES** play about 8 to 10 points fewer hard rounds than the engine and lose fewer sessions, but teach
  about 0.66 fewer skills when easy rounds restore. In the other settings the gain does not separate them.
- **The floor** is the one thing that moves willingness a lot (stopped sessions down 16 and 25 points in the first two
  settings), and it costs 1.0 to 3.0 skills there and under boredom.

## Limits

- The willingness numbers are made up. Under "bores" nearly every session is stopped whatever is picked, so that
  setting says little about the choice.
- A simulated learner can learn a skill from any round of it, however hard, which favours hard rounds and counts
  against the floor. Real learners may not.
- Gains are a skill or two on a base of about 17, so small differences are noise.
- `zpdes` is the paper's form with window, decay, rate and exploration chosen here, on the engine's candidates rather
  than the paper's zone.
- No choice screen, no off-policy estimates and no real learners.
