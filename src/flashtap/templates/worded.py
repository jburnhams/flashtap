"""A template's own wording over a generator that writes its lines itself.

Authoring found these generators ignored `wording` altogether, so a line a reviewer rejected could only be changed in
code (2026-12-24). A field a template leaves empty keeps the generator's line. The placeholders are what the round is
about: `{answer}` and `{tapped}` are the words of the right tile and of the one tapped, `{prompt}` and `{say}` the
generator's own lines, `{explain}` its own line for the tile the new one replaces (so a reworded line can keep why).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from strata_python.templates import BuiltOption, BuiltRound, Wording

PLACEHOLDERS = frozenset({"answer", "tapped", "prompt", "say", "explain"})
# Only the phonics rounds name these (`Body.names`); a line for a round without one has nothing in its place.
PHONICS_PLACEHOLDERS = PLACEHOLDERS | {"word", "letters", "sound"}


def fill(line: str, values: Mapping[str, str]) -> str:
    for name, value in values.items():
        line = line.replace("{" + name + "}", value)
    return line


def worded(built: BuiltRound, wording: Wording, names: Mapping[str, str] | None = None) -> BuiltRound:
    """`built` with each non-empty field of `wording` in place of the generator's line."""
    right = next((o.word or o.label for o in built.options if o.correct), "")

    def filled(line: str, tapped: str = "", explain: str = "") -> str:
        values = {"word": "", "letters": "", "sound": "", **(names or {})}
        values |= {"answer": right, "tapped": tapped, "prompt": built.prompt, "say": built.say, "explain": explain}
        return fill(line, values)

    # A field keyed by variant is pool_pick's own form, which none of these generators has.
    own = {
        n: v if isinstance(v := getattr(wording, n), str) else ""
        for n in ("prompt", "say", "hear", "success", "wrong", "reveal")
    }

    def option(o: BuiltOption) -> BuiltOption:
        line = own["success"] if o.correct else own["wrong"]
        changes: dict[str, str] = {}
        if line:
            changes["feedback"] = filled(line, o.word or o.label, o.feedback)
        if own["reveal"] and o.reveal:
            changes["reveal"] = filled(own["reveal"], o.word or o.label, o.reveal)
        return replace(o, **changes) if changes else o

    prompt = filled(own["prompt"]) if own["prompt"] else built.prompt
    lead = wording.lead if isinstance(wording.lead, tuple) and wording.lead else built.lead
    return replace(
        built,
        prompt=prompt,
        # A generator that says what it prints keeps doing so under the new words.
        say=filled(own["say"]) if own["say"] else prompt if built.say == built.prompt else built.say,
        lead=lead,
        hear=filled(own["hear"]) if own["hear"] else built.hear,
        options=tuple(option(o) for o in built.options),
        done_feedback=filled(own["success"], explain=built.done_feedback)
        if own["success"] and built.done_feedback
        else built.done_feedback,
    )
