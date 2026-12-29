"""Music (0.102.0, kinds/tones.py, rhythm.py): sounds to compare and a rhythm to switch on, each
with a held-out form in words."""

import itertools
import json
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from fastapi.testclient import TestClient
from strata_python.templates import RoundTemplate
from strata_python.templates.store import TemplateStore

from flashtap import cli, rounds, settings
from flashtap.engine import model, pathway, policy
from flashtap.learners import models
from flashtap.mechanics import InvalidRound, Mechanic, Mode, check
from flashtap.server.app import create_app, database
from flashtap.templates import api, helpers, trials
from flashtap.templates.export import export_release_bundle, import_release_bundle
from flashtap.templates.families import robot_audio_mirror_rhythm as ramr
from flashtap.templates.runtime import RETIRED_GENERATORS, load_runtime_templates, retired
from tests import _synthetic as syn

SKILLS = {
    Mode.TAP_BEAT: ("music.pulse.keep", Mode.WHICH_STEADY),
    Mode.HEAR_HIGHER: ("music.pitch.high_low", Mode.WHICH_HIGHER),
    Mode.HEAR_LOUDER: ("music.dynamics.loud_quiet", Mode.WHICH_LOUDER),
    Mode.COPY_RHYTHM: ("music.rhythm.make", Mode.WHICH_RHYTHM),
}


def test_each_practice_kind_has_a_held_out_form_of_its_skill_and_the_policy_knows_them() -> None:
    for mode, (skill, held) in SKILLS.items():
        assert rounds.TEMPLATES[mode].skills == ((skill, "primary"),)
        assert rounds.TEMPLATES[held].skills == ((skill, "primary"),)
        assert rounds.TEMPLATES[held].held_out
        assert not rounds.TEMPLATES[mode].held_out
        assert {mode, held} <= policy.MUSIC_KINDS
    assert set(SKILLS) == pathway.MUSIC_MODES  # only the practice kinds are in the bands
    assert not policy.MUSIC_KINDS & policy.OFFERS["utility@52"]
    assert policy.OFFERS["utility@54"] >= policy.MUSIC_KINDS
    assert not pathway.MUSIC_MODES & {m for _, ms in pathway.bands_for(52) for m in ms}
    assert {m for _, ms in pathway.bands_for(54) for m in ms} >= pathway.MUSIC_MODES
    assert policy.SKILLS_SINCE[54] == {s for s, _ in SKILLS.values()}  # a replay before 54 remakes without them


def test_the_steady_beat_is_the_one_with_equal_gaps() -> None:
    for seed in range(200):
        r = rounds.generate(Mode.WHICH_STEADY, 4, seed)
        steady = [o for o in r.options if o.correct]
        assert len(steady) == 1
        words = steady[0].word.replace("tap", "|").split("|")[1:]
        assert len({w.count("-") for w in words}) == 1  # every gap the same
        for o in r.options:
            if not o.correct:
                other = [w.count("-") for w in o.word.replace("tap", "|").split("|")[1:]]
                assert len(set(other)) > 1  # a wrong one bunches or stretches


@pytest.mark.parametrize(("mode", "volume"), [(Mode.HEAR_HIGHER, False), (Mode.HEAR_LOUDER, True)])
def test_the_right_sound_is_the_higher_or_the_louder_and_the_rest_differ_in_only_that(mode: Mode, volume: bool) -> None:
    for level in range(3):
        for seed in range(80):
            r = rounds.at_level(mode, level, seed)
            assert r.ladder is not None
            ts = {t.key: t for t in r.ladder.tones}
            assert len(ts) == ramr._TONE_HOW_MANY[level] == len(r.options)
            if volume:
                assert len({t.frequency for t in ts.values()}) == 1  # only the loudness differs
                values = {k: t.volume for k, t in ts.items()}
            else:
                assert len({t.volume for t in ts.values()}) == 1  # only the pitch differs
                values = {k: t.frequency for k, t in ts.items()}
            assert len(set(values.values())) == len(values)
            assert r.answer == max(values, key=lambda k: values[k])


def test_a_ladder_round_that_does_not_match_its_options_is_refused() -> None:
    r = rounds.at_level(Mode.HEAR_HIGHER, 0, 1)
    assert r.ladder is not None
    bad = r.model_copy(update={"ladder": r.ladder.model_copy(update={"tones": r.ladder.tones[:1]})})
    with pytest.raises(InvalidRound, match="a choose round with an option for each sound"):
        check(bad)


def test_the_words_name_a_higher_or_louder_thing_and_the_wrong_ones_are_the_other_way() -> None:
    for mode, pairs in ((Mode.WHICH_HIGHER, ramr._TONE_HIGHER), (Mode.WHICH_LOUDER, ramr._TONE_LOUDER)):
        high = {a for a, _ in pairs}
        low = {b for _, b in pairs}
        for seed in range(100):
            r = rounds.generate(mode, 4, seed)
            assert r.answer in high
            assert {o.id for o in r.options if not o.correct} <= low


