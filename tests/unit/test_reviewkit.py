"""The review kit (src/flashtap/reviewkit.py): what a reviewer is given for a kind, with the answer kept out of the blind view."""

import json
from pathlib import Path

import pytest

from flashtap import content, reviewkit, rounds, voice
from flashtap.content import bundle
from flashtap.mechanics import Mechanic, Mode
from tests import _synthetic as syn


@pytest.fixture
def kit_for(tmp_path: Path):
    def make(mode: Mode, seeds: tuple[int, ...] = (11, 207)) -> dict:
        reviewkit.make([mode], tmp_path / "kits", seeds=seeds, store=voice.Store(tmp_path / "voice"))
        return json.loads((tmp_path / "kits" / mode.value / "kit.json").read_text(encoding="utf-8"))

    return make


def test_the_kit_holds_the_kind_its_skills_levels_and_a_round_for_every_step_and_seed(kit_for) -> None:
    doc = kit_for(Mode.COUNTING)
    kind = doc["kind"]
    t = rounds.TEMPLATES[Mode.COUNTING]
    assert kind["mode"] == "counting"
    assert kind["name"] == t.name
    assert kind["description"] == t.description
    primary = next(s for s in kind["skills"] if s["role"] == "primary")
    assert primary["title"]
    assert primary["description"]
    assert primary["needs"]
    assert kind["band"]["title"]
    assert kind["levels"][0]["says"] == t.levels[0].says
    assert len(doc["rounds"]) == len(t.levels) * 2
    assert "aids" in doc["guide"].lower()


def test_the_blind_view_never_holds_what_gives_the_answer_and_the_key_does(kit_for) -> None:
    doc = kit_for(Mode.COUNTING)
    for r in doc["rounds"]:
        text = json.dumps(r["blind"])
        assert "correct" not in text
        assert "feedback" not in text
        assert '"answer"' not in text
        assert r["key"]["kind"] == "choose"
        assert r["key"]["answer"] in {o["id"] for o in r["blind"]["options"]}
        assert sum(o["correct"] for o in r["key"]["options"]) == 1


def test_a_place_round_keeps_where_each_piece_goes_in_the_key_only(kit_for) -> None:
    mode = next(m for m, t in rounds.TEMPLATES.items() if t.mechanic is Mechanic.SEQUENCE and m not in rounds.DISABLED)
    r = kit_for(mode, (11,))["rounds"][0]
    assert r["key"]["kind"] == "place"
    assert all(p["takes"] for p in r["key"]["places"])
    assert all("takes" not in p for p in r["blind"]["places"])


def test_rounds_are_the_same_every_time_and_ids_name_kind_step_and_seed(kit_for, tmp_path: Path) -> None:
    a = kit_for(Mode.COUNTING)
    b = kit_for(Mode.COUNTING)
    assert a == b
    assert a["rounds"][0]["id"] == reviewkit.round_id(Mode.COUNTING, 0, 11) == "counting-L0-s11"
    assert a["rounds"][0]["url"] == "review/round?mode=counting&seed=11&level=0"


def test_said_lines_carry_their_clip_when_built_and_say_which_come_before_an_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = voice.Store(tmp_path / "voice")
    r = rounds.at_level(Mode.COUNTING, 0, 11)
    wav = _wav(0.2)
    store.put(r.say, wav, source="generated", voice="v")
    reviewkit.make([Mode.COUNTING], tmp_path / "kits", seeds=(11,), levels=(0,), store=store)
    doc = json.loads((tmp_path / "kits" / "counting" / "kit.json").read_text(encoding="utf-8"))
    said = {s["line"]: s for s in doc["rounds"][0]["said"]}
    asked = said[r.say]
    assert asked["before_answer"]
    assert len(asked["clips"]) == 1
    assert asked["seconds"] is not None
    assert asked["source"] == "generated"
    assert (tmp_path / "kits" / "counting" / asked["clips"][0]).is_file()
    others = [s for line, s in said.items() if line != r.say]
    assert others
    assert all(s["clips"] == [] and s["source"] is None for s in others)
    names = {o.word for o in r.options}  # heard as a mouse comes over them, so before an answer too
    assert {s["line"] for s in others if s["before_answer"]} <= names
    assert not all(s["before_answer"] for s in others)


def test_a_line_made_only_of_a_persons_recording_says_so(tmp_path: Path) -> None:
    store = voice.Store(tmp_path / "voice")
    r = rounds.at_level(Mode.COUNTING, 0, 11)
    store.put(r.say, _wav(0.2), source="recorded", voice="recording")
    reviewkit.make([Mode.COUNTING], tmp_path / "kits", seeds=(11,), levels=(0,), store=store)
    doc = json.loads((tmp_path / "kits" / "counting" / "kit.json").read_text(encoding="utf-8"))
    assert {s["line"]: s["source"] for s in doc["rounds"][0]["said"]}[r.say] == "recorded"


def _wav(seconds: float) -> bytes:
    import io
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * int(16000 * seconds))
    return buf.getvalue()


