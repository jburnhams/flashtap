"""Whole voice clips for the rounds made overnight (voice.check_whole, voice.MadeVoice): made uncut, there and
of a sensible length, with strata-models answered by the plugin's stand-in."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from strata_python.testing import FakeModels, sine_wav

from flashtap import cli, cues, jobs, voice
from flashtap.engine import made, model
from flashtap.engine.policy import Config
from flashtap.learners import store as learners
from flashtap.mechanics import Mode
from flashtap.templates import native_body
from flashtap.templates.runtime import build_template_round, built_round_to_api
from tests import _synthetic as syn
from tests.unit.test_voice_templates import colour_round

NOW = datetime(2026, 6, 1, 3, 0, tzinfo=UTC)
MODES = [Mode.COUNTING, Mode.COLOURS, Mode.SHAPES, Mode.MATCHING]


@pytest.fixture
def store(tmp_path: Path) -> voice.Store:
    return voice.Store(tmp_path / "voice")


class Speaker:
    """`voice.build`'s speak call, answered here: a clip of `seconds`, and every line asked for kept."""

    def __init__(self, tmp_path: Path, seconds: float = 0.5) -> None:
        self.tmp_path, self.seconds, self.asked = tmp_path, seconds, list[tuple[str, dict[str, Any]]]()

    def __call__(self, text: str, **params: Any) -> tuple[dict[str, Any], Any]:
        self.asked.append((text, params))
        path = self.tmp_path / f"tts-{len(self.asked)}.wav"
        path.write_bytes(sine_wav(self.seconds, rate=24000, hz=200 + len(self.asked)))
        return {"path": str(path), "voice": voice.DEFAULT_VOICE}, None


def test_a_whole_build_makes_one_clip_a_line_and_keeps_a_parts_clip(store: voice.Store, tmp_path: Path) -> None:
    line = "Find the duck."
    assert voice.split(line) == ("Find", "the duck.")
    speak = Speaker(tmp_path)
    cut = voice.build(store, [line], speak=speak)
    assert cut.made == ["Find", "the duck."]
    whole = voice.build(store, [line, "the duck."], speak=speak, whole=True)
    assert whole.made == [line]
    assert whole.kept == ["the duck."]  # a part's clip, with a part's short ends, says the same words: not made again
    assert "edge" not in speak.asked[-1][1]
    assert store.read().clips[line].edge is None
    assert voice.parts(line, store.read().clips) == [line]  # a player says the whole clip before any join
    # and the build that cuts leaves the whole clip alone
    again = voice.build(store, [line], speak=speak)
    assert again.made == []


def test_lines_are_made_and_checked_once(store: voice.Store, tmp_path: Path) -> None:
    speak = Speaker(tmp_path)
    lines = ["Find the duck.", "duck", "/ʃ/"]
    first = voice.check_whole(store, [*lines, "duck"], speak=speak)
    assert (first.made, first.wrong) == (lines, {})
    again = voice.check_whole(store, lines, speak=speak)
    assert (again.made, again.wrong) == ([], {})
    assert len(speak.asked) == 3


def test_a_manifest_that_kept_what_was_heard_still_reads(store: voice.Store, tmp_path: Path) -> None:
    """Clips checked before 0.159.0 carry a `heard` field; they are kept, not made again."""
    import json

    speak = Speaker(tmp_path)
    voice.check_whole(store, ["ewe"], speak=speak)
    path = store.root / "manifest.json"
    old = json.loads(path.read_text(encoding="utf-8"))
    old["clips"]["ewe"]["heard"] = "you"
    path.write_text(json.dumps(old), encoding="utf-8")
    again = voice.check_whole(voice.Store(store.root), ["ewe"], speak=speak)
    assert (again.made, again.wrong) == ([], {})


def test_a_line_with_no_clip_or_a_clip_of_a_wrong_length_is_wrong(store: voice.Store, tmp_path: Path) -> None:
    def refuse(text: str, **params: Any) -> tuple[dict[str, Any], Any]:
        raise RuntimeError("CUDA out of memory")

    out = voice.check_whole(store, ["Find the duck."], speak=refuse)
    assert out.wrong == {"Find the duck.": "“Find the duck.” has no clip: CUDA out of memory."}

    long = voice.check_whole(store, ["duck"], speak=Speaker(tmp_path, 9.0))
    assert long.wrong == {"duck": "The clip of “duck” is 9 s long; between 0.1 and 4 was expected."}
    short = voice.check_whole(store, ["cow"], speak=Speaker(tmp_path, 0.02))
    assert list(short.wrong) == ["cow"]
    # a person's recording is theirs: any length
    store.put("hen", sine_wav(8.0, rate=24000), source="recorded", voice="recording")
    assert voice.check_whole(store, ["hen"], speak=Speaker(tmp_path)).wrong == {}


