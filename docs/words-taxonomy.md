# Word lists in the taxonomy repo: a plan

**What came of it (2026-12-24)**: the lists live in taxonomies as `domains/learning/wordlists/picture-words.csv` and `spelling-words.csv`, not in a `flashtap-words` domain, and Flashtap reads pinned copies of them (`src/flashtap/snapshots/`, moved forward by `tools/refresh_snapshots.py`). What follows is the plan as it was proposed.

Status: **proposal** (the owner, 2026-12-20: "could word lists live in taxonomy and use their process for any disputes?"; pictures are separate and will live in their own repo, so this is about word lists only).

## Why

Round reviews keep finding faults in the word list, not in a round: ship beside boat, a rooster as the picture for "chicken", a peanut for "nut". Today a finding is text in a review file and a fix is an edit to `packs/words.toml`; nobody records why a word is named, categorised or aliased as it is, and a dispute has no route. The taxonomies repo already has the process: a glossary per domain, term statuses (candidate, approved, deprecated), named operations (add, rename, split, merge, move, redefine, deprecate), "deprecate, never delete", `term-request` issues for any change or dispute, and a named owner who settles what an agent cannot.

## What lives where

| In the taxonomy (a `flashtap-words` domain) | Stays in Flashtap (`packs/words.toml`) |
| --- | --- |
| the word's id and preferred label | `level` (a teaching decision, derived today from the earliest source) |
| other names it goes by (aliases) and how each starts is derived, not stored | `onset`, `segments`, `plural`, `article` (phonics and grammar) |
| its category (a facet), status, scope note, history and who approved | `sentences` (`packs/sentences.toml`) |
| `source`: where in the curriculum or word lists it came from (recorded here at the seed; `words.toml` keeps its copy until step 4) | which picture it uses (an opaque picture id; pictures get their own repo later) |

Rule of thumb: **naming and categorising is the taxonomy's; teaching is Flashtap's.** Flashtap has no per-word status today and draws every word in the pack; the taxonomy records a status for each term, and a status filter in Flashtap is not part of this plan.

## How a change travels

1. A reviewer (the round review agent, a person, a story or lesson author) finds a fault. The agent's `words` finding already carries a structured `word_change` (word, change, detail).
2. It files a `term-request` issue in taxonomies, `[term] flashtap-words: boat`, with the evidence (the round, the screenshot, the reviewer's reasoning). A person can file the same issue by hand.
3. The weekly intake answers it with a named operation:

| Reviewer's change | Operation |
| --- | --- |
| `alias` (boat is also "ship") | add an alias (or merge, when two words are one idea) |
| `category` | move |
| `remove` | deprecate (never delete) |
| `add` | add |
| `pair` (two words a learner would confuse) | `Related` in each direction (the taxonomy allows an alias on one term only), which Flashtap turns into a `confusable` link that keeps the two apart where the board can still be filled (best effort, and only for kinds that draw wrong tiles from a category). One `Related` entry is enough to make the link symmetric, as Flashtap treats it as symmetric |
| `level` | not here: stays in Flashtap (see Decisions); filed as a note to the owner, not a term request |
| `picture` | not here: a picture change goes to the picture repo; the taxonomy's word record does not hold the picture id; it stays in Flashtap (`picture` in `words.toml`) until pictures have their own repo |

4. Flashtap picks up what changed (`term.py changes flashtap-words --since DATE`) and regenerates the naming part of its word table. The owner settles anything an agent cannot, as for every domain.

## Build order (each step a PR; step 1 done, 2 to 4 not started)

1. **Scope and facets** in taxonomies (done: taxonomies PR 199): `domains/flashtap-words/scope.md` (owner, readers, status), one facet (category) and a glossary seeded by script from the 192 words in `words.toml`, all `approved` (they are in use).
2. **Sync check** in Flashtap: a test that the names, aliases and categories in `words.toml` equal the taxonomy's export, so drift fails loudly. Record first: Flashtap stays the source and the check compares against a vendored export of the taxonomy, allowing an alias or word marked `candidate` in `words.toml` that the taxonomy has not yet recorded (a same-day fix waits for the next intake). `source` stays in `words.toml` until step 4 because the pack check needs it for level 1 to 3 words.
3. **Reviewer lookup**: `ShowWords` gains the taxonomy's `lookup` answer for a word (status, scope note, history), and a `words` finding is filed as a `term-request` by the agent.
4. **Generation**: only when 2 has held for a while, generate the naming columns of `words.toml` from the export instead of checking them.

## Decisions for the owner

- Is the taxonomy the **source** (Flashtap generates from it) or a **record** (Flashtap stays the source and the taxonomy is checked against it)? Recommendation: record first (step 2), source later (step 4), so a bad import cannot break the game.
- Is the category facet the one in `words.toml` today (ten categories: animals, food, vehicles, home, clothes, nature, things, shapes, places, play; step 1 seeded them) or should it be re-derived by the taxonomy's own method? Recommendation: adopt today's, let the method refine it.
- `level` (decided by the owner, 2026-12-20): left out for now, only `source` is stored so we know where in the curriculum a word came from. The aim is to **converge**: once the taxonomy is the source for the word list, `level` (and the other teaching metadata) should move into it, derived from `source` and the stage facets, so a word's record is complete in one place. Until then `level` stays in `words.toml` and Flashtap derives it from `source` as it does today; the taxonomy's `source` is a recorded copy.

## Risks

- A general taxonomy repo holding a children's word list is a new kind of domain (a controlled vocabulary of 200 words, not research concepts): keep it small and do not apply the research-domain stages to it.
- Two stores of the same names can drift: step 2 exists for that.
- Weekly intake is slower than a same-day fix: a reviewer's finding may use an alias in `words.toml` straight away (`candidate`) and have the taxonomy record it on the next intake, as `candidate` already allows.
