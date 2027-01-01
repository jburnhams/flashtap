"""Native template generators and builders for phonics, Phase 4 decoding, and two-sound digraphs.

Migrates 54 modes across seven parameterized generators:
- `flashtap.phonics_blend@1` (12 modes): oral blending, minimal pairs, sound positions, beats, phoneme manipulation,
  rhyme, sound counting, and their held-out picture-selection transfer forms.
- `flashtap.phonics_letters@1` (7 modes): capital sounds, double letters, double-letter sound counting, letter names,
  alphabet order, letters in a word, and two-sound letters (`x`, `qu`).
- `flashtap.phonics_words@1` (4 modes): decoding words, tricky words, and their held-out transfer forms.
- `flashtap.phonics_group@1` (10 modes): the five digraph/vowel groups (`consonant`, `long_vowel`, `r_vowel`,
  `diphthong`, `centring`) in both sound-pick and robot yes/no transfer forms, replacing the 10 `rounds.py` lambdas.
- `flashtap.phonics_robot@1` (11 modes): binary yes/no and same/different phonics verification transfer rounds.
- `flashtap.phase4@1` (6 modes): consonant clusters and polysyllabic words from `flashtap.kinds.phase4`.
- `flashtap.digraph_pair@1` (4 modes): two-sound digraph discrimination (`oo`, `th`) in both listen and match forms.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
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

from flashtap import lexicon, rounds
from flashtap.kinds import Body
from flashtap.mechanics import Mechanic, Mode
from flashtap.templates import helpers, own_words
from flashtap.templates.domains import phase4, phonics, start_sounds, th_sounds
from flashtap.templates.registry import normalize_show, picture_or_none
from flashtap.templates.worded import PHONICS_PLACEHOLDERS, worded

BlendVariant = Literal[
    "blend_continuous",
    "onset_rime",
    "sound_talk",
    "which_word",
    "sound_position",
    "beats",
    "change_sound",
    "rhyme",
    "count_sounds",
    "beats_picture",
    "odd_rhyme",
    "sounds_picture",
]
LettersVariant = Literal[
    "capital_sound",
    "double_letters",
    "double_count",
    "letter_name",
    "next_letter",
    "word_with_letters",
    "two_sounds_letters",
]
WordsVariant = Literal["read_word", "word_for_picture", "tricky_words", "missing_word"]
GraphemeGroup = Literal["consonant", "long_vowel", "r_vowel", "diphthong", "centring"]
RobotVariant = Literal[
    "robot_capital",
    "robot_letter_name",
    "robot_alphabet",
    "robot_word_with",
    "robot_two_sounds",
    "robot_talk",
    "robot_bits",
    "same_different",
    "robot_blend",
    "robot_end",
    "robot_change",
]
Phase4Variant = Literal[
    "read_cluster",
    "count_cluster_sounds",
    "read_long_word",
    "cluster_word_for_picture",
    "cluster_sounds_picture",
    "long_word_for_picture",
]
DigraphPair = Literal["oo", "th"]

_StepBuilder = Callable[[random.Random, int, int | None], Body]
_PlainBuilder = Callable[[random.Random, int], Body]

_BLEND_STEP_BUILDERS: Mapping[str, _StepBuilder] = {
    "blend_continuous": phonics.blend_continuous,
    "onset_rime": phonics.onset_rime,
    "sound_talk": phonics.sound_talk,
    "which_word": phonics.which_word,
    "sound_position": phonics.sound_position,
    "beats": phonics.beats,
    "change_sound": phonics.change_sound,
    "rhyme": phonics.rhyme,
    "count_sounds": phonics.count_sounds,
    "sounds_picture": phonics.sounds_picture,
}
_BLEND_PLAIN_BUILDERS: Mapping[str, _PlainBuilder] = {
    "beats_picture": phonics.beats_picture,
    "odd_rhyme": phonics.odd_rhyme,
}

_LETTERS_STEP_BUILDERS: Mapping[str, _StepBuilder] = {
    "capital_sound": phonics.capital_sound,
    "double_letters": phonics.double_letters,
    "letter_name": phonics.letter_name,
    "next_letter": phonics.next_letter,
    "word_with_letters": phonics.word_with_letters,
    "two_sounds_letters": phonics.two_sounds_letters,
}
_LETTERS_PLAIN_BUILDERS: Mapping[str, _PlainBuilder] = {
    "double_count": phonics.double_count,
}

_WORDS_STEP_BUILDERS: Mapping[str, _StepBuilder] = {
    "read_word": phonics.read_word,
    "tricky_words": phonics.tricky_words,
}
_WORDS_PLAIN_BUILDERS: Mapping[str, _PlainBuilder] = {
    "missing_word": phonics.missing_word,
}

_GROUP_MODES: Mapping[tuple[GraphemeGroup, bool], Mode] = {
    ("consonant", False): Mode.DIGRAPH_SOUNDS,
    ("long_vowel", False): Mode.LONG_VOWEL_SOUNDS,
    ("r_vowel", False): Mode.R_VOWEL_SOUNDS,
    ("diphthong", False): Mode.DIPHTHONG_SOUNDS,
    ("centring", False): Mode.CENTRING_SOUNDS,
    ("consonant", True): Mode.ROBOT_DIGRAPH,
    ("long_vowel", True): Mode.ROBOT_VOWEL_LETTERS,
    ("r_vowel", True): Mode.ROBOT_R_LETTERS,
    ("diphthong", True): Mode.ROBOT_DIPHTHONG,
    ("centring", True): Mode.ROBOT_CENTRING,
}

_ROBOT_BUILDERS: Mapping[RobotVariant, _PlainBuilder] = {
    "robot_capital": phonics.robot_capital,
    "robot_letter_name": phonics.robot_letter_name,
    "robot_alphabet": phonics.robot_alphabet,
    "robot_word_with": phonics.robot_word_with,
    "robot_two_sounds": phonics.robot_two_sounds,
    "robot_talk": phonics.robot_talk,
    "robot_bits": phonics.robot_bits,
    "same_different": phonics.same_different,
    "robot_blend": phonics.robot_blend,
    "robot_end": phonics.robot_end,
    "robot_change": phonics.robot_change,
}

_PHASE4_STEP_BUILDERS: Mapping[str, _StepBuilder] = {
    "read_cluster": phase4.read_cluster,
    "cluster_word_for_picture": phase4.cluster_word_for_picture,
    "count_cluster_sounds": phase4.count_cluster_sounds,
    "read_long_word": phase4.read_long_word,
    "long_word_for_picture": phase4.long_word_for_picture,
}
_PHASE4_PLAIN_BUILDERS: Mapping[str, _PlainBuilder] = {
    "cluster_sounds_picture": phase4.cluster_sounds_picture,
}

_DIGRAPH_PAIR_MODES: Mapping[tuple[DigraphPair, bool], Mode] = {
    ("oo", False): Mode.OO_SOUND,
    ("oo", True): Mode.SAME_OO,
    ("th", False): Mode.TH_SOUND,
    ("th", True): Mode.SAME_TH,
}
_DIGRAPH_STEP_BUILDERS: Mapping[DigraphPair, _StepBuilder] = {
    "oo": start_sounds.oo_sound,
    "th": th_sounds.th_sound,
}
_DIGRAPH_PLAIN_BUILDERS: Mapping[DigraphPair, _PlainBuilder] = {
    "oo": start_sounds.same_oo,
    "th": th_sounds.same_th,
}

# Modes whose `kinds.*` `Body` sets `read_aloud=True, say_on_hover=True` directly while `rounds.TEMPLATES[mode]` leaves
# both flags False; `StepAids` mirrors the effective runtime flags from `rounds.generate`.
_BODY_READ_ALOUD_MODES = frozenset(
    {"rhyme", "odd_rhyme", "sounds_picture", "beats_picture", "cluster_sounds_picture", "same_oo", "same_th"}
)

_PICTURE_TILE_MODES = frozenset(
    {
        "blend_continuous",
        "onset_rime",
        "sound_talk",
        "which_word",
        "sound_position",
        "change_sound",
        "word_with_letters",
        "rhyme",
        "read_word",
        "beats_picture",
        "odd_rhyme",
        "sounds_picture",
        "read_cluster",
        "read_long_word",
        "cluster_sounds_picture",
        "oo_sound",
        "same_oo",
        "th_sound",
        "same_th",
    }
)
_NUMERAL_TILE_MODES = frozenset({"beats", "count_sounds", "double_count", "count_cluster_sounds"})

_ETCH_INPUT_MODES = _PICTURE_TILE_MODES | frozenset(
    {
        "beats",
        "count_sounds",
        "robot_word_with",
        "robot_talk",
        "robot_bits",
        "robot_blend",
        "robot_end",
        "robot_change",
        "word_for_picture",
        "count_cluster_sounds",
        "cluster_word_for_picture",
        "long_word_for_picture",
    }
)


def _response_option(response: Mapping[str, Any]) -> str | None:
    """Accept both `strata_python.templates.verify` (`option_id`) and Flashtap attempt (`option`) payloads."""
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


def _option_verdict(key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
    chosen = _response_option(response)
    if chosen is not None and chosen == key.get("option"):
        return Verdict(True, 1.0)
    distractors = cast("Mapping[str, str]", key.get("distractors", {}))
    return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


def _option_samples(built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
    del built
    answer = str(key.get("option", ""))
    distractors = cast("Mapping[str, str]", key.get("distractors", {}))
    traps = tuple(
        TrapResponse(response={"option_id": opt_id}, misconception=reason)
        for opt_id, reason in sorted(distractors.items())
        if reason
    )
    return SampleResponses(
        valid=({"option_id": answer}, {"option": answer}),
        invalid=({"option_id": "__invalid__"}, {}),
        traps=traps,
    )


def _build_option_round(mode: Mode, body: Body) -> BuiltRound:
    """Convert a `kinds.Body` with `options` into a `BuiltRound` matching `legacy_stimulus`."""
    mechanic = rounds.TEMPLATES[mode].mechanic.value
    show_pic = picture_or_none(body.show)
    stimulus: dict[str, Any] = {"mode": mode.value, "mechanic": mechanic}
    if body.show:
        stimulus["show"] = normalize_show(body.show)
    if body.display is not None:
        stimulus["display"] = helpers.strip_display_prefixes(body.display.model_dump(mode="json"))
    option_groups = {o.id: o.group.model_dump(mode="json") for o in body.options if o.group is not None}
    if option_groups:
        stimulus["option_groups"] = option_groups
    non_asset_pics = {
        o.id: o.picture
        for o in body.options
        if picture_or_none(o.picture) is None and o.picture != o.word and o.picture != o.id
    }
    if non_asset_pics:
        stimulus["option_pictures"] = non_asset_pics
    options = tuple(
        BuiltOption(
            id=o.id,
            label=o.word or picture_or_none(o.picture) or "",
            word=o.word,
            picture=picture_or_none(o.picture),
            correct=o.correct,
            feedback=o.feedback,
            distractor=o.distractor or None,
            reveal=o.reveal or None,
        )
        for o in body.options
    )
    return BuiltRound(
        prompt=body.prompt,
        say=body.say or body.prompt,
        lead=tuple(body.lead),
        hear=body.hear,
        pictures=(show_pic,) if show_pic is not None else (),
        options=options,
        answer=body.answer,
        key={
            "kind": "option",
            "option": body.answer,
            "distractors": {o.id: o.distractor for o in body.options if o.distractor},
        },
        stimulus=stimulus,
    )


def _dispatch_step_or_plain(
    variant: str,
    step_builders: Mapping[str, _StepBuilder],
    plain_builders: Mapping[str, _PlainBuilder],
    rng: random.Random,
    choices: int,
    top: int | None,
) -> Body:
    step_fn = step_builders.get(variant)
    if step_fn is not None:
        return step_fn(rng, choices, top)
    return plain_builders[variant](rng, choices)


class _OptionMatchGeneratorBase:
    """Shared `Generator` boilerplate for `option_match` phonics families."""

    version = 1

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return PHONICS_PLACEHOLDERS

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _option_verdict(key, response)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        return _option_samples(built, key)


class PhonicsBlendParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: BlendVariant
    top: int | None = None


class PhonicsBlendGenerator(_OptionMatchGeneratorBase):
    """Native generator for oral blending, minimal pairs, sound positions, beats, manipulation, rhyme, and counting."""

    words_itself = True  # `generate` applies the template's wording; `OwnWording` must not again

    ref = "flashtap.phonics_blend"

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return PhonicsBlendParams

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.AUDIO_RESPOND.value, Mechanic.SELECT_ONE.value})

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data
        p = cast("PhonicsBlendParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        body = _dispatch_step_or_plain(p.variant, _BLEND_STEP_BUILDERS, _BLEND_PLAIN_BUILDERS, rng, choices, p.top)
        return worded(_build_option_round(Mode(p.variant), body), wording, body.names)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("PhonicsBlendParams", params)
        if p.variant == "beats":
            return phonics.UP_TO_FOUR if p.top is None else p.top
        if p.variant == "count_sounds":
            top = phonics.LONGER if p.top is None else p.top
            return 2 if top in (phonics.ONE_LETTER_EACH, phonics.TWO_LETTER_SOUNDS) else 4
        return None


class PhonicsLettersParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: LettersVariant
    top: int | None = None


class PhonicsLettersGenerator(_OptionMatchGeneratorBase):
    """Native generator for capital sounds, double letters, letter names, alphabet order, and `x`/`qu` two sounds."""

    words_itself = True  # `generate` applies the template's wording; `OwnWording` must not again

    ref = "flashtap.phonics_letters"

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return PhonicsLettersParams

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.AUDIO_RESPOND.value, Mechanic.SELECT_ONE.value})

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data
        p = cast("PhonicsLettersParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        body = _dispatch_step_or_plain(p.variant, _LETTERS_STEP_BUILDERS, _LETTERS_PLAIN_BUILDERS, rng, choices, p.top)
        return worded(_build_option_round(Mode(p.variant), body), wording, body.names)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("PhonicsLettersParams", params)
        if p.variant == "double_count":
            return 2
        if p.variant == "two_sounds_letters":
            return len(phonics.TWO_SOUNDS)
        if p.variant == "double_letters":
            return len(phonics.DOUBLES)
        return None


class PhonicsWordsParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: WordsVariant
    top: int | None = None
    words: tuple[own_words.OwnWord, ...] = ()
    """The words asked about and laid beside them, in place of the built-in ones; `top` then picks no words."""

    @model_validator(mode="after")
    def _words_fit(self) -> PhonicsWordsParams:
        if not self.words:
            return self
        if self.variant == "missing_word":
            raise ValueError("words: missing_word asks its own sentences; write them with flashtap.authored_choice.")
        own_words.check_words(self.words)
        own_words.enough(len(self.words), rounds.MIN_CHOICES)
        for word in self.words:
            if word.picture:  # even where none is drawn (tricky words): a misspelt id is said, not kept
                own_words.check_picture(word.picture)
        if self.variant != "tricky_words":  # a tricky word needs no picture
            own_words.things(self.words)
        return self


class PhonicsWordsGenerator(_OptionMatchGeneratorBase):
    """Native generator for reading words, tricky words, and their held-out transfer forms."""

    words_itself = True  # `generate` applies the template's wording; `OwnWording` must not again

    ref = "flashtap.phonics_words"

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return PhonicsWordsParams

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.AUDIO_RESPOND.value, Mechanic.SELECT_ONE.value})

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data
        p = cast("PhonicsWordsParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        if p.variant == "word_for_picture":
            body = phonics.word_for_picture(rng, choices, own_words.things(p.words) if p.words else (), p.top)
        elif not p.words:
            body = _dispatch_step_or_plain(p.variant, _WORDS_STEP_BUILDERS, _WORDS_PLAIN_BUILDERS, rng, choices, p.top)
        elif p.variant == "tricky_words":
            body = phonics.tricky_words(rng, choices, p.top, tuple(w.word for w in p.words))
        else:  # missing_word takes no words (`_words_fit`)
            body = phonics.read_word(rng, choices, p.top, own_words.things(p.words))
        return worded(_build_option_round(Mode(p.variant), body), wording, body.names)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        return len(cast("PhonicsWordsParams", params).words) or None


class PhonicsGroupParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    group: GraphemeGroup
    robot: bool = False
    top: int | None = None
    graphemes: tuple[str, ...] = ()
    """The letters of the group a sound-pick round asks for; empty is all of them."""

    wrong_graphemes: tuple[str, ...] = ()
    """The letters a sound-pick round's wrong tiles come from, any the phonics packs teach (j, v, qu too); empty is the
    Phase 3 letters. `graphemes` limits only what is asked for."""

    @model_validator(mode="after")
    def _graphemes_fit(self) -> PhonicsGroupParams:
        if self.wrong_graphemes:
            if self.robot:
                raise ValueError("wrong_graphemes is for sound-pick rounds, not robot ones")
            taught = {g.grapheme for g in lexicon.words().gpcs}
            if unknown := [g for g in self.wrong_graphemes if g not in taught]:
                raise ValueError(f"phonics_group: the phonics packs teach no {unknown[0]!r}")
        if not self.graphemes:
            return self
        if self.robot:
            raise ValueError("graphemes is for sound-pick rounds, not robot ones")
        has = sorted({g.grapheme for g in phonics.askable(self.group)})
        if unknown := [g for g in self.graphemes if g not in has]:
            raise ValueError(f"phonics_group: {self.group} asks no {unknown[0]!r}; it asks {', '.join(has)}")
        return self


class PhonicsGroupGenerator(_OptionMatchGeneratorBase):
    """Parameterized generator for the five digraph/vowel groups in sound-pick and robot transfer forms."""

    words_itself = True  # `generate` applies the template's wording; `OwnWording` must not again

    ref = "flashtap.phonics_group"

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return PhonicsGroupParams

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.AUDIO_RESPOND.value})

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data
        p = cast("PhonicsGroupParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        mode = _GROUP_MODES[(p.group, p.robot)]
        body = (
            phonics.robot_group((p.group,), rng, choices)
            if p.robot
            else phonics.group_sound(p.group, rng, choices, p.top, p.graphemes, p.wrong_graphemes)
        )
        return worded(_build_option_round(mode, body), wording)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("PhonicsGroupParams", params)
        return 2 if p.robot else len(phonics.GROUPS[p.group])


class PhonicsRobotParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: RobotVariant
    position: Literal["last", "middle", "both"] = "last"  # robot_end: which sound of the word the robot claims
    unseen: bool = False  # robot_talk: the word is said but neither printed nor pictured

    @model_validator(mode="after")
    def _position_fits(self) -> PhonicsRobotParams:
        if self.position != "last" and self.variant != "robot_end":
            raise ValueError("position needs variant 'robot_end'")
        if self.unseen and self.variant != "robot_talk":
            raise ValueError("unseen needs variant 'robot_talk'")
        return self


class PhonicsRobotGenerator(_OptionMatchGeneratorBase):
    """Native generator for binary yes/no and same/different phonics verification transfer rounds."""

    words_itself = True  # `generate` applies the template's wording; `OwnWording` must not again

    ref = "flashtap.phonics_robot"

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return PhonicsRobotParams

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.AUDIO_RESPOND.value, Mechanic.SELECT_ONE.value})

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data
        p = cast("PhonicsRobotParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        if p.variant == "robot_end":
            body = phonics.robot_end(rng, choices, p.position)
        elif p.variant == "robot_talk":
            body = phonics.robot_talk(rng, choices, p.unseen)
        else:
            body = _ROBOT_BUILDERS[p.variant](rng, choices)
        return worded(_build_option_round(Mode(p.variant), body), wording, body.names)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data, step
        return 2


class Phase4Params(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: Phase4Variant
    top: int | None = None


class Phase4Generator(_OptionMatchGeneratorBase):
    """Native generator for consonant-cluster and polysyllabic rounds in `flashtap.kinds.phase4`."""

    words_itself = True  # `generate` applies the template's wording; `OwnWording` must not again

    ref = "flashtap.phase4"

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return Phase4Params

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SELECT_ONE.value})

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data
        p = cast("Phase4Params", params)
        choices = step.choices or rounds.MIN_CHOICES
        body = _dispatch_step_or_plain(p.variant, _PHASE4_STEP_BUILDERS, _PHASE4_PLAIN_BUILDERS, rng, choices, p.top)
        return worded(_build_option_round(Mode(p.variant), body), wording, body.names)

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("Phase4Params", params)
        if p.variant == "count_cluster_sounds":
            top = phase4.AT_START_OR_END if p.top is None else p.top
            return 2 if top == phase4.AT_START else 3
        return None


class DigraphPairParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    digraph: DigraphPair
    same: bool = False
    top: int | None = None


class DigraphPairGenerator(_OptionMatchGeneratorBase):
    """Parameterized generator for two-sound digraph discrimination (`oo` and `th`) and same-sound transfers."""

    words_itself = True  # `generate` applies the template's wording; `OwnWording` must not again

    ref = "flashtap.digraph_pair"

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return DigraphPairParams

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.AUDIO_RESPOND.value, Mechanic.SELECT_ONE.value})

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data
        p = cast("DigraphPairParams", params)
        choices = step.choices or rounds.MIN_CHOICES
        mode = _DIGRAPH_PAIR_MODES[(p.digraph, p.same)]
        body = (
            _DIGRAPH_PLAIN_BUILDERS[p.digraph](rng, choices)
            if p.same
            else _DIGRAPH_STEP_BUILDERS[p.digraph](rng, choices, p.top)
        )
        return worded(_build_option_round(mode, body), wording)


GENERATORS: tuple[Generator, ...] = (
    PhonicsBlendGenerator(),
    PhonicsLettersGenerator(),
    PhonicsWordsGenerator(),
    PhonicsGroupGenerator(),
    PhonicsRobotGenerator(),
    Phase4Generator(),
    DigraphPairGenerator(),
)
