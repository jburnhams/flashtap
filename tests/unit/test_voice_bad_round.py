"""A round that cannot be made does not stop the voice build, and the th round that could not is made."""

import random

import pytest

from flashtap import rounds, voice
from flashtap.mechanics import InvalidRound
from flashtap.templates import native_body
from flashtap.templates.domains import th_sounds
from tests import _synthetic as syn


def test_a_bad_round_is_left_out() -> None:
    def broken() -> list[str]:
        raise InvalidRound("repeated options")

    assert voice._lines_of(broken, "x") is None  # pyright: ignore[reportPrivateUsage]


def test_a_sweep_goes_on_after_a_bad_seed(monkeypatch: pytest.MonkeyPatch) -> None:
    mode = rounds.Mode.BONDS_5
    real = rounds.generate

    def first_seed_broken(m: rounds.Mode, choices: int, seed: int) -> rounds.Round:
        if seed == 0:
            raise InvalidRound("repeated options")
        return real(m, choices, seed)

    with native_body.use_template_specs(syn.synthetic_templates_for_modes([mode])):
        monkeypatch.setattr(rounds, "generate", first_seed_broken)
        said = voice._sweep_kind(mode, [0, 1], [])  # pyright: ignore[reportPrivateUsage]
        assert set(voice.round_lines(real(mode, rounds.MIN_CHOICES, 1))) <= said


def test_th_sound_never_repeats_a_picture() -> None:
    for seed in range(1200):
        for top in (th_sounds.NONE, th_sounds.ONE, th_sounds.ALL):
            body = th_sounds.th_sound(random.Random(seed), th_sounds.MOST, top)
            assert len({o.picture for o in body.options}) == len(body.options)
