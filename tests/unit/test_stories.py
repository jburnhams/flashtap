"""Stories (flashtap.stories, `flashtap stories`): a story is written by strata-models' three roles (the plugin's
`fake_models` stands in for the service, the true external edge), every candidate is kept on a real SQLite database with
its scores, the machine picks, a person's choice wins, and the CLI reads it all back."""

import json
from pathlib import Path

import pytest
from strata_python.stories import BestOfN, Candidate
from strata_python.tasks import Conflict

from flashtap import cli, stories
from flashtap.learners import db

FIXTURE = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "stories.json").read_text(encoding="utf-8"))
SPEC, STORY, JUDGE = FIXTURE["spec"], FIXTURE["story"], FIXTURE["judge"]


def answer(payload: dict[str, object]) -> dict[str, object]:
    return {"text": json.dumps(payload), "json": payload, "model": "fake"}


@pytest.fixture
def engine():
    e = db.open_engine()
    yield e
    e.dispose()


def models_say(fake_models, edit: dict[str, object] | None = None) -> None:
    fake_models.results["write-story"] = answer(STORY)
    fake_models.results["judge-story"] = answer(JUDGE)
    fake_models.results["edit-story"] = answer(edit or {"changes": [], "evidence_updates": [], "declined": []})


def test_known_words_are_the_picture_words_and_their_plurals():
    known = stories.known_words()
    assert {"cat", "cats"} <= known
    assert all(w == w.lower() for w in known)


def test_a_story_is_written_judged_and_kept_with_the_machines_pick(fake_models, engine):
    models_say(fake_models)
    st = stories.store(engine)
    w = stories.write(st, "hen-seed", SPEC, n=0, band="early")
    assert [j["role"] for j in fake_models.jobs] == ["write-story", "judge-story"]
    assert len(w.candidates) == 1
    assert w.auto == w.candidates[0]
    got = st.get("hen-seed")
    assert got.band == "early"
    best = stories.best(st, "hen-seed")
    assert best is not None
    assert best.story["title"] == "Hen"
    assert best.score is not None
    assert best.score.weights == stories.WEIGHTS
    assert best.score.judge_role == stories.JUDGE_ROLE


def test_an_edit_round_adds_a_candidate_and_every_one_is_kept(fake_models, engine):
    patch = {
        "changes": [
            {"where": "story", "before": "She put it in a pot.", "after": "She put it in a bag.", "because": "x"}
        ],
        "evidence_updates": [],
        "declined": [],
    }
    models_say(fake_models, patch)
    judge_bad = {
        **JUDGE,
        "issues": [{"where": "story", "severity": "blocker", "type": "other", "detail": "d", "fix": "f"}],
    }
    readings = iter([answer(judge_bad), answer(JUDGE)])  # the draft has a blocker, the edit has none
    fake_models.results["judge-story"] = lambda params: next(readings)
    st = stories.store(engine)
    w = stories.write(st, "hen-seed", SPEC, n=1)
    assert len(w.candidates) == 2
    assert [c.source for c in st.candidates("hen-seed")] == ["draft", "edit"]
    assert len(st.runs("hen-seed")) == 1


def test_a_persons_choice_wins_over_the_machine_and_can_be_cleared(fake_models, engine):
    models_say(fake_models)
    st = stories.store(engine)
    w = stories.write(st, "hen-seed", SPEC, n=0)
    again = stories.write(st, "hen-seed", SPEC, n=0)  # a second go on the same brief adds candidates
    assert len(st.candidates("hen-seed")) == 2
    other = again.candidates[0]
    assert stories.choose(st, "hen-seed", other).chosen == other
    best = stories.best(st, "hen-seed")
    assert best is not None
    assert best.id == other
    assert stories.choose(st, "hen-seed", None).chosen is None
    best = stories.best(st, "hen-seed")
    assert best is not None
    assert best.id == st.get("hen-seed").auto
    assert w.auto is not None


def test_nothing_in_use_when_no_candidate_is_judged(engine):
    st = stories.store(engine)
    st.create("empty", SPEC)
    assert stories.best(st, "empty") is None


def test_no_draft_is_an_error_and_so_is_a_different_brief(engine):
    st = stories.store(engine)
    with pytest.raises(RuntimeError, match="no draft"):
        stories.write(st, "none", SPEC, run=lambda spec, n, known: None)
    with pytest.raises(Conflict):
        stories.write(
            st,
            "none",
            {**SPEC, "brief": "another"},
            run=lambda spec, n, known: BestOfN([Candidate(STORY, "draft", 0)], 0),
        )
    with pytest.raises(ValueError, match="edit rounds"):
        stories.write(st, "none", SPEC, n=-1)


def test_the_cli_writes_lists_shows_and_chooses(fake_models, tmp_path: Path, capsys):
    models_say(fake_models)
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(SPEC), encoding="utf-8")
    assert cli.main(["stories", "write", str(spec), "--id", "hen-seed", "--n", "0", "--band", "early"]) == 0
    assert "hen-seed: 1 candidate(s)" in capsys.readouterr().out
    assert cli.main(["stories", "list"]) == 0
    assert "hen-seed  draft  band early  1 candidate(s)" in capsys.readouterr().out
    assert cli.main(["stories", "list", "--status", "approved", "--band", "early"]) == 0
    assert capsys.readouterr().out == ""
    assert cli.main(["stories", "show", "hen-seed", "--text"]) == 0
    shown = capsys.readouterr().out
    assert "* 1  draft" in shown
    assert "Hen found a seed." in shown
    assert cli.main(["stories", "choose", "hen-seed", "1"]) == 0
    assert "chosen 1" in capsys.readouterr().out
    assert cli.main(["stories", "choose", "hen-seed", "0"]) == 0
    assert "chosen None" in capsys.readouterr().out
