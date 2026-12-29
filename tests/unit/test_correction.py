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
    fitted, why = correction.make(rows(300), AT)
    assert fitted is not None
    assert fitted.loss < fitted.engine_loss
    assert "better than the engine" in why
    assert fitted.predict(0.3, [True], [True]) > 0.7
    correction.write(fitted, tmp_path)
    assert correction.read(tmp_path) == fitted
    assert correction.make(rows(300), AT, fitted) == (None, f"no better than {fitted.id}")


def test_no_correction_from_too_little_or_from_an_engine_already_right() -> None:
    assert correction.make(rows(10), AT)[0] is None
    good = [Answer(AT + timedelta(minutes=i), 0.999999 if i % 2 else 0.000001, (), (), bool(i % 2)) for i in range(300)]
    fitted, why = correction.make(good, AT)
    assert fitted is None
    assert why.startswith("no better than the engine")


def test_a_file_that_cannot_be_used_reads_as_none(tmp_path: Path) -> None:
    assert correction.read(tmp_path) is None
    old = Correction(id="x", base=0.5, weights=[1.0], rows=1, loss=0.1, engine_loss=0.2)
    correction.write(old, tmp_path)
    assert correction.read(tmp_path) is None


def test_refit_says_why_nothing_was_written(tmp_path: Path) -> None:
    assert correction.refit({}, tmp_path, AT) == "kept as before: 0 answers, 200 needed"
