"""flashtap.player.journey: a learner's journey for the player, planned by the engine, its rounds and clips made ahead."""

import json
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from flashtap import cli, rounds, soundclips, talk, voice
from flashtap.engine import model, policy
from flashtap.engine.model import Knowledge
from flashtap.engine.policy import Candidate, Config, Why
from flashtap.learners import db as learner_db
from flashtap.learners import store
from flashtap.learners.evidence import Event, SkillUse, Told
from flashtap.mechanics import Mode
from flashtap.player import journey
from flashtap.player.journey import Journey
from flashtap.player.rule import Walk

T0 = datetime(2026, 11, 30, 18, 0, tzinfo=UTC)
G = model.graph()
CONFIG = Config(choices=4, tries=2)
FIRST = {Mode.SAME_PICTURE, Mode.SAME_COLOUR, Mode.SAME_SHAPE, Mode.SAME_NUMBER}  # where a new learner begins


def make(
    k: Knowledge, *, book: talk.Book | None = None, manifest: voice.Manifest | None = None, jid: str = "j1"
) -> Journey:
    return journey.make(
        k,
        learner_id="f0f0",
        nickname="Fox",
        config=CONFIG,
        now=T0,
        book=book or talk.Book(),
        manifest=manifest or voice.Manifest(),
        journey_id=jid,
        per_step=3,
    )


def event(mode: Mode, right: bool, at: datetime, level: int | None) -> Event:
    shape = model.SHAPE[mode]
    choices = rounds.TEMPLATES[mode].levels[level].choices if level is not None else 4
    return Event(
        event_id=uuid.uuid4().hex,
        session_id="s1",
        mode=mode.value,
        version=shape.version,
        choices=choices,
        seed=1,
        level=level,
        mechanic=shape.mechanic.value,
        options=shape.options(choices, level),
        skills=[SkillUse(skill=s, role=r) for s, r in shape.roles],
        asked="next",
        presented_at=at,
        answered_at=at + timedelta(seconds=3),
        first_answer={},
        first_correct=right,
        tries=1,
        outcome="right",
    )


def test_a_new_learners_journey_is_the_first_steps_from_the_easiest_with_every_step_made() -> None:
    j = make(Knowledge(G))
    assert {t.mode for t in j.topics} == FIRST
    assert j.reviews == []
    assert all(t.why is Why.PLACEMENT and t.start == 0 for t in j.topics)
    assert j.rule.up_after == 1  # a new learner climbs on every right answer, to find their level
    for t in j.topics:
        levels = rounds.TEMPLATES[t.mode].levels
        assert [s.level for s in t.steps] == list(range(len(levels)))
        for s in t.steps:
            assert s.says == levels[s.level].says
            assert len(s.rounds) == 3
            assert len({r.seed for r in s.rounds}) == 3
            for r in s.rounds:
                # voiced seeds, the answer kept for the Worker, the step's choices and Flashtap's tries
                assert r.seed < voice.swept_seeds(t.mode)
                assert r.answer
                assert r.level == s.level
                assert r.choices == levels[s.level].choices
                assert r.tries == rounds.tries_allowed(2, r)
    assert (j.format, j.learner_id, j.nickname, j.evidence, j.tries) == ("flashtap-journey@1", "f0f0", "Fox", 0, 2)
    # the same journey id makes the same rounds; another makes others
    assert make(Knowledge(G)).topics == j.topics
    assert make(Knowledge(G), jid="j2").topics != j.topics
    assert Journey.model_validate_json(j.model_dump_json()) == j


def test_the_rule_follows_the_engines_confidence() -> None:
    k = Knowledge(G)
    assert journey.rule_for(k).model_dump()["up_after"] == 1
    k.counted = journey.SETTLED
    assert (journey.rule_for(k).up_after, journey.rule_for(k).down_after) == (2, 1)
    k.recent = [False] * 8  # struggling everywhere: one more for each degree, never more than UP_MOST
    assert journey.rule_for(k).up_after == journey.UP_MOST
    k.counted = 0
    k.recent = [True, True, True, False, True, True, True, False]  # a quarter missed
    assert journey.rule_for(k).up_after == 2


