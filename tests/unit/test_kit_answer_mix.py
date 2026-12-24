"""A review kit's sample shows both answers of a yes/no kind."""

from collections.abc import Callable

from flashtap import reviewkit


def test_a_one_sided_sample_takes_a_seed_with_the_other_answer():
    seeds = reviewkit.SAMPLE_SEEDS[:3]
    other = reviewkit.SAMPLE_SEEDS[5]

    def yes_at(*yes: int) -> Callable[[int], str]:
        return lambda seed: "yes" if seed in yes else "no"

    assert reviewkit.both_answers(seeds, yes_at(other)) == [*seeds[:2], other]
    assert reviewkit.both_answers(seeds, yes_at()) == list(seeds)
    assert reviewkit.both_answers(seeds, yes_at(seeds[0])) == list(seeds)


def test_only_a_two_answer_pair_counts():
    assert reviewkit.two_way([("Yes", False), ("no", True)]) == "no"
    assert reviewkit.two_way([("True", True), ("False", False)]) == "true"
    assert reviewkit.two_way([("cat", True), ("dog", False)]) is None
