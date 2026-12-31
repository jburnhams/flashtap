"""How a round was tapped, and the rushed mark read from it (src/flashtap/learners/taps.py)."""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from flashtap.learners import store
from flashtap.learners.models import Attempt
from flashtap.learners.taps import (
    RUSHED_FIRST_MS,
    RUSHED_SHUT,
    Tap,
    TapSummary,
    first_after_open,
    read,
    rushed,
    rushed_days,
    sitting_rushed,
)
from flashtap.mechanics import Mode
from tests.unit.test_learners import T0, attempt


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(syn.synthetic_templates_for_modes([Mode.COUNTING])):
        yield


@pytest.fixture
def fox(db_session: Session) -> str:
    return store.add_learner(db_session, "Fox", at=T0).id


def summary(*, shut: int = 0, opened: int | None = 1000, first: int | None = 4000) -> TapSummary:
    taps = [] if first is None else [Tap(at=first, tile="a")]
    return TapSummary(shut=shut, opened=opened, taps=taps, pointer="touch")


def test_the_first_tap_is_timed_from_the_board_opening() -> None:
    assert first_after_open(summary(opened=1000, first=4000)) == 3000
    assert first_after_open(summary(opened=None)) is None  # a board that never said it opened
    assert first_after_open(summary(first=None)) is None  # no tile tapped
    assert first_after_open(summary(opened=5000, first=4000)) == 0  # clocks that disagree never give a time before 0


def test_a_rushed_answer_is_shut_taps_or_a_miss_at_once() -> None:
    quick = summary(opened=1000, first=1000 + RUSHED_FIRST_MS - 1)
    assert rushed(quick, first_correct=False)
    assert not rushed(quick, first_correct=True)  # fast and right is knowing it
    assert not rushed(summary(opened=1000, first=1000 + RUSHED_FIRST_MS), first_correct=False)
    assert rushed(summary(shut=RUSHED_SHUT), first_correct=True)  # tapping until something happens, right or not
    assert not rushed(summary(shut=RUSHED_SHUT - 1), first_correct=True)
    assert not rushed(None, first_correct=False)  # nothing kept says nothing


def test_a_sitting_is_rushed_when_enough_of_its_answers_are() -> None:
    hurried = (summary(shut=5).model_dump(), True)
    calm = (summary().model_dump(), True)
    silent = (None, False)
    assert not sitting_rushed([hurried, hurried, calm])  # two is not a habit
    assert sitting_rushed([hurried] * 3 + [calm] * 6 + [silent] * 20)  # a third of those that say
    assert not sitting_rushed([hurried] * 3 + [calm] * 7)
    assert not sitting_rushed([silent] * 5)


def test_a_sitting_past_midnight_is_judged_whole_and_counted_where_it_began() -> None:
    hurried = summary(shut=5).model_dump()
    eve, new = date(2026, 12, 31), date(2027, 1, 1)
    played = [("s1", eve, hurried, True), ("s1", eve, hurried, True), ("s1", new, hurried, True)]
    assert rushed_days(played) == {eve: 1}
    assert rushed_days([*played[:2], ("s2", new, hurried, True)]) == {}  # two sittings, neither with three


def test_a_tile_id_of_any_length_a_round_serves_is_kept() -> None:
    assert Tap(at=0, tile="x" * 256).tile == "x" * 256
    assert Tap(at=0, tile="x" * 255 + "\U0001f600").tile.endswith("\U0001f600")  # counted by whole characters
    with pytest.raises(ValidationError):
        Tap(at=0, tile="x" * 257)  # the board cuts an id at 256, so this is never a real round's


def test_a_summary_past_its_bounds_is_refused() -> None:
    with pytest.raises(ValidationError):
        TapSummary(shut=-1)
    with pytest.raises(ValidationError):
        TapSummary(taps=[Tap(at=1, tile="a")] * 51)
    with pytest.raises(ValidationError):
        TapSummary.model_validate({"pointer": "trackball"})


def test_the_summary_is_stored_with_the_answer_and_is_no_part_of_what_the_answer_is(
    db_session: Session, fox: str
) -> None:
    a = attempt(fox, right=False).model_copy(update={"taps": summary(shut=3, opened=800, first=1200)})
    store.record(db_session, a)
    kept = db_session.get(Attempt, a.event_id)
    assert kept is not None
    assert read(kept.taps) == a.taps
    assert rushed(read(kept.taps), kept.first_correct)
    assert read(store.events(db_session, fox)[0].taps) == a.taps  # and so it is in a learner's export
    # The same answer sent again without its taps is the same event: the summary describes it, it is not it.
    assert store.record(db_session, a.model_copy(update={"taps": None})).duplicate
    plain = attempt(fox, seed=2)
    store.record(db_session, plain)
    assert db_session.get(Attempt, plain.event_id).taps is None  # type: ignore[union-attr]
    assert read(None) is None
