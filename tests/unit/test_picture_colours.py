"""The colours of the picture words: copied from strata-etch, and the round that asks for a real thing by its colour."""

import json
import random
import urllib.error
from collections import Counter
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from strata_python.clients.etch import EtchClient, Rejected, Unavailable
from strata_python.templates import Step, Wording, verify_template

from flashtap import cli, distractors, lexicon, picturecolours
from flashtap.pictures import library as picture_library
from flashtap.player import sync
from flashtap.templates import build_verification_context, default_registry, pool_pick
from tests import _synthetic as syn

WORDING = Wording(
    prompt="Which one is {colour}?", success="Yes! That one is {colour}.", wrong="That one is {colour}. Look again."
)


def etch_app(shows: dict[str, dict[str, str] | None], status: int = 404) -> FastAPI:
    app = FastAPI()

    @app.get("/api/v1/sources/{ref:path}/meta")
    def meta(ref: str) -> dict[str, object]:
        if ref not in shows:
            raise HTTPException(status, "none")
        return {"picture_id": 1, "name": ref, "look": "noto", "svg_sha256": "x", "shows": shows[ref]}

    return app


def test_fetch_keeps_only_recorded_colours(live_app, tmp_path: Path) -> None:
    path = tmp_path / "colours.json"
    shows = {"noto:frog": {"colour": "green", "state": "whole"}, "noto:cat": None, "noto:dog": {"doing": "sitting"}}
    with live_app(etch_app(shows)) as base:
        client = EtchClient(base)
        assert picturecolours.fetch(client, ["noto:gone", *shows], path) == {"noto:frog": "green"}
    assert json.loads(path.read_text(encoding="utf-8"))["colours"] == {"noto:frog": "green"}


