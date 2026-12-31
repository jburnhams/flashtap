"""Lines a learner hears that agents reported as wrong English: articles, plurals and which th."""

import random

from strata_python.stories.model import Entity, Sentence, Story

from flashtap.english import with_article
from flashtap.templates.domains import phonics, structured, th_sounds
from flashtap.templates.families.overlays import Item, _mid_sentence, _with_articles


def _story(name: str, pronoun: str | None, plural: str | None = None) -> Story:
    return Story(
        id="s",
        title="S",
        level="L0.1",
        sentences=(Sentence(id="s1", text="The lamb was tiny. Then the lamb grew big.", paragraph="p1"),),
        entities=(Entity(id="e", name=name, kind="character", pronoun=pronoun, plural=plural),),  # type: ignore[arg-type]
    )


def _asked(story: Story, prompt: str) -> str:
    return _with_articles(story, Item("change", prompt, (), (), ())).prompt


def test_a_change_round_names_a_kind_of_thing_with_its_article_and_number() -> None:
    assert _asked(_story("lamb", "they"), "Then lamb was tiny. How are they now?") == (
        "Then the lamb was tiny. How is the lamb now?"
    )
    assert _asked(_story("ducks", "they"), "Then ducks was tiny. How are they now?") == (
        "Then the ducks were tiny. How are the ducks now?"
    )
    named = "Then Pip was tiny. How are they now?"
    assert _asked(_story("Pip", "they"), named) == named


def test_a_card_reads_as_part_of_a_sentence() -> None:
    story = _story("lamb", None)
    assert _mid_sentence(story, "The lamb grew.") == "the lamb grew"
    assert _mid_sentence(story, "lamb grew") == "the lamb grew"
    assert _mid_sentence(story, "Pip ran") == "Pip ran"


def test_one_of_a_kind_takes_the() -> None:
    assert with_article("sun", "a") == "the sun"
    assert with_article("moon", "a") == "the moon"


def test_one_bead_is_singular() -> None:
    lines = [o.feedback for s in range(60) for o in structured.rekenrek_count(random.Random(s), 3, 2).options]
    assert any("One bead is slid along." in line for line in lines)
    assert not any("One beads" in line for line in lines)


def test_a_wrong_count_of_sounds_names_the_word_and_its_count() -> None:
    body = phonics.sounds_picture(random.Random(1), 4)
    for o in body.options:
        if not o.correct:
            assert o.feedback.startswith(f"No, {o.word} has ")


def test_a_wrong_th_names_both_th_sounds() -> None:
    for seed in range(40):
        for body in (th_sounds.th_sound(random.Random(seed), 3), th_sounds.same_th(random.Random(seed), 3)):
            for o in body.options:
                if o.distractor == "other_th":
                    assert "the th in th" in o.feedback
                    assert f"{o.word} has the th in {o.word}." not in o.feedback
