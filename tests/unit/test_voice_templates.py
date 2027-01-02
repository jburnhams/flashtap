"""The voice build's lines for a round that exists only as a template: no built-in kind, so no sweep of the kinds."""

import random
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from strata_python.templates import RoundTemplate, Step, StepAids, Wording

from flashtap import jobs, picturecolours, rounds, voice
from flashtap.mechanics import BlocksDrawing, Mode
from flashtap.server.app import create_app, database, job_queue
from flashtap.templates import native_body
from flashtap.templates.registry import default_registry
from flashtap.templates.runtime import build_template_round, built_round_to_api
from tests import _synthetic as syn


def colour_round(tid: str = "syn_colours", band: str = "L0.1") -> RoundTemplate:
    return syn.synthetic_template(
        tid,
        "flashtap.pool_pick",
        params={"pool": "thing_of_a_colour", "distractor": "random", "names_mode": "unnamed"},
        steps=(
            Step(label="2", scaffolding="supported", choices=2),
            Step(label="3", scaffolding="supported", choices=3, aids=StepAids(say_on_hover=True)),
        ),
        area="literacy",
        band_override=band,
        title="Colours of things",
        wording=Wording(
            prompt="Which one is {colour}?",
            success="Yes! That one is {colour}.",
            wrong="That one is {colour}. Have another look.",
        ),
    )


def test_a_template_with_an_id_of_its_own_has_every_line_it_says_swept() -> None:
    made = colour_round()
    with native_body.use_template_specs({made.id: made}):
        said = voice.sweep_templates()[made.id]
        swept = voice.swept(seeds=1, step_seeds=900)
        assert set(swept.kinds) == {made.id}
        assert {"Which one is green?", "Time for a break?"} <= set(swept.lines)
    asked = {x for x in said if x.startswith("Which one is ")}
    assert len(asked) >= 7
    for colour in (x.removeprefix("Which one is ").removesuffix("?") for x in asked):
        assert colour in picturecolours.colours().values()
        assert f"That one is {colour}." in said
    assert {"Yes!", "Have another look."} <= said
    assert any(x.startswith("The right one was the ") for x in said)  # what the board adds after the last miss
    assert "crab" in said  # a tile's word, said on hover at the second step


def test_a_built_in_kind_is_left_to_its_own_sweep() -> None:
    specs = syn.synthetic_templates_for_modes([Mode.COUNTING])
    with native_body.use_template_specs(specs):
        assert voice.template_only() == {}
        assert voice.sweep_templates(5) == {}


def test_only_the_templates_near_a_learner_are_built() -> None:
    database(create_app())  # the learner records, empty: a new learner's reach
    near, far = colour_round("syn_near", "L0.2"), colour_round("syn_far", "L2.1")
    with native_body.use_template_specs({near.id: near, far.id: far}):
        reach = jobs.reachable()
        assert near.id in reach
        assert far.id not in reach
        voice.kept.cache_clear()
        try:
            lines = voice.lines_for([near.id, Mode.COUNTING])
            assert {"Which one is green?", "Try again."} <= set(lines)
            assert "Which one is green?" not in voice.lines_for([Mode.COUNTING])
        finally:
            voice.kept.cache_clear()


def _saved(c: TestClient, made: RoundTemplate) -> None:
    r = c.post(f"/api/v1/templates/{made.id}/versions", json={"spec": made.model_dump(mode="json")})
    assert r.status_code == 201, r.text


def test_going_to_learners_changes_the_lines_and_queues_a_build() -> None:
    app = create_app()
    made = colour_round()
    with TestClient(app) as c:
        _saved(c, made)
        with native_body.use_template_store(database(app).engine()):
            assert voice.template_only() == {}  # a draft is offered to nobody
            before = voice.fingerprint()
            r = c.post(f"/api/v1/templates/{made.id}/publish", json={"version": 1})
            assert r.status_code == 200, r.text
            assert set(voice.template_only()) == {made.id}
            assert voice.fingerprint() != before
            assert "Which one is green?" in voice.sweep_templates(600)[made.id]
        assert any(j.kind == jobs.VOICE_BUILD for j in job_queue(app).page().items)
    database(app).close()


def test_the_hint_said_after_a_wrong_arrangement_is_voiced() -> None:
    generator = default_registry().get("flashtap.authored_build", 1)
    params = generator.ParamsModel.model_validate({"answer": "cat", "hint": "It starts like cup."})
    step = Step(label="s", scaffolding="supported")
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    lines = set(
        voice.template_lines(
            SimpleNamespace(
                built=built,
                target_skill="literacy.spelling.build_words",
                spec=SimpleNamespace(
                    mechanics=SimpleNamespace(interaction="sequence"), curriculum=SimpleNamespace(skills=[])
                ),
            ),
            step,
        )
    )
    assert "It starts like cup." in lines


def test_a_heard_line_is_swept_and_near_spellings_are_not() -> None:
    made = syn.synthetic_template(
        "syn_spellings",
        "flashtap.authored_choice",
        params={"question": "Which ___ is right?", "answer": "cities", "others": ["citys"], "hear": "Big ___ towns."},
        steps=(Step(label="2", scaffolding="supported", aids=StepAids(read_aloud=True, say_on_hover=True)),),
        area="literacy",
    )
    with native_body.use_template_specs({made.id: made}):
        said = voice.sweep_templates(5)[made.id]
    assert {"Which ...", "is right?", "Big ...", "towns."} <= said
    assert not {"cities", "citys"} & said


@pytest.mark.parametrize(("other", "read"), [("citys", False), ("town", True)])
def test_a_served_round_with_near_spellings_reads_no_tile(other: str, read: bool) -> None:
    made = syn.synthetic_template(
        "syn_served",
        "flashtap.authored_choice",
        params={"question": "Which is right?", "answer": "cities", "others": [other]},
        steps=(Step(label="2", scaffolding="supported", aids=StepAids(read_aloud=True, say_on_hover=True)),),
        area="literacy",
    )
    served = built_round_to_api(build_template_round(None, made.id, seed=1, spec_override=made))
    assert (served.read_aloud, served.say_on_hover) == (read, read)


def test_what_is_said_as_a_mouse_comes_over_a_chart_is_voiced() -> None:
    rows = [{"label": "cats", "value": 5}, {"label": "guinea pigs", "value": 2}]
    assert list(voice.chart_names({"drawing": {"kind": "blocks", "rows": rows}})) == ["cats", "guinea pigs"]
    assert list(voice.chart_names({"drawing": {"kind": "pictogram", "rows": rows}})) == []
    assert list(voice.chart_names({})) == []
    template = syn.synthetic_template(
        "syn_chart_names",
        "flashtap.authored_choice",
        params={
            "question": "How many cats?",
            "answer": "5",
            "others": ["4"],
            "drawing": {"kind": "blocks", "rows": rows},
        },
    )
    made = build_template_round(None, template.id, level=0, seed=3, spec_override=template)
    assert "guinea pigs" in set(voice.template_lines(made, template.steps[0]))
    # a round made at night, and a built-in kind's round
    stored = {"stimulus": {"drawing": {"kind": "blocks", "rows": rows}}, "say_on_hover": True}
    assert "guinea pigs" in voice.made_lines({"template_round": stored})
    with native_body.use_template_specs(syn.synthetic_templates_for_modes([Mode.BONDS_5])):
        native = rounds.generate(Mode.BONDS_5, 4, 0)
    chart = BlocksDrawing.model_validate({"kind": "blocks", "rows": rows})
    drawn = native.model_copy(update={"drawing": chart, "say_on_hover": True})
    assert "guinea pigs" in set(voice.round_lines(drawn))
