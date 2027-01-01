"""Made rounds a review withdrew: looking at them and putting a good one back (`engine/putback.py`)."""

import json
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from flashtap import cli, rounds
from flashtap.engine import made, madereview, model, putback, watch
from flashtap.engine.policy import Config
from flashtap.learners import store
from flashtap.learners.models import TEMPLATES, MadeRound
from tests.unit.test_picker import MODES, SHARES, _db, _learner, _watch_set
from tests.unit.test_picker import watched as watched  # the four live kinds and a ready draft, `colours_new`
from tests.unit.test_watch import NEW, _engine

WITHDRAWN = "/api/v1/made/withdrawn"
BACK = "/api/v1/made/put-back"


def _night(db: Session, learner: str, now: datetime) -> made.Made:
    config = Config(choices=4, tries=0, live=[m.value for m in MODES])
    return made.make(db, learner, model.graph(), config, now, factor=2, floor=6, shares=SHARES, pictures=lambda _: True)


def _current(db: Session, learner: str) -> made.MadeSet:
    cur = made.current(db, learner)
    assert cur is not None
    return cur


def _withdraw(db: Session, template: str, n: int = 1) -> list[str]:
    """Have the reviewer find a major fault in `n` of a template's rounds, and say which rows that withdrew."""
    for r in db.scalars(select(MadeRound).where(MadeRound.template_id == template, MadeRound.state == made.UNPLAYED)):
        r.review = madereview.DUE
    db.flush()
    w = next(w for w in madereview.due(db) if w.template_id == template)
    found = [
        {"round": f"{template}-L{r.level}-s{r.seed}", "severity": "major", "title": "Two are right.", "body": "So."}
        for r in w.rounds[:n]
    ]
    madereview.record(
        db,
        store.now(),
        [
            madereview.Review(
                template_id=template,
                version=w.version,
                rounds=w.rounds[:n],
                findings=[madereview.Finding.model_validate(f) for f in found],
            )
        ],
    )
    return [r.id for r in db.scalars(select(MadeRound).where(MadeRound.review == madereview.MAJOR))]


def test_a_withdrawn_round_is_listed_with_its_findings_and_goes_back(watched: TestClient) -> None:
    learner = _learner(watched)
    _watch_set(watched, learner)
    assert watched.get(WITHDRAWN).json() == []
    with _db(watched) as db:
        (gone,) = _withdraw(db, "counting")
        assert "counting" in madereview.held(db, store.now())
    (row,) = watched.get(WITHDRAWN).json()
    assert (row["made"], row["template_id"], row["sets"], row["barred"]) == (gone, "counting", 1, None)
    assert row["findings"] == [{"severity": "major", "title": "Two are right.", "body": "So."}]
    assert learner not in json.dumps(row)
    done = watched.post(BACK, json={"made": gone})
    assert done.status_code == 200, done.text
    assert done.json() == {"template_id": "counting", "mode": row["mode"], "restored": 1, "already": 0}
    assert watched.get(WITHDRAWN).json() == []
    assert gone in {r["made"] for r in watched.get("/api/v1/made/rounds").json()}
    with _db(watched) as db:
        back = db.get(MadeRound, gone)
        assert back is not None
        assert (back.state, back.review) == (made.UNPLAYED, madereview.CLEAN)
        assert back.review_notes is not None
        assert back.review_notes["findings"][0]["title"] == "Two are right."  # kept, to be read later
        # Not kept out of the next night, and not sent to the reviewer again.
        assert madereview.held(db, store.now()) == set()
        asked = {(w.template_id, r.level, r.seed) for w in madereview.due(db) for r in w.rounds}
        assert ("counting", back.level, back.seed) not in asked
    again = watched.post(BACK, json={"made": gone})
    assert again.status_code == 404
    assert "back already" in again.json()["detail"]


