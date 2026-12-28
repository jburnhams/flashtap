"""What a cluster round marks and says about a wrong word, and which word a robot says it means."""

import random

from flashtap.templates.domains import phonics
from flashtap.templates.track_b.literacy import _marked  # pyright: ignore[reportPrivateUsage]


def test_the_cluster_is_bracketed_where_the_word_starts_or_ends_with_it() -> None:
    assert _marked("stop", "st", "initial") == "[st]op"
    assert _marked("melt", "lt", "final") == "me[lt]"


def test_the_robot_says_the_word_it_means() -> None:
    body = phonics.robot_word_with(random.Random(0), 2)

    assert f"The robot says {body.names['word']} has" in body.say
