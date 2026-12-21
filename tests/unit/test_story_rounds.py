"""Hear a story and answer (overlay-backed `flashtap.story_overlay@1`): a story and a question said aloud, answered by tapping."""

from flashtap import content, rounds
from flashtap.engine import pathway, policy
from flashtap.mechanics import Mode
from flashtap.templates.families import overlays as story_overlays
from flashtap.templates.overlays import pack_id_of


def test_a_round_says_a_packs_story_then_its_question_and_has_one_right_answer():
    pack = content.load().stories
    for seed in range(120):
        r = rounds.at_level(Mode.STORY_ANSWER, 1, seed)
        story, q = next(
            (s, q)
            for s in pack.values()
            for q in s.questions
            if q.kind == "detail" and r.say.endswith(q.prompt) and r.say.startswith(s.paragraphs[0])
        )
        assert r.say == f"{' '.join(story.paragraphs)} {q.prompt}"
        assert [o.word for o in r.options if o.correct] == [q.key]
        assert {o.word for o in r.options} <= set(q.choices)
        assert len(r.options) == min(3, len(q.choices))
        assert r.show not in story.paragraphs[0]  # the story is heard, never printed
        assert r.say_on_hover
        assert not r.read_aloud  # the story is long: reading the answers in turn would cut it short


def test_the_first_step_offers_two_answers_and_the_same_seed_gives_the_same_round():
    assert {len(rounds.at_level(Mode.STORY_ANSWER, 0, s).options) for s in range(60)} == {2}
    assert rounds.at_level(Mode.STORY_ANSWER, 1, 9) == rounds.at_level(Mode.STORY_ANSWER, 1, 9)


def test_only_detail_questions_are_asked_and_every_story_gives_some():
    asked = story_overlays.story_questions()
    assert {q.kind for _, q in asked} == {"detail"}
    assert {pack_id_of(ov) for ov, _ in asked} == set(content.load().stories)


def test_the_kind_credits_listening_to_a_story_and_opens_with_utility_44():
    assert rounds.TEMPLATES[Mode.STORY_ANSWER].skills == (("language.listening.story", "primary"),)
    assert {Mode.STORY_ANSWER, Mode.STORY_HEARD} == policy.STORY_KINDS
    assert rounds.TEMPLATES[Mode.STORY_HEARD].held_out
    assert rounds.TRANSFER["language.listening.story"] is Mode.STORY_HEARD
    assert Mode.STORY_ANSWER in {m for _, modes in pathway.bands_for(44) for m in modes}
    assert Mode.STORY_ANSWER not in {m for _, modes in pathway.bands_for(43) for m in modes}
    assert "utility@43" in policy.REPLAYS
    assert not rounds.TEMPLATES[Mode.STORY_ANSWER].held_out


def test_a_round_names_the_pack_of_stories_it_was_made_from():
    assert "stories.heard" in rounds.content_of(Mode.STORY_ANSWER)
    assert "stories.heard" not in rounds.content_of(Mode.COUNTING)


def test_a_heard_sentence_is_one_of_the_story_and_the_others_are_not():
    pack = content.load().stories
    for seed in range(120):
        r = rounds.at_level(Mode.STORY_HEARD, 1, seed)
        story = next(s for s in pack.values() if r.say.startswith(s.paragraphs[0]))
        text = " ".join(story.paragraphs)
        right = [o.word for o in r.options if o.correct]
        assert len(right) == 1
        assert right[0] in text
        assert all(o.word not in text for o in r.options if not o.correct)
        assert len(r.options) == 3


def test_the_voice_sweep_reaches_every_story_sentence_and_answer():
    from flashtap import voice

    said = voice._sweep_kind(Mode.STORY_ANSWER, list(range(1500)), list(range(1500)))  # pyright: ignore[reportPrivateUsage]
    # cut as the round says it (the whole story, then the question): a paragraph that ends on a quoted "Hello!" is cut
    # differently alone than joined to the next, so a story is never cut a paragraph at a time
    sentences = {
        x
        for ov, q in story_overlays.story_questions()
        for x in voice.segments(f"{' '.join(ov.extensions['paragraphs'])} {q.prompt}")
    }
    answers = {c.text for _, q in story_overlays.story_questions() for c in q.choices}
    assert sentences <= said
    assert answers <= said
