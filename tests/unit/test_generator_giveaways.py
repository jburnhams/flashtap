"""Rounds that could be passed without the skill, as round authoring found them."""

import random

from flashtap import content
from flashtap.templates.domains import phonics, spelling
from flashtap.templates.families import maps_cycles


def test_spare_tiles_stay_out_and_never_sound_like_the_word() -> None:
    for seed in range(200):
        plain = spelling.spell_word(random.Random(seed), 0, 3)
        body = spelling.spell_word(random.Random(seed), 0, 3, spare_tiles=2)
        takes = {t for place in body.places for t in place.takes}
        spares = [p.word for p in body.pieces if p.id not in takes]
        assert len(body.pieces) == len(plain.pieces) + 2
        assert len(spares) == 2
        assert not set(spares) & {p.word for p in body.pieces if p.id in takes}


def test_a_named_cycle_never_asks_for_a_word_of_its_own_title() -> None:
    for cycle in content.load().cycles.values():
        n = len(cycle.items)
        title = cycle.title.lower().split()
        for i in maps_cycles._untitled(cycle, True, range(n)):  # pyright: ignore[reportPrivateUsage]
            assert cycle.items[(i + 1) % n].lower() not in title


def test_the_ending_round_does_not_print_the_word() -> None:
    body = phonics.robot_end(random.Random(1), 2)
    assert body.prompt == "Is the robot right about this picture?"
