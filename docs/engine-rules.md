# The picker's hard rules, and which should become weights

The owner (2026-12-15): most hard rules in the picker should be probabilistic, penalties or weights in the utility, and
hard rules should stay only for something broken (a clip that is missing, a kind that is disabled). `utility@59` converts
the first four rows; the others are the proposal. A "set-aside" is a reason `policy.decide` removes a kind from the draw
(`SetAside` in `engine/policy.py`); a replay of an older decision keeps the old rule, so each change is a new version.

| Rule (set-aside) | What it does | Status | Proposed conversion |
|---|---|---|---|
| `learning_enough` | no new skill while three are being learnt | **gone at utility@59** | none: the familiar mix (`familiar_due`) keeps the run comfortable |
| `frustration_guard` | after 2 misses in a row, only likely rounds | **weight at utility@59**, hard only at 4 in a row | per-kind penalty by first-try misses among the last 8 answers (`Weights.kind_misses`) |
| `later_on_path` | a kind of a band past the furthest reached is never shown | **tasted at utility@59** | a small share of rounds (5 to 25%, by the results on such kinds) is the lowest closed band; later: a utility penalty by bands ahead instead of a gate |
| `area_full` / `kind_full` | an area (a kind) with 2 of the last 6 rounds waits while another is open | `kind_full` new at 59, `area_full` unchanged | replace both by one repetition term that grows per round in the window (`Weights.repetition` already does this for the kind in the last 4); keep a hard stop at 3 of 6 |
| `new_lately` | no new skill while one introduced in the last rounds is still new | soft, unchanged | a utility penalty per recent introduction (a weight of about the novelty bonus) |
| `familiar_due` | after 2 of the last 3 rounds on unshown skills, the next is on a known one | soft, unchanged | an `ahead` and retention bonus that grows with the run of unshown skills, so the mix is a tendency |
| `not_yet` | a kind whose prerequisite is not shown is never offered | hard, unchanged | a penalty by the share of its prerequisites unshown (the result of a probe says whether it was too hard); hard only when the kind cannot be built |
| `prerequisite_gap` | a known gap (p under 0.3 on a skill it needs) names the gap first | hard, unchanged | a bonus for kinds that repair the gap, no gate |
| `held_out` | a transfer kind is offered only when due | hard, unchanged | keep: a transfer check is a measurement, not a game |
| `repeat` | the same kind three times in a row never | hard, unchanged | covered by `kind_full` and the repetition term: drop at the next version |
| `sounds_unvoiced` | a sound with no clip yet is not offered | hard, unchanged | keep: it would play silence |
| `disabled` | a kind that cannot be built (no clip, no story) | hard, unchanged | keep |
| `coverage`, `taste_turn` | the turn of a never-given kind, or of a taste, so the others wait | new at 59, soft | keep as draws (they are the sampling plan, not a rule on the learner) |

The learner's draw itself is a softmax of utility with a uniform share (`tau` 0.15, `epsilon` 0.1); a larger `tau` while
the pool is small would spread the picks further and is the next knob if a skill keeps its share.