def test_a_rhythm_is_every_pattern_the_board_can_make_and_the_target_is_the_answer() -> None:
    for level, (rows, steps) in helpers.RHYTHM_SHAPES.items():
        r = rounds.at_level(Mode.COPY_RHYTHM, level, 5)
        assert r.mechanic is Mechanic.STEP_PATTERN
        assert r.sequencer is not None
        assert len(r.options) == 2 ** (rows * steps) == helpers.rhythm_answer_set(level)
        assert r.answer == "/".join(r.sequencer.target)
        assert 1 <= r.answer.count("#") < rows * steps  # a rhythm of nothing or of everything is no rhythm
        moved = [o for o in r.options if o.distractor == "beat_moved"]
        assert moved
        assert all(
            o.id.count("#") == r.answer.count("#") and not o.correct for o in moved
        )  # one beat in the wrong place
    assert helpers.rhythm_answer_set(None) == 16


def test_the_rhythm_held_out_form_names_the_steps_with_a_beat() -> None:
    for seed in range(100):
        r = rounds.generate(Mode.WHICH_RHYTHM, 4, seed)
        listed = r.prompt.split("switched on at ")[1].split(". Which")[0]
        steps = [int(x) for x in listed.replace(" and ", ", ").split(", ")]
        assert [i + 1 for i, c in enumerate(r.answer) if c == "#"] == steps
        assert [o.id for o in r.options if o.correct] == [r.answer]


def test_a_sequencer_that_is_not_every_pattern_is_refused() -> None:
    r = rounds.at_level(Mode.COPY_RHYTHM, 0, 1)
    with pytest.raises(InvalidRound, match="a sequencer needs an option for every pattern"):
        check(r.model_copy(update={"options": r.options[:-1]}))
    assert r.sequencer is not None
    with pytest.raises(InvalidRound, match="must be"):
        check(r.model_copy(update={"sequencer": r.sequencer.model_copy(update={"target": ["#"]})}))
    with pytest.raises(InvalidRound, match="only that, has a sequencer"):
        check(r.model_copy(update={"mechanic": Mechanic.SELECT_ONE}))


def test_the_guess_chance_counts_every_pattern() -> None:
    shape = model.RoundShape(
        Mode.COPY_RHYTHM, 1, Mechanic.STEP_PATTERN, "music.rhythm.make", ("music.rhythm.make",), ()
    )
    assert shape.options(3, 0) == 16
    assert shape.options(3, 2) == 64
    assert shape.options(3) == 16  # by hand, the fewest


def test_the_loudness_steps_close_up_in_the_order_they_promise() -> None:
    """A lot different, a little different, then close together: the smallest gap between neighbours shrinks each step."""
    gaps: list[float] = []
    for level in range(3):
        r = rounds.at_level(Mode.HEAR_LOUDER, level, 5)
        assert r.ladder is not None
        vs = sorted(t.volume for t in r.ladder.tones)
        gaps.append(min(b - a for a, b in itertools.pairwise(vs)))
    assert gaps[0] > gaps[1] > gaps[2] > 0


def test_a_hand_made_sound_round_is_guessed_among_the_options_it_really_has() -> None:
    assert model.SHAPE[Mode.HEAR_HIGHER].options(4) == 3
    assert model.SHAPE[Mode.HEAR_LOUDER].options(2) == 2
    assert model.SHAPE[Mode.HEAR_LOUDER].options(4, 2) == 3


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.COPY_RHYTHM,
                Mode.HEAR_HIGHER,
                Mode.HEAR_LOUDER,
                Mode.WHICH_HIGHER,
                Mode.WHICH_LOUDER,
                Mode.WHICH_RHYTHM,
                Mode.WHICH_STEADY,
            ]
        )
    ):
        yield


def test_tap_the_beat_is_retired_and_its_skill_holds_no_band_back() -> None:
    assert Mode.TAP_BEAT in rounds.DISABLED
    assert not any("music.pulse.keep" in skills for skills in pathway.skills_of())