def test_parse_modes_takes_all_or_names_and_refuses_an_unknown_kind() -> None:
    assert Mode.COUNTING in reviewkit.parse_modes(["all"])
    assert not set(reviewkit.parse_modes(["all"])) & rounds.DISABLED
    assert reviewkit.parse_modes(["counting"]) == [Mode.COUNTING]
    with pytest.raises(ValueError, match="nope"):
        reviewkit.parse_modes(["nope"])


def test_the_blind_view_of_mixing_paints_holds_no_result_colours(kit_for) -> None:
    r = kit_for(Mode.MIX_COLOURS, (11,))["rounds"][0]
    assert r["blind"]["mixer"]["paints"]
    assert "mixes" not in r["blind"]["mixer"]
    assert "mixes" not in json.dumps(r["blind"])


def test_parse_modes_refuses_mixed_which_has_no_kind_of_its_own() -> None:
    with pytest.raises(ValueError, match="mixed"):
        reviewkit.parse_modes(["mixed"])


_MODES = (Mode.COUNTING, Mode.MISSING, Mode.MIX_COLOURS, Mode.ORDER, Mode.SAME_PICTURE, Mode.SAME_START, Mode.SOUNDS)


def test_before_answer_covers_a_runs_parts_and_read_aloud_tile_words() -> None:
    r = next(r for m in _MODES if m not in rounds.DISABLED for r in [rounds.at_level(m, 0, 11)] if r.run)
    assert set(r.run) - {"?"} <= reviewkit._asked(r)  # pyright: ignore[reportPrivateUsage]
    read = next(
        r
        for m in _MODES
        if m not in rounds.DISABLED
        for r in [rounds.at_level(m, 0, 11)]
        if r.read_aloud or r.say_on_hover
    )
    assert {o.word for o in read.options} <= reviewkit._asked(read)  # pyright: ignore[reportPrivateUsage]


def test_a_count_of_seeds_gives_each_step_its_own_seeds_at_every_count() -> None:
    for count in (3, 4, 8):
        rs = reviewkit.sample(Mode.SOUNDS, count)
        steps = len(rounds.TEMPLATES[Mode.SOUNDS].levels)
        assert len(rs) == steps * count
        by_step = [tuple(r.seed for r in rs[n * count : (n + 1) * count]) for n in range(steps)]
        assert len(set(by_step)) == steps  # no two steps repeat the same seeds (the same order, at 8)
    first = {r.seed for r in reviewkit.sample(Mode.SOUNDS, 3)}
    assert len(first) > 3  # more than three seeds are drawn across the steps


def test_a_kit_of_picture_words_carries_the_word_table_and_how_to_propose_a_change(kit_for) -> None:
    words = kit_for(Mode.SAME_START)["words"]
    assert "| nut | noto:peanuts |" in words["table"]
    assert "peanut" in words["table"]
    assert "word_change" in words["how"]


def test_a_kit_of_numbers_carries_no_word_table(kit_for) -> None:
    assert "words" not in kit_for(Mode.COUNTING)


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(syn.synthetic_templates_for_modes(_MODES)):
        yield


def test_reviewkit_unknown_skills_and_names_mode() -> None:
    from flashtap import content
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    empty_summary = content.ContentSummary(
        packs=[], sources=[], objectives=[], domains=[], strands=[], skills=[], misconceptions=[], phonics=[]
    )
    unknown = reviewkit._skills(Mode.COUNTING, empty_summary)  # pyright: ignore[reportPrivateUsage]
    assert unknown
    assert "title" not in unknown[0]

    matching_tpl = syn.synthetic_legacy_mode_templates()[Mode.MATCHING.value]
    matching_with_names = matching_tpl.model_copy(
        update={
            "generator": matching_tpl.generator.model_copy(
                update={"params": {**matching_tpl.generator.params, "names_mode": "told"}}
            )
        }
    )
    with native_body.use_template_specs({Mode.MATCHING.value: matching_with_names}):
        assert reviewkit._names(Mode.MATCHING) == "told"  # pyright: ignore[reportPrivateUsage]

    from strata_python.templates import SkillLink

    unknown_tpl = matching_tpl.model_copy(
        update={
            "curriculum": matching_tpl.curriculum.model_copy(
                update={"skills": (SkillLink(skill="no.such.skill", role="primary"),)}
            )
        }
    )
    got = reviewkit._template_skills(unknown_tpl, empty_summary)  # pyright: ignore[reportPrivateUsage]
    assert got
    assert got[0]["id"] == "no.such.skill"


def test_a_repeated_line_of_the_question_is_listed_each_time(tmp_path: Path) -> None:
    store = voice.Store(tmp_path / "voice")
    question = voice.segments("Rain, go away. Come again. Rain, go away.")
    lines = reviewkit._as_said(question, [*question, "Yes!", "Yes!"])  # pyright: ignore[reportPrivateUsage]
    said = reviewkit._clips(lines, store, tmp_path)  # pyright: ignore[reportPrivateUsage]
    assert [s["line"] for s in said] == ["Rain, go away.", "Come again.", "Rain, go away.", "Yes!"]


