"""Kinds described by spec files (flashtap/specs.py): the same round as the function they replaced, and a spec that is
wrong is refused when it loads."""

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from flashtap import rounds, specs
from flashtap.mechanics import Mode

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/spec-parity.json"
GOLDEN = json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("mode", GOLDEN["modes"])
def test_a_spec_makes_the_round_the_function_it_replaced_made(mode: str) -> None:
    """The hashes were recorded from the hand-written builders (scripts/spec_parity.py), every step and seed."""
    for key, want in GOLDEN["hashes"][mode].items():
        level, seed = (int(x) for x in key.split(":"))
        r = rounds.at_level(Mode(mode), level, seed)
        assert hashlib.sha256(r.model_dump_json().encode()).hexdigest()[:16] == want, f"{mode} step {level} seed {seed}"


def test_every_spec_file_is_a_kind_that_uses_it() -> None:
    for mode in specs.load():
        assert mode in GOLDEN["modes"]  # a spec with no recorded rounds has no parity check
        assert getattr(rounds.TEMPLATES[Mode(mode)].build, "spec", None) is specs.load()[mode]


def _spec(**over: str) -> dict[str, str]:
    base = {
        "mode": "matching", "shape": "pick_picture", "pool": "one_category", "prompt": "Find the {word}.",
        "show": "{picture}", "success": "Yes!", "distractor": "same_category",
    }  # fmt: skip
    return base | over


def test_a_spec_that_names_something_that_does_not_exist_is_refused() -> None:
    specs.PickSpec.model_validate(_spec())
    for bad in (
        {"distractor": "nonsense"},
        {"prompt": "Find the {worde}."},
        {"pool": "everything"},
        {"shape": "clock"},
        {"colour": "x"},
        {"wrong": "No, {mate_word} is the pair."},  # only a pool with mates supplies it
        {"success": "Yes, {mate_word}."},
        {"pool": "same_start", "distractor": "random"},  # that pool chooses its own wrong tiles
    ):
        with pytest.raises(ValidationError):
            specs.PickSpec.model_validate(_spec(**bad))


@pytest.fixture
def no_overrides():
    yield
    specs.OVERRIDES.clear()


def _matching_text(**swap: str) -> str:
    text = (specs.SPEC_DIR / "matching.toml").read_text(encoding="utf-8")
    for old, new in swap.items():
        assert old in text
        text = text.replace(old, new)
    return text


@pytest.mark.usefixtures("no_overrides")
def test_a_spec_file_outside_the_repository_is_swept_and_replaces_the_kind_for_the_run(tmp_path) -> None:
    from flashtap import speccheck

    path = tmp_path / "matching.toml"
    path.write_text(_matching_text(**{"Find the {word}.": "Where is the {word}?"}), encoding="utf-8")
    got = speccheck.sweep(path, 50)
    assert got["ok"], got["problems"]
    assert got["mode"] == "matching"
    assert rounds.at_level(Mode.MATCHING, 0, 3).prompt.startswith("Where is the ")
    specs.OVERRIDES.clear()
    assert rounds.at_level(Mode.MATCHING, 0, 3).prompt.startswith("Find the ")


@pytest.mark.usefixtures("no_overrides")
def test_a_sweep_finds_a_spec_that_makes_malformed_rounds_or_does_not_load(tmp_path) -> None:
    from flashtap import speccheck

    empty = tmp_path / "matching.toml"
    empty.write_text(_matching_text(**{'wrong = "No, that\'s {a}."': 'wrong = ""'}), encoding="utf-8")
    got = speccheck.sweep(empty, 20)
    assert not got["ok"]
    assert any("no feedback line" in p for p in got["problems"])
    specs.OVERRIDES.clear()
    broken = tmp_path / "x.toml"
    broken.write_text(_matching_text(**{'pool = "one_category"': 'pool = "nowhere"'}), encoding="utf-8")
    assert "does not load" in speccheck.sweep(broken, 20)["problems"][0]
    stranger = tmp_path / "y.toml"
    stranger.write_text(_matching_text(**{'mode = "matching"': 'mode = "counting"'}), encoding="utf-8")
    assert "not a kind that is built from a spec" in speccheck.sweep(stranger, 20)["problems"][0]
