"""Stories (flashtap.stories, the `stories` CLI, the story_run job) on a real SQLite store, with strata-models' three
story roles answered by the plugin's `fake_models` stand-in (the true external edge)."""

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Engine
from strata_python.db.web import database
from strata_python.tasks import Conflict

from flashtap import jobs, stories
from flashtap.cli import main
from flashtap.server.app import create_app, job_queue

SPEC: dict[str, Any] = {
    "id": "red-hen",
    "title": "The Red Hen",
    "level": {"id": "start", "name": "listening only, short sentences, early words"},
    "language": "en-GB",
    "key_facts": [{"id": "k1", "text": "The hen has a seed.", "must_say": ["seed"]}],
}
DRAFT: dict[str, Any] = {
    "title": "The Red Hen",
    "paragraphs": ["The hen had a seed. She put it in a pot."],
    "questions": [
        {
            "id": "q1",
            "kind": "detail",
            "skill": "detail",
            "prompt": "What did the hen have?",
            "choices": ["a seed", "a bag"],
            "key": "a seed",
            "evidence": [1],
        }
    ],
}
READING: dict[str, Any] = {
    "answers": [{"id": "q1", "choice": "a seed", "needs_inference": False}],
    "scores": {"vocabulary": 5, "brief_fidelity": 5, "narrative": 4, "distractors": 4},
    "key_facts": [{"id": "k1", "stated": False}],
    "reading_level": {"fits": True},
}

EDIT: dict[str, Any] = {
    "changes": [
        {"where": "story", "before": "She put it in a pot.", "after": "She put it in a tin.", "because": "plainer"}
    ]
}


@pytest.fixture
def roles(fake_models):
    fake_models.results["write-story"] = {"text": "", "json": DRAFT}
    fake_models.results["judge-story"] = {"text": "", "json": READING}
    fake_models.results["edit-story"] = {"text": "", "json": EDIT}
    return fake_models


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    app = create_app()
    return database(app).engine()


def test_known_words_are_the_packs_words_and_their_plurals():
    known = stories.known_words()
    assert "hen" in known or "cat" in known
    assert all(w == w.lower() for w in known)


def test_a_story_is_written_and_every_candidate_kept(roles, engine):
    st = stories.store(engine)
    result = stories.write(st, "red-hen", SPEC, band="first-words", n=2)
    assert result is not None
    stored = st.candidates("red-hen")
    assert len(stored) == len(result.candidates) == 3  # the draft and two edits, every one kept
    assert stored[0].source == "draft"
    assert {c.source for c in stored} >= {"draft", "edit"}
    assert st.get("red-hen").band == "first-words"
    assert st.eligible_best("red-hen") == stored[result.best].id


def test_a_failed_writer_leaves_a_draft_story_and_no_run(roles, engine):
    roles.fail("no GPU", role="write-story")
    st = stories.store(engine)
    assert stories.write(st, "red-hen", SPEC) is None
    assert st.get("red-hen").status == "draft"
    assert st.candidates("red-hen") == []


def test_a_person_chooses_a_candidate_and_clears_it(roles, engine):
    st = stories.store(engine)
    stories.write(st, "red-hen", SPEC)
    first = st.candidates("red-hen")[0].id
    st.choose("red-hen", first)
    assert st.get("red-hen").chosen == first
    st.choose("red-hen", None)
    assert st.get("red-hen").chosen is None


def test_the_cli_writes_lists_shows_and_chooses(roles, tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(SPEC), encoding="utf-8")
    assert main(["stories", "write", "red-hen", str(spec), "--band", "first-words", "-n", "1"]) == 0
    assert "<- best" in capsys.readouterr().out
    assert main(["stories", "list"]) == 0
    assert "red-hen" in capsys.readouterr().out
    assert main(["stories", "show", "red-hen"]) == 0
    first = capsys.readouterr().out.split()[0].removeprefix("#")
    assert main(["stories", "choose", "red-hen", first]) == 0
    assert main(["stories", "choose", "red-hen", "--clear"]) == 0


