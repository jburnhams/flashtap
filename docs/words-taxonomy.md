# Word lists in the taxonomy repo: a plan

Status: **proposal** (the owner, 2026-12-20: "could word lists live in taxonomy and use their process for any disputes?"; pictures are separate and will live in their own repo, so this is about word lists only).

## Why

Round reviews keep finding faults in the word list, not in a round: ship beside boat, a rooster as the picture for "chicken", a peanut for "nut". Today a finding is text in a review file and a fix is an edit to `packs/words.toml`; nobody records why a word is named, categorised or aliased as it is, and a dispute has no route. The taxonomies repo already has the process: a glossary per domain, term statuses (candidate, approved, deprecated), named operations (add, rename, split, merge, move, redefine, deprecate), "deprecate, never delete", `term-request` issues for any change or dispute, and a named owner who settles what an agent cannot.

## What lives where

| In the taxonomy (a `flashtap-words` domain) | Stays in Flashtap (`packs/words.toml`) |
| --- | --- |
| the word's id and preferred label | `level` (a teaching decision, derived today from the earliest source) |
| other names it goes by (aliases) and how each starts is derived, not stored | `onset`, `segments`, `plural`, `article` (phonics and grammar) |
| its category (a facet), status, scope note, history and who approved | `sentences` (`packs/sentences.toml`) |
| `source`: where in the curriculum or word lists it came from (as `words.toml` has it today) | which picture it uses (an opaque picture id; pictures get their own repo later) |

Rule of thumb: **naming and categorising is the taxonomy's; teaching is Flashtap's.** Flashtap reads only approved terms; a candidate can be used in a round played by hand but never drawn by the engine.

## How a change travels

1. A reviewer (the round review agent, a person, a story or lesson author) finds a fault. The agent's `words` finding already carries a structured `word_change` (word, change, detail).
2. It files a `term-request` issue in taxonomies, `[term] flashtap-words: boat`, with the evidence (the round, the screenshot, the solver's "also possible"). A person can file the same issue by hand.
3. The weekly intake answers it with a named operation:

| Reviewer's change | Operation |
| --- | --- |
| `alias` (boat is also "ship") | add an alias (or merge, when two words are one idea) |
| `category` | move |
| `remove` | deprecate (never delete) |
| `add` | add |
| `pair` (two words a learner would confuse) | `Related` in each direction (the taxonomy allows an alias on one term only), which Flashtap turns into the alias that keeps the two off one board |
| `picture` | not here: a picture change goes to the picture repo; the word record only holds the picture id |

4. Flashtap picks up what changed (`term.py changes flashtap-words --since DATE`) and regenerates the naming part of its word table. The owner settles anything an agent cannot, as for every domain.

## Build order (each step a PR, none started)

1. **Scope and facets** in taxonomies (done: taxonomies PR 199): `domains/flashtap-words/scope.md` (owner, readers, status), one facet (category) and a glossary seeded by script from the 192 words in `words.toml`, all `approved` (they are in use). Needs the owner's yes on scope.
2. **Sync check** in Flashtap: a test that the names, aliases and categories in `words.toml` equal the taxonomy's export, so drift fails loudly. One direction first: the taxonomy is the source, and an export file is vendored into Flashtap.
3. **Reviewer lookup**: `ShowWords` gains the taxonomy's `lookup` answer for a word (status, scope note, history), and a `words` finding is filed as a `term-request` by the agent.
4. **Generation**: only when 2 has held for a while, generate the naming columns of `words.toml` from the export instead of checking them.

## Decisions for the owner

- Is the taxonomy the **source** (Flashtap generates from it) or a **record** (Flashtap stays the source and the taxonomy is checked against it)? Recommendation: record first (step 2), source later (step 4), so a bad import cannot break the game.
- Is the category facet the one in `words.toml` today (animals, food, vehicles, home, clothes, nature) or should it be re-derived by the taxonomy's own method? Recommendation: adopt today's, let the method refine it.
- `level` (decided by the owner, 2026-12-20): left out for now, only `source` is stored so we know where in the curriculum a word came from. The aim is to **converge**: once the taxonomy is the source for the word list, `level` (and the other teaching metadata) should move into it, derived from `source` and the stage facets, so a word's record is complete in one place. Until then Flashtap derives `level` from the sources as it does today.

## Risks

- A general taxonomy repo holding a children's word list is a new kind of domain (a controlled vocabulary of 200 words, not research concepts): keep it small and do not apply the research-domain stages to it.
- Two stores of the same names can drift: step 2 exists for that.
- Weekly intake is slower than a same-day fix: a reviewer's finding may use an alias in `words.toml` straight away (`candidate`) and have the taxonomy record it on the next intake, as `candidate` already allows.
