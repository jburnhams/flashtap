"""The first letters of the reading spine (learning-research `design/flashtap-way-forward.md`, phase 4): three skills had
no round to practise, so every skill after them opened on nothing.

- `flashtap.letter_shapes@1` (`english.word_reading.letters_identify`): tell a letter from the ones that look like it,
  by eye alone. Nothing says the letter's name or sound, which are later skills. `find`: a letter, and the same letter
  among look-alikes. `in_word`: a letter, and the word that has it (big, dig, pig), the second form.
- `flashtap.letters_for_sound@1` (`gpc_phase3`): `heard`: a sound, and the letters that make it. `in_word`: a word said,
  and the letters that make one of its sounds, the second form. `robot`: letters shown, and a robot's sound for them to
  judge, the second form of saying a letter's sound (`flashtap.grapheme_sound`'s `graphemes` is the first).

Which letters a template asks for is its own (`graphemes`), so one generator serves Phase 2 and Phase 3.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Verdict
from strata_python.templates import BuiltOption, BuiltRound, EmptyModel, Step, VerificationContext, Wording

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.content.model import GPC
from flashtap.templates.domains.choose import sound_token

Wrong = Literal["apart", "near"]

# Sounds these letters also make, or nearly make, in words a learner will meet (snow, fly, bear, chef): never the wrong
# answer for them, though the packs teach only the first.
ALSO_SAYS: Mapping[str, frozenset[str]] = {
    "a": frozenset({"ɑː", "eɪ"}),
    "c": frozenset({"s"}),
    "ch": frozenset({"ʃ", "k"}),
    "e": frozenset({"iː", "ɪ"}),
    "ear": frozenset({"eə", "ɜː"}),
    "er": frozenset({"ɜː", "ʊə"}),
    "g": frozenset({"dʒ"}),
    "i": frozenset({"aɪ"}),
    "o": frozenset({"ʌ", "uː", "əʊ"}),
    "or": frozenset({"ɜː", "ʊə"}),
    "ow": frozenset({"əʊ"}),
    "s": frozenset({"z"}),
    "u": frozenset({"uː", "ʊ"}),
    "ur": frozenset({"ə", "ʊə"}),
    "ure": frozenset({"ɔː", "ə", "ɜː"}),
    "y": frozenset({"aɪ", "iː", "ɪ"}),
}
VOWELS = "aeiou"


def correspondences(graphemes: tuple[str, ...]) -> list[GPC]:
    """The packs' letters and sounds for `graphemes`, in the order taught."""
    gpcs = lexicon.words().gpcs
    if unknown := sorted(set(graphemes) - {g.grapheme for g in gpcs}):
        raise ValueError(f"`graphemes` not in the phonics packs: {', '.join(unknown)}.")
    seen: set[str] = set()
    first: list[GPC] = []
    for g in gpcs:
        # A letter's later sounds (o in mother, ea in head) are not the ones taught with it; th and oo are taught with two.
        if g.grapheme in graphemes and (g.grapheme not in seen or g.grapheme in ("th", "oo")):
            first.append(g)
            seen.add(g.grapheme)
    return first


def says(grapheme: str) -> set[str]:
    """Every sound the letters make, so that no one of them is called wrong."""
    return {g.phoneme for g in lexicon.words().gpcs if g.grapheme == grapheme} | ALSO_SAYS.get(grapheme, frozenset())


def wrong_sounds(grapheme: str, pool: list[str], wrong: Wrong) -> tuple[list[str], list[str]]:
    """The sounds of `pool` that are wrong for the letters: those to take first, then the rest. `near`: the closest in
    sound first. `apart`: those not close first."""
    fair = [p for p in dict.fromkeys(pool) if p not in says(grapheme)]
    mine = [g.phoneme for g in correspondences((grapheme,))]
    close = {n for p in mine for n in dx.phonological_neighbours(p)}
    first = [p for p in fair if (p in close) == (wrong == "near")]
    return first, [p for p in fair if p not in first]