def test_the_cli_says_when_there_is_no_draft(roles, tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    roles.fail("no GPU", role="write-story")
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(SPEC), encoding="utf-8")
    assert main(["stories", "write", "red-hen", str(spec)]) == 1
    assert "no draft" in capsys.readouterr().out


def test_the_job_writes_a_story_on_the_queue(roles):
    app = create_app()
    q = job_queue(app)
    q.enqueue(jobs.STORY_RUN, {"id": "red-hen", "spec": SPEC, "band": "first-words", "n": 1})
    done = q.step(jobs.HANDLERS)
    assert done is not None
    finished = q.get(done.id)
    assert finished is not None
    assert finished.state == "done"
    assert finished.result is not None
    assert finished.result["story"] == "red-hen"
    assert stories.store(database(app).engine()).candidates("red-hen")


def test_a_changed_brief_or_band_is_refused_before_any_model_call(roles, engine):
    st = stories.store(engine)
    stories.write(st, "red-hen", SPEC, band="first-words", n=1)
    asked = len(roles.jobs)
    with pytest.raises(Conflict):
        stories.write(st, "red-hen", {**SPEC, "title": "Another"}, band="first-words", n=1)
    with pytest.raises(Conflict):
        stories.write(st, "red-hen", SPEC, band="later", n=1)
    assert len(roles.jobs) == asked


def test_choose_needs_a_candidate_or_clear_but_not_both(roles):
    with pytest.raises(SystemExit, match=r"candidate or --clear$"):
        main(["stories", "choose", "red-hen"])
    with pytest.raises(SystemExit, match="not both"):
        main(["stories", "choose", "red-hen", "3", "--clear"])


def test_the_job_is_tried_again_later_when_there_is_no_draft(roles):
    roles.fail("no GPU", role="write-story")
    app = create_app()
    q = job_queue(app)
    q.enqueue(jobs.STORY_RUN, {"id": "red-hen", "spec": SPEC, "n": 1})
    done = q.step(jobs.HANDLERS)
    assert done is not None
    again = q.get(done.id)
    assert again is not None
    assert again.state != "done"
    assert again.state != "failed"


def test_best_is_the_persons_choice_else_the_machines_pick_else_nothing(roles, engine):
    st = stories.store(engine)
    stories.write(st, "red-hen", SPEC, n=2)
    machine = stories.best(st, "red-hen")
    assert machine is not None
    assert machine.id == st.get("red-hen").auto
    other = next(c for c in st.candidates("red-hen") if c.id != machine.id)
    st.choose("red-hen", other.id)
    picked = stories.best(st, "red-hen")
    assert picked is not None
    assert picked.id == other.id
    st.create("empty", {**SPEC, "id": "empty"})
    assert stories.best(st, "empty") is None


def test_a_negative_number_of_edit_rounds_is_refused(roles, engine):
    with pytest.raises(ValueError, match="0 or more"):
        stories.write(stories.store(engine), "red-hen", SPEC, n=-1)


def test_the_cli_says_when_a_story_id_has_another_brief(roles, tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(SPEC), encoding="utf-8")
    assert main(["stories", "write", "red-hen", str(spec), "-n", "0"]) == 0
    spec.write_text(json.dumps({**SPEC, "title": "Another"}), encoding="utf-8")
    capsys.readouterr()
    assert main(["stories", "write", "red-hen", str(spec), "-n", "0"]) == 1
    assert "different brief" in capsys.readouterr().out


