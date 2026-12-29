"""The pictures counted in sums and patterns."""

from flashtap import lexicon


def test_counting_pool_has_things_only() -> None:
    pool = lexicon.counting_pool()
    pictures = {t.picture for t in pool}
    assert "noto:two-thirty" not in pictures
    assert not any(t.word == "clock" for t in pool)
    assert len(pool) > 200
