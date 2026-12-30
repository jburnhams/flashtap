# Pool-pick kinds

The eleven picture-word kinds that share one board (`flashtap.pool_pick@1`) are defined in Python in
[`src/flashtap/templates/pool_pick.py`](../src/flashtap/templates/pool_pick.py) (`POOL_PICK_SPECS`), replacing the
former `src/flashtap/specs/*.toml` files, `flashtap.specs`, `flashtap.speccheck`, `flashtap.adopt`,
`scripts/spec_parity.py`, and `FLASHTAP_SPEC_FILES`.

Each `PoolPickSpec` holds what an editor changes (the wording, which pool the answer comes from, the distractor rule)
and validates itself at import time against `POOLS` and `flashtap.distractors`.

```python
PoolPickSpec(
    mode="matching",
    pool="one_category",
    names="told",
    prompt="Where is the {word}?",
    show="",
    success="Yes! You found the {word}.",
    wrong="Not quite. Listen again and have another look.",
    distractor="same_category",
)
```

Fields in a template: `{word}`, `{picture}`, `{a}` ("a cow"), `{label}`, `{colour}`, `{COLOUR}`, `{letter}`,
`{answer_word}`, and `{answer_label}`, plus the pool's own fields (`{sentence}`, `{cue_word}`, `{sound_line}`,
`{given_word}`, and `{mate_word}` for wrong tiles in `odd_start`). A text may be a dict of wordings keyed by the
pool's variants (`odd_start` uses `given`, `pair`, and `many`).

Kinds: Matching, Colours, Shapes, Same first sound, Same start, Odd one out by start, Letters, Same animal, Same
colour, Same shape, and Hear and find.

**Real things by colour.** `thing_of_a_colour` asks for one thing by its colour ("Which one is {colour}?"), over the
picture words whose drawing is one colour. The colours are strata-etch's (`picturecolours.py`, copied with
`flashtap pictures colours --etch URL`); near colours are never on one board and doubtful pictures are left out
(`CLOSE`, `UNFAIR`). Where the browser has strata-etch, a picture whose parts can be repainted is also asked for in
other colours (`noto:dress~red`, the same command lists which in `snapshots/picture-paints.json`). `top` is the highest word level and `distractor` is `random`. Word a wrong tile with its own
colour: "That one is {colour}. Look again." ("The {word} is" goes wrong on grapes and shorts.)

**Authoring and verification.** Native `RoundTemplate`s (including the `pool_pick` kinds) are seeded from
`src/flashtap/templates/seed.py` and verified through the permanent 6-layer `verify_template` suite
(`flashtap templates` commands and `tests/unit/test_templates*.py`). `flashtap kinds sources MODE --out DIR` writes
`DIR/sources.json` via `src/flashtap/kitsources.py`: the `kind-dossier` plus, for `one_category` and
`one_category_heard`, the `word-table` up to the highest level the kind's steps open. The former `kinds check --spec`,
`kinds adopt`, `kinds kit --spec`, and `templates parity` commands have been removed.

`flashtap kinds sources --skill ID [--skill ID ...] --out DIR` writes the dossier of those curriculum skills alone
(description, band, curriculum text, misconception ids), for a template that does not exist yet.