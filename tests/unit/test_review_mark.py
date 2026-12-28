"""A review kit can mark the rounds a generator marks, without whoever reads it importing Flashtap."""

import json
from pathlib import Path

import pytest

from flashtap import cli, reviewkit
from tests._synthetic import synthetic_templates_for_all_generators

VERIFIED = [t for t in synthetic_templates_for_all_generators() if t.mechanics.scoring == "verifier_check"]


def test_every_checked_round_shows_its_shape_and_accepts_its_example(tmp_path: Path):
    failed: list[str] = []
    for spec in VERIFIED:
        folder = reviewkit.make_template(spec, tmp_path, seeds=1)
        for r in json.loads((folder / "kit.json").read_text(encoding="utf-8"))["rounds"]:
            got = reviewkit.mark(folder, r["id"], r["key"]["example"])
            if not (got["correct"] or got["reason"] in ("answered", "unscored", "review")):
                failed.append(f"{r['id']}: {got}")
            assert r["blind"]["response_shape"] is not None
            assert "example" not in r["blind"]
    assert VERIFIED
    assert failed == []


def test_the_shape_holds_no_value_of_the_answer():
    shape = reviewkit._blank({"count": 11, "placed": {"c3": True}, "order": ["b", "a"]})  # pyright: ignore[reportPrivateUsage]
    assert shape == {"count": "<number>", "placed": {"<id>": "<true or false>"}, "order": ["<text>"]}


def test_the_command_marks_an_answer(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    spec = next(t for t in VERIFIED if t.generator.ref == "flashtap.clock_set")
    folder = reviewkit.make_template(spec, tmp_path, seeds=1)
    r = json.loads((folder / "kit.json").read_text(encoding="utf-8"))["rounds"][0]
    args = ["kinds", "mark", str(folder), r["id"]]
    assert cli.main([*args, json.dumps(r["key"]["example"])]) == 0
    assert json.loads(capsys.readouterr().out)["correct"] is True
    assert cli.main([*args, "[1]"]) == 2


def test_a_round_that_is_not_there_or_not_checked_is_refused(tmp_path: Path):
    templates = synthetic_templates_for_all_generators()
    spec = next(t for t in templates if t.generator.ref == "flashtap.choose")
    folder = reviewkit.make_template(spec, tmp_path, seeds=1)
    r = json.loads((folder / "kit.json").read_text(encoding="utf-8"))["rounds"][0]
    with pytest.raises(ValueError, match="no round"):
        reviewkit.mark(folder, "nope", {})
    with pytest.raises(ValueError, match="not one its generator marks"):
        reviewkit.mark(folder, r["id"], {})
    assert cli.main(["kinds", "mark", str(folder), "nope", "{}"]) == 2


def test_a_wrong_answer_comes_back_with_what_the_board_says(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    def board(*_: object) -> dict[str, str]:
        return {"message": "Count them again."}

    monkeypatch.setattr("flashtap.templates.feedback.board_feedback", board)
    spec = next(t for t in VERIFIED if t.generator.ref == "flashtap.clock_set")
    folder = reviewkit.make_template(spec, tmp_path, seeds=1)
    r = json.loads((folder / "kit.json").read_text(encoding="utf-8"))["rounds"][0]
    assert reviewkit.mark(folder, r["id"], r["key"]["example"])["feedback"] == {"message": "Count them again."}
