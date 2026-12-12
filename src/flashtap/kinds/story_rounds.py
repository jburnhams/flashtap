"""Rounds made from a story (0.88.0, docs/stories.md): `language.listening.story` (L0.2), over the stories in the pack
`stories-heard.toml`, never the live database, so a round is a pure function of the pack's version and replays.

- **Hear a story and answer** (`audio_respond`): the story is said, then a question about it, and the learner taps the
  answer among words (a short phrase each, read aloud on a tap, as the days are). Only the questions that ask for a fact
  the story states or implies (`detail`: what, who, why, what happened) are used; the gap and order questions need
  their own mechanics (a sentence with a blank, a run to put in order) and are left to later kinds.

- **Heard in the story** (held out): the story is said, with no question, and the learner taps which of a few sentences
  was in it; the others are sentences of other stories. Another form of listening to a story (recall, not a question), so
  a right tap here is evidence the skill carries over.

The step changes how many answers there are (two, then three; a question with fewer is not asked at a step that needs more). The story and
the question are never printed, only heard: the skill is listening. A question's wrong answers are the story's own
authors' (a story is reviewed before it is exported), so they are kept as written, and the right one is where the
seed puts it.
"""

import random
import re
from functools import cache

from flashtap import content
from flashtap.content.model import PackStory, StoryQuestion
from flashtap.kinds import Body
from flashtap.mechanics import Option

MOST = 3  # the most answers to pick from: a story's own questions offer up to three


@cache
def questions() -> tuple[tuple[PackStory, StoryQuestion], ...]:
    """Every question a round can ask, in the pack's order (a story's id, then the question's)."""
    out = [(s, q) for s in content.load().stories.values() for q in s.questions if q.kind == "detail"]
    return tuple(sorted(out, key=lambda sq: (sq[0].id, sq[1].id)))


def hear_story(rng: random.Random, choices: int) -> Body:
    fits = [sq for sq in questions() if len(sq[1].choices) >= min(choices, MOST)] or list(questions())
    story, q = rng.choice(fits)
    wrong = [c for c in q.choices if c != q.key]
    rng.shuffle(wrong)
    shown = [q.key, *wrong[: max(1, min(choices, len(q.choices)) - 1)]]
    rng.shuffle(shown)
    return Body(
        prompt="Listen to the story, then tap the answer.",  # printed: the story is only heard
        say=f"{' '.join(story.paragraphs)} {q.prompt}",
        show="noto:speaker-high-volume",  # speaker: the story is heard, never shown
        options=[
            Option(
                id=f"c{i}",
                picture=text,
                word=text,
                correct=text == q.key,
                feedback="Yes!" if text == q.key else f"No, it was {q.key}.",
                distractor="" if text == q.key else "story_wrong_answer",
                reveal=q.key,
            )
            for i, text in enumerate(shown)
        ],
        answer=f"c{shown.index(q.key)}",
        say_on_hover=True,  # a phrase says itself when a mouse is over it; not read in turn, which would cut the story short
    )


def _sentences(story: PackStory) -> list[str]:
    return [x for p in story.paragraphs for x in re.split(r"(?<=[.!?\"\u201d])\s+", p.strip()) if len(x.split()) >= 3]


def heard_in_story(rng: random.Random, choices: int) -> Body:
    stories = sorted(content.load().stories.values(), key=lambda s: s.id)
    story = rng.choice(stories)
    mine = _sentences(story)
    answer = rng.choice(mine)
    others = sorted({x for s in stories if s is not story for x in _sentences(s)} - set(mine))
    shown = [answer, *rng.sample(others, min(choices, MOST, len(others) + 1) - 1)]
    rng.shuffle(shown)
    return Body(
        prompt="Listen to the story, then tap what was in it.",
        say=f"{' '.join(story.paragraphs)} Which of these was in the story?",
        show="noto:speaker-high-volume",
        options=[
            Option(
                id=f"c{i}",
                picture=text,
                word=text,
                correct=text == answer,
                feedback="Yes!" if text == answer else f"No, it was {answer}",
                distractor="" if text == answer else "other_story",
                reveal=answer,
            )
            for i, text in enumerate(shown)
        ],
        answer=f"c{shown.index(answer)}",
        say_on_hover=True,
    )
