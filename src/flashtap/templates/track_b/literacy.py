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
    EmptyModel,
    Step,
    VerificationContext,
    Wording,
)

from flashtap import lexicon
from flashtap.content.model import GPC
from flashtap.templates.domains.phase4 import UNCLEAR_PICTURES
from flashtap.templates.domains.phonics import VOWEL_LETTERS
from flashtap.templates.registry import strip_icon_prefix
from flashtap.templates.track_b.first_letters import Wrong, wrong_sounds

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
        if sum(1 for g in t.sounds if not _is_consonant(g)) != 1 or t.word in UNCLEAR_PICTURES:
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


def _marked(word: str, cluster: str, position: str) -> str:
    """`word` with its starting or ending `cluster` in brackets: `[st]op`, `me[lt]`."""
    if position == "initial":
        return f"[{cluster}]{word[len(cluster) :]}"
    return f"{word[: -len(cluster)]}[{cluster}]"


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
        # A word with the same cluster only when no other is left: ant beside tent is told apart by its first letter, and
        # the cluster is never read.
        wrongs = sorted(same_lead + rest, key=lambda it: it.cluster == answer.cluster)[: n - 1]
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
            # only a word that is the answer less one letter of its cluster shows a dropped letter
            dropped = any(w.word == answer.word.replace(c, "", 1) for c in answer.cluster)
            reason = "dropped_cluster_letter" if dropped else "wrong_cluster"
            distractors[w.word] = reason
            opts.append(
                BuiltOption(
                    id=w.word,
                    label=w.word,
                    word=w.word,
                    picture=w.picture,
                    correct=False,
                    feedback=(
                        f"That is {w.word}. It has {w.cluster} too, so read the whole word: {answer.word}."
                        if w.cluster == answer.cluster
                        else f"That is {w.word}, which has {w.cluster}. Look for {answer.cluster} in {answer.word}."
                    ),
                    distractor=reason,
                )
            )
        rng.shuffle(opts)
        prompt = f"Read the word and tap its picture: {answer.word}"
        return BuiltRound(
            prompt=prompt,
            say="Read the word, then tap its picture.",
            pictures=(),
            options=tuple(opts),
            answer=answer.word,
            stimulus={
                "kind": "cluster_word",
                "word": answer.word,
                "cluster": answer.cluster,
                "position": p.position,
                "highlight_cluster": p.highlight_cluster,
                # The board marks the bracketed letters where the word is printed in the heading.
                **({"mark": _marked(answer.word, answer.cluster, p.position)} if p.highlight_cluster else {}),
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
        if not pool:  # the pack's shortest sentences are longer than a stored template may ask for
            shortest = min(len(row[3].split()) for row in _sentence_entries())
            pool = [row for row in _sentence_entries() if len(row[3].split()) == shortest]
        n = step.choices or 3
        _sid, target_word, target_pic, sentence = rng.choice(pool)
        all_pics = {w: pic for _i, w, pic, _s in _sentence_entries() if w != target_word}
        # The same kind of thing first (another animal for an animal): an unrelated picture is ruled out by one word.
        kind = {t.word: t.category for t in lexicon.words().everything}
        near = [w for w in sorted(all_pics) if kind[w] == kind[target_word]]
        far = [w for w in sorted(all_pics) if kind[w] != kind[target_word]]
        wrong_words = rng.sample(near, min(n - 1, len(near)))
        wrong_words += rng.sample(far, n - 1 - len(wrong_words))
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
                    feedback=f"That is {w}, not {target}. They look alike: check the shape and which way it faces.",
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
    letter_name: str
    schwa: str


_SOUND_PROBES: tuple[_SoundProbe, ...] = (
    _SoundProbe(grapheme="s", letter_name="ess", schwa="suh"),
    _SoundProbe(grapheme="m", letter_name="em", schwa="muh"),
    _SoundProbe(grapheme="f", letter_name="eff", schwa="fuh"),
    _SoundProbe(grapheme="n", letter_name="en", schwa="nuh"),
    _SoundProbe(grapheme="l", letter_name="el", schwa="luh"),
    _SoundProbe(grapheme="r", letter_name="ar", schwa="ruh"),
    _SoundProbe(grapheme="v", letter_name="vee", schwa="vuh"),
    _SoundProbe(grapheme="z", letter_name="zed", schwa="zuh"),
)


class GraphemeSoundParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    include_schwa_trap: bool = True
    graphemes: tuple[str, ...] | None = Field(default=None, min_length=2)
    """The letters on the card, from the phonics packs (`sh`, `ai`, `igh`): the choices are then sounds heard, one per
    numbered tile, since a sound spelt out on a tile would give a digraph away."""
    wrong: Wrong | None = None
    """With `graphemes`: wrong sounds `apart` from the right one or `near` it first, and never one the letters make in
    other words (ow in snow). Empty draws any, as stored templates do."""


_NUMBERS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


def _sound_cards(graphemes: tuple[str, ...], n: int, rng: random.Random, near: Wrong | None = None) -> BuiltRound:
    gpcs = lexicon.words().gpcs
    sounds: dict[str, list[str]] = {}
    for g in gpcs:
        sounds.setdefault(g.grapheme, []).append(g.phoneme)
    if unknown := sorted(set(graphemes) - set(sounds)):
        raise ValueError(f"`graphemes` not in the phonics packs: {', '.join(unknown)}.")
    # Every configured card must have enough wrong tiles, or the same template would fail on some seeds only.
    every = {p for g in graphemes for p in sounds[g]}
    most = min(min(len(every - set(sounds[g])) for g in graphemes) + 1, 6)
    if n > most:
        raise ValueError(f"choices ({n}) is more than these graphemes' sounds allow ({most}).")
    grapheme = rng.choice(sorted(set(graphemes)))
    answer = rng.choice(sounds[grapheme])
    # Another sound of the same letters (`th`, `oo`) would be right too, so it is never a wrong tile.
    wrong = sorted({p for g in graphemes for p in sounds[g]} - set(sounds[grapheme]))
    if near is None:
        shown = [answer, *rng.sample(wrong, n - 1)]
    else:
        for g in graphemes:
            if sum(map(len, wrong_sounds(g, sorted(every), near))) < n - 1:
                raise ValueError(f"choices ({n}) is more than these graphemes' sounds allow beside {g!r}.")
        first, rest = wrong_sounds(grapheme, wrong, near)
        ranked = [*rng.sample(first, len(first)), *rng.sample(rest, len(rest))]
        shown = [answer, *ranked[: n - 1]]
    rng.shuffle(shown)
    opts: list[BuiltOption] = []
    distractors: dict[str, str] = {}
    for number, phoneme in enumerate(shown, start=1):
        oid = f"s_{number}"
        if phoneme != answer:
            distractors[oid] = "wrong_grapheme"
        opts.append(
            BuiltOption(
                id=oid,
                label=str(number),
                picture=str(number),  # or a built-in drawing of the round would print the sound on the tile
                word=f"/{phoneme}/",
                correct=phoneme == answer,
                feedback=f"Yes! {grapheme} says /{answer}/."
                if phoneme == answer
                else f"Not that one. {grapheme} says /{answer}/.",
                distractor=None if phoneme == answer else "wrong_grapheme",
            )
        )
    heard = " ".join(f"{_NUMBERS[i].title()}. /{p}/." for i, p in enumerate(shown))
    # Nothing is said by the learner: no round may need speaking.
    ask = "sound does this letter make" if len(grapheme) == 1 else "sound do these letters make"
    return BuiltRound(
        prompt=f"What {ask}? Tap its number.",
        say=f"Which {ask}? {heard}",
        options=tuple(opts),
        answer=next(o.id for o in opts if o.correct),
        stimulus={"kind": "grapheme_card", "grapheme": grapheme, "show": grapheme},
        key={"option": next(o.id for o in opts if o.correct), "distractors": distractors},
    )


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
        del data, step
        p = cast("GraphemeSoundParams", params)
        if p.graphemes is None:
            return len(_SOUND_PROBES)
        # The answers are sounds, and two graphemes may share one (`c`, `k`).
        return len({g.phoneme for g in lexicon.words().gpcs if g.grapheme in p.graphemes})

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
        if p.graphemes is not None:
            return _sound_cards(p.graphemes, step.choices or 3, rng, p.wrong)
        probe = rng.choice(_SOUND_PROBES)
        n = step.choices or 3
        max_options = len(_SOUND_PROBES) + 1 + (1 if p.include_schwa_trap else 0)
        if n > max_options:
            raise ValueError(f"choices ({n}) exceeds available grapheme sound options ({max_options}).")
        # Every tile is a number and its sound is only heard: a sound spelt out ("zzzz" beside "zed" and "zuh") picks
        # itself out by its shape. A grapheme of these probes is also how its pure sound is written in IPA.
        # The ids, the draws from `rng` and their order are version 1's first ones: a board served before the tiles
        # became numbers is rebuilt from its seed to mark the tap, so none of them may change under this version.
        pure = f"/{probe.grapheme}/"
        name_slip, schwa_slip = "misc.english.letter_name_for_sound", "misc.english.added_schwa"
        # (id, what is heard, the mistake, what a tap on it says)
        heard: list[tuple[str, str, str | None, str]] = [
            ("pure", pure, None, f"Yes! Keep the sound pure: {pure}"),
            ("name", probe.letter_name, name_slip, f"That is the letter name, not its sound. Its sound is {pure}"),
        ]
        if p.include_schwa_trap and n >= 3:
            heard.append(("schwa", probe.schwa, schwa_slip, f"No extra 'uh' at the end. Say {pure}"))
        while len(heard) < n:
            g = rng.choice([x for x in _SOUND_PROBES if x.grapheme != probe.grapheme]).grapheme
            if all(h[0] != f"other_{g}" for h in heard):
                heard.append((f"other_{g}", f"/{g}/", "wrong_grapheme", f"That sound belongs to the letter {g}."))
        rng.shuffle(heard)
        opts: list[BuiltOption] = []
        distractors: dict[str, str] = {}
        for number, (oid, word, mistake, feedback) in enumerate(heard, start=1):
            if mistake is not None:
                distractors[oid] = mistake
            opts.append(
                BuiltOption(
                    id=oid,
                    label=str(number),
                    word=word,
                    correct=mistake is None,
                    feedback=feedback,
                    distractor=mistake,
                )
            )
        answer = next(o.id for o in opts if o.correct)
        listed = " ".join(f"{_NUMBERS[i].title()}. {o.word.rstrip('.')}." for i, o in enumerate(opts))
        return BuiltRound(
            prompt=f"Which number says the sound of the letter '{probe.grapheme}'?",
            say=f"Which number is the pure sound of the letter {probe.grapheme}? {listed}",
            options=tuple(opts),
            answer=answer,
            # The number is the tile's drawing, so no other board draws the word, which is the sound spelt out.
            stimulus={
                "kind": "grapheme_card",
                "grapheme": probe.grapheme,
                "option_pictures": {o.id: o.label for o in opts},
            },
            key={"option": answer, "distractors": distractors},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return _pick_option_verdict(key, response)
