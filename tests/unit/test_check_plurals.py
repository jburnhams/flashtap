import importlib.util
from pathlib import Path

# tools/ is not a package; load the module by path so its pure helper can be tested without the model service.
_spec = importlib.util.spec_from_file_location(
    "check_plurals", Path(__file__).resolve().parents[2] / "tools/check_plurals.py"
)
if _spec is None or _spec.loader is None:
    raise ImportError("tools/check_plurals.py cannot be loaded")
check_plurals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_plurals)


def test_plurals_agree_ignoring_case_and_spacing() -> None:
    assert check_plurals.agrees("cherries", " Cherries ")
    assert check_plurals.agrees("mice", "mice")


def test_a_different_plural_disagrees() -> None:
    assert not check_plurals.agrees("mouses", "mice")
    assert not check_plurals.agrees("dice", "dices")


def test_a_word_the_model_cannot_place_never_agrees() -> None:
    assert not check_plurals.compare("cherries", "not_a_noun", "")
    assert not check_plurals.compare("cherries", "unknown", "")
    assert check_plurals.compare("cherries", "noun", "cherries")
    assert not check_plurals.compare("cherries", "noun", "berries")


def test_answers_are_paired_by_name_and_a_mismatch_is_refused() -> None:
    names = ["cherry", "dice"]
    ok = [
        {"name": "dice", "kind": "noun", "plural": "dice"},
        {"name": "cherry", "kind": "unknown", "plural": ""},
    ]
    assert check_plurals.pair_answers(names, ok) == {"cherry": ("unknown", ""), "dice": ("noun", "dice")}
    missing = [{"name": "cherry", "kind": "noun", "plural": "cherries"}]
    extra = [*ok, {"name": "grape", "kind": "noun", "plural": "grapes"}]
    repeat = [
        {"name": "cherry", "kind": "noun", "plural": "cherries"},
        {"name": "cherry", "kind": "noun", "plural": "cherries"},
    ]
    blank = [{"name": "cherry", "kind": "noun", "plural": ""}, {"name": "dice", "kind": "noun", "plural": "dice"}]
    for bad in (missing, extra, repeat, blank):
        try:
            check_plurals.pair_answers(names, bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")


def test_the_locked_client_has_the_calls_the_checker_uses() -> None:
    # strata-python 0.2.29 (uv.lock) has no `poll`; the checker reads a job with `request`. A missing name fails here.
    from strata_python.clients import models

    for name in ("request", "submit_many", "JobFailed"):
        assert hasattr(models, name), name


def test_a_job_is_read_once_and_a_failed_job_raises(monkeypatch) -> None:
    import pytest
    from strata_python.clients import models

    rows = {
        1: {"status": "queued"},
        2: {"status": "done", "result": {"json": {"plurals": []}}},
        3: {"status": "failed", "error": "model refused"},
    }

    def fake_request(method: str, path: str, *args: object, **kwargs: object) -> dict:
        return rows[int(path.removeprefix("/api/jobs/").split("?")[0])]

    monkeypatch.setattr(models, "request", fake_request)
    assert check_plurals.job_result(1) is None
    assert check_plurals.job_result(2) == {"json": {"plurals": []}}
    with pytest.raises(models.JobFailed, match="model refused"):
        check_plurals.job_result(3)


def test_a_saved_row_stays_current_after_its_plural_is_accepted() -> None:
    row = {"name": "game die", "plural": "game dies", "accepted_plural": "dice"}
    for title_plural in ("game dies", "dice"):
        assert check_plurals.still_current(row, {"name": "game die", "title_plural": title_plural})
    assert not check_plurals.still_current(row, {"name": "game die", "title_plural": "cubes"})
    assert not check_plurals.still_current(row, {"name": "die", "title_plural": "dice"})


def test_a_new_first_check_answer_keeps_what_later_stages_put_on_the_row() -> None:
    rows = [{"id": "x", "name": "mask", "plural": "masks", "title_by": "owner"}]
    check_plurals.put_row(rows, {"id": "x", "name": "mask", "plural": "theatre masks"})
    assert rows == [{"id": "x", "name": "mask", "plural": "theatre masks", "title_by": "owner"}]
    check_plurals.put_row(rows, {"id": "x", "name": "face", "plural": "faces"})
    check_plurals.put_row(rows, {"id": "y", "name": "cat", "plural": "cats"})
    assert rows == [{"id": "x", "name": "face", "plural": "faces"}, {"id": "y", "name": "cat", "plural": "cats"}]
