"""A story that says the total is not one to ask "how many altogether" about."""

import random
from types import SimpleNamespace
from typing import Any

import pytest
from strata_python.stories.rounds import CannotBuild

from flashtap.templates.families import overlays


def _count(entity: str, value: int) -> SimpleNamespace:
    return SimpleNamespace(kind="count", entity=entity, value=float(value))


@pytest.mark.parametrize(("third", "asked"), [(None, True), (_count("leaf", 7), True), (_count("acorn", 7), False)])
def test_a_stated_total_of_the_thing_added_is_not_asked_for(
    monkeypatch: pytest.MonkeyPatch, third: SimpleNamespace | None, asked: bool
) -> None:
    parts = [_count("acorn", 3), _count("acorn", 4)]
    story: Any = SimpleNamespace(entities=(), quantities=[*parts, *([third] if third else [])])
    item = SimpleNamespace(prompt="How many acorns altogether?", key=7)
    monkeypatch.setattr(overlays, "sum_item", lambda story, *, seed: item)
    monkeypatch.setattr(overlays, "_sum_pair", lambda story: (parts[0], parts[1]))

    if asked:
        assert overlays._sum(story, random.Random(0), 3) is item  # pyright: ignore[reportPrivateUsage]
    else:
        with pytest.raises(CannotBuild):
            overlays._sum(story, random.Random(0), 3)  # pyright: ignore[reportPrivateUsage]