def test_a_learner_who_knows_a_lot_is_checked_in_new_forms_and_reviews_what_they_know() -> None:
    k = Knowledge(G)
    for i, skill in enumerate(G.skills):  # a grown-up says they can do every one
        k.tell(Told(id=f"{i:032x}", skill=skill, says="can", observer="parent", at=T0 - timedelta(days=2)))
    for n in range(6):  # and they answer Same number right, up its steps
        k.observe(event(Mode.SAME_NUMBER, True, T0 - timedelta(days=1, minutes=-n), n % 4))
    j = make(k)
    topics, reviews = journey.plan(k, CONFIG, T0, "j1")
    # Same number, known and practised, is checked in its held-out form; the rest is kept going at its own step
    assert [(t.mode, t.why) for t in j.topics] == [(Mode.NUMBER_TWINS, Why.TRANSFER)]
    assert j.reviews
    assert all(t.why in journey.KEPT and len(t.steps) == 1 for t in j.reviews)
    assert [(t.mode, t.start) for t in j.reviews] == [(c.mode, c.level) for c in reviews]
    assert [t.start for t in j.topics] == [c.level for c in topics]
    assert j.evidence == k.counted > 0


def test_with_nothing_left_to_teach_the_journey_keeps_what_they_know_going() -> None:
    k = Knowledge(G)
    for i, skill in enumerate(G.skills):
        k.tell(Told(id=f"{i:032x}", skill=skill, says="can", observer="parent", at=T0 - timedelta(days=2)))
    j = make(k)
    assert j.topics
    assert all(t.why in journey.KEPT for t in j.topics)
    assert j.reviews == []


def test_topics_alternate_areas_and_take_few_new_skills() -> None:
    def cand(mode: Mode, skill: str, action: Why, utility: float) -> Candidate:
        zero = dict.fromkeys(
            ("p_right", "learning", "information", "retention", "enjoyment", "frustration", "repetition", "diagnostic"),
            0.0,
        )
        return Candidate(
            mode=mode,
            skill=skill,
            action=action,
            contrast=False,
            utility=utility,
            probability=0,
            set_aside=None,
            **zero,
        )

    maths = [cand(Mode.COUNTING, "maths.a", Why.PRACTISE, 5), cand(Mode.MISSING, "maths.b", Why.PRACTISE, 4)]
    words = [cand(Mode.LETTERS, "literacy.a", Why.INTRODUCE, 3), cand(Mode.SOUNDS, "literacy.b", Why.INTRODUCE, 2)]
    later = cand(Mode.CAPITALS, "literacy.c", Why.INTRODUCE, 1)
    out = journey._ordered([*maths, *words, later], 9, 2)  # pyright: ignore[reportPrivateUsage]
    assert [c.skill for c in out] == ["maths.a", "literacy.a", "maths.b", "literacy.b"]
    assert policy.area("maths.a") != policy.area("literacy.a")


def test_the_talk_has_the_nickname_and_the_journeys_kinds_only() -> None:
    book = talk.Book(lines={"right": [talk.Written(text="Brilliant, {name}!", model="m", made=T0.isoformat())]})
    j = make(Knowledge(G), book=book)
    assert j.talk["right"] == ["Yes!", "Brilliant, Fox!"]
    assert "pick" not in j.talk  # the player offers no choice of two
    assert {k for k in j.talk if k.startswith("intro.")} == {talk.intro_key(m) for m in FIRST}


def test_every_line_needs_a_generated_clip() -> None:
    j = make(Knowledge(G))
    lines = journey.said(j, j.talk)
    assert set(j.clips.missing) == set(lines)
    assert not j.clips.ready
    assert "Brilliant, Fox!" not in lines
    assert "Yes!" in lines
    assert set(voice.APP_LINES) <= set(lines)
    made = voice.Clip(file="clips/abc.wav", source="generated", voice="v", seconds=1, made="2026-11-30")
    recorded = made.model_copy(update={"file": "clips/rec.wav", "source": "recorded"})
    m = voice.Manifest(clips=dict.fromkeys(lines, made) | {lines[0]: recorded})
    c = journey.clips(lines, m)
    assert c.missing == {lines[0]: "recorded only"}
    assert c.files[lines[1]] == "abc.wav"
    # a sound fetched from the shared recordings goes out; one recorded on the Sounds screen never does
    fetched = recorded.model_copy(update={"voice": soundclips.VOICE})
    f = journey.clips(lines, voice.Manifest(clips=dict.fromkeys(lines, made) | {lines[0]: fetched}))
    assert f.missing == {}
    assert f.files[lines[0]] == "rec.wav"
    full = journey.clips(lines, voice.Manifest(clips=dict.fromkeys(lines, made)))
    assert full.ready
    assert make(Knowledge(G), manifest=voice.Manifest(clips=dict.fromkeys(lines, made))).clips.ready