def _round(
    prompt: str,
    say: str,
    hear: str,
    kind: str,
    show: str,
    tiles: list[tuple[str, str, bool, str, str]],
    option_pictures: Mapping[str, str] | None = None,
) -> BuiltRound:
    """A choose round of (id, word, right, feedback, mistake) tiles."""
    answer = next(t[0] for t in tiles if t[2])
    stimulus: dict[str, Any] = {"kind": kind, "show": show}
    if option_pictures:
        stimulus["option_pictures"] = dict(option_pictures)
    return BuiltRound(
        prompt=prompt,
        say=say,
        hear=hear,
        options=tuple(
            BuiltOption(id=i, label=w, word=w, correct=right, feedback=told, distractor=None if right else why)
            for i, w, right, told, why in tiles
        ),
        answer=answer,
        stimulus=stimulus,
        key={"option": answer, "distractors": {t[0]: t[4] for t in tiles if not t[2]}},
    )


class _Generator:
    """What the two generators here share."""

    version = 1

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"select_one", "audio_respond"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        raw = response.get("option_id", response.get("option"))
        chosen = None if raw is None else str(raw)
        if chosen is not None and chosen == key.get("option"):
            return Verdict(True, 1.0)
        return Verdict(False, 0.0, reason=cast("Mapping[str, str]", key.get("distractors", {})).get(chosen or ""))


# --- Letter shapes ---

# Letters that differ by a stroke or a gap, and letters that are each other turned over or round.
LOOK_ALIKES = ("ceo", "hnr", "ft", "ijl", "vwy", "gqy", "ao")
MIRRORS: Mapping[str, str] = {"b": "dpq", "d": "bqp", "p": "qbd", "q": "pdb", "n": "u", "u": "n", "m": "w", "w": "m"}

# (before, the letters that fit, after): each a real word, and no letter of a set is anywhere else in its words.
_FRAMES: Mapping[str, tuple[tuple[str, str, str], ...]] = {
    "look_alikes": (("", "hln", "ot"), ("", "hlr", "ip"), ("", "ftk", "in"), ("", "ftr", "an"), ("", "vwn", "et")),
    "mirrors": (
        ("", "bdp", "ig"),
        ("", "bdp", "in"),
        ("", "bdp", "ay"),
        ("", "mnw", "et"),
        ("la", "bdp", ""),
        ("ri", "bdp", ""),
    ),
}


class LetterShapesParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    form: Literal["find", "in_word"] = "find"
    letters: Literal["look_alikes", "mirrors"] = Field(
        default="look_alikes",
        description="What is beside the letter: ones a stroke apart (h, n, r) or ones turned over or round (b, d, p, q).",
    )


class LetterShapesGenerator(_Generator):
    """Letters told apart by eye (`flashtap.letter_shapes@1`)."""

    ref = "flashtap.letter_shapes"

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return LetterShapesParams

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("LetterShapesParams", params)
        if p.form == "in_word":
            return len({c for _, letters, _ in _FRAMES[p.letters] for c in letters})
        return len(MIRRORS) if p.letters == "mirrors" else len(set("".join(LOOK_ALIKES)))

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
        p = cast("LetterShapesParams", params)
        n = step.choices or 3
        most = 3 if p.form == "in_word" else 4
        if n > most:
            raise ValueError(f"choices ({n}) is more than letter_shapes lays out for {p.form} ({most}).")
        mirrored = p.letters == "mirrors"
        why = "misc.english.mirror_letters" if mirrored else dx.CONFUSABLE_GRAPHEME
        again = "Look which way it faces." if mirrored else "Look at its shape again."
        if p.form == "in_word":
            before, letters, after = rng.choice(_FRAMES[p.letters])
            target, *others = rng.sample(letters, n)
            tiles = [(f"w_{before}{c}{after}", f"{before}{c}{after}", c == target) for c in (target, *others)]
            rng.shuffle(tiles)
            return _round(
                "Which word has this letter in it?",
                "Which word has this letter in it?",
                "",
                "letter_card",
                target,
                [
                    (i, w, right, "Yes! The letter is in that word." if right else f"Not that one. {again}", why)
                    for i, w, right in tiles
                ],
            )
        target = rng.choice(sorted(MIRRORS) if mirrored else sorted(set("".join(LOOK_ALIKES))))
        like = (
            list(MIRRORS[target]) if mirrored else sorted({c for s in LOOK_ALIKES if target in s for c in s} - {target})
        )
        rng.shuffle(like)
        chosen = like[: n - 1]
        rest = sorted(set("".join(LOOK_ALIKES) + "".join(MIRRORS)) - {target, *like})
        chosen += rng.sample(rest, n - 1 - len(chosen))
        letters_ = [target, *chosen]
        rng.shuffle(letters_)
        return _round(
            "Tap the same letter.",
            "Look at the letter. Tap the same letter.",
            "",
            "letter_card",
            target,
            [
                (
                    f"l_{c}",
                    c,
                    c == target,
                    "Yes! That is the same letter." if c == target else f"Not that one. {again if c in like else 'Look at its shape again.'}",
                    why if c in like else dx.RANDOM,
                )
                for c in letters_
            ],
        )  # fmt: skip


