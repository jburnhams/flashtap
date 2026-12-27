from strata_python.templates import RoundTemplate

from flashtap.reviewkit import _blank  # pyright: ignore[reportPrivateUsage]
from flashtap.templates.runtime import build_template_round, built_round_to_api
from tests import _synthetic as syn


def test_a_sign_and_number_pair_shows_both() -> None:
    assert _blank({"labels": [["+", 5], ["\u2212", 2]]}) == {"labels": [["<+ or \u2212>", "<number>"]]}


def test_a_drawing_shows_the_words_the_marker_reads() -> None:
    stroke = {"seq": 4, "t": 9, "type": "stroke", "pointer": "pen", "ink": "red", "points": [[1.0, 2.0, 0, 0.5]]}
    shape = _blank({"kind": "canvas", "version": 1, "events": [stroke, stroke], "submittedAt": 3})
    assert shape["kind"] == "canvas"
    assert shape["version"] == 1
    [event] = shape["events"]
    assert event["type"] == "stroke"
    assert event["pointer"] == "pen"
    assert event["ink"] == "<an ink on the board>"
    assert len(event["points"]) == 2


def test_a_sequence_rule_round_is_sent_with_its_display_word() -> None:
    spec = next(
        t for t in syn.synthetic_templates_for_all_generators() if t.generator.ref.startswith("strata.maths.")
    ).model_dump(mode="json")
    spec["id"] = "sequence_rule"
    spec["generator"] = {"ref": "strata.maths.sequence_rule", "version": 1}
    spec["steps"] = [{**spec["steps"][0], "params": {"mode": "terms"}, "traps": []}]
    template = RoundTemplate.model_validate(spec)
    built = build_template_round(None, template.id, level=0, seed=11, spec_override=template)
    assert built_round_to_api(built).stimulus["display"] == "list"
