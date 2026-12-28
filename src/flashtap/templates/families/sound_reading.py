"""`flashtap.sound_reading@1`: read words that write one sound in different ways, or one spelling for two sounds.

`spelling_pattern` asks which way to *spell* a word. The reading half of the same curriculum lines (oa, o-e, oe and ow
all read as long o; ow read two ways) had no round, so authoring runs kept ending blocked. The words, their sounds and
their spellings are the same pinned `spelling-words.csv` snapshot.

- `same_sound`: one word is printed with its spelling marked (a split one is not: the vowel sound is asked), and the
  learner taps the word with the same sound. A wrong
  tile has another sound, and where the list has one it is written with the same letters (snow: cow), so matching the
  letters by eye is not enough.
- `hear_word`: a word is said and the learner taps it in print, among the words of the group that look most like it.
"""

from __future__ import annotations

import difflib
import random
from collections.abc import Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, model_validator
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

from flashtap.mechanics import Mechanic
from flashtap.templates.families.spelling_patterns import SpellingWord, groups, spelling_words

OTHER_SOUND = "other_sound"
OTHER_WORD = "other_word"

# Sounds the list labels apart that a child hears as one, so neither is ever the wrong answer to the other.
_ALIKE = {"/i/": "/iː/", "/juː/": "/uː/"}
# Said two ways in print ("read"), so a printed tile cannot be judged.
_HETERONYMS = frozenset({"read"})
# Words the list marks for one sound that also hold another one somewhere else: never a wrong tile for it.
_ALSO_HOLDS: Mapping[str, tuple[str, ...]] = {
    "/eɪ/": ("Thursday",),
    "/tʃ/": ("change", "charge"),
    "/m/": ("gnome",),
    "/n/": ("wren", "written"),
    "/r/": ("crumb",),
}
_VOWEL_GROUPS = "gpc_alt_"
# Listed words that sound alike: a heard word can never be told apart from its partner in print.
_HOMOPHONES = tuple(frozenset(p) for p in (("see", "sea"), ("bare", "bear"), ("pair", "pear"), ("dear", "deer")))


def _sound(sound: str) -> str:
    return _ALIKE.get(sound, sound)


class SoundReadingParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    group: str
    variant: Literal["same_sound", "hear_word"] = "same_sound"
    spellings: tuple[str, ...] = ()
    """The spellings the answer (and, for `hear_word`, every tile) is drawn from; empty is all the group's."""
    sound: str = ""
    """One sound of the group, such as `/aʊ/`, for a group whose spellings stand for more than one."""

    @model_validator(mode="after")
    def _can_be_asked(self) -> SoundReadingParams:
        if self.group not in groups():
            raise ValueError(f"sound_reading: {self.group!r} is not a group; use one of {', '.join(groups())}")
        listed = [w for w in spelling_words() if w.skill == self.group]
        has = sorted({w.spelling for w in listed})
        if unknown := [s for s in self.spellings if s not in has]:
            raise ValueError(f"sound_reading: {self.group} has no spelling {unknown[0]!r}; it has {', '.join(has)}")
        sounds = sorted({w.sound for w in listed})
        if self.sound and self.sound not in sounds:
            raise ValueError(f"sound_reading: {self.group} has no sound {self.sound!r}; it has {', '.join(sounds)}")
        if self.variant == "same_sound" and _asked(self) and not any(_wrong_words(t) for t in _asked(self)):
            raise ValueError(
                f"sound_reading: every word in {self.group} has one sound, so same_sound has no wrong answer;"
                " use variant 'hear_word'"
            )
        if not _targets(self):
            raise ValueError("sound_reading: these spellings and this sound leave no word to ask")
        return self


def _asked(params: SoundReadingParams) -> list[SpellingWord]:
    return sorted(
        (
            w
            for w in spelling_words()
            if w.skill == params.group
            and w.word not in _HETERONYMS
            and (not params.spellings or w.spelling in params.spellings)
            and (not params.sound or w.sound == params.sound)
        ),
        key=lambda w: w.id,
    )


def _wrong_words(target: SpellingWord) -> list[SpellingWord]:
    """Words that certainly lack the target's sound. A vowel may be set against any vowel group; a consonant only
    against its own group, since any other word might hold it somewhere the list does not mark."""
    vowel = target.skill.startswith(_VOWEL_GROUPS)
    holds = _ALSO_HOLDS.get(target.sound, ())
    return sorted(
        (
            w
            for w in spelling_words()
            if (w.skill.startswith(_VOWEL_GROUPS) if vowel else w.skill == target.skill)
            and _sound(w.sound) != _sound(target.sound)
            and w.word not in _HETERONYMS
            and w.word not in holds
        ),
        key=lambda w: w.id,
    )


