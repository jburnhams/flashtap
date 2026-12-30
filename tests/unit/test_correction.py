"""correction.py: recent form correcting the engine's chance of a right answer, kept only when it predicts better."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from flashtap.engine import correction
from flashtap.engine.correction import Answer, Correction

AT = datetime(2026, 1, 1, tzinfo=UTC)


def rows(n: int, p_right: float = 0.3) -> list[Answer]:
    """A learner nearly always right, whom the engine rates low."""
    return [Answer(AT + timedelta(minutes=i), p_right, (True,), (True,), i % 10 != 0) for i in range(n)]


def test_a_correction_that_predicts_better_is_kept_and_read_back(tmp_path: Path) -> None:
    fitted, why, stale = correction.make(rows(300), AT)
    assert fitted is not None
    assert not stale
    assert fitted.loss < fitted.engine_loss
    assert "better than the engine" in why
    assert fitted.predict(0.3, [True], [True]) > 0.7
    correction.write(fitted, tmp_path)
    assert correction.read(tmp_path) == fitted
    assert correction.make(rows(300), AT, fitted) == (None, f"no better than {fitted.id}", False)


def test_recent_form_changes_the_prediction() -> None:
    # Right after a right answer, wrong after a wrong one, in runs of ten: only the history can tell them apart.
    runs = [
        Answer(AT + timedelta(minutes=i), 0.5, (i // 10 % 2 == 0,) * 6, (i // 10 % 2 == 0,) * 6, i // 10 % 2 == 0)
        for i in range(400)
    ]
    fitted, _, _ = correction.make(runs, AT)
    assert fitted is not None
    assert fitted.predict(0.5, [True] * 6, [True] * 6) > 0.8 > 0.2 > fitted.predict(0.5, [False] * 6, [False] * 6)


def test_training_settles_where_full_newton_steps_would_swing() -> None:
    swing = [Answer(AT + timedelta(minutes=i), 0.9, (i % 2 == 0,), (i % 2 == 0,), i % 2 == 0) for i in range(300)]
    fitted, _, _ = correction.make(swing, AT)
    assert fitted is not None
    assert fitted.loss < 0.7


def test_no_correction_from_too_little_or_from_an_engine_already_right() -> None:
    assert correction.make(rows(10), AT)[0] is None
    good = [Answer(AT + timedelta(minutes=i), 0.999999 if i % 2 else 0.000001, (), (), bool(i % 2)) for i in range(300)]
    kept = Correction(id="old", at=AT, base=0.5, weights=[3, 0, 0, 0, 0], rows=1, loss=0.1, engine_loss=0.2)
    fitted, why, stale = correction.make(good, AT, kept)
    assert fitted is None
    assert why.startswith("no better than the engine")
    assert stale  # the kept one is beaten by the engine too


def test_a_file_that_cannot_be_used_reads_as_none(tmp_path: Path) -> None:
    assert correction.read(tmp_path) is None
    old = Correction(id="x", at=AT, base=0.5, weights=[1.0], rows=1, loss=0.1, engine_loss=0.2)
    correction.write(old, tmp_path)
    assert correction.read(tmp_path) is None
    (tmp_path / correction.PATH).write_text(old.model_dump_json().replace("[1.0]", "[NaN,1,0,0,0]"))
    assert correction.read(tmp_path) is None


def test_refit_drops_a_kept_correction_the_engine_beats(tmp_path: Path, monkeypatch) -> None:
    good = [Answer(AT + timedelta(minutes=i), 0.999999 if i % 2 else 0.000001, (), (), bool(i % 2)) for i in range(300)]
    monkeypatch.setattr(correction, "answers", lambda db: good)
    assert correction.refit(None, tmp_path, AT).startswith("kept as before")  # pyright: ignore[reportArgumentType]
    kept = Correction(id="old", at=AT, base=0.5, weights=[3, 0, 0, 0, 0], rows=1, loss=0.1, engine_loss=0.2)
    correction.write(kept, tmp_path)
    assert correction.refit(None, tmp_path, AT).startswith("dropped")  # pyright: ignore[reportArgumentType]
    assert correction.read(tmp_path) is None


def test_a_new_fit_that_does_not_beat_the_kept_one_is_not_taken() -> None:
    fitted, _, _ = correction.make(rows(300), AT)
    assert fitted is not None
    sharper = fitted.model_copy(update={"weights": [2.197, 0, 0, 0, 0]})  # nine in ten, as the learner is
    assert correction.make(rows(300), AT, sharper)[0] is None
