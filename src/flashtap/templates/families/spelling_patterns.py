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

from flashtap import lexicon, snapshots, wordsource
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
# The list's own two ways of writing a sound that `_SPELLINGS` does not offer as a tile.
_LIST_ONLY = frozenset({("/ɔː/", "ar"), ("/ɜː/", "wor")})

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


def _live(packaged: dict[str, str], given: dict[str, str] | None) -> dict[str, str]:
    """The live row when a round can be made of it, else the packaged one. The service is edited by hand, and a kept row
    outlives a restart, so a sound with no other spellings here, or a spelling we do not know, must not get through."""
    if not given:
        return packaged
    word, sound, spelling = (given.get(k) for k in ("word", "sound", "spelling"))
    if not word or not sound or not spelling or sound not in _SPELLINGS:
        return packaged
    if spelling not in _SPELLINGS[sound] and (sound, spelling) not in _LIST_ONLY:
        return packaged
    pattern = re.escape(spelling).replace(re.escape("-"), "[^aeiou]+")
    return given if re.search(pattern, word, re.IGNORECASE) else packaged


def _skill(given: dict[str, str] | None, pinned: str, known: set[str]) -> str | None:
    """The word's group: the pinned one unless the service holds its provenance, and then the one skill it gives, or
    None when there are no rounds for what it gives."""
    if not given or "provenance" not in given:
        return pinned
    held = cast("dict[str, Any]", json.loads(given["provenance"]))
    skills = [str(s).removeprefix(_SKILL_PREFIX) for s in cast("list[Any]", held.get("skills", []))]
    return skills[0] if len(skills) == 1 and skills[0] in known else None


