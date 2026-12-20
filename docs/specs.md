# Spec-driven kinds

A kind of round can be a **spec file** (`src/flashtap/specs/<mode>.toml`) instead of a function of its own (`flashtap/specs.py`). The file holds what a reviewer or an editor changes (the wording, which pool the answer comes from, the name of the rule that made each wrong tile); the code holds the logic (the pools, and the one board each `shape` makes). `rounds.TEMPLATES` still declares the kind (version, mechanic, skills, steps) and names its builder `specs.builder("<mode>")`.

```toml
mode = "matching"          # the file is named for it: matching.toml
shape = "pick_picture"     # the board: a picture word asked for among others
pool = "one_category"      # where the answer and the wrong tiles come from (specs.POOLS)
prompt = "Where is the {word}?"
names = "told"             # how the learner meets the names: told (said, so only that word is the answer), inferred (the learner names the pictures, so aliases count), unnamed (matched by look)
show = ""                  # the big picture above the tiles ("{picture}" shows it; empty shows none)
success = "Yes! You found the {word}."
wrong = "Not quite. Listen again and have another look."  # may use the tapped tile's own word, e.g. {a}
distractor = "same_category"  # the generator that chose the wrong tiles (flashtap.distractors)
```

Fields in a template: `{word}`, `{picture}`, `{a}` ("a cow"), `{label}`, `{colour}`, `{COLOUR}`, `{letter}` (the tile's own, filled in for the answer in a prompt), `{answer_word}` and `{answer_label}`, plus the pool's own fields. `{mate_word}` is only for the `wrong` line of a pool whose wrong tiles have a mate (`odd_start`). A `distractor` is only taken by the pools that draw their wrong tiles with one; the others choose their own and refuse it. A file that names a pool, a shape or a distractor that does not exist, an unknown key or a template with another field is refused when it loads.

**Parity.** A pool draws from the seeded generator in a fixed order, so a spec makes the same round as the function it replaced for the same seed. `scripts/spec_parity.py` records a hash of every step's round for 124 seeds in `tests/fixtures/spec-parity.json`, first from the hand-written builders; `tests/unit/test_specs.py` checks the specs against it. Changing a spec's wording changes rounds, so it bumps the template's `version` in `rounds.py` and re-records the hashes (`uv run python scripts/spec_parity.py <mode>`), as for any change to a kind.

A text can also be a table of wordings, one for each variant the pool says (`odd_start.toml` has `given`, `pair` and `many`: two to pick from shows one of the pair as the cue, three says two start the same, more does not). A pool says which extra fields its templates may name (`{cue_word}`, `{sound_line}`, `{given_word}`; a wrong tile's line may name `{mate_word}`).

Kinds so far: Matching, Colours, Shapes, Same first sound, Same start, Odd one out by start, Letters, Same animal, Same colour, Same shape, Hear and find (a pool that also draws the answer's sentence, `{sentence}`). Next: the number and letter kinds that are not picture words (Same letter, Same number, Listen, Sounds), which need a pool of their own.

**A spec outside the repository.** `flashtap kinds check --spec FILE [--seeds N]` makes `N` rounds (default 1000) at every step of the kind the file names and lists what is malformed or unvaried; `flashtap kinds kit --spec FILE --out DIR` makes the review kit from it. The file replaces that kind's own spec for the run (`specs.use_file`), so an author, or the authoring agent, can try a spec before it is merged. Only a kind that is already built from a spec can be replaced: a new kind also needs its template in `rounds.py`.

**Adopting a spec.** `flashtap kinds adopt --spec FILE [--root CHECKOUT]` (`src/flashtap/adopt.py`) is the one change adoption makes to a checkout: it sweeps the file as `kinds check` does, copies it over `specs/<mode>.toml`, raises that kind's template `version` in `rounds.py` by one and re-records the kind's parity hashes in a fresh process. Run it in a worktree off main, then `scripts/check --fast`, update the changelog and open a pull request; the authoring agent's result is a draft that a person adopts this way.

**What an author may read.** `flashtap kinds sources MODE [--spec FILE] --out DIR` writes `DIR/sources.json`: the material someone writing or judging a spec may check against, and no more (`src/flashtap/kitsources.py`). A list of `{name, why, media_type, text}`: the `kind-dossier` (what the kind is, the skills it is credited with and what the programmes say of each, its step ladder: the text the round review reads) and, for a kind whose spec draws words by category (`one_category`, `one_category_heard`), the `word-table` (every word it can draw up to the highest level its steps open, with category, level, where the word turns up and other names for the picture). A kind that draws no such words gets the dossier alone. The authoring agent in strata-agent stores each as an artifact and lists it in the brief (docs/authoring.md there).

The same replacement works for a server: `FLASHTAP_SPEC_FILES=FILE flashtap serve` (paths separated by the OS path separator) draws that spec's rounds, which is how the review screenshots show the candidate and not the repository's spec. The variable is read once per process (and again if its value changes), so a server draws the file as it was at start: write the candidate to a new file and start a fresh server for each review, as the authoring engine does.
