"""Breathy or voiced th and Same th (kinds/th_sounds.py)."""

import pytest

from flashtap import rounds
from flashtap.engine import pathway, policy
from flashtap.mechanics import Mode
from flashtap.templates.domains import th_sounds as ts


def test_both_th_sounds_have_words_and_every_one_has_a_picture():
    breathy, voiced = ts._th_words()  # pyright: ignore[reportPrivateUsage]
    assert {t.id for t in breathy} >= {"sloth", "tooth", "thumb", "thread"}
    assert {t.id for t in voiced} == {"feather", "weather", "mother", "father", "brother"}
    assert all(t.picture for t in (*breathy, *voiced))


def test_th_sound_right_picture_has_the_sound_and_the_steps_set_how_many_others_have_th():
    breathy, voiced = ts._th_words()  # pyright: ignore[reportPrivateUsage]
    ids = {t.id for t in (*breathy, *voiced)}
    for lvl in range(len(rounds.TEMPLATES[Mode.TH_SOUND].levels)):
        for seed in range(150):
            r = rounds.at_level(Mode.TH_SOUND, lvl, seed)
            assert r.hear in {"/θ/", "/ð/"}
            right = next(o for o in r.options if o.correct)
            pool = breathy if r.hear == "/θ/" else voiced
            assert right.id in {t.id for t in pool}
            n_th = sum(o.id in ids for o in r.options)
            other = {t.id for t in (voiced if r.hear == "/θ/" else breathy)}
            wrong = [o for o in r.options if not o.correct]
            if lvl >= 1:  # the steps with a th wrong picture draw it from the other th, never the asked-for one
                assert sum(o.id in ids for o in wrong) == n_th - 1
                assert all(o.id in other for o in wrong if o.id in ids)
            else:
                assert not any(o.id in ids for o in wrong)
            if lvl == 0:
                assert n_th == 1
            if lvl == 1:
                assert n_th == 2
            if lvl == 2:
                assert n_th == len(r.options)


def test_the_voiced_th_is_asked_about_as_often_as_the_breathy_one():
    heard = [rounds.generate(Mode.TH_SOUND, 3, seed).hear for seed in range(400)]
    assert 120 < heard.count("/ð/") < 280


def test_same_th_wrong_pictures_have_the_other_th():
    breathy, voiced = ts._th_words()  # pyright: ignore[reportPrivateUsage]
    bids, vids = {t.id for t in breathy}, {t.id for t in voiced}
    for seed in range(200):
        r = rounds.generate(Mode.SAME_TH, 3, seed)
        right = next(o for o in r.options if o.correct)
        side = bids if right.id in bids else vids
        other = vids if side is bids else bids
        assert all(o.id in other for o in r.options if not o.correct)


def test_the_kinds_are_new_at_utility_43_banded_and_held_out_one_each():
    banded = {m for _, modes in pathway.bands_for(policy.POLICY.version) for m in modes}
    assert Mode.TH_SOUND in banded
    assert Mode.TH_SOUND not in {m for _, modes in pathway.bands_for(42) for m in modes}
    assert Mode.SAME_TH not in banded
    assert rounds.TEMPLATES[Mode.SAME_TH].held_out
    assert {Mode.TH_SOUND, Mode.SAME_TH} == policy.TH_KINDS


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(syn.synthetic_templates_for_modes([Mode.SAME_TH, Mode.TH_SOUND])):
        yield
