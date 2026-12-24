"""A 24-hour time read back to its a.m. or p.m. time."""

import random

from flashtap.templates.families import charts_dates_timekeeping as timekeeping


def test_a_24_hour_time_is_read_back_to_am_or_pm() -> None:
    params = timekeeping.TimekeepingParams(mode="twenty_four", back=True)
    for seed in range(100):
        built = timekeeping._back_from_twenty_four(  # pyright: ignore[reportPrivateUsage]
            random.Random(seed), params, (20, 15), 3
        )
        words = [o.word for o in built.options]
        assert built.prompt == "Which time is 20:15?"
        assert len(set(words)) == 3
        assert "8:15 pm" in words
        assert [o.word for o in built.options if o.correct] == ["8:15 pm"]