def test_a_clip_whose_file_has_gone_is_made_again_and_a_lost_recording_is_wrong(
    store: voice.Store, tmp_path: Path
) -> None:
    speak = Speaker(tmp_path)
    voice.check_whole(store, ["duck"], speak=speak)
    (store.root / store.read().clips["duck"].file).unlink()
    again = voice.check_whole(store, ["duck"], speak=speak)
    assert (again.made, again.wrong) == (["duck"], {})
    assert (store.root / store.read().clips["duck"].file).is_file()
    rec = store.put("hen", sine_wav(1.0, rate=24000), source="recorded", voice="recording")
    (store.root / rec.file).unlink()
    lost = voice.check_whole(store, ["hen"], speak=speak)
    assert lost.wrong == {"hen": "The clip of “hen” is in the manifest, but its file is missing."}


def _sent(**fields: Any) -> dict[str, Any]:
    return {"template_round": {"say": "Put them in order.", "prompt": "Put them in order.", **fields}}


def test_a_run_is_also_one_line_for_its_replay() -> None:
    said = voice.made_lines(_sent(stimulus={"run": ["Wednesday", "?", "Friday"]}))
    assert said == ["Put them in order.", "Wednesday", "missing", "Friday", "Wednesday, missing, Friday"]


def test_a_sentences_words_are_said_whatever_the_aids() -> None:
    pieces = [{"id": "t0", "word": "dog"}, {"id": "t1", "word": "The"}, {"id": "capital", "word": "Aa"}]
    assert voice.made_lines(_sent(pieces=pieces)) == ["Put them in order."]
    said = voice.made_lines(_sent(pieces=pieces, stimulus={"builder": {"capital": True, "stop": False}}))
    assert said == ["Put them in order.", "dog", "The"]


def test_a_basket_round_says_every_count_it_can_be_given() -> None:
    said = voice.made_lines(
        _sent(interaction="give_n", pieces=[{"id": "a", "word": "duck"}], places=[{"id": "b", "word": "the basket"}])
    )
    counts = ["You put 0 in the basket.", "You put 1 in the basket."]
    assert said == ["Put them in order.", *counts, "That’s too many.", "That’s not enough."]  # turns.ts placeFeedback
    chart = _sent(interaction="build_chart", say_on_hover=True, options=[{"word": "1 leopard, 5 rams"}])
    assert "1 leopard, 5 rams" not in voice.made_lines(chart)  # what a chart is judged by, never a tile
    assert "That’s too many." not in voice.made_lines(_sent())  # only where a count is given


def test_a_built_in_basket_round_says_them_too() -> None:
    from flashtap import rounds

    with native_body.use_template_specs(syn.synthetic_templates_for_modes([Mode.GIVE, Mode.COUNTING])):
        basket = {"round": rounds.generate(Mode.GIVE, 3, seed=7).model_dump(mode="json")}
        counting = {"round": rounds.generate(Mode.COUNTING, 3, seed=7).model_dump(mode="json")}
    assert {"That’s too many.", "That’s not enough."} <= set(voice.made_lines(basket))
    assert "That’s too many." not in voice.made_lines(counting)


def test_a_recording_kept_meanwhile_is_not_the_clip_forgotten(store: voice.Store) -> None:
    made_clip = store.put("duck", sine_wav(0.5, rate=24000), source="generated", voice="bf_emma")
    store.put("duck", sine_wav(0.6, rate=24000), source="recorded", voice="recording")
    assert not store.remove("duck", made_clip.file)
    assert store.read().clips["duck"].source == "recorded"


@pytest.fixture
def db(db_env: str) -> Iterator[Session]:
    specs = syn.synthetic_templates_for_modes(MODES)
    engine = create_engine(db_env)
    syn.seed_synthetic_db(engine, templates=list(specs.values()), live_ids=list(specs), include_overlays=False)
    with native_body.use_template_specs(specs), Session(engine) as s:
        yield s
    engine.dispose()