def test_a_line_made_as_a_head_and_a_tail_is_sent_as_both_clips() -> None:
    made = voice.Clip(file="clips/abc.wav", source="generated", voice="v", seconds=1, made="2026-12-01")
    m = voice.Manifest(clips={"Find": made, "the cow.": made.model_copy(update={"file": "clips/cow.wav"})})
    c = journey.clips(["Find the cow.", "Find the hen."], m)
    assert c.files == {"Find": "abc.wav", "the cow.": "cow.wav"}  # under their own text, as the player looks them up
    assert c.missing == {"Find the hen.": "none"}


def test_every_line_of_a_journey_is_one_the_voice_build_makes() -> None:
    """The rounds are made with seeds the voice build's sweep goes through, so it says each of their lines: the sweep
    makes each step's rounds at the first step with the same choices and top (`voice._sweep_kind`), which say the
    same lines. (The sweep itself takes minutes; `test_voice.py` checks that seeds beyond it add no line.)"""
    j = make(Knowledge(G))
    for t in j.topics:
        levels = rounds.TEMPLATES[t.mode].levels
        for s in t.steps:
            first = next(
                i for i, x in enumerate(levels) if (x.choices, x.top) == (levels[s.level].choices, levels[s.level].top)
            )
            for r in s.rounds:
                swept = rounds.at_level(t.mode, first, r.seed)
                assert r.seed < voice.swept_seeds(t.mode)
                assert set(voice.round_lines(r)) == set(voice.round_lines(swept))


def test_the_rule_walks_a_journey() -> None:
    j = make(Knowledge(G))
    topics, reviews = j.shapes()
    assert [s.rounds for s in topics] == [[3] * len(t.steps) for t in j.topics]
    w = Walk(topics, reviews, j.rule, j.seed)
    play, _ = w.next()
    assert (play.topic, play.step) == (0, j.topics[0].start)


def test_a_journey_from_the_database(db_session: Session) -> None:
    fox = store.add_learner(db_session, "Fox", at=T0 - timedelta(days=1)).id
    j = journey.build(db_session, fox, G, CONFIG, T0, book=talk.Book(), manifest=voice.Manifest(), titles={})
    assert (j.learner_id, j.nickname, j.evidence) == (fox, "Fox", 0)
    assert {t.mode for t in j.topics} == FIRST
    with pytest.raises(KeyError):
        journey.build(db_session, "nobody", G, CONFIG, T0, book=talk.Book(), manifest=voice.Manifest())


def test_the_cli_makes_a_journey_and_exits_1_while_a_clip_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    engine = learner_db.open_engine()
    with Session(engine) as s:
        fox = store.add_learner(s, "Fox", at=T0).id
    engine.dispose()
    out = tmp_path / "journey.json"
    assert cli.main(["player", "journey", fox, "--out", str(out), "--per-step", "2"]) == 1
    printed = capsys.readouterr().out.splitlines()
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["format"] == "flashtap-journey@1"
    assert saved["learner_id"] == fox
    assert printed[0] == f"journey {saved['id']} for Fox, from 0 counted answer(s)"
    assert printed[1] == "rule: up after 1 right, down after 1 missed"
    assert any(line.startswith("clips: 0 of ") for line in printed)
    assert any(line.startswith("missing clip (none): ") for line in printed)
    assert cli.main(["player", "journey", "nobody"]) == 2
    assert "No learner nobody" in capsys.readouterr().err