# --- Letters for a sound ---

# Sounds in a word that its letters do not show, so the letters for them are no wrong tile: sure begins with the sound
# of sh, pure and cure have the sound of y, and qu has a w in it.
_HIDDEN: Mapping[str, frozenset[str]] = {
    "sure": frozenset({"ʃ"}),
    "pure": frozenset({"j"}),
    "cure": frozenset({"j"}),
    **dict.fromkeys(("quiz", "queen", "quick"), frozenset({"w", "k"})),
}


class LettersForSoundParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    graphemes: tuple[str, ...] = Field(
        min_length=3, description="The letters asked for and laid out (`j`, `sh`, `igh`)."
    )
    form: Literal["heard", "in_word", "robot"] = "heard"
    wrong: Wrong = Field(
        default="apart",
        description="Wrong letters (or the robot's wrong sound): `near` in sound to the right one first, or `apart`.",
    )

    @model_validator(mode="after")
    def _known(self) -> LettersForSoundParams:
        correspondences(self.graphemes)
        return self


class LettersForSoundGenerator(_Generator):
    """A sound and the letters that make it, over the template's own letters (`flashtap.letters_for_sound@1`)."""

    ref = "flashtap.letters_for_sound"

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return LettersForSoundParams

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("LettersForSoundParams", params)
        return 2 if p.form == "robot" else len(set(p.graphemes))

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
        p = cast("LettersForSoundParams", params)
        known = correspondences(p.graphemes)
        _enough(known, step.choices or 3, p)
        # letters first, then one of their sounds, so th and oo are not asked for twice as often
        letters = rng.choice(sorted({g.grapheme for g in known}))
        answer = rng.choice([g for g in known if g.grapheme == letters])
        if p.form == "robot":
            return _robot(rng, answer, known, p.wrong)
        return _pick(rng, answer, known, step.choices or 3, p)


def _fair(answer: GPC, known: list[GPC], word: str) -> list[GPC]:
    """The letters that are wrong for the sound, and, asked about a word, not in it or heard in it."""
    hidden = _HIDDEN.get(word, frozenset[str]())
    return [
        g
        for g in known
        if answer.phoneme not in says(g.grapheme) and not (word and (g.grapheme in word or g.phoneme in hidden))
    ]


def _enough(known: list[GPC], n: int, p: LettersForSoundParams) -> None:
    """Every letter asked for must have its wrong answers, or the same template would fail on some seeds only."""
    for g in known:
        if p.form == "robot":
            pool = [k.phoneme for k in known if (k.grapheme[0] in VOWELS) == (g.grapheme[0] in VOWELS)]
            if not any(wrong_sounds(g.grapheme, pool, p.wrong)):
                raise ValueError(f"These graphemes give no wrong sound for {g.grapheme!r}: add more of its kind.")
            continue
        for word in g.words if p.form == "in_word" else ("",):
            if len({k.grapheme for k in _fair(g, known, word)}) < n - 1:
                raise ValueError(f"choices ({n}) is more than these graphemes allow beside {g.grapheme!r}.")


