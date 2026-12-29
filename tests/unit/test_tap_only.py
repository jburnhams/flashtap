import pytest
from sqlalchemy.orm import Session

from flashtap import kindstatus
from flashtap.mechanics import Mode
from flashtap.templates import tap_only


def spec(ref: str, *params: dict[str, object]) -> dict[str, object]:
    return {"generator": {"ref": ref, "params": {}}, "steps": [{"params": p} for p in params or ({},)]}


@pytest.mark.parametrize(
    "bad",
    [
        spec("flashtap.beat_tap"),
        spec("strata.maths.ruler"),
        spec("strata.maths.spoken_answer"),
        spec("strata.maths.rubric_marker", {"turns": [{"rubric": {"input": "speech"}}]}),
        spec("strata.maths.value_entry", {"kind": "number_words"}),
        spec("strata.maths.measure_compare", {"task": "measure"}),
        spec("strata.maths.pen_canvas", {"task": "colour"}, {"task": "select"}),
        spec("strata.maths.pen_canvas", {}),
        spec("strata.maths.pen_canvas", {"one_of": [{"authored": {"tasks": [{"type": "trace"}]}}]}),
    ],
)
def test_refuses_what_is_not_tapping(bad: dict[str, object]) -> None:
    assert [i.code for i in tap_only.issues(bad)][:1] == ["NOT_TAP_ONLY"]


@pytest.mark.parametrize(
    "good",
    [
        spec("flashtap.pool_pick"),
        spec("strata.maths.value_entry", {"kind": "number"}),
        spec("strata.maths.pen_canvas", {"task": "join"}),
        spec("strata.maths.pen_canvas", {"one_of": [{"authored": {"tasks": [{"type": "clusters"}]}}]}),
        spec("strata.maths.measure_compare", {"task": "order"}),
    ],
)
def test_allows_tapping(good: dict[str, object]) -> None:
    assert tap_only.issues(good) == []


def test_tap_the_beat_is_not_put_live(db_session: Session) -> None:
    with pytest.raises(ValueError, match="tap only"):
        kindstatus.set_status(db_session, [Mode.TAP_BEAT], "live")


def test_seeding_keeps_tap_the_beat_a_draft(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(kindstatus, "_rights", lambda _db: {m.value: 99 for m in Mode})
    kindstatus.seed(db_session, 1)
    assert "tap_beat" not in (kindstatus.live_modes(db_session) or [])