def test_it_goes_back_for_every_learner_and_into_the_set_in_play(watched: TestClient) -> None:
    fox, owl = _learner(watched, "Fox"), _learner(watched, "Owl")
    for x in (fox, owl):
        _watch_set(watched, x)
    with _db(watched) as db:
        (gone,) = _withdraw(db, "counting")
        mine = db.get(MadeRound, gone)
        assert mine is not None
        other = fox if mine.learner_id == owl else owl
        twin = next(r for r in made.rounds_of(db, _current(db, other).id) if r.template_id == "counting")
        for k in ("mode", "version", "level", "seed", "payload", "state", "review", "reviewed_at", "review_notes"):
            setattr(twin, k, getattr(mine, k))
        db.commit()
        tonight = store.now() + timedelta(hours=1)
        for x in (fox, owl):  # the night runs before anyone has looked
            assert _night(db, x, tonight).status == made.GOOD
        assert mine.set_id != _current(db, mine.learner_id).id
        # One of the two was given the same round again meanwhile.
        has = made.rounds_of(db, _current(db, other).id)[0]
        has.mode, has.payload, has.review = mine.mode, mine.payload, madereview.DUE
        waiting = has.id
        db.commit()
    (row,) = watched.get(WITHDRAWN).json()
    assert row["sets"] == 2
    assert watched.post(BACK, json={"made": row["made"]}).json() | {"mode": ""} == {
        "template_id": "counting",
        "mode": "",
        "restored": 1,
        "already": 1,
    }
    with _db(watched) as db:
        back = db.get(MadeRound, gone)
        assert back is not None
        assert (back.state, back.set_id) == (made.UNPLAYED, _current(db, back.learner_id).id)
        # The other learner has the round already: their copy stays out, and no longer keeps the template out.
        copy = db.scalars(
            select(MadeRound).where(MadeRound.learner_id == other, MadeRound.state == made.WITHDRAWN)
        ).one()
        assert copy.review == madereview.CLEAN
        # The one that waits is the one judged fine: not reviewed again, and kept the next night.
        has = db.get(MadeRound, waiting)
        assert has is not None
        assert (has.state, has.review) == (made.UNPLAYED, madereview.CLEAN)
        assert putback.stays(has, store.now())
        assert madereview.held(db, store.now()) == set()
    assert watched.get(WITHDRAWN).json() == []


def test_a_round_put_back_is_kept_while_its_template_sits_out_for_another(watched: TestClient) -> None:
    learner = _learner(watched)
    _watch_set(watched, learner)
    with _db(watched) as db:
        gone = _withdraw(db, "counting", 2)
        assert len(gone) == 2
        assert putback.restore(db, store.now(), gone[0]).restored == 1
        now = store.now() + timedelta(hours=1)
        assert madereview.held(db, now) == {"counting"}  # for the other one
        config = Config(choices=4, tries=0, live=[m.value for m in MODES])
        # Made again by hand: nothing of the kind is played by the engine's choice, and this one stays.
        made.quick(db, learner, model.graph(), config, now, factor=2, floor=6, shares=SHARES, pictures=lambda _: True)
        assert [
            r.id for r in made.rounds_of(db, _current(db, learner).id, made.UNPLAYED) if r.mode.startswith("counting")
        ] == [gone[0]]
        out = _night(db, learner, now)
        cur = _current(db, learner)
        assert (cur.id, out.status) == (out.set_id, made.GOOD)
        counting = [r for r in made.rounds_of(db, cur.id) if r.template_id == "counting"]
        assert [r.id for r in counting] == [gone[0]]
        assert cur.counts["carried"] + cur.counts["made"] == len(made.rounds_of(db, cur.id))
        # After three days it is a round like any other.
        assert putback.stays(counting[0], now)
        assert not putback.stays(counting[0], now + timedelta(days=4))


@pytest.mark.parametrize("build", [made.make, made.quick])
def test_a_kind_put_on_the_hold_list_takes_a_round_put_back_out_again(watched: TestClient, build: Any) -> None:
    learner = _learner(watched)
    _watch_set(watched, learner)
    with _db(watched) as db:
        (gone,) = _withdraw(db, "counting")
        assert putback.restore(db, store.now(), gone).restored == 1
        now = store.now() + timedelta(hours=1)
        config = Config(choices=4, tries=0, live=[m.value for m in MODES])
        known = {"factor": 2, "floor": 6, "shares": SHARES, "pictures": lambda _: True}
        build(db, learner, model.graph(), config, now, hold=("counting",), **known)
        waiting = {r.template_id for r in made.rounds_of(db, _current(db, learner).id, made.UNPLAYED)}
        assert waiting
        assert "counting" not in waiting


def _set_template(watched: TestClient, tid: str, **values: Any) -> None:
    with _engine(watched).begin() as c:
        c.execute(update(TEMPLATES.templates).where(TEMPLATES.templates.c.id == tid).values(**values))


