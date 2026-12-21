"""Track B native literacy generators and templates for unserved and diagnostic curriculum skills.

Covers:
- `initial_cluster_read` -> `english.word_reading.gpc_initial_clusters`
- `final_cluster_read` -> `english.word_reading.gpc_final_clusters`
- `read_sentence_match` -> `english.word_reading.read_sentences_fluently`
- `mirror_letters_b_d_p_q` -> `english.word_reading.letters_identify` (`misc.english.mirror_letters`)
- `grapheme_sound_probe` -> `english.word_reading.sound_from_grapheme` (`misc.english.letter_name_for_sound`, `misc.english.added_schwa`)

Comprehension/story overlays and `english.transcription.letter_formation` stay deferred per the learning-ecosystem
architecture doc until core templates and story overlays land.
"""

from __future__ import annotations

import random
import tomllib
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltOption,
    BuiltRound,
    CurriculumSpec,
    EmptyModel,
    GeneratorSpec,
    IconRef,
    InputBinding,
    ManualChoices,
    MechanicsSpec,
    RoundTemplate,
    SchedulingSpec,
    SkillLink,
    Step,
    StepAids,
    StimulusSpec,
    VerificationContext,
    Wording,
)

from flashtap import lexicon
from flashtap.content.model import GPC
from flashtap.templates.domains.phonics import VOWEL_LETTERS
from flashtap.templates.registry import strip_icon_prefix

_PACKS_DIR = Path(__file__).resolve().parents[2] / "packs"


