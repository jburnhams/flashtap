"""The review of made rounds (engine/madereview.py): which rounds are drawn, what strata-agent's round review is
asked for, and what its findings do. The reviewer itself is strata-agent's and is tested there."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from flashtap import cli, reviewkit, rounds
from flashtap.engine import made, madereview, model
from flashtap.engine.policy import Config
from flashtap.learners import store
from flashtap.learners.models import TEMPLATES, MadeRound
from flashtap.mechanics import Mode
from flashtap.server.app import create_app
from flashtap.templates import native_body
from tests import _synthetic as syn

NOW = datetime(2026, 6, 1, 3, 0, tzinfo=UTC)
SHARES = made.parse_shares(made.DEFAULT_SHARES)
MODES = [Mode.COUNTING, Mode.COLOURS, Mode.SHAPES, Mode.MATCHING]


@pytest.fixture
def db(db_env: str) -> Iterator[Session]:
    specs = syn.synthetic_templates_for_modes(MODES)
    engine = create_engine(db_env)
    syn.seed_synthetic_db(engine, templates=list(specs.values()), live_ids=list(specs), include_overlays=False)
    with native_body.use_template_specs(specs), Session(engine) as s:
        yield s
    engine.dispose()


def _make(db: Session, learner: str, now: datetime = NOW) -> made.Made:
    config = Config(choices=3, tries=0, live=[m.value for m in MODES])
    return made.make(db, learner, model.graph(), config, now, factor=2, floor=6, shares=SHARES)


def _rounds(db: Session, learner: str) -> list[MadeRound]:
    cur = made.current(db, learner)
    assert cur is not None
    return made.rounds_of(db, cur.id)


def _review(w: madereview.Wanted, *findings: dict[str, Any], rounds: int | None = None) -> madereview.Review:
    return madereview.Review(
        template_id=w.template_id,
        version=w.version,
        rounds=w.rounds[:rounds],
        findings=[madereview.Finding(**f) for f in findings],
        run_id=7,
        model="reviewer",
    )


def _kit_id(w: madereview.Wanted, n: int = 0) -> str:
    r = w.rounds[n]
    return f"{w.template_id}-L{r.level}-s{r.seed}"


def test_every_round_of_a_kind_nobody_has_answered_is_drawn(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    out = _make(db, learner)
    rows = _rounds(db, learner)
    assert len(rows) == out.made > 0
    assert {r.review for r in rows} == {madereview.DUE}


def test_one_in_ten_of_the_rest_is_drawn(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    rows = _rounds(db, learner)
    for r in rows:
        r.review = None
    played = rows[0].mode
    n = madereview.choose(db, rows[0].set_id, {played})
    rest = [r for r in rows if r.mode == played]
    fresh = [r for r in rows if r.mode != played]
    assert all(r.review == madereview.DUE for r in fresh)
    drawn = [r for r in rest if r.review == madereview.DUE]
    assert len(drawn) == -(-len(rest) // madereview.ONE_IN)
    assert n == len(fresh) + len(drawn)
    assert madereview.choose(db, "no such set") == 0
    for r in rows:
        r.review = madereview.CLEAN
    rows[0].review, rows[0].template_id = None, None  # a round of no stored template cannot be put in a kit
    assert madereview.choose(db, rows[0].set_id, set()) == 0


def test_the_rounds_waiting_are_listed_once_each_with_nothing_of_a_learner(db: Session) -> None:
    fox, owl = store.add_learner(db, "Fox").id, store.add_learner(db, "Owl").id
    _make(db, fox)
    _make(db, owl)
    wanted = madereview.due(db)
    rows = [*_rounds(db, fox), *_rounds(db, owl)]
    assert {w.template_id for w in wanted} == {r.template_id for r in rows}
    for w in wanted:
        assert len(w.rounds) == len({(r.level, r.seed) for r in rows if r.template_id == w.template_id})
        assert w.rounds_arg.split(",")[0] == f"{w.rounds[0].level}:{w.rounds[0].seed}"
    sent = str([w.model_dump() for w in wanted])
    assert not any(x in sent for x in (fox, owl, "Fox", "Owl"))
    rows[0].state = made.PLAYED  # played before its turn: no longer asked for
    db.flush()
    assert sum(len(w.rounds) for w in madereview.due(db)) <= sum(len(w.rounds) for w in wanted)


def test_a_kit_holds_exactly_the_rounds_asked_for(db: Session, tmp_path: Any) -> None:
    from strata_python.templates.store import TemplateStore

    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    w = madereview.due(db)[0]
    engine = db.get_bind()
    stored = TemplateStore(engine, TEMPLATES).get_version(w.template_id, w.version)  # type: ignore[arg-type]
    assert stored is not None
    exact = [(r.level, r.seed) for r in w.rounds]
    folder = reviewkit.make_template(stored.spec, tmp_path, version=w.version, engine=engine, exact=exact)  # type: ignore[arg-type]
    import json

    kit = json.loads((folder / "kit.json").read_text(encoding="utf-8"))
    assert sorted(r["id"] for r in kit["rounds"]) == sorted(_kit_id(w, n) for n in range(len(w.rounds)))
    with pytest.raises(ValueError, match="no step 99"):
        reviewkit.make_template(stored.spec, tmp_path, version=w.version, engine=engine, exact=[(99, 1)])  # type: ignore[arg-type]
    assert cli._exact_rounds("0:12, 1:7") == [(0, 12), (1, 7)]  # pyright: ignore[reportPrivateUsage]
    with pytest.raises(Exception, match="not step:seed"):
        cli._exact_rounds("0-12")  # pyright: ignore[reportPrivateUsage]


def test_a_built_in_kind_is_asked_for_at_its_stored_version_not_its_version_in_the_code(
    db: Session, tmp_path: Any
) -> None:
    import json

    from strata_python.templates.store import TemplateStore

    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    engine = db.get_bind()
    templates = TemplateStore(engine, TEMPLATES)  # type: ignore[arg-type]
    rows = [r for r in _rounds(db, learner) if r.mode == Mode.MATCHING.value]
    assert {r.version for r in rows} == {rounds.TEMPLATES[Mode.MATCHING].version} != {1}
    # A later stored version, of the number the kind has in the code: its rounds are still built from the first.
    first = templates.get_version("matching", 1)
    assert first is not None
    while templates.save_version(first.spec, author="test").version < rows[0].version:
        pass
    (w,) = [w for w in madereview.due(db) if w.template_id == "matching"]
    assert w.version == 1
    # The kit made at that version holds the round the learner will meet.
    exact = [(r.level, r.seed) for r in w.rounds]
    folder = reviewkit.make_template(first.spec, tmp_path, version=1, engine=engine, exact=exact)  # type: ignore[arg-type]
    kit = {r["id"]: r for r in json.loads((folder / "kit.json").read_text(encoding="utf-8"))["rounds"]}
    for r in rows:
        assert r.payload["round"]["prompt"] in json.dumps(kit[f"matching-L{r.level}-s{r.seed}"], ensure_ascii=False)
    assert madereview.record(db, NOW, [_review(w)]).clean == len(rows)
    assert not [w for w in madereview.due(db) if w.template_id == "matching"]


def test_a_built_in_kind_no_longer_stored_is_not_asked_for(db: Session) -> None:
    _make(db, store.add_learner(db, "Fox").id)
    row = db.scalars(select(MadeRound).where(MadeRound.mode == Mode.MATCHING.value)).first()
    assert row is not None
    row.template_id = "gone"
    db.flush()
    assert "gone" not in {w.template_id for w in madereview.due(db)}


def test_a_clean_and_a_minor_round_stay_and_a_major_one_is_withdrawn_for_every_learner(db: Session) -> None:
    fox, owl = store.add_learner(db, "Fox").id, store.add_learner(db, "Owl").id
    _make(db, fox)
    _make(db, owl)
    wanted = madereview.due(db)
    w = max(wanted, key=lambda x: len(x.rounds))
    assert len(w.rounds) >= 3
    done = madereview.record(
        db,
        NOW,
        [
            _review(
                w,
                {"round": _kit_id(w, 0), "severity": "major", "title": "Two tiles are right."},
                {"round": _kit_id(w, 1), "severity": "minor", "title": "Awkward wording."},
                {"round": _kit_id(w, 2), "severity": "nit", "title": "A comma."},
                rounds=3,
            )
        ],
    )
    rows = [r for r in (*_rounds(db, fox), *_rounds(db, owl)) if r.template_id == w.template_id]

    def of(n: int) -> list[MadeRound]:
        ref = w.rounds[n]
        return [r for r in rows if (r.level, r.seed) == (ref.level, ref.seed)]

    assert (done.major, done.minor, done.clean) == (len(of(0)), len(of(1)), len(of(2)))
    assert {(r.review, r.state) for r in of(0)} == {(madereview.MAJOR, made.WITHDRAWN)}
    assert {(r.review, r.state) for r in of(1)} == {(madereview.MINOR, made.UNPLAYED)}
    assert {(r.review, r.state) for r in of(2)} == {(madereview.CLEAN, made.UNPLAYED)}
    notes = of(0)[0].review_notes
    assert notes is not None
    assert (notes["run_id"], notes["model"], notes["findings"][0]["title"]) == (7, "reviewer", "Two tiles are right.")
    assert done.dropped == {w.template_id: ["Two tiles are right."]}
    # a round the kit did not hold stays due, and one already taken in is not waiting
    assert {r.review for r in rows if r not in (*of(0), *of(1), *of(2))} <= {madereview.DUE}
    assert madereview.record(db, NOW, [_review(w, rounds=3)]).unknown == 3


def test_a_finding_on_the_kind_or_a_doubted_key_withdraws_every_waiting_round(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    a, b = madereview.due(db)[:2]
    done = madereview.record(
        db,
        NOW,
        [
            _review(a, {"round": "kind", "severity": "blocker", "title": "Needs a ruler."}),
            _review(b, {"round": _kit_id(b), "severity": "minor", "category": "wrong_answer", "title": "Key?"}),
        ],
    )
    rows = _rounds(db, learner)
    assert {r.state for r in rows if r.template_id == a.template_id} == {made.WITHDRAWN}
    assert [r.state for r in rows if r.template_id == b.template_id].count(made.WITHDRAWN) == 1
    assert done.major == len(a.rounds) + 1


def test_a_fault_of_the_kind_reaches_rounds_the_kit_did_not_hold_and_is_said_once(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    a = max(madereview.due(db), key=lambda w: len(w.rounds))
    assert len(a.rounds) > 1
    blocker = {"round": "kind", "severity": "blocker", "title": "Broken"}
    done = madereview.record(db, NOW, [_review(a, blocker, rounds=1)])
    assert {r.state for r in _rounds(db, learner) if r.template_id == a.template_id} == {made.WITHDRAWN}
    assert done.dropped == {a.template_id: ["Broken"]}
    assert a.template_id in madereview.held(db, NOW + timedelta(hours=24))


def test_a_major_finding_after_many_nits_still_withdraws_and_is_kept(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    a = madereview.due(db)[0]
    nits = [{"round": _kit_id(a), "severity": "nit", "title": f"nit {n}"} for n in range(madereview.MAX_FINDINGS)]
    done = madereview.record(
        db, NOW, [_review(a, *nits, {"round": _kit_id(a), "severity": "major", "title": "Two right"}, rounds=1)]
    )
    assert done.major == 1
    row = next(r for r in _rounds(db, learner) if r.review == madereview.MAJOR)
    assert row.review_notes is not None
    assert len(row.review_notes["findings"]) == madereview.MAX_FINDINGS
    assert row.review_notes["findings"][0]["title"] == "Two right"


def test_rounds_on_watch_are_all_drawn_and_rounds_for_one_skill_are_not(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    cur = made.current(db, learner)
    assert cur is not None
    rows = made.rounds_of(db, cur.id)
    for r in rows:
        r.review = None
    rows[0].watch, rows[1].target_skill = True, "maths.counting.to_5"
    db.flush()
    madereview.choose(db, cur.id, played={r.mode for r in rows})
    assert rows[0].review == madereview.DUE
    assert rows[1].review is None


def test_rounds_without_a_template_is_refused(tmp_path: Any, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["kinds", "kit", "counting", "--out", str(tmp_path), "--rounds", "0:1"]) == 2
    assert "--template" in capsys.readouterr().err


def test_a_template_with_a_major_finding_sits_out_the_next_night_only(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    w = madereview.due(db)[0]
    madereview.record(db, NOW, [_review(w, {"round": _kit_id(w), "severity": "major", "title": "Wrong key."})])
    assert madereview.held(db, NOW + timedelta(hours=24)) == {w.template_id}
    _make(db, learner, NOW + timedelta(hours=24))
    assert w.template_id not in {r.template_id for r in _rounds(db, learner)}
    assert madereview.held(db, NOW + timedelta(hours=48)) == set()
    _make(db, learner, NOW + timedelta(hours=48))
    assert w.template_id in {r.template_id for r in _rounds(db, learner)}


def test_the_reviewer_asks_and_answers_over_http_and_by_hand(
    db: Session, tmp_path: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    import json

    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    db.commit()
    with TestClient(create_app()) as client:
        wanted = client.get("/api/v1/made/reviews/due").json()
        assert wanted[0]["rounds_arg"]
        w = madereview.Wanted.model_validate(wanted[0])
        sent = client.post("/api/v1/made/reviews", json=[_review(w).model_dump()])
        assert sent.status_code == 200
        assert sent.json() == {"clean": len(w.rounds), "minor": 0, "major": 0, "unknown": 0, "dropped": {}}
    assert cli.main(["rounds", "due"]) == 0
    assert f"{wanted[1]['template_id']}@" in capsys.readouterr().out
    assert cli.main(["rounds", "due", "--json"]) == 0
    left = json.loads(capsys.readouterr().out)
    assert [x["template_id"] for x in left] == [x["template_id"] for x in wanted[1:]]
    file = tmp_path / "reviews.json"
    v = madereview.Wanted.model_validate(left[0])
    file.write_text(
        json.dumps([_review(v, {"round": "kind", "severity": "major", "title": "Unfair."}).model_dump()]), "utf-8"
    )
    assert cli.main(["rounds", "reviewed", str(file)]) == 0
    assert f"withdrawn {v.template_id}: Unfair." in capsys.readouterr().out
    file.write_text("{", "utf-8")
    assert cli.main(["rounds", "reviewed", str(file)]) == 2
    db.expire_all()
    for r in _rounds(db, learner):
        r.review = madereview.CLEAN
    db.commit()
    assert cli.main(["rounds", "due"]) == 0
    assert "no made round is waiting" in capsys.readouterr().out