@cache
def spelling_words() -> tuple[SpellingWord, ...]:
    """`spelling-words.csv` and its provenance's skill, with strata-taxonomy's live rows and skills laid over them by
    `id`. A live id the snapshot lacks is not read: what else a word sounds like (`sail`, `sale`) is reviewed here word
    by word, so a new one needs a snapshot update, or a right answer could be marked wrong."""
    with (snapshots.SNAPSHOTS_DIR / "spelling-words.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    raw = json.loads((snapshots.SNAPSHOTS_DIR / "spelling-words-provenance.json").read_text(encoding="utf-8"))
    skills: dict[str, str] = {}
    for w in cast("list[dict[str, Any]]", raw["words"]):
        (skill,) = cast("list[str]", w["skills"])  # a second skill would need a second group: fail, never drop it
        skills[str(w["id"])] = skill.removeprefix(_SKILL_PREFIX)
    known = set(skills.values())
    live = wordsource.kept_spelling()

    def place(reverted: set[str]) -> list[SpellingWord]:
        out: list[SpellingWord] = []
        for r in rows:
            given = None if r["id"] in reverted else live.get(r["id"])
            row = _live(r, given)
            if skill := _skill(given if row is given else None, skills[r["id"]], known):
                out.append(SpellingWord(row["id"], row["word"], row["sound"], row["spelling"], skill))
        return out

    # A template may name a group's spelling or sound, so the service can never leave one with no words, or a spelling
    # with none this mechanic can ask: the pinned words that held it come back. Again until it holds, since a word coming back leaves the group it had moved to.
    pinned = place(set(skills))
    held = _covered(pinned)
    reverted: set[str] = set()
    while missing := held - _covered(out := place(reverted)):
        back = {w.id for w in pinned if _covered([w]) & missing} - reverted
        if not back:
            break
        reverted |= back
    return tuple(out)


def _covered(words: list[SpellingWord]) -> set[tuple[str, str, str]]:
    """What templates can name of these words: the spellings and sounds `sound_reading` reads, and the spellings this
    mechanic can make a round of."""
    out = {("spelling", w.skill, w.spelling) for w in words} | {("sound", w.skill, w.sound) for w in words}
    return out | {
        ("asked", w.skill, w.spelling) for w in words if (w.skill, w.spelling) not in _NOT_ASKED and wrong_spellings(w)
    }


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
    with (snapshots.SNAPSHOTS_DIR / "spelling-words.csv").open(encoding="utf-8", newline="") as f:
        spelling = {r["word"] for r in csv.DictReader(f)}
    spelling |= {row["word"] for row in wordsource.kept_spelling().values() if row.get("word")}
    known = {t.word for t in (*words.everything, *words.later)} | spelling | REAL_WORDS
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

    gap: bool = False
    """Ask for the missing letters ("na__": ture or tion) rather than which whole word is spelt right. The group's own
    spellings are set against each other, so the choice between them is what is asked, not spotting the real word."""

    @model_validator(mode="after")
    def _spelt(self) -> SpellingPatternParams:
        # The gap is shown only in the generated prompt, which a template's own wording would replace.
        if self.gap and getattr(self, "use_wording", False):
            raise ValueError("spelling_pattern: a gap step cannot use_wording, which would hide the gap")
        if self.spellings:
            pool = _pool(self.group, 1 if self.gap else 2)
            # A split spelling (`a-e`) has no one place to leave out, so a gap step never asks it.
            has = sorted({w.spelling for w in pool if not self.gap or "-" not in w.spelling})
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


GAP = "__"
# Endings taught against each other although they sound different.
_BY_LETTERS = frozenset({"read_tion_ture"})


@cache
def _gap_word(word: SpellingWord) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    """`word` with its spelling left out, then the wrong letters that could be written there, the group's own first.

    They say the same sound, so the ear cannot rule one out (a "ch" tile is no choice for "fudge"), and none spells a
    real word. A group set by its letters (`_BY_LETTERS`) instead offers its own endings whatever they sound like
    ("na__": ture or tion, though "nation" is a word), then others for the sound. No split spelling (`a-e`)."""
    old = "or" if word.spelling == "wor" else word.spelling
    if "-" in old:
        return "", (), ()
    at = word.word.lower().rfind(old)
    head, tail = word.word[:at], word.word[at + len(old) :]
    own = {w.spelling for w in spelling_words() if w.skill == word.skill}
    said = _AR_SPELLINGS if word.spelling == "ar" else _SPELLINGS[word.sound]

    def fits(new: str) -> bool:
        if new in (old, "wor") or "-" in new or (new == "j" and not tail):
            return False
        return new not in said or f"{head}{new}{tail}".lower() not in _real_words()

    first = tuple(sorted(s for s in own if fits(s) and (word.skill in _BY_LETTERS or s in said)))
    then = tuple(s for s in said if s not in first and fits(s))
    return f"{head}{GAP}{tail}", first, then


def _gap_round(answer: SpellingWord, choices: int, rng: random.Random) -> BuiltRound:
    shown_word, own, others = _gap_word(answer)
    right = "or" if answer.spelling == "wor" else answer.spelling
    wrong = rng.sample(own, min(len(own), choices - 1))
    wrong += rng.sample(others, choices - 1 - len(wrong))
    shown = [right, *wrong]
    rng.shuffle(shown)
    # "__gust" is filled with "Au", not "au".
    capital = shown_word.startswith(GAP) and answer.word[0].isupper()
    options = tuple(
        BuiltOption(
            id=f"g_{s}",
            label=s.capitalize() if capital else s,
            word=s,
            correct=s == right,
            feedback=f"Yes! {answer.word}." if s == right else f"No, {answer.word} is not spelt like that.",
            distractor=None if s == right else WRONG_SPELLING,
        )
        for s in shown
    )
    return BuiltRound(
        prompt=f"Which letters are missing? {shown_word}",
        say=f"Which letters are missing from {answer.word}?",
        hear=answer.word,
        options=options,
        answer=f"g_{right}",
        key={"option": f"g_{right}", "distractors": {o.id: o.distractor for o in options if o.distractor}},
        stimulus={"mode": Mode.SPELLED_RIGHT.value, "mechanic": Mechanic.SELECT_ONE.value},
        target_word=answer.word,
    )


def _words_for(p: SpellingPatternParams, choices: int) -> list[SpellingWord]:
    """The words one step can ask about."""
    if p.gap:
        pool = [w for w in _pool(p.group, 1) if sum(map(len, _gap_word(w)[1:])) >= choices - 1]
    else:
        pool = _pool(p.group, choices)
    pool = [w for w in pool if not p.spellings or w.spelling in p.spellings]
    return _of_length(pool, p.length)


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

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data
        p = cast("SpellingPatternParams", params)
        if not p.gap:
            return None
        # The answer is the missing letters, and a group such as tion and ture has only two.
        return len({w.spelling for w in _words_for(p, step.choices or 2)})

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
        pool = _words_for(p, choices)
        if not pool:
            raise ValueError(f"spelling_pattern: no word in {group!r} has {choices - 1} wrong spellings")
        answer = rng.choice(pool)
        if p.gap:
            return _gap_round(answer, choices, rng)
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
