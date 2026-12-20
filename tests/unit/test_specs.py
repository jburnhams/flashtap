"""Kinds described by spec files (flashtap/specs.py): the same round as the function they replaced, and a spec that is
wrong is refused when it loads."""

import hashlib
import json
import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from flashtap import rounds, specs
from flashtap.mechanics import Mode

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/spec-parity.json"
GOLDEN = json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("mode", GOLDEN["modes"])
def test_a_spec_makes_the_round_the_function_it_replaced_made(mode: str) -> None:
    """The hashes were recorded from the hand-written builders (scripts/spec_parity.py), every step and seed."""
    for key, want in GOLDEN["hashes"][mode].items():
        level, seed = (int(x) for x in key.split(":"))
        r = rounds.at_level(Mode(mode), level, seed)
        assert hashlib.sha256(r.model_dump_json().encode()).hexdigest()[:16] == want, f"{mode} step {level} seed {seed}"


def test_every_spec_file_is_a_kind_that_uses_it() -> None:
    for mode in specs.load():
        assert mode in GOLDEN["modes"]  # a spec with no recorded rounds has no parity check
        assert getattr(rounds.TEMPLATES[Mode(mode)].build, "spec", None) is specs.load()[mode]


def _spec(**over: str) -> dict[str, str]:
    base = {
        "mode": "matching", "shape": "pick_picture", "pool": "one_category", "prompt": "Find the {word}.",
        "show": "{picture}", "success": "Yes!", "distractor": "same_category",
    }  # fmt: skip
    return base | over


def test_a_spec_that_names_something_that_does_not_exist_is_refused() -> None:
    specs.PickSpec.model_validate(_spec())
    for bad in (
        {"distractor": "nonsense"},
        {"prompt": "Find the {worde}."},
        {"pool": "everything"},
        {"shape": "clock"},
        {"colour": "x"},
        {"wrong": "No, {mate_word} is the pair."},  # only a pool with mates supplies it
        {"success": "Yes, {mate_word}."},
        {"pool": "same_start", "distractor": "random"},  # that pool chooses its own wrong tiles
    ):
        with pytest.raises(ValidationError):
            specs.PickSpec.model_validate(_spec(**bad))


@pytest.fixture
def no_overrides():
    yield
    specs.OVERRIDES.clear()


def _matching_text(**swap: str) -> str:
    text = (specs.SPEC_DIR / "matching.toml").read_text(encoding="utf-8")
    for old, new in swap.items():
        assert old in text
        text = text.replace(old, new)
    return text


@pytest.mark.usefixtures("no_overrides")
def test_a_spec_file_outside_the_repository_is_swept_and_replaces_the_kind_for_the_run(tmp_path) -> None:
    from flashtap import speccheck

    path = tmp_path / "matching.toml"
    path.write_text(_matching_text(**{"Where is the {word}?": "Find the {word}."}), encoding="utf-8")
    got = speccheck.sweep(path, 50)
    assert got["ok"], got["problems"]
    assert got["mode"] == "matching"
    assert rounds.at_level(Mode.MATCHING, 0, 3).prompt.startswith("Find the ")
    specs.OVERRIDES.clear()
    assert rounds.at_level(Mode.MATCHING, 0, 3).prompt.startswith("Where is the ")


@pytest.mark.usefixtures("no_overrides")
def test_a_sweep_finds_a_spec_that_makes_malformed_rounds_or_does_not_load(tmp_path) -> None:
    from flashtap import speccheck

    empty = tmp_path / "matching.toml"
    empty.write_text(
        _matching_text(**{'wrong = "Not quite. Listen again and have another look."': 'wrong = ""'}), encoding="utf-8"
    )
    got = speccheck.sweep(empty, 20)
    assert not got["ok"]
    assert any("no feedback line" in p for p in got["problems"])
    specs.OVERRIDES.clear()
    broken = tmp_path / "x.toml"
    broken.write_text(_matching_text(**{'pool = "one_category"': 'pool = "nowhere"'}), encoding="utf-8")
    assert "does not load" in speccheck.sweep(broken, 20)["problems"][0]
    stranger = tmp_path / "y.toml"
    stranger.write_text(_matching_text(**{'mode = "matching"': 'mode = "counting"'}), encoding="utf-8")
    assert "not a kind that is built from a spec" in speccheck.sweep(stranger, 20)["problems"][0]


