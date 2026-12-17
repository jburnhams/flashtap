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