def _pick(rng: random.Random, answer: GPC, known: list[GPC], n: int, p: LettersForSoundParams) -> BuiltRound:
    heard = list(answer.words)
    word = rng.choice(heard) if p.form == "in_word" else ""
    fair = _fair(answer, known, word)
    close = set(dx.phonological_neighbours(answer.phoneme))
    first = [g for g in fair if (g.phoneme in close) == (p.wrong == "near")]
    rest = [g for g in fair if g not in first]
    rng.shuffle(first)
    rng.shuffle(rest)
    # Then the answer's own kind (a vowel's letters beside a vowel's) when the wrong ones are to be near, and its own
    # length: the only pair among single letters is picked by its look.
    kind = answer.grapheme[0] in VOWELS
    ranked = sorted(
        [*first, *rest],
        key=lambda g: (
            g in rest and (p.wrong == "apart" or (g.grapheme[0] in VOWELS) != kind),
            len(g.grapheme) != len(answer.grapheme),
        ),
    )
    others = {g.grapheme: dx.PHONOLOGICAL_NEIGHBOUR if g.phoneme in close else dx.RANDOM for g in reversed(ranked)}
    others = dict(list(reversed(others.items()))[: n - 1])
    shown = [answer.grapheme, *others]
    rng.shuffle(shown)
    token = sound_token(answer.phoneme)
    spoken: dict[str, str] = {}
    for g in known:  # th and oo are taught with two sounds, and a wrong tap is told both
        token_ = sound_token(g.phoneme)
        spoken[g.grapheme] = f"{spoken[g.grapheme]} or {token_}" if g.grapheme in spoken else token_
    if word:
        prompt = "Listen to the word, then tap letters you can hear in it."
        say = f"Listen. {word}. Which letters make a sound in {word}?"
        hear = word
        good = f"Yes! {answer.grapheme} makes {token} in {word}."
        ask = f"Listen to {word} again."
    else:
        # the words it is heard in, never one that is spelt as a tile is (ear beside ear)
        named = [w for w in heard if w not in shown]
        prompt = "Listen, then tap the letters that make the sound."
        say = f"Find the sound {token} {token} {token}" + (f", as in {' and '.join(named[:2])}" if named else "")
        say += f". Tap the letters that make {token}."
        hear = token
        good = f"Yes! {answer.grapheme} makes that sound."
        ask = f"Find the letters that make {token}."
    return _round(
        prompt,
        say,
        hear,
        "sound_letters",
        "noto:speaker-high-volume",
        [
            (
                f"g_{g}",
                g,
                g == answer.grapheme,
                good if g == answer.grapheme else f"No, {g} makes {spoken[g]}. {ask}",
                others.get(g, ""),
            )
            for g in shown
        ],
    )


def _robot(rng: random.Random, answer: GPC, known: list[GPC], wrong: Wrong) -> BuiltRound:
    """Letters, and a robot says their sound; half the time it says another's. A vowel's wrong sound is a vowel's."""
    right = rng.random() < 0.5
    said = answer.phoneme
    if not right:
        vowel = answer.grapheme[0] in VOWELS
        pool = [g.phoneme for g in known if (g.grapheme[0] in VOWELS) == vowel]
        first, rest = wrong_sounds(answer.grapheme, pool, wrong)
        said = rng.choice(first or rest)
    own, told = sound_token(answer.phoneme), sound_token(said)
    # One line for either wrong tap: what the letters say, to compare by.
    these, make, those = (
        ("This letter", "makes", "this letter")
        if len(answer.grapheme) == 1
        else ("These letters", "make", "these letters")
    )
    again = f"Not yet. {these} {make} {own}. Listen to the robot again. Is it the same?"
    good = "Yes! The robot got it right." if right else f"Yes! The robot got it wrong. {these} {make} {own}."
    return _round(
        f"Is the robot right about {those}?",
        f"The robot says {those} {make} the sound {told}. Is the robot right?",
        told,
        "sound_letters",
        answer.grapheme,
        [
            ("yes", "yes", right, good if right else again, dx.WRONG_SOUND),
            ("no", "no", not right, again if right else good, dx.RANDOM),
        ],
        {"yes": "\U0001f44d", "no": "\U0001f44e"},
    )