def _defect(name: str, base):
    """A round of Matching made wrong in one way, to see the sweep name it."""
    a, b, *rest = base.options
    if name == "one_tile":
        return base.model_copy(update={"options": [a]})
    if name == "same_id":
        return base.model_copy(update={"options": [a, b.model_copy(update={"id": a.id}), *rest]})
    if name == "two_right":
        return base.model_copy(
            update={"options": [a.model_copy(update={"correct": True}), b.model_copy(update={"correct": True}), *rest]}
        )
    if name == "none_right":
        return base.model_copy(update={"options": [o.model_copy(update={"correct": False}) for o in base.options]})
    if name == "answer_elsewhere":
        return base.model_copy(update={"answer": "nothing"})
    if name == "same_word":
        return base.model_copy(update={"options": [a, b.model_copy(update={"word": a.word}), *rest]})
    if name == "empty_prompt":
        return base.model_copy(update={"prompt": " "})
    raise AssertionError(name)


@pytest.mark.usefixtures("no_overrides")
@pytest.mark.parametrize(
    ("defect", "said"),
    [
        ("one_tile", "fewer than two tiles"),
        ("same_id", "share an id"),
        ("two_right", "2 tiles are right"),
        ("none_right", "0 tiles are right"),
        ("answer_elsewhere", "answer is not the right tile"),
        ("same_word", "print the same word"),
        ("empty_prompt", "prompt is empty"),
    ],
)
def test_the_sweep_names_each_kind_of_malformed_round(tmp_path, monkeypatch, defect: str, said: str) -> None:
    from flashtap import speccheck

    path = tmp_path / "matching.toml"
    path.write_text(_matching_text(), encoding="utf-8")
    bad = _defect(defect, rounds.at_level(Mode.MATCHING, 0, 1))
    monkeypatch.setattr(rounds, "at_level", lambda *_a, **_k: bad)
    got = speccheck.sweep(path, 5)
    assert not got["ok"]
    assert any(said in p for p in got["problems"]), got["problems"]


@pytest.mark.usefixtures("no_overrides")
def test_a_sweep_notices_a_seed_that_makes_two_rounds_and_too_few_different_answers(tmp_path, monkeypatch) -> None:
    from flashtap import speccheck

    path = tmp_path / "matching.toml"
    path.write_text(_matching_text(), encoding="utf-8")
    calls = iter(range(10**6))
    base = rounds.at_level(Mode.MATCHING, 0, 1)
    monkeypatch.setattr(rounds, "at_level", lambda *_a, **_k: base.model_copy(update={"prompt": f"p{next(calls)}"}))
    got = speccheck.sweep(path, 100)
    assert any("two different rounds" in p for p in got["problems"])
    assert any("only 1 different answers" in p for p in got["problems"])


def test_a_spec_with_the_wrong_file_name_or_two_files_for_a_kind_or_the_wrong_wordings_is_refused(
    tmp_path, monkeypatch
) -> None:
    text = (specs.SPEC_DIR / "matching.toml").read_text(encoding="utf-8")
    (tmp_path / "other.toml").write_text(text, encoding="utf-8")
    monkeypatch.setattr(specs, "SPEC_DIR", tmp_path)
    specs.load.cache_clear()
    try:
        with pytest.raises(ValueError, match="named for its kind"):
            specs.load()
        specs.load.cache_clear()
        (tmp_path / "other.toml").unlink()
        (tmp_path / "matching.toml").write_text(text, encoding="utf-8")
        assert set(specs.load()) == {"matching"}
        specs.load.cache_clear()
        (tmp_path / "other.toml").write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match="two spec files"):
            specs.load()
    finally:
        specs.load.cache_clear()
    with pytest.raises(ValidationError, match="one wording for each"):
        specs.PickSpec.model_validate(_spec(pool="odd_start", prompt="Find it.", distractor=""))
    with pytest.raises(ValidationError, match="one wording for each"):
        specs.PickSpec.model_validate({**_spec(pool="odd_start", distractor=""), "prompt": {"given": "a", "pair": "b"}})
    with pytest.raises(ValidationError, match="needs a `distractor`"):
        specs.PickSpec.model_validate({**_spec(), "distractor": ""})


