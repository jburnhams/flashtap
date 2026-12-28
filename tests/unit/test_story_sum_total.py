"""A story that says the total is not one to ask "how many altogether" about."""

import random
from types import SimpleNamespace
from typing import Any

import pytest
from strata_python.stories.rounds import CannotBuild

from flashtap.templates.families import overlays


@pytest.mark.parametrize(("counts", "asked"), [((3, 4), True), ((3, 4, 7), False)])
def test_a_stated_total_is_not_asked_for(monkeypatch: pytest.MonkeyPatch, counts: tuple[int, ...], asked: bool) -> None:
    story: Any = SimpleNamespace(
        entities=(), quantities=[SimpleNamespace(kind="count", value=float(v)) for v in counts]
    )
    item = SimpleNamespace(prompt="How many acorns altogether?", key=7)
    monkeypatch.setattr(overlays, "sum_item", lambda story, *, seed: item)

    if asked:
        assert overlays._sum(story, random.Random(0), 3) is item  # pyright: ignore[reportPrivateUsage]
    else:
        with pytest.raises(CannotBuild):
            overlays._sum(story, random.Random(0), 3)  # pyright: ignore[reportPrivateUsage]
