"""`flashtap.spelling_pattern@1`: hear a word and tap how it is spelt, among spellings that sound the same.

`spelling_build` and `spelling_choice` spell a pictured word from its sounds, one grapheme each. This asks the next
thing the KS1 and KS2 programmes teach: one sound has several spellings, and each word takes a particular one
(rain, day, cake). A wrong tile is the word with another spelling of the same sound, so it sounds right and only the
spelling tells them apart. The words are the taxonomy's `spelling-words.csv` snapshot, grouped by the skill its
`learning-research` provenance gives them; the template says which skill a round credits.
"""

from __future__ import annotations

import csv
import json
import random
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltOption,
    BuiltRound,
    EmptyModel,
    Generator,
    SampleResponses,
    Step,
    TrapResponse,
    VerificationContext,
    Wording,
)

from flashtap import lexicon, snapshots
from flashtap.mechanics import Mechanic, Mode
from flashtap.templates.domains.spelling import REAL_WORDS

_SKILL_PREFIX = "english.word_reading."
WRONG_SPELLING = "wrong_spelling"

# The spellings offered for each sound: those the list holds, plus the plain letters a learner reaches for first
# (n for kn, j for dge). A sound with one spelling here could not make a round.
_SPELLINGS: Mapping[str, tuple[str, ...]] = {
    "/eɪ/": ("ai", "ay", "a-e", "eigh", "ey"),
    "/iː/": ("ee", "ea", "e-e", "ey", "y"),
    "/i/": ("ee", "ey", "y"),
    "/aɪ/": ("igh", "ie", "i-e", "y"),
    "/əʊ/": ("oa", "o-e", "oe", "ow"),
    "/uː/": ("oo", "ue", "ew", "u-e"),
    "/juː/": ("oo", "ue", "ew", "u-e"),
    "/ɔː/": ("or", "aw", "au", "al"),
    "/ɜː/": ("er", "ir", "ur", "or"),
    "/aʊ/": ("ow", "ou"),
    "/ɔɪ/": ("oi", "oy"),
    "/eə/": ("air", "are", "ear", "ere"),
    "/ɪə/": ("ear", "eer", "ere"),
    "/tʃ/": ("tch", "ch"),
    "/dʒ/": ("dge", "ge", "j"),
    "/n/": ("kn", "gn", "n"),
    "/r/": ("wr", "r"),
    "/m/": ("mb", "m", "mm"),
    "/əl/": ("le", "el", "al", "il"),
    "/ʃən/": ("tion", "shun", "shon"),
    "/tʃə/": ("ture", "cher", "chur"),
    "/ɒ/": ("a", "o"),
}
# The list writes the sound of `war` and `towards` as /ɔː/ spelt `ar`, which `or` and `aw` also spell.
_AR_SPELLINGS = ("ar", "or", "aw")

# Words a respelling can land on, many of them sounding the same (pair and pare, meet and meat), read off every
# candidate of every listed word by eye: a learner who only hears the word could rightly tap one, so none is offered.
# `domains.spelling.REAL_WORDS` and the pack and list words are left out too.
_OTHER_WORDS = frozenset(
    [
        "appal",
        "are",
        "ate",
        "awl",
        "bawl",
        "bawn",
        "bee",
        "blew",
        "bloe",
        "caul",
        "cawl",
        "cere",
        "chare",
        "cloo",
        "com",
        "cote",
        "dere",
        "doge",
        "doj",
        "doe",
        "ere",
        "erm",
        "fare",
        "fete",
        "feat",
        "flue",
        "foo",
        "fue",
        "gait",
        "gloo",
        "goas",
        "hare",
        "here",
        "hie",
        "irk",
        "lam",
        "lite",
        "maid",
        "meet",
        "mete",
        "nee",
        "nite",
        "one",
        "owt",
        "pare",
        "pere",
        "rap",
        "rede",
        "reed",
        "reign",
        "rite",
        "rode",
        "rood",
        "rote",
        "rued",
        "sal",
        "shalt",
        "tale",
        "tern",
        "toa",
        "toon",
        "torn",
        "trea",
        "trey",
        "troo",
        "choo",
        "clew",
        "nock",
        "tow",
        "wai",
        "waw",
        "way",
        "ware",
        "weight",
        "were",
        "wey",
        "wont",
        "wonder",  # a real word, so "wander" cannot be asked: both tiles would be spelt right
    ]
)