def _partners(target: SpellingWord, params: SoundReadingParams) -> list[SpellingWord]:
    """The right tiles for `target`: its sound, in the spellings asked for, another spelling than its own first."""
    same = [w for w in _asked(params) if w.sound == target.sound and w.id != target.id]
    other = [w for w in same if w.spelling != target.spelling]
    return other or same


def _near(target: SpellingWord, params: SoundReadingParams) -> list[SpellingWord]:
    """The words a heard `target` can be told apart from, the most alike in print first."""
    alike = next((pair for pair in _HOMOPHONES if target.word in pair), frozenset[str]())
    rest = [w for w in _asked(params) if w.id != target.id and w.word not in alike]
    return sorted(rest, key=lambda w: (-_likeness(w.word, target.word), w.id))


def _targets(params: SoundReadingParams, choices: int = 2) -> list[SpellingWord]:
    """The words that can be asked with `choices` tiles."""
    asked = _asked(params)
    if params.variant == "hear_word":
        return [w for w in asked if len(_near(w, params)) >= choices - 1]
    return [w for w in asked if _partners(w, params) and len(_wrong_words(w)) >= choices - 1]


def _marked(word: SpellingWord) -> str:
    """The word with the letters that make the sound in brackets: `sn[ow]`."""
    letters = "or" if word.spelling == "wor" else word.spelling
    at = word.word.lower().rfind(letters)
    return f"{word.word[:at]}[{word.word[at : at + len(letters)]}]{word.word[at + len(letters) :]}"


def _likeness(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()


class SoundReadingGenerator:
    ref = "flashtap.sound_reading"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return SoundReadingParams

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
        p = cast("SoundReadingParams", params)
        choices = step.choices or 2
        same = p.variant == "same_sound"
        targets = _targets(p, choices)
        if not targets:
            raise ValueError(f"sound_reading: not enough words for {choices} choices; use fewer or more spellings")
        target = rng.choice(targets)
        if same:
            answer = rng.choice(_partners(target, p))
            pool = _wrong_words(target)
            # Same letters, other sound, first: it is the tile that shows whether the word was read or only matched.
            lookalike = [w for w in pool if w.spelling == target.spelling]
            wrong = rng.sample(lookalike, 1) if lookalike else []
            rest = [w for w in pool if w.word not in {x.word for x in wrong}]
            wrong += rng.sample(rest, choices - 1 - len(wrong))
        else:
            answer = target
            # A few more than are needed, so the same word does not bring the same tiles every time.
            wrong = rng.sample(_near(target, p)[: choices + 1], choices - 1)
        shown = [answer, *wrong]
        rng.shuffle(shown)
        trap = OTHER_SOUND if same else OTHER_WORD
        right = f"Yes! {target.word} and {answer.word} share that sound." if same else f"Yes! {answer.word}."
        options = tuple(
            BuiltOption(
                id=f"w_{w.word}",
                label=w.word,
                word=w.word,
                correct=w.id == answer.id,
                feedback=right
                if w.id == answer.id
                else (f"No, {w.word} has another sound." if same else f"No, that says {w.word}."),
                distractor=None if w.id == answer.id else trap,
            )
            for w in shown
        )
        # A split spelling (a-e) is two letters apart, which one mark cannot show: it is asked by its vowel sound.
        split = "-" in target.spelling
        if not same:
            prompt = "Which word do you hear?"
        elif split:
            prompt = f"{target.word}: tap a word with the same vowel sound."
        else:
            # The word comes first, so the mark lands in it and not in a word of the instruction ("word", "sound").
            prompt = f"{target.word}: tap a word with the same sound as the marked letters."
        stimulus: dict[str, Any] = {"mechanic": Mechanic.SELECT_ONE.value}
        if same and not split:
            stimulus["mark"] = _marked(target)
        return BuiltRound(
            prompt=prompt,
            say=prompt if same else f"Tap the word {target.word}.",
            hear=target.word,
            options=options,
            answer=f"w_{answer.word}",
            key={"option": f"w_{answer.word}", "distractors": {o.id: o.distractor for o in options if o.distractor}},
            stimulus=stimulus,
            target_word=target.word,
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


GENERATORS: tuple[Generator, ...] = (SoundReadingGenerator(),)