@pytest.mark.usefixtures("no_overrides")
def test_a_server_takes_spec_files_from_the_environment(tmp_path, monkeypatch) -> None:
    one, two = tmp_path / "matching.toml", tmp_path / "colours.toml"
    one.write_text(_matching_text(**{"Where is the {word}?": "Show me the {word}."}), encoding="utf-8")
    two.write_text((specs.SPEC_DIR / "colours.toml").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.delenv("FLASHTAP_SPEC_FILES", raising=False)
    assert specs.use_env() == []
    monkeypatch.setenv("FLASHTAP_SPEC_FILES", os.pathsep.join([str(one), str(two)]))
    assert sorted(specs.use_env()) == ["colours", "matching"]
    assert rounds.at_level(Mode.MATCHING, 0, 3).prompt.startswith("Show me the ")
    monkeypatch.delenv("FLASHTAP_SPEC_FILES")
    assert rounds.at_level(Mode.MATCHING, 0, 3).prompt.startswith(
        "Where is the "
    )  # dropping the variable drops the override


@pytest.mark.usefixtures("no_overrides")
def test_a_spec_file_that_is_missing_or_not_a_spec_kind_stops_the_server_at_start(tmp_path, monkeypatch) -> None:
    from flashtap import cli
    from flashtap.server import app as server_app

    monkeypatch.setattr(server_app, "main", lambda argv: None)
    monkeypatch.setenv("FLASHTAP_SPEC_FILES", str(tmp_path / "matching.toml"))
    with pytest.raises(FileNotFoundError):
        cli.main(["serve"])
    stranger = tmp_path / "counting.toml"
    stranger.write_text(_matching_text(**{'mode = "matching"': 'mode = "counting"'}), encoding="utf-8")
    monkeypatch.setenv("FLASHTAP_SPEC_FILES", str(stranger))
    with pytest.raises(ValueError, match="not a kind that is built from a spec"):
        cli.main(["serve"])


@pytest.mark.usefixtures("no_overrides")
def test_serve_applies_the_environment_before_starting_and_the_voice_lines_depend_on_it(tmp_path, monkeypatch) -> None:
    from flashtap import cli, voice
    from flashtap.server import app as server_app

    path = tmp_path / "matching.toml"
    path.write_text(_matching_text(**{"Where is the {word}?": "Show me the {word}."}), encoding="utf-8")
    seen: list[str] = []
    monkeypatch.setattr(server_app, "main", lambda argv: seen.append(rounds.at_level(Mode.MATCHING, 0, 3).prompt))
    monkeypatch.setenv("FLASHTAP_SPEC_FILES", str(path))
    assert cli.main(["serve"]) == 0
    assert seen[0].startswith("Show me the ")
    voice.fingerprint.cache_clear()
    with_spec = voice.fingerprint()
    monkeypatch.delenv("FLASHTAP_SPEC_FILES")
    voice.fingerprint.cache_clear()
    assert voice.fingerprint() != with_spec
    voice.fingerprint.cache_clear()


def test_a_kind_that_draws_words_by_category_gets_its_dossier_and_a_word_table_and_no_more(tmp_path) -> None:
    from flashtap import cli, kitsources

    got = {s["name"]: s for s in kitsources.sources(Mode.MATCHING)}
    assert list(got) == ["kind-dossier", "word-table"]
    assert json.loads(got["kind-dossier"]["text"])["mode"] == "matching"
    table = got["word-table"]["text"]
    assert "| cat | noto:cat | animals | 0 | a starting word |" in table
    assert "| chicken | noto:rooster | animals | 0 | a starting word | rooster |" in table
    assert "shapes" not in table  # never a word these kinds draw
    top = max(int(lv["top"] or 0) for lv in json.loads(got["kind-dossier"]["text"])["levels"])
    assert f"| {top + 1} |" not in table  # nothing above the highest level its steps open
    assert cli.main(["kinds", "sources", "matching", "--out", str(tmp_path)]) == 0
    assert [s["name"] for s in json.loads((tmp_path / "sources.json").read_text(encoding="utf-8"))] == [
        "kind-dossier",
        "word-table",
    ]


def test_a_kind_that_draws_no_words_by_category_gets_only_its_dossier(tmp_path) -> None:
    from flashtap import kitsources

    assert [s["name"] for s in kitsources.sources(Mode.LETTERS)] == ["kind-dossier"]


@pytest.mark.usefixtures("no_overrides")
def test_sources_take_a_spec_file_and_refuse_a_kind_that_does_not_exist(tmp_path, capsys) -> None:
    from flashtap import cli

    spec = tmp_path / "matching.toml"
    spec.write_text(Path("src/flashtap/specs/matching.toml").read_text(encoding="utf-8"), encoding="utf-8")
    assert cli.main(["kinds", "sources", "matching", "--spec", str(spec), "--out", str(tmp_path / "o")]) == 0
    assert cli.main(["kinds", "sources", "nonsense", "--out", str(tmp_path / "p")]) == 2
    assert "flashtap kinds:" in capsys.readouterr().err


def _checkout(tmp_path: Path, version: int = 3) -> Path:
    (tmp_path / "src/flashtap/specs").mkdir(parents=True)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "src/flashtap/specs/matching.toml").write_text("old", encoding="utf-8")
    (tmp_path / "src/flashtap/rounds.py").write_text(
        f"A = (\n    Template(\n        Mode.MATCHING, {version}, Mechanic.SELECT_ONE, 'Matching',\n    ),\n    Template(Mode.COUNTING, 2, M),\n)\n",
        encoding="utf-8",
    )
    (tmp_path / "scripts/spec_parity.py").write_text(
        "import os, sys, pathlib\npathlib.Path('recorded').write_text(sys.argv[1] + ' ' + os.environ['PYTHONPATH'])\n",
        encoding="utf-8",
    )
    return tmp_path


