"""The count of the research graph's skills with a round, and the skills play has adopted (content/coverage.py)."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from flashtap import cli, rounds
from flashtap.content import bundle, coverage
from flashtap.engine import picker
from tests.unit.test_picker import (  # pyright: ignore[reportPrivateUsage]
    _answer,
    _db,
    _learner,
    _next,
    _session,
    client,  # noqa: F401 - the fixture
)


def test_the_list_names_skills_of_the_graph_that_no_kind_asks():
    """A skill with a built-in kind can be asked, so it has no place on the list."""
    listed = coverage.cannot_ask()
    assert listed["english.oral.hold_conversation"] == "speech"
    assert listed["english.transcription.letter_formation"] == "handwriting"
    assert not {s for s, status in coverage.best_rounds(None).items() if status == coverage.LIVE} & set(listed)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('[a]\nwhy = "x"\nskills = ["no.such.skill"]\n', "not a skill"),
        (
            '[a]\nwhy = "x"\nskills = ["english.oral.short_talk"]\n[b]\nwhy = "y"\nskills = ["english.oral.short_talk"]\n',
            "listed twice",
        ),
        ("[a]\nskills = []\n", "why"),
    ],
)
def test_a_list_that_miscounts_is_refused(tmp_path: Path, text: str, message: str):
    path = tmp_path / "cannot_ask.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        coverage.cannot_ask(path)


def test_each_skill_is_counted_once_by_its_best_round():
    best = {"english.oral.short_talk": coverage.DRAFT, "english.word_reading.rhyme": coverage.LIVE}
    found = coverage.rows(best, ["english"], ["L0", "L1"])
    assert [r.band for r in found] == ["L0.1", "L0.2", "L0.3", "L0.4", "L1.1", "L1.2", "L1.3"]
    for r in found:
        assert r.skills == r.live + r.trial + r.draft + r.none + r.cannot_ask
        assert len(r.missing) == r.none
    # A round made for a listed skill is counted as the round it is: the list never hides one.
    assert sum(r.draft for r in found) == sum(r.live for r in found) == 1
    assert sum(r.cannot_ask for r in found) == len(coverage.cannot_ask()) - 1


def test_the_command_prints_the_count(capsys: pytest.CaptureFixture[str]):
    assert cli.main(["content", "coverage", "--subject", "maths", "--band", "L0", "--missing"]) == 0
    out = capsys.readouterr().out
    assert "cannot ask" in out
    assert "L0.3 maths.number.add_sub.add_objects_within_5" in out
    assert cli.main(["content", "coverage", "--subject", "maths", "--json"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert sum(r["skills"] for r in got) == sum(s.subject == "maths" for s in bundle.load().skills)


def _always(*_: object) -> bool:
    return True


def test_a_skill_is_adopted_by_enough_answers_with_nobody_stuck(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(picker, "STUCK_ANSWERS", 2)  # a short sitting stands for a fortnight of one kind
    fox, modes = _learner(client), list[str]()
    session = _session(client, fox)
    for seq in range(12):
        offer = _next(client, session, seq)
        if offer["round"] is None:  # the sitting is over
            break
        _answer(client, fox, offer, True)
        modes.append(offer["round"]["mode"])
    often = {m for m in modes if modes.count(m) >= 2}
    assert often
    research = {pack: r for r, pack in bundle.load().flashtap_ids().items()}
    with _db(client) as db:
        got = coverage.adopted(db)
        monkeypatch.setattr(picker, "STUCK_ANSWERS", 100)
        assert coverage.adopted(db) == []  # too few answers for the stuck rule to have spoken
        monkeypatch.setattr(picker, "STUCK_ANSWERS", 2)
        monkeypatch.setattr(picker, "stuck", _always)
        assert coverage.adopted(db) == []
    primaries = {next(s for s, r in rounds.TEMPLATES[rounds.Mode(m)].skills if r == "primary") for m in often}
    assert set(got) == {research.get(s, s) for s in primaries}
