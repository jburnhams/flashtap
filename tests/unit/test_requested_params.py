"""Params the authoring agents asked for on existing generators."""

import random

import pytest
from pydantic import ValidationError
from strata_python.templates import Step, VerificationContext, Wording

from flashtap.templates import default_registry
from flashtap.templates.domains import dates


def _build(ref: str, params: dict[str, object], seed: int, choices: int = 3):
    gen = default_registry().get(ref, 1)
    step = Step(label="s", scaffolding="independent", choices=choices)
    return gen.generate(
        VerificationContext(),
        gen.ParamsModel.model_validate(params),
        gen.DataModel(),
        Wording(),
        step,
        random.Random(seed),
    )


def test_a_sound_round_can_ask_only_some_letters_of_its_group() -> None:
    params = {"group": "diphthong", "graphemes": ["ow"]}
    for seed in range(30):
        assert _build("flashtap.phonics_group", params, seed, 4).answer == "g_ow"


def test_the_robot_can_be_heard_without_the_word_on_screen() -> None:
    for seed in range(30):
        built = _build("flashtap.phonics_robot", {"variant": "robot_talk", "unseen": True}, seed, 2)
        assert built.prompt == "Is the robot right? Listen."
        assert not built.pictures
        assert (built.stimulus or {}).get("show") == "\U0001f50a"


@pytest.mark.parametrize("mode", ["missing_day", "missing_month"])
def test_wrong_names_can_all_come_from_outside_the_run(mode: str) -> None:
    for seed in range(60):
        built = _build("flashtap.dates", {"mode": mode, "outside": True}, seed, 4)
        run = {w for w in (built.stimulus or {})["run"] if w != "?"}
        offered = {o.word for o in built.options}
        assert len(offered) == 4
        assert not offered & run
        assert offered <= set(dates.DAYS if mode == "missing_day" else dates.MONTHS)


@pytest.mark.parametrize(
    ("ref", "params"),
    [
        ("flashtap.phonics_group", {"group": "diphthong", "graphemes": ["ai"]}),
        ("flashtap.phonics_group", {"group": "diphthong", "graphemes": ["ow"], "robot": True}),
        ("flashtap.phonics_robot", {"variant": "robot_end", "unseen": True}),
        ("flashtap.dates", {"mode": "tomorrow", "outside": True}),
    ],
)
def test_a_param_that_does_not_fit_is_refused(ref: str, params: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        default_registry().get(ref, 1).ParamsModel.model_validate(params)


def test_more_tiles_than_there_are_names_outside_the_run_is_an_error() -> None:
    with pytest.raises(ValueError, match="4 choices or fewer"):
        _build("flashtap.dates", {"mode": "missing_day", "outside": True}, 0, 5)
    assert len(_build("flashtap.dates", {"mode": "missing_month", "outside": True}, 0, 9).options) == 9
    with pytest.raises(ValueError, match="9 choices or fewer"):
        _build("flashtap.dates", {"mode": "missing_month", "outside": True}, 0, 10)


def test_a_month_run_past_december_shows_no_numbers() -> None:
    wrapped = 0
    for mode in ("months", "missing_month"):
        for seed in range(200):
            built = _build("flashtap.dates", {"mode": mode, "cue": dates.CUE_NUMBER}, seed)
            stimulus = built.stimulus or {}
            named = [p.word for p in built.pieces] or [w for w in stimulus["run"] if w != "?"]
            at = {dates.MONTHS.index(w) for w in named}
            if {0, 11} <= at:
                wrapped += 1
                assert not stimulus.get("captions")  # where the month numbers go
                assert not any(c.isdigit() for p in built.pieces for c in str(p.picture or ""))
    assert wrapped
