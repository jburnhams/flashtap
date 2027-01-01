"""The rounds where things are put in places (`templates/domains/place.py`)."""

import random

from flashtap.templates.domains import place


def test_a_first_colour_box_asks_for_one_shape():
    for seed in range(60):
        body = place.colour_box(random.Random(seed), 5, seed % 2)  # 0 is read as 1: a round has something to find
        assert len(body.places[0].takes) == 1
        assert body.say.startswith("Put the ")
        assert body.say.endswith(" shape in the box.")
        assert len(place.colour_box(random.Random(seed), 5, 2).places[0].takes) <= 2