def test_show_marks_the_candidate_in_use_and_follows_a_choice(
    roles, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(SPEC), encoding="utf-8")
    assert main(["stories", "write", "red-hen", str(spec), "-n", "2"]) == 0
    capsys.readouterr()
    main(["stories", "show", "red-hen"])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 3  # the draft and two edits, each listed with its source
    assert sum("<- in use" in x for x in lines) == 1
    other = next(x for x in lines if "<- in use" not in x).split()[0].removeprefix("#")
    main(["stories", "choose", "red-hen", other])
    capsys.readouterr()
    main(["stories", "show", "red-hen"])
    marked = [x for x in capsys.readouterr().out.splitlines() if "<- in use" in x]
    assert [x.split()[0].removeprefix("#") for x in marked] == [other]


def test_a_story_in_use_is_spoken_and_the_voice_build_wants_its_lines(roles, engine, voice_lines):
    st = stories.store(engine)
    assert stories.spoken(st) == []  # nothing written yet
    stories.write(st, "red-hen", SPEC, n=0)
    said = stories.spoken(st)
    assert "The hen had a seed." in said or "The hen had a seed. She put it in a pot." in said
    assert "What did the hen have?" in said
    assert "a seed" in said
    assert "a bag" in said
    assert len(said) == len(set(said))
    from flashtap import voice

    wanted = voice.wanted(spoken=said)
    assert "What did the hen have?" in wanted
    assert "The hen had a seed." in wanted  # a paragraph is cut into sentences, each its own clip


def test_a_retired_story_and_one_with_no_candidate_are_not_voiced(roles, engine):
    st = stories.store(engine)
    stories.write(st, "red-hen", SPEC, n=0)
    st.create("empty", {**SPEC, "id": "empty"})  # no run yet: nothing in use
    assert stories.spoken(st) != []
    st.set_status("red-hen", "retired")
    assert stories.spoken(st) == []


def test_the_voice_build_job_and_cli_read_the_stories_lines(roles, engine):
    stories.write(stories.store(engine), "red-hen", SPEC, n=0)
    assert "What did the hen have?" in jobs.story_lines()


# A research pack in miniature (learning-research `exercises/stories/packs/*.json`): two paragraphs, a detail question and a sequence.
PACK: dict[str, Any] = {
    "id": "red-hen-pack",
    "title": "The Red Hen",
    "level": {"id": "reception", "name": "listening only, short sentences"},
    "language": "en-GB",
    "key_facts": [{"id": "k1", "text": "The hen has a seed.", "must_say": ["seed"], "sentence": "s1"}],
    "sentences": [
        {"id": "s1", "paragraph": 1, "text": "The hen had a seed."},
        {"id": "s2", "paragraph": 1, "text": "She put it in a pot."},
        {"id": "s3", "paragraph": 2, "text": "Then she ate it."},
    ],
    "questions": [
        {
            "id": "q1",
            "kind": "detail",
            "skill": "detail",
            "prompt": "What did the hen have?",
            "choices": [{"id": "q1c1", "text": "a seed"}, {"id": "q1c2", "text": "a bag"}],
            "key": ["q1c1"],
            "evidence": ["s1"],
        },
        {
            "id": "q2",
            "kind": "sequence",
            "skill": "order",
            "prompt": "Put these in order.",
            "choices": [{"id": "q2c1", "text": "She put it in a pot"}, {"id": "q2c2", "text": "She ate it"}],
            "key": ["q2c1", "q2c2"],
            "evidence": ["s2", "s3"],
        },
    ],
    "status": "draft",
}


def test_a_pack_becomes_the_brief_and_the_text_the_store_keeps():
    spec, story = stories.from_pack(PACK)
    assert spec["key_facts"] == [{"id": "k1", "text": "The hen has a seed.", "must_say": ["seed"]}]
    assert story["paragraphs"] == ["The hen had a seed. She put it in a pot.", "Then she ate it."]
    detail, order = story["questions"]
    assert (detail["choices"], detail["key"], detail["evidence"]) == (["a seed", "a bag"], "a seed", [1])
    assert order["key"] == "She put it in a pot > She ate it"