@pytest.mark.usefixtures("no_overrides")
def test_adopting_a_spec_copies_it_raises_only_that_kinds_version_and_records_parity(tmp_path) -> None:
    from flashtap import adopt

    root = _checkout(tmp_path / "repo")
    new = Path("src/flashtap/specs/matching.toml").read_text(encoding="utf-8")
    spec = tmp_path / "matching.toml"
    spec.write_text(new.replace("Where is the {word}?", "Find the {word}."), encoding="utf-8")
    said = adopt.adopt(spec, root, seeds=20)
    assert said == "matching: spec replaced, template version 3 -> 4, parity re-recorded"
    assert "Find the {word}." in (root / "src/flashtap/specs/matching.toml").read_text(encoding="utf-8")
    rounds_py = (root / "src/flashtap/rounds.py").read_text(encoding="utf-8")
    assert "Mode.MATCHING, 4," in rounds_py
    assert "Mode.COUNTING, 2," in rounds_py  # another kind's version is not touched
    # the hashes are made from the checkout's own src, first on the path
    assert (root / "recorded").read_text(encoding="utf-8").startswith(f"matching {root / 'src'}")


@pytest.mark.usefixtures("no_overrides")
def test_a_spec_that_fails_the_sweep_or_has_no_place_in_the_checkout_is_not_adopted(tmp_path) -> None:
    from flashtap import adopt

    good = Path("src/flashtap/specs/matching.toml").read_text(encoding="utf-8")
    bad = tmp_path / "matching.toml"
    bad.write_text(
        good.replace('wrong = "Not quite. Listen again and have another look."', 'wrong = ""'), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="does not pass the sweep"):
        adopt.adopt(bad, _checkout(tmp_path / "a"), seeds=20)
    ok = tmp_path / "ok.toml"
    ok.write_text(good, encoding="utf-8")
    empty = tmp_path / "b"
    empty.mkdir()
    with pytest.raises(ValueError, match="only a kind built from a spec"):
        adopt.adopt(ok, empty, seeds=20)
    nothing = _checkout(tmp_path / "c")
    (nothing / "src/flashtap/rounds.py").write_text("x = 1", encoding="utf-8")
    with pytest.raises(ValueError, match=r"no template for Mode\.MATCHING"):
        adopt.adopt(ok, nothing, seeds=20)
    failing = _checkout(tmp_path / "d")
    (failing / "scripts/spec_parity.py").write_text("raise SystemExit(3)", encoding="utf-8")
    with pytest.raises(ValueError, match="parity hashes could not be re-recorded"):
        adopt.adopt(ok, failing, seeds=20)
    # nothing is left half adopted: the spec and the version are as they were
    assert (failing / "src/flashtap/specs/matching.toml").read_text(encoding="utf-8") == "old"
    assert "Mode.MATCHING, 3," in (failing / "src/flashtap/rounds.py").read_text(encoding="utf-8")