def test_a_round_that_could_not_be_played_is_not_put_back(watched: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _watch_set(watched, _learner(watched))
    with _db(watched) as db:
        (gone,) = _withdraw(db, NEW)

    def barred() -> str | None:
        (row,) = watched.get(WITHDRAWN).json()
        return row["barred"]

    assert barred() is None
    monkeypatch.setenv("FLASHTAP_MADE_HOLD", NEW)
    assert barred() == "Its kind is on the hold list."
    monkeypatch.delenv("FLASHTAP_MADE_HOLD")
    _set_template(watched, NEW, status="retired")
    assert barred() == "Its template has been retired."
    _set_template(watched, NEW, status="live", live_version=2)
    assert barred() == "Its template has changed since."
    refused = watched.post(BACK, json={"made": gone})
    assert refused.status_code == 400
    assert refused.json()["detail"] == "That round cannot be put back. Its template has changed since."
    _set_template(watched, NEW, status="draft", live_version=None)
    with _db(watched) as db:
        watch.pull(_engine(watched), db, NEW, store.now(), reason=watch.BY_A_GROWN_UP, version=1)
        db.commit()
    assert barred() == "Its template was pulled."
    # Made live at the version it was made from: an ordinary round now, no longer on watch.
    _set_template(watched, NEW, status="live", live_version=1)
    assert watched.post(BACK, json={"made": gone}).json()["restored"] == 1
    with _db(watched) as db:
        back = db.get(MadeRound, gone)
        assert back is not None
        assert not back.watch


def test_a_copy_made_on_watch_does_not_bring_back_one_that_was_not(watched: TestClient) -> None:
    fox, owl = _learner(watched, "Fox"), _learner(watched, "Owl")
    for x in (fox, owl):
        _watch_set(watched, x)
    with _db(watched) as db:
        (gone,) = _withdraw(db, NEW)
        mine = db.get(MadeRound, gone)
        assert mine is not None
        other = fox if mine.learner_id == owl else owl
        twin = made.rounds_of(db, _current(db, other).id)[0]
        kept = ("mode", "template_id", "version", "level", "seed", "payload", "state", "review", "reviewed_at")
        for k in (*kept, "review_notes"):
            setattr(twin, k, getattr(mine, k))
        mine.watch, twin.watch = (
            True,
            False,
        )  # the template was live when the other learner's was made, and is a draft now
        ordinary = twin.id
        db.commit()
    listed = {r["made"]: r["barred"] for r in watched.get(WITHDRAWN).json()}
    assert listed == {gone: None, ordinary: "Its template is not live now."}
    assert watched.post(BACK, json={"made": gone}).json()["restored"] == 1
    assert [r["made"] for r in watched.get(WITHDRAWN).json()] == [ordinary]


def test_a_round_of_a_kind_or_template_that_is_no_longer_there(watched: TestClient) -> None:
    _watch_set(watched, _learner(watched))
    with _db(watched) as db:
        (gone,) = _withdraw(db, "counting")
        row = db.get(MadeRound, gone)
        assert row is not None
        bar = putback._bars(db)  # pyright: ignore[reportPrivateUsage]
        _set_template(watched, "counting", status="draft")
        assert bar(row) == "Its template is not live now."
        _set_template(watched, "counting", status="live")
        row.template_id, row.payload = "nothing", {"template_round": {}}
        assert bar(row) == "Its template is gone."
        row.template_id, row.mode, row.payload = None, "counting", {"round": {}}
        row.version = rounds.TEMPLATES[MODES[0]].version
        assert bar(row) is None
        row.version += 1
        assert bar(row) == "Its kind has changed since."
        db.rollback()


def test_withdrawn_and_restore_by_hand(watched: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    _watch_set(watched, _learner(watched))
    assert cli.main(["rounds", "withdrawn"]) == 0
    assert "no review withdrew" in capsys.readouterr().out
    with _db(watched) as db:
        (gone,) = _withdraw(db, NEW)
    assert cli.main(["rounds", "withdrawn"]) == 0
    told = capsys.readouterr().out
    assert gone in told
    assert "major: Two are right. So." in told
    _set_template(watched, NEW, status="retired")
    assert cli.main(["rounds", "withdrawn"]) == 0
    assert "It cannot be put back. Its template has been retired." in capsys.readouterr().out
    _set_template(watched, NEW, status="draft")
    assert cli.main(["rounds", "withdrawn", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["made"] == gone
    assert cli.main(["rounds", "restore", "nothing", gone]) == 1  # the one that is there still goes back
    said = capsys.readouterr()
    assert "colours_new: back in 1 sets" in said.out
    assert "nothing: That round is not one" in said.err
    assert cli.main(["rounds", "withdrawn"]) == 0
    assert "no review withdrew" in capsys.readouterr().out