def test_a_template_kit_lists_the_question_in_order_and_a_heard_line_as_said_before_the_tap(tmp_path: Path) -> None:
    made = syn.synthetic_template(
        "syn_refrain",
        "flashtap.authored_choice",
        params={"question": "Rain, go away. Rain, go away.", "answer": "rain", "others": ["sun"], "hear": "Drip drop."},
        area="literacy",
    )
    folder = reviewkit.make_template(made, tmp_path / "kits", seeds=(1,), store=voice.Store(tmp_path / "voice"))
    said = json.loads((folder / "kit.json").read_text(encoding="utf-8"))["rounds"][0]["said"]
    assert [s["line"] for s in said[:2]] == ["Rain, go away.", "Rain, go away."]
    assert [s["before_answer"] for s in said if s["line"] == "Drip drop."] == [True]


def test_a_built_in_rounds_replayed_line_is_said_before_the_tap() -> None:
    [first] = reviewkit.sample(Mode.COUNTING, (1,), (0,))
    r = first.model_copy(update={"hear": "Drip drop."})
    assert "Drip drop." in reviewkit._asked(r)  # pyright: ignore[reportPrivateUsage]


def test_a_bundle_skill_says_what_comes_before_it() -> None:
    (skill,) = reviewkit.skills_dossier(["english.word_reading.read_tch_dge_ge"])["skills"]
    assert [n["relation"] for n in skill["needs"]] == ["prerequisite-strong"]
    assert all("." not in n["skill"] for n in skill["needs"])  # titles a reviewer can judge by, not ids


def test_a_skill_a_wider_one_is_made_of_is_not_said_to_come_before_it() -> None:
    b = bundle.load()
    strong = {e.to for e in b.edges if e.relation == "prerequisite-strong"}
    part = next(e.to for e in b.edges if e.relation == "part-of" and e.to not in strong)
    assert reviewkit.skills_dossier([part])["skills"][0]["needs"] == []


def test_a_kind_that_follows_another_says_so() -> None:
    spec = syn.synthetic_template(
        "number_grid_typed", "strata.maths.number_grid", mechanic="encode_compose", scoring="verifier_check"
    )
    summary = content.summarise(content.load(), {m.value: ids for m, ids in rounds.MODE_SKILLS.items()})
    assert reviewkit.template_dossier(spec, 1, summary)["follows"] is None
    after = spec.model_copy(update={"extensions": {"follows": "number_grid_choice"}})
    assert reviewkit.template_dossier(after, 1, summary)["follows"]["id"] == "number_grid_choice"
    known = spec.model_copy(update={"id": "classification"})  # known from the start, with nothing in its extensions
    assert reviewkit.template_dossier(known, 1, summary)["follows"]["id"] == "odd_even"


def test_a_template_kit_names_a_picture_as_the_board_draws_it_and_leaves_a_word_a_word(tmp_path: Path) -> None:
    """Read as a printed word, "dog" was never asked what it shows, and two pictures of a dog passed in one round."""
    kinds = syn.synthetic_templates_for_modes([Mode.WORD_FOR_PICTURE, Mode.SAME_PICTURE, Mode.READ_WORD])
    blind = {}
    for name, spec in kinds.items():
        folder = reviewkit.make_template(spec, tmp_path, seeds=(1,), levels=(0,), store=voice.Store(tmp_path / "voice"))
        blind[name] = json.loads((folder / "kit.json").read_text(encoding="utf-8"))["rounds"][0]["blind"]
    above = {name: b["stimulus"]["show"] for name, b in blind.items()}
    assert above["word_for_picture"].startswith("noto:")
    assert above["same_picture"].startswith("noto:")
    assert above["read_word"].isalpha()  # printed to be read
    assert {o["picture"] for o in blind["word_for_picture"]["options"]} == {None}
    assert all(o["picture"].startswith("noto:") for o in blind["same_picture"]["options"])


def test_a_template_kit_names_the_pictures_of_pieces_and_places_too(tmp_path: Path) -> None:
    (spec,) = syn.synthetic_templates_for_modes([Mode.PICTURE_TWINS]).values()
    folder = reviewkit.make_template(spec, tmp_path, seeds=(1,), levels=(0,), store=voice.Store(tmp_path / "voice"))
    blind = json.loads((folder / "kit.json").read_text(encoding="utf-8"))["rounds"][0]["blind"]
    for part in ("pieces", "places"):
        assert blind[part]
        assert all(t["picture"].startswith("noto:") for t in blind[part]), part


def test_a_template_kit_shows_nothing_where_the_board_has_no_artwork_to_draw(tmp_path: Path) -> None:
    """The kit kept the name of a picture nobody has made, so a reviewer judged one the learner never sees."""
    made = syn.synthetic_template(
        "syn_no_art",
        "flashtap.authored_choice",
        params={"question": "Where does rain come from?", "answer": "clouds", "others": ["soil"]}
        | {"picture": "diagram:nobody-has-drawn-this"},
    )
    folder = reviewkit.make_template(made, tmp_path, seeds=(1,), store=voice.Store(tmp_path / "voice"))
    blind = json.loads((folder / "kit.json").read_text(encoding="utf-8"))["rounds"][0]["blind"]
    assert blind["stimulus"]["show"] == ""