def _make(db: Session, learner: str, **kw: Any) -> made.Made:
    config = Config(choices=3, tries=0, live=[m.value for m in MODES])
    now = kw.pop("now", NOW)
    return made.make(db, learner, model.graph(), config, now, factor=2, floor=6, shares=SHARES, **kw)


SHARES = made.parse_shares(made.DEFAULT_SHARES)


def test_a_made_rounds_lines_are_what_the_round_says(db: Session) -> None:
    learner = learners.add_learner(db, "Fox").id
    out = _make(db, learner)
    for r in made.rounds_of(db, out.set_id):
        said = voice.made_lines(r.payload)
        assert said
        assert len(set(said)) == len(said)
        shown = r.payload["round"]
        assert set(voice.segments(shown["say"])) <= set(said)


def test_a_template_rounds_lines_come_from_the_round_built_again(db_env: str) -> None:
    spec = colour_round()
    engine = create_engine(db_env)
    syn.seed_synthetic_db(engine, templates=[spec], live_ids=[spec.id], include_overlays=False)
    try:
        for level in (0, 1):
            built = build_template_round(engine, spec.id, level=level, seed=7)
            payload = {"template_round": built_round_to_api(built).model_dump(mode="json")}
            said = voice.made_lines(payload)
            assert set(said) == {x for x in voice.template_lines(built, spec.steps[level]) if x}
            assert any(x.startswith("The right one was the ") for x in said)  # what the record does not send
            words = {o.word for o in built.built.options}
            assert words <= set(said)  # tiles say their names on hover at every step
    finally:
        engine.dispose()


def test_the_night_drops_a_round_whose_voice_fails_and_names_it(
    db: Session, store: voice.Store, tmp_path: Path
) -> None:
    learner = learners.add_learner(db, "Fox").id
    check = voice.MadeVoice(store, speak=Speaker(tmp_path))
    good = _make(db, learner, voiced=check)
    assert good.status == made.GOOD
    assert good.dropped == {}
    rows = made.rounds_of(db, good.set_id)
    # the round's own lines, and its kind's short cue, which the stored round does not carry
    said = {x for r in rows for x in voice.made_lines(r.payload)}
    said |= {c[1] for r in rows if (c := cues.of(r.mode)) and c[1]}
    assert said == check.lines
    clips = store.read().clips
    assert said <= set(clips)
    assert all(clips[x].edge is None for x in said)  # every line whole: none is a head or a tail
    assert check.result() == {
        "checked": True,
        "lines": len(said),
        "made": len(said),
    }

    def refuse(text: str, **params: Any) -> tuple[dict[str, Any], Any]:
        raise RuntimeError("no GPU")

    other = learners.add_learner(db, "Owl").id
    bad = _make(db, other, voiced=voice.MadeVoice(voice.Store(tmp_path / "empty"), speak=refuse))
    assert bad.status == made.FAILED
    assert any("has no clip: no GPU." in why for whys in bad.dropped.values() for why in whys)