def test_fetch_invalidates_askable_cache(live_app, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "colours.json"
    path.write_text(json.dumps({"colours": {"noto:apple": "red"}}), encoding="utf-8")
    monkeypatch.setattr(picturecolours, "PATH", path)
    monkeypatch.setattr(picturecolours, "_canonical_path", lambda: tmp_path / "canonical.json")
    picturecolours.colours.cache_clear()
    picturecolours.kept_canonical.cache_clear()
    picturecolours.askable.cache_clear()
    try:
        assert "teal" not in picturecolours.askable()
        with live_app(etch_app({"noto:frog": {"colour": "teal"}})) as base:
            assert picturecolours.fetch(EtchClient(base), ["noto:frog"], path) == {"noto:frog": "teal"}
        assert "teal" in picturecolours.askable()
    finally:
        picturecolours.colours.cache_clear()
        picturecolours.kept_canonical.cache_clear()
        picturecolours.askable.cache_clear()


def test_a_failed_fetch_leaves_the_file_as_it_was(live_app, tmp_path: Path) -> None:
    path = tmp_path / "colours.json"
    path.write_text("as it was", encoding="utf-8")
    with live_app(etch_app({}, status=400)) as base, pytest.raises(Rejected):
        picturecolours.fetch(EtchClient(base), ["noto:frog"], path)
    with pytest.raises(Unavailable):
        picturecolours.fetch(EtchClient("http://127.0.0.1:1", retries=0), ["noto:frog"], path)
    assert path.read_text(encoding="utf-8") == "as it was"


def test_the_command_says_what_changed(live_app, tmp_path: Path, monkeypatch, capsys) -> None:
    path = tmp_path / "colours.json"
    path.write_text(json.dumps({"colours": {"noto:frog": "red", "noto:pear": "green"}}), encoding="utf-8")
    monkeypatch.setattr(picturecolours, "PATH", path)
    monkeypatch.setattr(picturecolours.fetch, "__defaults__", (path,))
    paints = tmp_path / "paints.json"
    monkeypatch.setattr(picturecolours, "PAINTS_PATH", paints)
    monkeypatch.setattr(picturecolours.fetch_paints, "__defaults__", (paints,))
    monkeypatch.delenv("FLASHTAP_ETCH_URL", raising=False)
    picturecolours.colours.cache_clear()
    try:
        with pytest.raises(SystemExit, match="Say where strata-etch is"):
            cli.main(["pictures", "colours"])
        with live_app(etch_app({"noto:frog": {"colour": "green"}})) as base:
            assert cli.main(["pictures", "colours", "--etch", base]) == 0
    finally:
        picturecolours.colours.cache_clear()
    out = capsys.readouterr().out
    assert "1 of 192 picture words have a colour" in out
    assert "noto:frog: red -> green" in out
    assert "noto:pear: green -> none" in out
    assert "0 picture words can be painted another colour" in out


def paint_app(can: set[tuple[str, str]], status: int = 400) -> FastAPI:
    app = FastAPI()

    @app.get("/api/v1/concepts/{concept_id}/picture")
    def picture(concept_id: int, colour: str) -> dict[str, str]:
        if (str(concept_id), colour) not in can:
            raise HTTPException(status, "cannot")
        return {}

    return app


def test_paints_are_what_etch_answers_for(live_app, tmp_path: Path) -> None:
    path = tmp_path / "paints.json"
    concept = str(picture_library.pictures()["noto:dress"].concept_id)
    with live_app(paint_app({(concept, "red"), (concept, "green")})) as base:
        assert picturecolours.fetch_paints(base, ["noto:dress"], path) == {"noto:dress": ["green", "red"]}
    with live_app(paint_app(set(), status=500)) as base, pytest.raises(urllib.error.HTTPError):
        picturecolours.fetch_paints(base, ["noto:dress"], path)
    with pytest.raises(ValueError, match="must start with"):
        picturecolours.fetch_paints("file:///tmp", ["noto:dress"], path)


@pytest.mark.parametrize("choices", [2, 4, 6])
def test_a_thing_etch_can_paint_is_asked_for_in_any_colour(choices: int, monkeypatch) -> None:
    pool, _, _ = pool_pick.POOLS["thing_of_a_colour"]
    monkeypatch.setattr(picturecolours, "paints", lambda: {"noto:dress": list(picturecolours.askable())})
    monkeypatch.setenv(picture_library.ENV, "/etch/")
    asked: set[str] = set()
    for seed in range(400):
        scene = pool(random.Random(seed), None, choices, distractors.RANDOM)
        colour = scene.answer.colour or ""
        assert len({t.id for t, _ in scene.shown}) == choices
        assert all(t is scene.answer or picturecolours.told_apart(colour, t.colour or "") for t, _ in scene.shown)
        if scene.answer.picture.startswith("noto:dress~"):
            asked.add(colour)
    assert len(asked) >= 7
    # A synced player has only the bundled files, which cannot be repainted.
    monkeypatch.setattr(sync, "is_configured", lambda: True)
    assert not pool_pick.painted_things(None)


def test_the_packaged_colours_are_of_picture_words() -> None:
    known = picturecolours.colours()
    assert known.keys() <= {t.picture for t in lexicon.words().all}
    assert known.keys() >= picturecolours.UNFAIR
    # The coloured shapes say their colour in their own name, so they check the copy.
    shapes = {t.picture: t.colour for t in lexicon.words().shapes}
    assert {ref: known[ref] for ref in shapes} == shapes


def test_colours_that_could_be_taken_for_each_other_are_not_told_apart() -> None:
    assert picturecolours.told_apart("red", "green")
    assert not picturecolours.told_apart("red", "red")
    assert not picturecolours.told_apart("red", "orange")
    assert not picturecolours.told_apart("orange", "red")


@pytest.mark.parametrize("top", [0, None])
@pytest.mark.parametrize("choices", [2, 3, 4, 6])
def test_one_thing_is_the_colour_and_no_other_is_near_it(top: int | None, choices: int) -> None:
    pool, _, _ = pool_pick.POOLS["thing_of_a_colour"]
    asked: Counter[str] = Counter()
    for seed in range(400):
        scene = pool(random.Random(seed), top, choices, distractors.RANDOM)
        colour = scene.answer.colour or ""
        asked[colour] += 1
        assert len({t.id for t, _ in scene.shown}) == choices
        assert sum(t is scene.answer for t, _ in scene.shown) == 1
        for t, _ in scene.shown:
            assert t.picture not in picturecolours.UNFAIR
            assert t.category != "shapes"
            assert t is scene.answer or picturecolours.told_apart(colour, t.colour or "")
    assert len(asked) >= 7
    assert max(asked.values()) < 400 / 4  # no colour takes over, though a third of the things are brown


def test_a_thing_named_by_a_colour_is_not_asked_about() -> None:
    names = {name for t in pool_pick.coloured_things(None) for name in " ".join(t.names).split()}
    assert not names & set(picturecolours.colours().values())


def test_a_template_over_it_passes_the_verifier() -> None:
    made = syn.synthetic_template(
        "syn_thing_of_a_colour",
        "flashtap.pool_pick",
        params={"pool": "thing_of_a_colour", "distractor": "random", "names_mode": "unnamed"},
        steps=tuple(Step(label=f"{n}", scaffolding="supported", choices=n) for n in (2, 3, 4)),
        area="literacy",
        wording=WORDING,
    )
    report = verify_template(made, default_registry(), build_verification_context(), mode="draft", seeds=60)
    assert report.ok, [i.model_dump() for i in report.issues]


def test_canonical_colours_from_taxonomy_refresh_cache_and_askable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from strata_python.client import Rejected as TxRejected
    from strata_python.client import Unavailable as TxUnavailable
    from strata_python.clients.taxonomy import ColourEntry, TaxonomyClient

    from flashtap import wordsource

    class FakeTx(TaxonomyClient):
        def __init__(self, entries: tuple[ColourEntry, ...] = (), *, fail: Exception | None = None) -> None:
            self._entries = entries
            self._fail = fail

        def colours(self) -> tuple[ColourEntry, ...]:
            if self._fail is not None:
                raise self._fail
            return self._entries

    monkeypatch.setenv("FLASHTAP_HOME", str(tmp_path))
    monkeypatch.setenv("FLASHTAP_LIVE_WORDS", "0")
    wordsource.forget()
    assert picturecolours.kept_canonical() == ()
    assert not picturecolours.refresh_canonical(FakeTx((ColourEntry("red", "#d32f2f", (), True),)))

    monkeypatch.setenv("FLASHTAP_LIVE_WORDS", "1")
    wordsource.forget()
    assert picturecolours.kept_canonical() == ()
    assert not picturecolours.refresh_canonical(FakeTx(fail=TxUnavailable("down")))
    assert not picturecolours.refresh_canonical(FakeTx(fail=TxRejected(503, "err")))
    assert not picturecolours.refresh_canonical(FakeTx(()))

    initial = (
        ColourEntry("red", "#d32f2f", (), True),
        ColourEntry("grey", "#9e9e9e", ("gray",), True),
    )
    assert picturecolours.refresh_canonical(FakeTx(initial))
    assert picturecolours.kept_canonical() == ("grey", "red")
    assert picturecolours.askable() == ("grey", "red")
    assert not picturecolours.refresh_canonical(FakeTx(initial))  # unchanged payload

    # Updated hex/alias refreshes cleanly.
    updated = (
        ColourEntry("red", "#cc0000", ("crimson",), True),
        ColourEntry("grey", "#9e9e9e", ("gray",), True),
    )
    assert picturecolours.refresh_canonical(FakeTx(updated))

    # Corrupt / non-list files are ignored on read and rewritten on refresh.
    path = picturecolours._canonical_path()
    path.write_text("{not json", encoding="utf-8")
    wordsource.forget()
    assert picturecolours.kept_canonical() == ()
    assert picturecolours.refresh_canonical(FakeTx(updated))
    path.write_text('{"not": "a list"}', encoding="utf-8")
    wordsource.forget()
    assert picturecolours.kept_canonical() == ()
    monkeypatch.setenv("FLASHTAP_LIVE_WORDS", "0")
    wordsource.forget()
