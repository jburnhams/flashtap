"""A round that cannot be made does not stop the voice build, and the th round that could not is made."""

import random

from flashtap import voice
from flashtap.mechanics import InvalidRound
from flashtap.templates.domains import th_sounds


def test_a_bad_round_is_left_out() -> None:
    def broken() -> list[str]:
        raise InvalidRound("repeated options")

    assert voice._lines_of(broken, "x") == []  # pyright: ignore[reportPrivateUsage]


def test_th_sound_never_repeats_a_picture() -> None:
    for seed in range(1200):
        for top in (th_sounds.NONE, th_sounds.ONE, th_sounds.ALL):
            body = th_sounds.th_sound(random.Random(seed), th_sounds.MOST, top)
            assert len({o.picture for o in body.options}) == len(body.options)