@pytest.mark.usefixtures("no_overrides")
def test_the_adopt_command_reports_a_problem_and_adopts(tmp_path, capsys) -> None:
    from flashtap import cli

    root = _checkout(tmp_path / "repo")
    ok = tmp_path / "ok.toml"
    ok.write_text(Path("src/flashtap/specs/matching.toml").read_text(encoding="utf-8"), encoding="utf-8")
    assert cli.main(["kinds", "adopt", "--spec", str(ok), "--root", str(root), "--seeds", "20"]) == 0
    assert "template version 3 -> 4" in capsys.readouterr().out
    assert cli.main(["kinds", "adopt", "--spec", str(ok), "--root", str(tmp_path / "missing")]) == 2
    assert "flashtap kinds:" in capsys.readouterr().err


def test_a_picture_that_goes_by_another_words_name_is_never_on_a_board_with_it() -> None:
    import random

    from flashtap import lexicon

    ws = lexicon.words()
    boat = next(t for t in ws.at(None) if t.word == "boat")
    ship = next(t for t in ws.at(None) if t.word == "ship")
    assert boat.confusable(ship)
    assert ship.confusable(boat)
    assert not boat.confusable(boat)
    pool = tuple(t for t in ws.at(None) if t.category == boat.category)
    for seed in range(300):
        shown = specs.pick(random.Random(seed), pool, ship, 3, "same_category")
        assert not {t.word for t, _ in shown} >= {"boat", "ship"}


def test_a_confusable_tile_is_kept_when_no_other_would_fill_the_board() -> None:
    import random

    from flashtap import lexicon

    ws = lexicon.words()
    boat = next(t for t in ws.at(None) if t.word == "boat")
    ship = next(t for t in ws.at(None) if t.word == "ship")
    shown = specs.pick(random.Random(1), (boat, ship), ship, 2, "same_category")
    assert {t.word for t, _ in shown} == {"boat", "ship"}


def test_every_spec_says_how_its_pictures_names_are_met_and_the_kit_passes_it_on() -> None:
    from flashtap import reviewkit

    assert {m: s.names for m, s in specs.load().items()} == {
        "matching": "told", "hear_find": "told", "colours": "told", "shapes": "told",
        "letters": "inferred", "same_sound": "inferred", "same_start": "inferred", "odd_start": "inferred",
        "same_picture": "unnamed", "same_colour": "unnamed", "same_shape": "unnamed",
    }  # fmt: skip
    assert reviewkit._names(Mode.HEAR_FIND) == "told"
    assert reviewkit._names(Mode.COUNTING) is None


def test_a_spec_with_an_unknown_names_rule_is_refused() -> None:
    with pytest.raises(ValidationError):
        specs.PickSpec(
            mode="matching",
            shape="pick_picture",
            pool="one_category",
            prompt="x",
            show="",
            success="y",
            names="guessed",
        )


def test_confusable_words_are_symmetric_and_keep_each_others_first_sounds() -> None:
    from flashtap import content, lexicon

    r = content.load()
    assert r.confusable_ids(r.words["ship"]) == ("boat",)  # named on the boat only
    assert r.confusable_ids(r.words["boat"]) == ("ship",)
    ws = {t.id: t for t in lexicon.words().at(None)}
    assert ws["boat"].confusable(ws["ship"])
    assert ws["ship"].confusable(ws["boat"])
    assert ws["boat"].ambiguous  # a boat could be taken for a ship: b or sh
    assert ws["ship"].ambiguous
