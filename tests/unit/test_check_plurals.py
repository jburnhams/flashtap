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


def test_answers_are_paired_by_name_and_a_mismatch_is_refused() -> None:
    names = ["cherry", "dice"]
    ok = [{"name": "dice", "plural": "dice"}, {"name": "cherry", "plural": "cherries"}]
    assert check_plurals.pair_answers(names, ok) == {"cherry": "cherries", "dice": "dice"}
    missing = [{"name": "cherry", "plural": "cherries"}]
    extra = [*ok, {"name": "grape", "plural": "grapes"}]
    repeat = [{"name": "cherry", "plural": "cherries"}, {"name": "cherry", "plural": "cherries"}]
    for bad in (missing, extra, repeat):
        try:
            check_plurals.pair_answers(names, bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")
