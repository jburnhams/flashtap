# Seasons and life cycles round a ring

Added in 0.99.0 (utility@50). The first science kinds, and the first use of strata-react's `CycleWheel`: things that go round, drawn as a ring.

## How a cycle round works

- A pack declares `[[cycles]]` (`packs/science.toml`): an id (always `cycle.<name>`, since pack ids are one global space and the words already use plain ones such as "frog"), a title, a skill, the cards in order (`items`, three to twelve) and `rotates`. `flashtap content check` holds them: the skill exists and no two cards share a name.
- `rotates = true` (the seasons: winter leads back to spring) means any card may sit at the top; a life (egg, tadpole, froglet, frog) has a first stage and always starts there.
- `kinds/cycles.py` `ring` turns a cycle into an ordinary anchored sequence: the first card is fixed at the top (`Round.ring.anchor`), the rest are the pieces, and the places are the slots after it in order. So judging, tries, feedback and reports are the sequence round's own; only the board differs. Anchoring is what avoids accepting every rotation of the ring.
- The web board (`web/play/Board.tsx` `RingBoard`) draws `CycleWheel` when `round.ring` is set: two taps put a card in a slot, a placed card can be taken back, and Check is greyed until every card is placed.

## Kinds

| Kind | Skill | What |
|---|---|---|
| `seasons_ring` | `science.earth.seasons` | Put the four seasons in order round a ring, from a given start |
| `life_ring` | `science.biology.life_cycles` | Put the stages of a frog, butterfly, plant or chicken in order round a ring |
| `season_after`, `stage_after` | the same | Held out: which season or stage comes after another, with no ring (a transfer check). The one just before is offered as a wrong answer (`backwards`) |

## Adding a cycle

Add its card names to `[[cycles]]`, with pictures the catalogue has (a card's picture is its word). For a new subject, add the skill to a pack (research id in `curriculum/ids.toml` and a fresh `flashtap content sync`), a template pair (practice and held-out) and the usual new-policy-version steps in `docs/progress.md`.