@pytest.mark.parametrize(
    ("ref", "params", "gone"),
    [
        ("strata.maths.spoken_answer@1", {}, True),
        ("strata.maths.rubric_marker@1", {}, False),
        ("strata.maths.rubric_marker@1", {"rubric": {"input": "drawing"}}, True),
        ("strata.maths.pen_canvas@1", {"task": "place"}, False),
        ("strata.maths.pen_canvas@1", {"one_of": [{"authored": {"tasks": [{"type": "select"}]}}]}, False),
        ("strata.maths.pen_canvas@1", {"one_of": [{"authored": {"tasks": [{"type": "trace"}]}}]}, True),
        ("strata.maths.pen_canvas@1", {}, True),
        ("strata.maths.value_entry@1", {"kind": "number_words"}, False),
        ("strata.maths.value_entry@1", {"kind": "number"}, False),
        ("flashtap.pool_pick@1", {"cells": [{"input": "pen"}]}, True),
        ("flashtap.pool_pick@1", {"input": []}, False),
        ("strata.maths.pen_canvas@1", {"authored": {"tasks": [{"type": "select", "mark": "ring"}]}}, True),
        ("strata.maths.pen_canvas@1", {"authored": {"tasks": [{"type": "select", "marks": {"a": "tick"}}]}}, True),
        ("strata.maths.pen_canvas@1", {"one_of": [{"task": "place"}, {}]}, True),
        ("strata.maths.pen_canvas@1", {"task": "place", "one_of": ["bad"]}, True),
        ("strata.maths.pen_canvas@1", {"authored": {"tasks": [{"type": "place", "axis": "flat"}]}}, True),
        ("strata.maths.pen_canvas@1", {"authored": {"tasks": []}}, True),
        ("strata.maths.pen_canvas@1", {"one_of": [{"authored": {"tasks": [{"type": "containers"}]}}]}, False),
        ("strata.maths.pen_canvas@1", {"one_of": [{"authored": {"tasks": [{"type": "clusters"}]}}]}, False),
        ("strata.maths.pen_canvas@1", {"authored": {"tasks": ["trace"]}}, True),
    ],
)
def test_speaking_and_drawing_rounds_are_retired_and_typing_is_not(
    ref: str, params: dict[str, object], gone: bool
) -> None:
    spec = SimpleNamespace(generator=SimpleNamespace(ref=ref.split("@")[0], params=params, data={}), steps=())
    assert retired(cast("RoundTemplate", spec)) is gone


def test_a_retired_kind_is_refused_when_asked_for_by_name() -> None:
    response = TestClient(create_app()).get("/api/round", params={"mode": "tap_beat"})
    assert response.status_code == 400
    assert response.json()["detail"] == "tap_beat is no longer played"


def test_the_import_command_names_what_it_left_out(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    engine = database(create_app()).engine()
    bundle = tmp_path / "bundle.json"
    stored = {**export_release_bundle(engine, include_drafts=True), "templates": [{"spec": _SPOKEN}]}
    bundle.write_text(json.dumps(stored))
    assert cli.main(["templates", "import", str(bundle), "--skip-voice-check"]) == 0
    assert "left out, no longer played: say_it" in capsys.readouterr().out


def test_a_step_override_replaces_the_canvas_default() -> None:
    step = SimpleNamespace(params={"task": "place"})
    generator = SimpleNamespace(ref="strata.maths.pen_canvas", params={"task": "any"}, data={})
    assert not retired(cast("RoundTemplate", SimpleNamespace(generator=generator, steps=(step,))))


def test_no_author_is_offered_a_retired_generator() -> None:
    engine = database(create_app()).engine()
    refs = {g["ref"] for g in api.capabilities(engine).generators}
    assert "flashtap.pool_pick" in refs
    assert not refs & RETIRED_GENERATORS


# A retired template as it was stored before the rule (learning-research `nonflashtap-rounds/`).
_SPOKEN = syn.synthetic_template(
    "say_it",
    "strata.maths.spoken_answer",
    params={
        "turns": [{"id": "t1", "say": "Say it.", "rubric": {"prompt": "Say it.", "mode": "private", "input": "speech"}}]
    },
    mechanic="encode_compose",
    scoring="verifier_check",
).model_dump(mode="json")


# A review good enough for the trial queue, so only the retirement keeps the template out of it.
_PASSED = {
    "ok": True,
    "perfect_review": True,
    "triage_bucket": "perfect_review",
    "verify_errors": 0,
    "verify_warnings": 0,
    "render_defects": 0,
    "review_findings": [],
    "sanity_ok": True,
    "model_families": ["anthropic", "google"],
}


def test_a_stored_retired_template_is_not_served_saved_or_imported() -> None:
    engine = database(create_app()).engine()
    spec = RoundTemplate.model_validate(_SPOKEN)
    TemplateStore(engine, models.TEMPLATES).save_version(spec, author="migration", review_summary=_PASSED)
    assert "say_it" not in load_runtime_templates(engine, include_drafts=True)
    with pytest.raises(ValueError, match="plays no round"):
        api.template_round(engine, "say_it")
    with pytest.raises(ValueError, match="plays no round"):
        api.save_version(engine, "say_it", api.SaveVersionIn(spec=_SPOKEN))
    out = import_release_bundle(
        engine, {**export_release_bundle(engine, include_drafts=True), "templates": [{"spec": _SPOKEN}]}
    )
    assert (out["retired"], out["templates"]) == (["say_it"], 0)
    with pytest.raises(ValueError, match="plays no round"):
        api.publish_version(engine, "say_it", api.PublishIn(version=1))
    with pytest.raises(ValueError, match="plays no round"):
        api.start_trial(engine, "say_it", api.StartTrialIn(version=1))
    queue = trials._collect_queue_state(TemplateStore(engine, models.TEMPLATES))[1]  # pyright: ignore[reportPrivateUsage]
    assert "say_it" not in [candidate.template_id for candidate, _, _ in queue]


def test_a_saved_default_that_was_retired_plays_the_mix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLASHTAP_MODE", "tap_beat")
    assert settings.mode() is Mode.MIXED
