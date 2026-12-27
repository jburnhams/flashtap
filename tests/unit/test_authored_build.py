"""`flashtap.authored_build` has the learner build a word the template writes."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest
from pydantic import ValidationError
from strata_python.templates import Step, Wording

from flashtap import reviewkit, voice
from flashtap.templates.registry import default_registry
from tests._synthetic import synthetic_template


def _build(params: dict, seed: int = 1, **aids: bool):
    generator = default_registry().get("flashtap.authored_build", 1)
    step = Step.model_validate({"label": "s", "scaffolding": "supported", "aids": aids})
    built = generator.generate(
        None, generator.ParamsModel.model_validate(params), generator.DataModel(), Wording(), step, random.Random(seed)
    )
    return generator, built


def test_like_tiles_fill_either_place_and_spares_stay_out() -> None:
    for seed in range(30):
        generator, built = _build({"answer": "ball", "spare": ["w"], "why": "a before ll says or."}, seed)
        ids = {p.word: p.id for p in built.pieces}
        ls = [p.id for p in built.pieces if p.word == "l"]
        right = {ids["b"]: "first", ids["a"]: "second", ls[1]: "third", ls[0]: "fourth"}
        assert generator.check(built.key, {"placement": right}).correct
        assert not generator.check(built.key, {"placement": {**right, ids["w"]: "first"}, "order": None}).correct
        assert [p.word for p in built.pieces if p.word != "w"] != list("ball")
        assert built.done_feedback == "Yes! That spells ball: b-a-l-l. a before ll says or."
    sample = generator.sample_responses(built, built.key)
    assert all(generator.check(built.key, r).correct for r in sample.valid)
    assert not any(generator.check(built.key, r).correct for r in sample.invalid)
    assert not generator.check(built.key, {}).correct


def test_chunks_a_hidden_picture_and_the_order_form() -> None:
    params = {"answer": "catch", "parts": ["c", "a", "tch"], "picture": "noto:cat"}
    generator, shown = _build(params)
    assert shown.pictures == ("cat",)
    assert generator.check(shown.key, {"order": ["t0", "t1", "t2"]}).correct
    assert _build(params, hide_cue=True)[1].pictures == ()


@pytest.mark.parametrize(
    "params",
    [
        {"answer": "catch", "parts": ["ca", "ch"]},
        {"answer": "cat", "question": "Spell cat now"},
        {"answer": "cat", "picture": "cat"},
        {"answer": "cat", "question": "Spell the word CAT."},
        {"answer": "cat", "spare": [""]},
        {"answer": "cat", "hint": "Starts like CAT."},
        {"answer": "cat", "spare": ["t"]},
    ],
)
def test_a_round_that_would_not_build_or_would_give_itself_away_is_refused(params: dict) -> None:
    generator = default_registry().get("flashtap.authored_build", 1)
    with pytest.raises(ValidationError):
        generator.ParamsModel.model_validate(params)


def test_a_template_line_is_kept_only_when_it_carries_the_rounds_own_words() -> None:
    generator = default_registry().get("flashtap.authored_build", 1)
    params = generator.ParamsModel.model_validate({"answer": "cat", "why": "It purrs.", "question": "Spell the pet."})
    step = Step.model_validate({"label": "s", "scaffolding": "supported"})
    plain = generator.generate(
        None, params, generator.DataModel(), Wording(prompt="Build it.", success="Done."), step, random.Random(1)
    )
    assert (plain.prompt, plain.done_feedback) == ("Spell the pet.", "Yes! That spells cat: c-a-t. It purrs.")
    own = generator.generate(
        None,
        params,
        generator.DataModel(),
        Wording(prompt="{prompt} Go.", success="{answer}!"),
        step,
        random.Random(1),
    )
    assert (own.prompt, own.done_feedback) == ("Spell the pet. Go.", "cat! It purrs.")


def test_a_hint_is_said_after_a_miss_and_an_own_clue_keeps_the_word_unsaid() -> None:
    plain = _build({"answer": "cat"})[1]
    assert (plain.hear, "miss" in plain.stimulus) == ("", False)
    assert plain.say.startswith("Spell cat.")  # the dictation
    clued = _build({"answer": "cat", "say": "The pet that purrs.", "hint": "It starts like cup."})[1]
    assert (clued.hear, clued.stimulus["miss"]) == ("", "It starts like cup.")


def test_chunk_tiles_are_spelt_out_by_letter() -> None:
    built = _build({"answer": "catch", "parts": ["c", "a", "tch"]})[1]
    assert built.done_feedback == "Yes! That spells catch: c-a-t-c-h."
    assert built.say == "Spell catch. Tap its parts in order."


def test_a_review_kit_keeps_the_hint_out_of_the_blind_view(tmp_path: Path) -> None:
    tpl = synthetic_template(
        "syn_hinted",
        "flashtap.authored_build",
        params={"answer": "catch", "hint": "Listen for the end."},
        mechanic="sequence",
        scoring="arrangement_match",
        area="literacy",
    )
    folder = reviewkit.make_template(tpl, tmp_path / "kit", levels=[0], seeds=1, store=voice.Store(tmp_path / "voice"))
    round_ = json.loads((folder / "kit.json").read_text(encoding="utf-8"))["rounds"][0]
    assert "miss" not in round_["blind"]["stimulus"]
    assert round_["key"]["miss"] == "Listen for the end."
