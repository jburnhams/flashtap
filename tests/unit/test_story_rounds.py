"""Hear a story and answer (overlay-backed `flashtap.story_overlay@1`): synthetic story overlay fixtures."""

from __future__ import annotations

import pytest

from flashtap import rounds
from flashtap.engine import pathway, policy
from flashtap.mechanics import Mode
from flashtap.templates import native_body
from flashtap.templates.families import overlays as story_overlays
from flashtap.templates.overlays import overlay_to_story, pack_id_of
from tests import _synthetic as syn

STORIES = syn.synthetic_story_overlays()


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    with (
        native_body.use_template_specs(syn.synthetic_templates_for_modes([Mode.STORY_ANSWER, Mode.STORY_HEARD])),
        story_overlays.use_overlay_pool(stories=STORIES),
    ):
        yield


def test_a_round_says_a_story_then_its_question_and_has_one_right_answer() -> None:
    decoded = {ov.id: overlay_to_story(ov) for ov in STORIES}
    for seed in range(60):
        r = rounds.at_level(Mode.STORY_ANSWER, 3, seed)  # the last step: a whole story, three tiles
        ov, q = next(
            (ov, q)
            for ov in STORIES
            for q in decoded[ov.id].questions
            if q.kind == "detail" and r.say.endswith(q.prompt) and r.say.startswith(ov.extensions["paragraphs"][0])
        )
        assert r.say == f"{' '.join(ov.extensions['paragraphs'])} {q.prompt}"
        key_text = next(c.text for c in q.choices if c.id == q.key[0])
        assert [o.word for o in r.options if o.correct] == [key_text]
        assert {o.word for o in r.options} <= {c.text for c in q.choices}
        assert len(r.options) == min(3, len(q.choices))
        assert r.show not in ov.extensions["paragraphs"][0]
        assert r.say_on_hover
        assert not r.read_aloud


def test_the_first_step_offers_two_answers_and_the_same_seed_gives_the_same_round() -> None:
    assert {len(rounds.at_level(Mode.STORY_ANSWER, 0, s).options) for s in range(40)} == {2}
    assert rounds.at_level(Mode.STORY_ANSWER, 1, 9) == rounds.at_level(Mode.STORY_ANSWER, 1, 9)


def test_only_detail_questions_are_asked_and_every_story_gives_some() -> None:
    asked = story_overlays.story_questions()
    assert {q.kind for _, q in asked} == {"detail"}
    assert {pack_id_of(ov) for ov, _ in asked} == {pack_id_of(ov) for ov in STORIES}


def test_the_kind_credits_listening_to_a_story_and_opens_with_utility_44() -> None:
    assert rounds.TEMPLATES[Mode.STORY_ANSWER].skills == (("language.listening.story", "primary"),)
    assert {Mode.STORY_ANSWER, Mode.STORY_HEARD} == policy.STORY_KINDS
    assert rounds.TEMPLATES[Mode.STORY_HEARD].held_out
    assert rounds.TRANSFER["language.listening.story"] is Mode.STORY_HEARD
    assert Mode.STORY_ANSWER in {m for _, modes in pathway.bands_for(44) for m in modes}
    assert Mode.STORY_ANSWER not in {m for _, modes in pathway.bands_for(43) for m in modes}
    assert "utility@43" in policy.REPLAYS
    assert not rounds.TEMPLATES[Mode.STORY_ANSWER].held_out


def test_a_round_no_longer_depends_on_a_stories_pack() -> None:
    assert "stories.heard" not in rounds.content_of(Mode.STORY_ANSWER)
    assert "stories.heard" not in rounds.content_of(Mode.COUNTING)


def test_a_heard_sentence_is_one_of_the_story_and_the_others_are_not() -> None:
    for seed in range(60):
        r = rounds.at_level(Mode.STORY_HEARD, 3, seed)  # the last step: a whole story, three tiles
        ov = next(ov for ov in STORIES if r.say.startswith(ov.extensions["paragraphs"][0]))
        text = " ".join(ov.extensions["paragraphs"])
        right = [o.word for o in r.options if o.correct]
        assert len(right) == 1
        assert right[0] in text
        assert all(o.word not in text for o in r.options if not o.correct)
        assert len(r.options) == 3


def test_the_voice_sweep_reaches_every_story_sentence_and_answer() -> None:
    from flashtap import voice

    said = voice._sweep_kind(Mode.STORY_ANSWER, list(range(120)), list(range(120)))  # pyright: ignore[reportPrivateUsage]
    sentences = {
        x
        for ov, q in story_overlays.story_questions()
        for x in voice.segments(f"{' '.join(ov.extensions['paragraphs'])} {q.prompt}")
    }
    answers = {c.text for _, q in story_overlays.story_questions() for c in q.choices}
    assert sentences <= said
    assert answers <= said