def test_no_transaction_is_open_while_a_rounds_lines_are_voiced(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """New lines can take half an hour, and Postgres ends a session idle in a transaction after two minutes."""
    learner = learners.add_learner(db, "Fox").id
    held: list[bool] = []

    def voiced(_payload: Any) -> list[str]:
        held.append(db.in_transaction())
        return []

    first = _make(db, learner, voiced=voiced)
    assert first.status == made.GOOD
    again = _make(db, learner, now=NOW + timedelta(days=1), voiced=voiced)  # with rounds carried between the waits
    assert again.status == made.GOOD
    assert again.carried > 0
    before = len(held)
    real = made.problems
    seen: list[int] = []

    def once_wrong(payload: Any) -> list[str]:  # every other round must be made again, so its new one is voiced
        seen.append(1)
        return ["Changed."] if len(seen) % 2 else real(payload)

    monkeypatch.setattr(made, "problems", once_wrong)
    config = Config(choices=3, tries=0, live=[m.value for m in MODES])
    quick = made.quick(db, learner, model.graph(), config, NOW, factor=2, floor=6, shares=SHARES, voiced=voiced)
    assert quick.status == made.GOOD
    assert len(held) > before
    assert not any(held)


def test_a_night_that_fails_after_a_wait_leaves_the_set_before_as_it_was(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    learner = learners.add_learner(db, "Fox").id
    first = _make(db, learner)
    rows = {r.id: (r.watch, r.negative, r.state) for r in made.rounds_of(db, first.set_id)}
    monkeypatch.setattr(made.marks, "negative", lambda *_a: True)  # tonight every round would be marked negative
    monkeypatch.setattr(made, "NEGATIVE_SHARE", 1)
    monkeypatch.setattr(made, "steady_from", lambda *_a: True)
    calls: list[int] = []

    def voiced(_payload: Any) -> list[str]:
        calls.append(1)
        return [] if len(calls) < 3 else ["No clip."]

    bad = _make(db, learner, now=NOW + timedelta(days=1), voiced=voiced)
    assert bad.status == made.FAILED
    assert len(calls) >= 3
    db.expire_all()
    assert {r.id: (r.watch, r.negative, r.state) for r in made.rounds_of(db, first.set_id)} == rows


def test_a_round_whose_lines_cannot_be_worked_out_is_dropped_not_the_night(db: Session) -> None:
    def broken(_payload: Any) -> list[str]:
        raise KeyError("template gone")

    out = _make(db, learners.add_learner(db, "Fox").id, voiced=broken)
    assert out.status == made.FAILED
    assert any(
        why.startswith("Its voice could not be checked: KeyError") for whys in out.dropped.values() for why in whys
    )


def test_the_job_voices_the_night_when_strata_models_answers(
    db: Session,
    fake_models: FakeModels,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from flashtap.server.app import create_app, job_queue

    def speak(params: dict[str, object]) -> dict[str, object]:
        path = tmp_path / f"tts-{len(fake_models.jobs)}.wav"
        path.write_bytes(sine_wav(0.3, rate=24000, hz=200 + len(fake_models.jobs)))
        return {"path": str(path), "duration_s": 0.3, "sample_rate": 24000, "voice": params["voice"]}

    fake_models.results["speak"] = speak
    fake_models.models["speak"] = "kokoro-v1"
    monkeypatch.setenv("FLASHTAP_MADE_FLOOR", "6")
    learners.add_learner(db, "Fox")
    q = job_queue(create_app())
    q.enqueue(jobs.ROUNDS_MAKE)
    step = q.step(jobs.HANDLERS)
    assert step is not None
    job = q.get(step.id)
    assert job is not None
    assert (job.state, job.error) == ("done", None)
    assert job.result["failed"] == []
    v = job.result["voice"]
    assert v["checked"] is True
    assert v["lines"] == v["made"] > 0
    assert not any(j["role"] == "transcribe" for j in fake_models.jobs)  # the voice is trusted: no clip is played back
    assert job.result["dropped"] == 0
    clips = voice.Store(voice.home()).read().clips
    assert len(clips) == v["lines"]

    assert cli.main(["rounds", "make", "--learner", "Fox"]) == 0
    shown = capsys.readouterr().out
    assert f"voice: {v['lines']} lines, 0 clips made" in shown

    fake_models.down = True
    assert voice.made_voice() is None
    assert cli.main(["rounds", "make", "--learner", "Fox"]) == 0
    assert "strata-models does not answer: no clip was made or checked" in capsys.readouterr().out


def _board(stimulus: dict[str, Any]) -> list[str]:
    return voice.made_lines(
        {"template_round": {"interaction": "verifier_check", "say": "What comes next?", "stimulus": stimulus}}
    )


def test_a_boards_tiles_and_its_own_instruction_are_said() -> None:
    assert _board(
        {
            "kind": "pattern_continue",
            "instruction": "Put in the next three.",
            "rows": [{"shown": [{"token": "t", "shape": "triangle", "colour": "yellow"}], "ask": 3}],
            "bank": [
                {"token": "red", "colour": "red"},
                {"token": "duck", "count": 2},
                {"token": "star", "colour": "blue"},
            ],
        }
    ) == ["What comes next?", "Put in the next three.", "yellow triangle", "red", "2 duck", "blue star"]


def test_a_boards_labels_are_said_but_not_its_numbers_or_passages() -> None:
    long = "a label that is as long as a sentence"
    said = _board(
        {
            "kind": "comparison_count",
            "prompt": "What comes next?",
            "scene": [{"label": "ducks"}, {"label": "7"}, {"name": long}],
        }
    )
    assert said == ["What comes next?", "ducks"]
    assert _board({"show": "duck", "label": "ducks"}) == ["What comes next?"]  # not a board of its own


def test_only_lines_no_clip_says_are_unmade(store: voice.Store, tmp_path: Path) -> None:
    voice.build(store, ["Look again."], speak=Speaker(tmp_path))
    assert voice.unmade(store, ["Look again. Keep counting.", "Keep counting."]) == ["Keep counting."]