@dataclass(frozen=True)
class SpellingWord:
    id: str
    word: str
    sound: str
    spelling: str
    skill: str


@cache
def spelling_words() -> tuple[SpellingWord, ...]:
    """`spelling-words.csv` joined by `id` with its provenance's skill."""
    with (snapshots.SNAPSHOTS_DIR / "spelling-words.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    raw = json.loads((snapshots.SNAPSHOTS_DIR / "spelling-words-provenance.json").read_text(encoding="utf-8"))
    skills: dict[str, str] = {}
    for w in cast("list[dict[str, Any]]", raw["words"]):
        (skill,) = cast("list[str]", w["skills"])  # a second skill would need a second group: fail, never drop it
        skills[str(w["id"])] = skill.removeprefix(_SKILL_PREFIX)
    return tuple(SpellingWord(r["id"], r["word"], r["sound"], r["spelling"], skills[r["id"]]) for r in rows)


@cache
def groups() -> tuple[str, ...]:
    return tuple(sorted({w.skill for w in spelling_words()}))


def respell(word: str, old: str, new: str) -> str:
    """`word` with its `old` spelling written as `new`. A split spelling (`a-e`) goes round the next consonants."""
    low = word
    if "-" in old:
        vowel, end = old.split("-")
        found = list(re.finditer(rf"{vowel}([^aeiou]+){end}", low, re.IGNORECASE))
        match = found[-1]
        head, middle, tail = low[: match.start()], match.group(1), low[match.end() :]
    else:
        at = low.lower().rfind(old)
        head, middle, tail = low[:at], "", low[at + len(old) :]
        if low[at].isupper():  # August stays a capital however its first sound is spelt
            new = new.capitalize()
    if "-" in new:
        vowel, end = new.split("-")
        if not middle:  # the consonants after the sound move inside the split spelling
            found_tail = re.match(r"[^aeiou]+", tail, re.IGNORECASE)
            if found_tail is None:
                return ""  # nothing to split round
            middle, tail = found_tail.group(0), tail[found_tail.end() :]
        return f"{head}{vowel}{middle}{end}{tail}"
    return f"{head}{new}{middle}{tail}"


@cache
def _real_words() -> frozenset[str]:
    words = lexicon.words()
    known = {t.word for t in (*words.everything, *words.later)} | {w.word for w in spelling_words()} | REAL_WORDS
    known |= _OTHER_WORDS
    return frozenset(w.lower() for w in known)


@cache
def wrong_spellings(word: SpellingWord) -> tuple[str, ...]:
    options = _AR_SPELLINGS if word.spelling == "ar" else _SPELLINGS[word.sound]
    out: list[str] = []
    # The list marks the `or` of word and worm as `wor`: the w is not part of the sound, so it stays.
    old = "or" if word.spelling == "wor" else word.spelling
    for new in options:
        if new == old:
            continue
        spelt = respell(word.word, old, new)
        if spelt.endswith("j") and spelt.lower() not in _real_words():
            # No child ends a word in j, so "huj" is wrong on sight: "huje". After a short vowel (badge) the added e
            # would read as a long one ("baje"), a different word to the ear, so there the tile is dropped.
            spelt = f"{spelt}e" if old == "ge" else ""
        if spelt and spelt.lower() != word.word.lower() and spelt.lower() not in _real_words() and spelt not in out:
            out.append(spelt)
    return tuple(out)


class SpellingPatternParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    group: str
    spellings: tuple[str, ...] = ()
    """The spellings the answer word is written with, for a step that asks only some of them; empty is all."""

    length: Literal["shorter", "longer"] | None = None
    """For a step of a ladder: only the group's shorter words (its first steps), or only its longer ones (its last)."""

    @model_validator(mode="after")
    def _spelt(self) -> SpellingPatternParams:
        if self.spellings:
            has = sorted({w.spelling for w in _pool(self.group, 2)})
            if unknown := [s for s in self.spellings if s not in has]:
                raise ValueError(f"spelling_pattern: {self.group} asks no {unknown[0]!r}; it asks {', '.join(has)}")
        return self

    @field_validator("group")
    @classmethod
    def _known(cls, value: str) -> str:
        if value not in groups():
            raise ValueError(f"spelling_pattern: {value!r} is not a group; use one of {', '.join(groups())}")
        return value


# Listed under a group whose spellings it does not use: "walk" is not or, aw or au, and "word" is not er, ir or ur.
_NOT_ASKED = frozenset({("gpc_alt_or", "al"), ("gpc_alt_er", "wor")})


def _pool(group: str, choices: int) -> list[SpellingWord]:
    return sorted(
        (
            w
            for w in spelling_words()
            if w.skill == group and (group, w.spelling) not in _NOT_ASKED and len(wrong_spellings(w)) >= choices - 1
        ),
        key=lambda w: w.id,
    )


def _of_length(pool: list[SpellingWord], length: str | None) -> list[SpellingWord]:
    """The shorter or longer half of `pool`; a word of the middle length is in both."""
    if length is None or not pool:
        return pool
    middle = sorted(len(w.word) for w in pool)[len(pool) // 2]
    return [w for w in pool if (len(w.word) <= middle if length == "shorter" else len(w.word) >= middle)]


class SpellingPatternGenerator:
    ref = "flashtap.spelling_pattern"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return SpellingPatternParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SELECT_ONE.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data, wording
        p = cast("SpellingPatternParams", params)
        group = p.group
        choices = step.choices or 2
        pool = [w for w in _pool(group, choices) if not p.spellings or w.spelling in p.spellings]
        pool = _of_length(pool, p.length)
        if not pool:
            raise ValueError(f"spelling_pattern: no word in {group!r} has {choices - 1} wrong spellings")
        answer = rng.choice(pool)
        shown = [answer.word, *rng.sample(wrong_spellings(answer), choices - 1)]
        rng.shuffle(shown)
        options = tuple(
            BuiltOption(
                id=f"w_{w}",
                label=w,
                word=w,
                correct=w == answer.word,
                feedback=f"Yes! {answer.word}." if w == answer.word else f"No, {answer.word} is not spelt like that.",
                distractor=None if w == answer.word else WRONG_SPELLING,
            )
            for w in shown
        )
        return BuiltRound(
            prompt="Which is spelt right?",
            say=f"Which is the right way to spell {answer.word}?",
            hear=answer.word,
            options=options,
            answer=f"w_{answer.word}",
            key={"option": f"w_{answer.word}", "distractors": {o.id: o.distractor for o in options if o.distractor}},
            stimulus={"mode": Mode.SPELLED_RIGHT.value, "mechanic": Mechanic.SELECT_ONE.value},
            target_word=answer.word,
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        raw = response.get("option_id", response.get("option"))
        chosen = None if raw is None else str(raw)
        if chosen is not None and chosen == key.get("option"):
            return Verdict(True, 1.0)
        distractors = cast("Mapping[str, str]", key.get("distractors", {}))
        return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        answer = str(key.get("option", ""))
        distractors = cast("Mapping[str, str]", key.get("distractors", {}))
        return SampleResponses(
            valid=({"option_id": answer}, {"option": answer}),
            invalid=({"option_id": "__invalid__"}, {}),
            traps=tuple(
                TrapResponse(response={"option_id": i}, misconception=why) for i, why in sorted(distractors.items())
            ),
        )


GENERATORS: tuple[Generator, ...] = (SpellingPatternGenerator(),)