def test_a_pack_is_kept_once_as_a_code_scored_attempt_that_is_never_the_automatic_best(engine):
    st = stories.store(engine)
    cid = stories.import_pack(st, PACK)
    assert cid is not None
    assert stories.import_pack(st, PACK) is None  # a second run adds nothing
    row = st.get("red-hen-pack")
    assert (row.band, row.status) == ("", "draft")  # the pack's school-year level is not a pathway band
    [cand] = st.candidates("red-hen-pack")
    assert (cand.source, cand.id) == ("manual", cid)
    assert st.eligible_best("red-hen-pack") is None  # nobody has judged it
    assert stories.import_pack(st, {**PACK, "id": "other"}, band="first-words") is not None
    assert st.get("other").band == "first-words"


def test_the_cli_imports_a_folder_and_a_file_and_says_what_it_skipped(
    engine, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    folder = tmp_path / "packs"
    folder.mkdir()
    (folder / "one.json").write_text(json.dumps(PACK), encoding="utf-8")
    assert main(["stories", "import", str(folder)]) == 0
    assert "one: kept as attempt" in capsys.readouterr().out
    assert main(["stories", "import", str(folder / "one.json")]) == 0
    assert "one: already has attempts" in capsys.readouterr().out
    assert main(["stories", "list"]) == 0
    assert "red-hen-pack" in capsys.readouterr().out


def _approved(engine: Engine, story_id: str = "red-hen") -> Any:
    st = stories.store(engine)
    spec, story = stories.from_pack({**PACK, "id": story_id})
    st.create(story_id, spec, band="first-words")
    st.add_manual(story_id, story, known=stories.known_words(), weights=stories.WEIGHTS)
    st.choose(story_id, st.candidates(story_id)[0].id)
    st.set_status(story_id, "approved")
    return st


def test_export_keeps_the_approved_stories_as_the_text_in_use(engine):
    st = _approved(engine)
    cid = stories.import_pack(st, PACK)  # a draft story is left out
    st.choose("red-hen-pack", cid)
    [s] = stories.export_stories(st)
    assert (s.id, s.band, s.title) == ("red-hen", "first-words", "The Red Hen")
    assert s.questions[0].choices == ("a seed", "a bag")
    assert s.questions[1].key == "She put it in a pot > She ate it"
    [d] = stories.export_stories(st, ids=["red-hen-pack"])  # named stories go whatever their status
    assert d.id == "red-hen-pack"
    with pytest.raises(ValueError, match="no such story: nope"):
        stories.export_stories(st, ids=["nope"])


def test_an_exported_pack_reads_back_and_passes_the_content_checks(engine, tmp_path: Path):
    import tomllib

    from flashtap.content.model import Pack
    from flashtap.content.registry import Registry, check

    exported = stories.export_stories(_approved(engine))
    text = stories.render_pack(exported, 3)
    pack = Pack.model_validate(tomllib.loads(text))
    assert (pack.pack, pack.version, pack.stories) == (stories.PACK_ID, 3, tuple(exported))
    assert not [p for p in check(Registry([pack])) if p.where.startswith("red-hen")]
    broken = pack.model_copy(
        update={
            "stories": (
                exported[0].model_copy(
                    update={
                        "questions": (exported[0].questions[0].model_copy(update={"key": "a moon", "evidence": (9,)}),)
                    }
                ),
            )
        }
    )
    why = [p.message for p in check(Registry([broken])) if p.where.startswith("red-hen")]
    assert any("not one of the choices" in m for m in why)
    assert any("not a sentence" in m for m in why)


def test_the_cli_exports_and_raises_the_version_only_when_the_text_changed(
    engine, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    st = _approved(engine)
    _approved(engine, "owl")  # two at least: Heard in the story takes its wrong sentences from another story
    out = tmp_path / "stories-heard.toml"
    assert main(["stories", "export", "--out", str(out)]) == 0
    first = capsys.readouterr().out
    assert "2 stories written" in first
    assert "version 1" in first
    assert main(["stories", "export", "--out", str(out)]) == 0
    assert "version 1" in capsys.readouterr().out  # nothing changed
    spec, story = stories.from_pack({**PACK, "id": "pea"})
    st.create("pea", spec)
    st.add_manual("pea", story, known=stories.known_words(), weights=stories.WEIGHTS)
    st.choose("pea", st.candidates("pea")[0].id)
    st.set_status("pea", "approved")
    assert main(["stories", "export", "--out", str(out)]) == 0
    assert "3 stories written" in capsys.readouterr().out
    assert "version = 2" in out.read_text(encoding="utf-8")


def test_a_story_with_no_candidate_in_use_cannot_be_exported(engine):
    st = stories.store(engine)
    st.create("empty", {"id": "empty", "title": "E", "level": {"id": "x", "name": "x"}, "key_facts": []})
    st.set_status("empty", "approved")
    with pytest.raises(ValueError, match="no candidate in use"):
        stories.export_stories(st)


def test_a_bad_export_is_refused_and_leaves_the_pack_as_it_was(
    engine, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    st = _approved(engine)
    _approved(engine, "owl")
    out = tmp_path / "stories-heard.toml"
    assert main(["stories", "export", "--out", str(out)]) == 0
    before = out.read_text(encoding="utf-8")
    spec, story = stories.from_pack({**PACK, "id": "bad"})
    story["questions"][0]["key"] = "a moon"  # scoring notes it, but nothing stops a person approving it
    st.create("bad", spec)
    st.add_manual("bad", story, known=stories.known_words(), weights=stories.WEIGHTS)
    st.choose("bad", st.candidates("bad")[0].id)
    st.set_status("bad", "approved")
    with pytest.raises(SystemExit, match="bad q1: key 'a moon' is not one of the choices"):
        main(["stories", "export", "--out", str(out)])
    assert out.read_text(encoding="utf-8") == before


def test_text_survives_the_pack_whatever_it_holds(engine):
    import tomllib

    tricky = 'Fox said, "Go." Then he ran.\x7f'
    assert tomllib.loads(f"t = {stories._q(tricky)}")["t"] == tricky  # pyright: ignore[reportPrivateUsage]
    quoted = {
        **PACK,
        "id": "quoted",
        "sentences": [{"paragraph": 1, "text": 'Fox said, "Go."'}, {"paragraph": 1, "text": "Then he ran."}],
    }
    quoted["questions"] = [{**PACK["questions"][0], "evidence": ["s2"]}]
    spec, story = stories.from_pack(quoted)
    st = stories.store(engine)
    st.create("quoted", spec)
    st.add_manual("quoted", story, known=stories.known_words(), weights=stories.WEIGHTS)
    st.choose("quoted", st.candidates("quoted")[0].id)
    st.set_status("quoted", "approved")
    # sound as a story, but one story alone cannot make a Heard in the story round
    assert [
        m for m in stories.check_pack(stories.render_pack(stories.export_stories(st), 1)) if "rounds need" not in m
    ] == []


def test_a_pack_the_round_kinds_cannot_use_is_refused():
    """Heard in the story needs a second story to take wrong sentences from, and Hear a story and answer a detail question."""
    from flashtap.templates.overlays import overlay_to_story
    from tests import _synthetic as syn

    pack_stories = []
    for ov in syn.synthetic_story_overlays():
        st = overlay_to_story(ov)
        from flashtap.content.model import PackStory, StoryQuestion

        qs = tuple(
            StoryQuestion(
                id=q.id,
                kind=q.kind,
                skill=q.skill,
                prompt=q.prompt,
                choices=tuple(c.text for c in q.choices),
                key=next(c.text for c in q.choices if c.id == q.key[0]),
                evidence=(1,),
            )
            for q in st.questions
        )
        pack_stories.append(
            PackStory(
                id=ov.id,
                title=ov.title,
                band="first-words",
                paragraphs=tuple(s.text for s in st.sentences),
                questions=qs,
            )
        )
    text = stories.render_pack(pack_stories, 1)
    assert stories.check_pack(text) == []
    one = stories.check_pack(stories.render_pack(pack_stories[:1], 1))
    assert any("at least two stories" in m for m in one)
    no_detail = [
        s.model_copy(update={"questions": [q for q in s.questions if q.kind != "detail"]}) for s in pack_stories
    ]
    assert any("detail question" in m for m in stories.check_pack(stories.render_pack(no_detail, 1)))


STRUCTURE: dict[str, Any] = {
    "entities": [
        {"id": "hen", "kind": "character", "name": "hen", "plural": None},
        {"id": "seed", "kind": "object", "name": "seed", "plural": None},
        {"id": "pot", "kind": "object", "name": "pot", "plural": None},
    ],
    "events": [
        {
            "id": "e1",
            "action": "had",
            "sentence": "s1",
            "actor": "hen",
            "object": "seed",
            "place": None,
            "caption": None,
        },
        {
            "id": "e2",
            "action": "put",
            "sentence": "s2",
            "actor": "hen",
            "object": "seed",
            "place": "pot",
            "caption": None,
        },
    ],
    "facts": [],
    "quantities": [],
    "relations": [],
    "seeds": [],
}


def test_a_structure_reading_is_kept_checked_and_the_newest_is_in_use(roles, engine):
    roles.results["describe-story"] = {"text": "", "json": STRUCTURE}
    st = stories.store(engine)
    stories.write(st, "red-hen", SPEC, n=1)
    assert stories.structure(engine, "red-hen") is None  # nothing read yet
    first = stories.describe(engine, st, "red-hen")
    assert first is not None
    assert 0 < first.score <= 1
    assert first.supports["order"] is False  # two events are not an order to put right
    assert first.role == stories.DESCRIBE_ROLE
    best = stories.best(st, "red-hen")
    assert best is not None
    assert first.candidate == best.id
    again = stories.describe(engine, st, "red-hen")
    assert again is not None
    assert again.id != first.id  # append-only
    newest = stories.structure(engine, "red-hen")
    assert newest is not None
    assert newest.id == again.id


def test_no_reading_when_the_model_gives_none_or_there_is_no_candidate(roles, engine):
    st = stories.store(engine)
    st.create("red-hen", SPEC)
    assert stories.describe(engine, st, "red-hen") is None  # no candidate yet
    stories.write(st, "red-hen", SPEC, n=0)
    roles.fail("no GPU", role="describe-story")
    assert stories.describe(engine, st, "red-hen") is None
    with pytest.raises(KeyError, match="no candidate 9999"):
        stories.describe(engine, st, "red-hen", 9999)  # a candidate that is not there is not a service outage


def test_the_story_job_keeps_a_reading_and_the_cli_says_what_it_supports(roles, capsys: pytest.CaptureFixture[str]):
    roles.results["describe-story"] = {"text": "", "json": STRUCTURE}
    app = create_app()
    q = job_queue(app)
    q.enqueue(jobs.STORY_RUN, {"id": "red-hen", "spec": SPEC, "n": 0})
    assert q.step(jobs.HANDLERS) is not None
    assert stories.structure(database(app).engine(), "red-hen") is not None
    assert main(["stories", "describe", "red-hen"]) == 0
    assert "supports:" in capsys.readouterr().out
    assert main(["stories", "describe", "nobody"]) == 1


def test_a_reading_that_raises_does_not_fail_or_repeat_the_run(roles, monkeypatch: pytest.MonkeyPatch):
    def boom(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("reading broke")

    monkeypatch.setattr(stories, "describe", boom)
    app = create_app()
    q = job_queue(app)
    q.enqueue(jobs.STORY_RUN, {"id": "red-hen", "spec": SPEC, "n": 0})
    done = q.step(jobs.HANDLERS)
    assert done is not None
    finished = q.get(done.id)
    assert finished is not None
    assert finished.state == "done"
    assert len(stories.store(database(app).engine()).candidates("red-hen")) == 1  # written once, not again


def test_export_carries_the_newest_good_reading_and_leaves_out_a_weak_one(roles, engine):
    st = stories.store(engine)
    stories.write(st, "red-hen", SPEC, n=1)
    [none] = stories.export_stories(st, ids=["red-hen"])
    assert none.structure == ""  # nothing read yet
    facts = [
        {"id": f"f{i}", "kind": "what", "text": "The hen had a seed.", "must_say": ["zebra"], "evidence": ["s1"]}
        for i in range(1, 9)
    ]
    ungrounded = {**STRUCTURE, "facts": facts}
    roles.results["describe-story"] = {"text": "", "json": ungrounded}
    weak = stories.describe(engine, st, "red-hen")
    assert weak is not None
    assert weak.score < stories.STRUCTURE_AT_LEAST  # a fact that says what the story does not
    [left] = stories.export_stories(st, ids=["red-hen"])
    assert left.structure == ""  # a weak reading is not exported
    best = stories.best(st, "red-hen")
    assert best is not None
    roles.results["describe-story"] = {"text": "", "json": STRUCTURE}
    newest = stories.describe(engine, st, "red-hen")
    assert newest is not None
    assert newest.score >= stories.STRUCTURE_AT_LEAST
    [kept] = stories.export_stories(st, ids=["red-hen"])
    assert json.loads(kept.structure) == newest.reading  # the newest reading, whole
    assert "\n" not in kept.structure


def test_a_reading_that_no_longer_fits_the_text_in_use_is_left_out_of_the_export(roles, engine):
    roles.results["describe-story"] = {"text": "", "json": STRUCTURE}
    st = stories.store(engine)
    stories.write(st, "red-hen", SPEC, n=1)
    assert stories.describe(engine, st, "red-hen") is not None
    best = stories.best(st, "red-hen")
    assert best is not None
    other = {**best.story, "paragraphs": ["The text moved under the reading."]}
    assert stories._structure_text(engine, "red-hen", best.id, other) == ""


def test_a_suggestion_with_no_attempt_yet_says_so(roles, engine):
    st = stories.store(engine)
    st.create("red-hen", SPEC)
    assert stories.suggest(st, "red-hen", "shorter") == (None, ["the story has no attempt to edit yet"])


def test_stories_api_suggest_reclaims_review_and_restores_on_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy.orm import Session

    from flashtap import stories_api

    app = create_app()
    q = job_queue(app)
    eng = database(app).engine()
    try:
        st = stories.store(eng)
        st.create("rev-story", SPEC)
        st.set_status("rev-story", "review")

        # 1. Reclaim when in `review` with no waiting job.
        with Session(eng) as s:
            started = stories_api.suggest(s, q, "rev-story", "shorter")
        assert started.story == "rev-story"
        assert st.get("rev-story").status == "review"

        # 2. Enqueue failure resets status back to `draft` and re-raises.
        st.set_status("rev-story", "draft")

        def _fail_enqueue(*_a: Any, **_kw: Any) -> Any:
            raise RuntimeError("queue down")

        monkeypatch.setattr(q, "enqueue", _fail_enqueue)
        with Session(eng) as s, pytest.raises(RuntimeError, match="queue down"):
            stories_api.suggest(s, q, "rev-story", "shorter")
        assert st.get("rev-story").status == "draft"

        # 3. Reclaim finds a waiting job after flipping to `draft`: restores `review` and raises.
        st.set_status("rev-story", "review")
        calls = 0

        def _flip_waiting(*_a: Any, **_kw: Any) -> bool:
            nonlocal calls
            calls += 1
            return calls >= 2

        monkeypatch.setattr(stories_api, "_edit_waiting", _flip_waiting)
        with Session(eng) as s, pytest.raises(ValueError, match="already waiting"):
            stories_api.suggest(s, q, "rev-story", "shorter")
        assert st.get("rev-story").status == "review"
    finally:
        database(app).close()