def test_the_cli_rehearses(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    from flashtap.engine import simulate

    monkeypatch.setattr(
        simulate, "CONFIG", simulate.CONFIG.model_copy(update={"live": [m.value for m in _SCOPED_MODES]})
    )
    assert cli.main(["player", "rehearse", "--learners", "3", "--sessions", "1", "--rounds", "8"]) == 0
    assert capsys.readouterr().out.startswith("3 simulated learners")
    assert (
        cli.main(
            ["player", "rehearse", "--learners", "3", "--sessions", "1", "--rounds", "8", "--up-after", "2", "--json"]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["rule"]["up_after"] == 2


def test_a_journey_is_planned_with_the_fit_flashtap_serves() -> None:
    """The learned fit a new Flashtap session takes is the one a journey is planned with (Codex on #84)."""
    from test_learned import rows  # pyright: ignore[reportMissingImports, reportUnknownVariableType]

    from flashtap import settings
    from flashtap.engine import learned

    home = Path(settings.SETTINGS.home())
    assert journey.config().fit is None  # none served yet: the hand-set weights
    learned.write(learned.make(rows(2000, size=2.0), T0), home)  # pyright: ignore[reportUnknownArgumentType]
    served = learned.serving(home)
    assert served is not None
    c = journey.config()
    assert (c.fit, c.choices, c.tries) == (served, settings.choices(), settings.tries())
    k = Knowledge(G)
    with_fit = journey.plan(k, c, T0, "j1")[0]
    assert [x.utility for x in with_fit] != [x.utility for x in journey.plan(k, CONFIG, T0, "j1")[0]]


PLAYER_FIXTURE = Path(__file__).resolve().parents[2] / "tests/fixtures/player-journey.json"


def _answers(r: rounds.Round) -> list[dict[str, object]]:
    """A right, a wrong and an impossible first answer to `r`, each with Flashtap's verdict (`store.first_right`)."""
    if r.mechanic in store.PLACE:
        placed: dict[str, str] = {}
        for place in r.places:
            placed.update(dict.fromkeys(place.takes[: place.holds], place.id))
        tries: list[dict[str, object]] = [
            {"placement": placed},
            {"placement": {}},
            {"placement": {"no-such-piece": r.places[0].id}},
        ]
    else:
        wrong = next(o.id for o in r.options if not o.correct)
        tries = [{"option": r.answer}, {"option": wrong}, {"option": "no-such-option"}]
    out: list[dict[str, object]] = []
    for first in tries:
        a = store.AttemptIn.model_validate(
            {
                "event_id": "a" * 32,
                "learner_id": "f0f0f0f0",
                "session_id": "b" * 32,
                "asked": "player",
                "presented_at": T0,
                "answered_at": T0,
                "tries": 1,
                "outcome": "right",
                "first_answer": first,
                **r.model_dump(include={"mode", "version", "choices", "seed", "level", "content"}),
            }
        )
        try:
            verdict: bool | None = store.first_right(a)[1]
        except ValueError:
            verdict = None  # refused: the answer is not one this round has
        out.append({"first_answer": first, "right": verdict})
    return out


def _player_fixture() -> dict[str, object]:
    k = Knowledge(G)
    for i, skill in enumerate(G.skills):  # a learner who knows a lot: reviews as well as topics
        k.tell(Told(id=f"{i:032x}", skill=skill, says="can", observer="parent", at=T0 - timedelta(days=2)))
    for n in range(6):
        k.observe(event(Mode.SAME_NUMBER, True, T0 - timedelta(days=1, minutes=-n), n % 4))
    new = journey.make(
        Knowledge(G),
        learner_id="f0f0f0f0f0f0f0f0f0f0f0f0f0f0f0f0",
        nickname="Fox",
        config=CONFIG,
        now=T0,
        book=talk.Book(),
        manifest=voice.Manifest(),
        journey_id="1" * 32,
        per_step=2,
    )
    known = journey.make(
        k,
        learner_id="f0f0f0f0f0f0f0f0f0f0f0f0f0f0f0f0",
        nickname="Fox",
        config=CONFIG,
        now=T0,
        book=talk.Book(),
        manifest=voice.Manifest(),
        journey_id="2" * 32,
        per_step=2,
    )
    by_mechanic: dict[str, rounds.Round] = {}
    for mode in _SCOPED_MODES:
        if mode not in rounds.DISABLED:
            r = rounds.at_level(mode, 0, 1)
            by_mechanic.setdefault(r.mechanic.value, r)
    return {
        "about": (
            "Two journeys as Flashtap makes them (a new learner's, and one for a learner who knows a lot, with reviews),"
            " and a round of every mechanic with first answers and Flashtap's verdict on each (null: refused), for the"
            " player's Worker tests (player/tests). Written by tests/unit/test_journey.py with UPDATE_FIXTURES=1,"
            " checked by it otherwise; app_version is fixed so a release does not change it."
        ),
        "journeys": [j.model_copy(update={"app_version": "fixture"}).model_dump(mode="json") for j in (new, known)],
        "judged": [
            {"round": r.model_dump(mode="json"), "answers": _answers(r)} for _, r in sorted(by_mechanic.items())
        ],
    }


def test_the_players_fixture_is_flashtaps_journeys_and_verdicts() -> None:
    want = _player_fixture()
    if os.environ.get("UPDATE_FIXTURES"):
        PLAYER_FIXTURE.write_text(json.dumps(want, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assert json.loads(PLAYER_FIXTURE.read_text(encoding="utf-8")) == want
    for j in json.loads(PLAYER_FIXTURE.read_text(encoding="utf-8"))["journeys"]:
        Journey.model_validate(j)


_SCOPED_MODES = [m for m in Mode if m is not Mode.MIXED and not m.value.startswith("lesson_")]


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from flashtap.templates.families.overlays import use_overlay_pool
    from tests import _synthetic as syn

    with (
        native_body.use_template_specs(syn.synthetic_templates_for_modes(_SCOPED_MODES)),
        use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()),
    ):
        yield