def _pick_option_verdict(key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    chosen = None if raw is None else str(raw)
    if chosen is not None and chosen == key.get("option"):
        return Verdict(True, 1.0)
    distractors = cast("Mapping[str, str]", key.get("distractors", {}))
    return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


# --- Consonant clusters (initial and final) ---


class _ClusterItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    word: str
    picture: str
    cluster: str
    drop_word: str


_EXTRA_FINAL_CLUSTERS: tuple[_ClusterItem, ...] = (
    _ClusterItem(word="ant", picture="ant", cluster="nt", drop_word="an"),
    _ClusterItem(word="bank", picture="bank", cluster="nk", drop_word="bak"),
    _ClusterItem(word="gift", picture="wrapped-gift", cluster="ft", drop_word="git"),
    _ClusterItem(word="wolf", picture="wolf", cluster="lf", drop_word="wof"),
    _ClusterItem(word="wind", picture="wind-face", cluster="nd", drop_word="win"),
    _ClusterItem(word="vest", picture="safety-vest", cluster="st", drop_word="ves"),
    _ClusterItem(word="salt", picture="salt", cluster="lt", drop_word="sat"),
)


def _is_consonant(g: GPC) -> bool:
    return g.grapheme[0] not in VOWEL_LETTERS


def _is_cluster_pair(sounds: tuple[GPC, ...], *, end: bool) -> bool:
    pair = sounds[-2:] if end else sounds[:2]
    # A final single 's' is usually a plural ending rather than a consonant cluster (e.g. chips).
    return (
        len(pair) == 2
        and all(len(g.grapheme) == 1 and _is_consonant(g) for g in pair)
        and not (end and pair[1].grapheme == "s")
    )


@cache
def _cluster_items(position: Literal["initial", "final"]) -> tuple[_ClusterItem, ...]:
    items: list[_ClusterItem] = []
    seen: set[str] = set()
    for t in lexicon.words().segmented:
        if sum(1 for g in t.sounds if not _is_consonant(g)) != 1:
            continue
        if position == "initial" and _is_cluster_pair(t.sounds, end=False):
            cl = t.sounds[0].grapheme + t.sounds[1].grapheme
            drop = t.word[1:] if len(t.word) > 2 else t.word
        elif position == "final" and _is_cluster_pair(t.sounds, end=True):
            cl = t.sounds[-2].grapheme + t.sounds[-1].grapheme
            drop = t.word[:-1] if len(t.word) > 2 else t.word
        else:
            continue
        items.append(
            _ClusterItem(
                word=t.word,
                picture=strip_icon_prefix(t.picture),
                cluster=cl,
                drop_word=drop,
            )
        )
        seen.add(t.word)
    if position == "final":
        for extra in _EXTRA_FINAL_CLUSTERS:
            if extra.word not in seen:
                items.append(extra)
    return tuple(items)


class ClusterDecodeParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    position: Literal["initial", "final"]
    highlight_cluster: bool = False


class ClusterDecodeGenerator:
    """Native generator for initial/final consonant cluster reading (`flashtap.cluster_decode@1`)."""

    ref = "flashtap.cluster_decode"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ClusterDecodeParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset({"word", "cluster"})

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
        p = cast("ClusterDecodeParams", params)
        pool = list(_cluster_items(p.position))
        n = step.choices or 3
        answer = rng.choice(pool)
        others = [it for it in pool if it.word != answer.word]
        # Prefer distractors sharing the first letter of the cluster to force decoding both consonants.
        same_lead = [it for it in others if it.cluster[0] == answer.cluster[0]]
        rest = [it for it in others if it.cluster[0] != answer.cluster[0]]
        rng.shuffle(same_lead)
        rng.shuffle(rest)
        wrongs = (same_lead + rest)[: n - 1]
        opts: list[BuiltOption] = [
            BuiltOption(
                id=answer.word,
                label=answer.word,
                word=answer.word,
                picture=answer.picture,
                correct=True,
                feedback=f"Yes! Every sound in {answer.word} ({answer.cluster}) matches.",
            )
        ]
        distractors: dict[str, str] = {}
        for w in wrongs:
            reason = "dropped_cluster_letter" if w.cluster[0] == answer.cluster[0] else "wrong_cluster"
            distractors[w.word] = reason
            opts.append(
                BuiltOption(
                    id=w.word,
                    label=w.word,
                    word=w.word,
                    picture=w.picture,
                    correct=False,
                    feedback=f"That is {w.word}. Blend both consonants in {answer.cluster}.",
                    distractor=reason,
                )
            )
        rng.shuffle(opts)
        pos_label = "starting" if p.position == "initial" else "ending"
        prompt = f"Read the word and tap its picture: {answer.word}"
        return BuiltRound(
            prompt=prompt,
            say=f"Read the word with the {pos_label} cluster and tap the picture.",
            pictures=(),
            options=tuple(opts),
            answer=answer.word,
            stimulus={
                "kind": "cluster_word",
                "word": answer.word,
                "cluster": answer.cluster,
                "position": p.position,
                "highlight_cluster": p.highlight_cluster,
            },
            key={"option": answer.word, "distractors": distractors},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _pick_option_verdict(key, response)


# --- Short sentences reading fluency ---


@cache
def _sentence_entries() -> tuple[tuple[str, str, str, str], ...]:
    """Return `(id, word, picture, sentence)` tuples from `packs/sentences.toml` verified against the lexicon."""
    raw = tomllib.loads((_PACKS_DIR / "sentences.toml").read_text(encoding="utf-8"))
    by_word = {t.word: (strip_icon_prefix(t.picture), t.category) for t in lexicon.words().everything}
    out: list[tuple[str, str, str, str]] = []
    for idx, row in enumerate(cast("list[dict[str, Any]]", raw["sentences"])):
        word = str(row["word"])
        text = str(row["text"])
        if word in by_word and len(text.split()) <= 8:
            pic, _cat = by_word[word]
            out.append((f"s{idx}_{word}", word, pic, text))
    return tuple(out)


class SentenceReadParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    max_words: int = Field(default=6, ge=4, le=8)


class SentenceReadGenerator:
    """Native generator for reading short sentences to match a picture (`flashtap.sentence_read@1`)."""

    ref = "flashtap.sentence_read"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return SentenceReadParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset({"sentence"})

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
        p = cast("SentenceReadParams", params)
        pool = [row for row in _sentence_entries() if len(row[3].split()) <= p.max_words]
        n = step.choices or 3
        _sid, target_word, target_pic, sentence = rng.choice(pool)
        all_pics = {w: pic for _i, w, pic, _s in _sentence_entries() if w != target_word}
        wrong_words = rng.sample(sorted(all_pics), n - 1)
        opts: list[BuiltOption] = [
            BuiltOption(
                id=target_word,
                label=target_word,
                word=target_word,
                picture=target_pic,
                correct=True,
                feedback=f"Yes! That sentence is about the {target_word}.",
            )
        ]
        distractors: dict[str, str] = {}
        for ww in wrong_words:
            distractors[ww] = "wrong_sentence_match"
            opts.append(
                BuiltOption(
                    id=ww,
                    label=ww,
                    word=ww,
                    picture=all_pics[ww],
                    correct=False,
                    feedback=f"No, that is the {ww}. Read the whole sentence again.",
                    distractor="wrong_sentence_match",
                )
            )
        rng.shuffle(opts)
        return BuiltRound(
            prompt=f"Read the sentence and tap the matching picture: {sentence}",
            say="Read the sentence yourself, then tap the picture it matches.",
            options=tuple(opts),
            answer=target_word,
            stimulus={"kind": "sentence_card", "sentence": sentence},
            key={"option": target_word, "distractors": distractors},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _pick_option_verdict(key, response)


# --- Mirror letters diagnostic (b/d/p/q, n/u, m/w) ---

_MIRROR_GROUPS: dict[str, tuple[str, ...]] = {
    "bdpq": ("b", "d", "p", "q"),
    "extended": ("b", "d", "p", "q", "n", "u", "m", "w"),
}
_MIRROR_PARTNERS: dict[str, tuple[str, ...]] = {
    "b": ("d", "p", "q"),
    "d": ("b", "q", "p"),
    "p": ("q", "b", "d"),
    "q": ("p", "d", "b"),
    "n": ("u", "m", "h"),
    "u": ("n", "v", "w"),
    "m": ("w", "n", "r"),
    "w": ("m", "v", "u"),
}


class MirrorLettersParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    letter_set: Literal["bdpq", "extended"] = "bdpq"


class MirrorLettersGenerator:
    """Dedicated mirror-letter diagnostic (`flashtap.mirror_letters@1`, `misc.english.mirror_letters`)."""

    ref = "flashtap.mirror_letters"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return MirrorLettersParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset({"letter"})

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del data, step
        p = cast("MirrorLettersParams", params)
        return len(_MIRROR_GROUPS[p.letter_set])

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
        p = cast("MirrorLettersParams", params)
        letters = _MIRROR_GROUPS[p.letter_set]
        n = min(step.choices or 4, 4)
        target = rng.choice(letters)
        partners = list(_MIRROR_PARTNERS[target])
        wrongs = partners[: n - 1]
        opts: list[BuiltOption] = [
            BuiltOption(
                id=target,
                label=target,
                word=target,
                correct=True,
                feedback=f"Yes! That is the letter {target}.",
            )
        ]
        distractors: dict[str, str] = {}
        for w in wrongs:
            distractors[w] = "misc.english.mirror_letters"
            opts.append(
                BuiltOption(
                    id=w,
                    label=w,
                    word=w,
                    correct=False,
                    feedback=f"That is {w}, a mirror of {target}. Look at which way it faces.",
                    distractor="misc.english.mirror_letters",
                )
            )
        rng.shuffle(opts)
        return BuiltRound(
            prompt="Listen and tap the matching letter.",
            say=f"Find the letter {target}.",
            options=tuple(opts),
            answer=target,
            stimulus={"kind": "letter_tiles", "hide_cue": True},
            key={"option": target, "distractors": distractors},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _pick_option_verdict(key, response)


# --- Grapheme-to-sound diagnostic (pure phoneme vs letter name vs added schwa) ---


class _SoundProbe(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    grapheme: str
    pure_sound: str
    letter_name: str
    schwa: str


_SOUND_PROBES: tuple[_SoundProbe, ...] = (
    _SoundProbe(grapheme="s", pure_sound="ssss", letter_name="ess", schwa="suh"),
    _SoundProbe(grapheme="m", pure_sound="mmmm", letter_name="em", schwa="muh"),
    _SoundProbe(grapheme="f", pure_sound="ffff", letter_name="eff", schwa="fuh"),
    _SoundProbe(grapheme="n", pure_sound="nnnn", letter_name="en", schwa="nuh"),
    _SoundProbe(grapheme="l", pure_sound="llll", letter_name="el", schwa="luh"),
    _SoundProbe(grapheme="r", pure_sound="rrrr", letter_name="ar", schwa="ruh"),
    _SoundProbe(grapheme="v", pure_sound="vvvv", letter_name="vee", schwa="vuh"),
    _SoundProbe(grapheme="z", pure_sound="zzzz", letter_name="zed", schwa="zuh"),
)


class GraphemeSoundParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    include_schwa_trap: bool = True


class GraphemeSoundGenerator:
    """Diagnostic for pure grapheme sound vs letter name and added schwa (`flashtap.grapheme_sound@1`)."""

    ref = "flashtap.grapheme_sound"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return GraphemeSoundParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"audio_respond", "select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset({"grapheme"})

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data, step
        return len(_SOUND_PROBES)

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
        p = cast("GraphemeSoundParams", params)
        probe = rng.choice(_SOUND_PROBES)
        n = step.choices or 3
        opts: list[BuiltOption] = [
            BuiltOption(
                id="pure",
                label=probe.pure_sound,
                word=probe.pure_sound,
                correct=True,
                feedback=f"Yes! Keep the sound pure: {probe.pure_sound}.",
            ),
            BuiltOption(
                id="name",
                label=probe.letter_name,
                word=probe.letter_name,
                correct=False,
                feedback=f"That is the letter name ({probe.letter_name}), not its pure sound.",
                distractor="misc.english.letter_name_for_sound",
            ),
        ]
        distractors: dict[str, str] = {"name": "misc.english.letter_name_for_sound"}
        if p.include_schwa_trap and n >= 3:
            distractors["schwa"] = "misc.english.added_schwa"
            opts.append(
                BuiltOption(
                    id="schwa",
                    label=probe.schwa,
                    word=probe.schwa,
                    correct=False,
                    feedback=f"No extra 'uh' at the end — say {probe.pure_sound}, not {probe.schwa}.",
                    distractor="misc.english.added_schwa",
                )
            )
        max_options = len(_SOUND_PROBES) + 1 + (1 if p.include_schwa_trap else 0)
        if n > max_options:
            raise ValueError(f"choices ({n}) exceeds available grapheme sound options ({max_options}).")
        while len(opts) < n:
            other = rng.choice([x for x in _SOUND_PROBES if x.grapheme != probe.grapheme])
            oid = f"other_{other.grapheme}"
            if oid not in {o.id for o in opts}:
                distractors[oid] = "wrong_grapheme"
                opts.append(
                    BuiltOption(
                        id=oid,
                        label=other.pure_sound,
                        word=other.pure_sound,
                        correct=False,
                        feedback=f"That sound belongs to the letter {other.grapheme}.",
                        distractor="wrong_grapheme",
                    )
                )
        rng.shuffle(opts)
        return BuiltRound(
            prompt=f"Which sound does the letter '{probe.grapheme}' make?",
            say=f"Which pure sound does the letter {probe.grapheme} make?",
            options=tuple(opts),
            answer="pure",
            stimulus={"kind": "grapheme_card", "grapheme": probe.grapheme},
            key={"option": "pure", "distractors": distractors},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _pick_option_verdict(key, response)


def build_literacy_templates() -> tuple[RoundTemplate, ...]:
    """Return all five Track B native literacy templates (canonical skill IDs, verified Etch picture names)."""
    initial_clusters = RoundTemplate(
        schema_version=1,
        id="initial_cluster_read",
        role="practice",
        title="Read initial cluster words",
        description="Read a word beginning with two consonants blended together and match its picture.",
        icon=IconRef(picture="frog", look="early"),
        area="phonics",
        curriculum=CurriculumSpec(
            skills=(
                SkillLink(skill="english.word_reading.gpc_initial_clusters", role="primary"),
                SkillLink(skill="english.word_reading.decode_clusters", role="secondary"),
            ),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="cluster_word", prompt_modality="text"),
            interaction="select_one",
            scoring="option_match",
            option_renderer="picture_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref="flashtap.cluster_decode", version=1, params={"position": "initial"}),
        wording=Wording(prompt="Read the word and tap its picture: {word}"),
        steps=(
            Step(
                label="2 choices, cluster highlighted",
                scaffolding="supported",
                choices=2,
                params={"highlight_cluster": True},
            ),
            Step(
                label="3 choices, plain word",
                scaffolding="independent",
                choices=3,
                params={"highlight_cluster": False},
            ),
            Step(
                label="4 choices, plain word",
                scaffolding="stretch",
                choices=4,
                params={"highlight_cluster": False},
            ),
        ),
        scheduling=SchedulingSpec(manual_choices=ManualChoices(min=2, max=4)),
    )

    final_clusters = RoundTemplate(
        schema_version=1,
        id="final_cluster_read",
        role="practice",
        title="Read final cluster words",
        description="Read a word ending with two consonants blended together and match its picture.",
        icon=IconRef(picture="tent", look="early"),
        area="phonics",
        curriculum=CurriculumSpec(
            skills=(
                SkillLink(skill="english.word_reading.gpc_final_clusters", role="primary"),
                SkillLink(skill="english.word_reading.decode_clusters", role="secondary"),
            ),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="cluster_word", prompt_modality="text"),
            interaction="select_one",
            scoring="option_match",
            option_renderer="picture_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref="flashtap.cluster_decode", version=1, params={"position": "final"}),
        wording=Wording(prompt="Read the word and tap its picture: {word}"),
        steps=(
            Step(
                label="2 choices, cluster highlighted",
                scaffolding="supported",
                choices=2,
                params={"highlight_cluster": True},
            ),
            Step(
                label="3 choices, plain word",
                scaffolding="independent",
                choices=3,
                params={"highlight_cluster": False},
            ),
            Step(
                label="4 choices, plain word",
                scaffolding="stretch",
                choices=4,
                params={"highlight_cluster": False},
            ),
        ),
        scheduling=SchedulingSpec(manual_choices=ManualChoices(min=2, max=4)),
    )

    sentence_read = RoundTemplate(
        schema_version=1,
        id="read_sentence_match",
        role="practice",
        title="Read a short sentence",
        description="Read a complete short sentence independently and choose the picture it matches.",
        icon=IconRef(picture="open-book", look="early"),
        area="reading",
        curriculum=CurriculumSpec(
            skills=(SkillLink(skill="english.word_reading.read_sentences_fluently", role="primary"),),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="sentence_card", prompt_modality="text"),
            interaction="select_one",
            scoring="option_match",
            option_renderer="picture_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref="flashtap.sentence_read", version=1, params={"max_words": 6}),
        wording=Wording(prompt="Read the sentence and tap the matching picture: {sentence}"),
        steps=(
            Step(label="2 pictures, up to 6 words", scaffolding="supported", choices=2, params={"max_words": 6}),
            Step(label="3 pictures, up to 7 words", scaffolding="independent", choices=3, params={"max_words": 7}),
            Step(label="4 pictures, up to 8 words", scaffolding="stretch", choices=4, params={"max_words": 8}),
        ),
        scheduling=SchedulingSpec(manual_choices=ManualChoices(min=2, max=4)),
    )

    mirror_letters = RoundTemplate(
        schema_version=1,
        id="mirror_letters_b_d_p_q",
        role="diagnostic",
        title="Mirror letters: b, d, p and q",
        description="Distinguish confusable mirror-image letters when listening for the target letter.",
        icon=IconRef(picture="pencil", look="early"),
        area="letters",
        curriculum=CurriculumSpec(
            skills=(SkillLink(skill="english.word_reading.letters_identify", role="primary"),),
            misconceptions=("misc.english.mirror_letters",),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="letter_tiles", prompt_modality="spoken"),
            interaction="select_one",
            scoring="option_match",
            option_renderer="word_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref="flashtap.mirror_letters", version=1, params={"letter_set": "bdpq"}),
        wording=Wording(prompt="Listen and tap the matching letter."),
        steps=(
            Step(
                label="b/d/p/q, 2 choices",
                scaffolding="supported",
                choices=2,
                aids=StepAids(hide_cue=True),
                params={"letter_set": "bdpq"},
                traps=("misc.english.mirror_letters",),
            ),
            Step(
                label="b/d/p/q, 4 choices",
                scaffolding="independent",
                choices=4,
                aids=StepAids(hide_cue=True),
                params={"letter_set": "bdpq"},
                traps=("misc.english.mirror_letters",),
            ),
            Step(
                label="extended mirrors, 4 choices",
                scaffolding="stretch",
                choices=4,
                aids=StepAids(hide_cue=True),
                params={"letter_set": "extended"},
                traps=("misc.english.mirror_letters",),
            ),
        ),
    )

    grapheme_sound = RoundTemplate(
        schema_version=1,
        id="grapheme_sound_probe",
        role="diagnostic",
        title="Pure sound from a letter",
        description="Pick the pure phoneme sound rather than the letter name or an added schwa.",
        icon=IconRef(picture="speaker-high-volume", look="early"),
        area="phonics",
        curriculum=CurriculumSpec(
            skills=(SkillLink(skill="english.word_reading.sound_from_grapheme", role="primary"),),
            misconceptions=("misc.english.letter_name_for_sound", "misc.english.added_schwa"),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="grapheme_card", prompt_modality="spoken_and_text"),
            interaction="select_one",
            scoring="option_match",
            option_renderer="word_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref="flashtap.grapheme_sound", version=1, params={"include_schwa_trap": True}),
        wording=Wording(prompt="Which sound does the letter '{grapheme}' make?"),
        steps=(
            Step(
                label="pure vs letter name",
                scaffolding="supported",
                choices=2,
                params={"include_schwa_trap": False},
                traps=("misc.english.letter_name_for_sound",),
            ),
            Step(
                label="pure vs name vs schwa",
                scaffolding="independent",
                choices=3,
                params={"include_schwa_trap": True},
                traps=("misc.english.letter_name_for_sound", "misc.english.added_schwa"),
            ),
        ),
    )

    return (initial_clusters, final_clusters, sentence_read, mirror_letters, grapheme_sound)
