"""Hearing and reading words (kinds/phonics.py, 0.42.0): what each kind asks, what its steps change, and the wrong
answers each slip would give."""

import random
import re

import pytest

from flashtap import distractors as dx
from flashtap import lexicon, mistakes, rounds, voice
from flashtap.content.model import GPC
from flashtap.mechanics import Mode
from flashtap.templates.domains import early, phase4
from flashtap.templates.domains import phonics as ph

SEEDS = range(300)


def right(r: rounds.Round) -> rounds.Option:
    return next(o for o in r.options if o.correct)


def thing(id_: str) -> lexicon.Thing:
    return next(t for t in lexicon.words().decodable if t.id == id_)


def test_the_decodable_words_carry_their_sounds_and_rhymes():
    cat, fish, chips, fox = thing("cat"), thing("fish"), thing("chips"), thing("fox")
    assert ph.said(cat) == "/k/ /æ/ /t/"
    assert ph.rime(cat) == ph.rime(thing("hat")) == ("æ", "t")
    assert ph.rime(thing("car")) == ph.rime(thing("star"))
    assert (len(fish.sounds), ph.letters(fish)) == (3, 4)
    assert (len(chips.sounds), ph.letters(chips)) == (4, 5)
    assert [g.grapheme for g in fox.sounds] == ["f", "o", "x"]
    # Only segmented words are decodable: a word given its onset alone (horse) or nothing (aeroplane) has no sounds.
    ids = {t.id for t in lexicon.words().decodable}
    assert {"cat", "fish", "rocket"} <= ids
    assert not {"horse", "aeroplane", "red_circle"} & ids


@pytest.mark.parametrize("mode", [Mode.SOUND_TALK, Mode.READ_WORD])
def test_sound_talk_and_read_the_word_start_with_the_first_sound_enough_then_take_it_away(mode):
    for seed in SEEDS:
        easy = rounds.at_level(mode, ph.APART, seed)
        word = thing(right(easy).id)
        assert len(word.sounds) == 3
        assert all(len(g.grapheme) == 1 for g in word.sounds)
        # first step: every other picture starts with another sound, so the first sound is enough
        assert all(thing(o.id).sounds[0].phoneme != word.sounds[0].phoneme for o in easy.options if not o.correct)
        same = rounds.at_level(mode, ph.SAME_START, seed)
        assert any(o.distractor == dx.SAME_START for o in same.options)
        two = thing(right(rounds.at_level(mode, ph.DIGRAPHS, seed)).id)
        assert any(len(g.grapheme) > 1 for g in two.sounds)


def test_sound_talk_says_the_sounds_and_never_the_word():
    for seed in SEEDS:
        r = rounds.generate(Mode.SOUND_TALK, 4, seed)
        word = thing(right(r).id)
        assert r.hear == ph.said(word)
        assert r.say.startswith(ph.said(word))
        assert word.word not in r.say.replace(ph.said(word), "")
        assert r.show == "\U0001f50a"


def test_read_the_word_shows_the_word_and_never_says_it_and_its_traps_start_with_its_letter():
    for seed in SEEDS:
        r = rounds.at_level(Mode.READ_WORD, ph.SAME_START, seed)
        word = right(r).word
        assert r.show == word
        assert word not in r.say
        traps = [o for o in r.options if o.distractor == dx.SAME_START]
        assert traps
        assert all(o.word[0] == word[0] for o in traps)
        assert mistakes.traps(r) == {mistakes.FIRST_LETTER_GUESS: [o.id for o in traps]}


def test_rhyme_offers_one_rhyme_and_from_its_third_step_a_word_that_starts_the_same():
    for seed in SEEDS:
        r = rounds.at_level(Mode.RHYME, 2, seed)
        word = next(t for t in lexicon.words().decodable if r.prompt == f"Which one rhymes with {t.word}?")
        assert r.show == word.picture
        rhymes = [o for o in r.options if ph.rime(thing(o.id)) == ph.rime(word)]
        assert rhymes == [right(r)]
        assert word.id not in {o.id for o in r.options}
        trap = [o for o in r.options if o.distractor == dx.SAME_START]
        assert len(trap) == 1
        assert thing(trap[0].id).sounds[0] == word.sounds[0]
        assert mistakes.traps(r) == {mistakes.RHYME_START: [trap[0].id]}
        first = rounds.at_level(Mode.RHYME, 0, seed)
        assert not any(o.distractor == dx.SAME_START for o in first.options)
    vowels = {o.distractor for s in SEEDS for o in rounds.at_level(Mode.RHYME, 3, s).options}
    assert dx.SAME_VOWEL in vowels


def test_count_the_sounds_counts_sounds_not_letters_and_offers_the_letters_from_its_third_step():
    for seed in SEEDS:
        r = rounds.at_level(Mode.COUNT_SOUNDS, 2, seed)
        word = next(t for t in lexicon.words().decodable if r.say == f"How many sounds in {t.word}?")
        assert right(r).word == str(len(word.sounds))
        assert "x" not in word.word  # x writes two sounds with one letter
        counted = [o for o in r.options if o.distractor == dx.LETTERS_COUNTED]
        assert [o.word for o in counted] == [str(ph.letters(word))]
        assert mistakes.traps(r) == {mistakes.LETTERS_FOR_SOUNDS: [counted[0].id]}
        assert not any(o.distractor == dx.LETTERS_COUNTED for o in rounds.at_level(Mode.COUNT_SOUNDS, 0, seed).options)
    longest = {right(rounds.at_level(Mode.COUNT_SOUNDS, 3, s)).word for s in SEEDS}
    assert {"2", "3", "4", "5"} == longest


def test_tricky_words_grow_a_phase_at_a_time_and_end_beside_words_spelt_alike():
    for level in range(len(ph.TRICKY)):
        words = {w for ws in ph.TRICKY[: level + 1] for w in ws}
        for seed in SEEDS:
            r = rounds.at_level(Mode.TRICKY_WORDS, level, seed)
            assert {o.word for o in r.options} <= words
            assert r.hear == right(r).word
            assert r.say == f"Find the word {right(r).word}. {right(r).word}."
    alike = [
        o for s in SEEDS for o in rounds.at_level(Mode.TRICKY_WORDS, 3, s).options if o.distractor == dx.SPELT_ALIKE
    ]
    assert alike
    assert {"he", "she", "they", "there"} <= set(ph._spelt_alike("the", ph.ALL_TRICKY))
    assert not ph._spelt_alike("I", ph.ALL_TRICKY)  # one letter looks like no other


def test_robot_talk_is_right_half_the_time_and_changes_one_sound_when_it_is_not():
    yes = 0
    for seed in SEEDS:
        r = rounds.generate(Mode.ROBOT_TALK, 2, seed)
        word = next(t for t in lexicon.words().decodable if t.picture == r.show)
        heard = r.hear.split(" ")
        meant = ph.said(word).split(" ")
        assert len(heard) == len(meant)
        if right(r).id == "yes":
            yes += 1
            assert heard == meant
        else:
            assert sum(a != b for a, b in zip(heard, meant, strict=True)) == 1
            assert next(o for o in r.options if o.id == "yes").distractor == dx.WRONG_SOUND
    assert 100 < yes < 200


def test_odd_one_out_has_one_word_that_does_not_rhyme_with_the_other_two():
    for seed in SEEDS:
        r = rounds.generate(Mode.ODD_RHYME, 3, seed)
        rimes = [ph.rime(thing(o.id)) for o in r.options]
        odd = ph.rime(thing(right(r).id))
        assert rimes.count(odd) == 1
        assert len({x for x in rimes if x != odd}) == 1


def test_sounds_to_picture_finds_the_one_word_with_that_many_sounds():
    for seed in SEEDS:
        r = rounds.generate(Mode.SOUNDS_PICTURE, 4, seed)
        n = int(r.show)
        counts = [len(thing(o.id).sounds) for o in r.options]
        assert counts.count(n) == 1
        assert len(thing(right(r).id).sounds) == n
        for o in r.options:
            if o.distractor == dx.LETTERS_COUNTED:
                assert ph.letters(thing(o.id)) == n


def test_word_for_the_picture_shows_written_words_that_start_the_same_or_rhyme():
    why = set[str]()
    for seed in SEEDS:
        r = rounds.generate(Mode.WORD_FOR_PICTURE, 4, seed)
        word = thing(right(r).id)
        assert r.show == word.picture
        assert all(o.picture == o.word for o in r.options)
        why |= {o.distractor for o in r.options}
    assert {dx.SAME_START, dx.SAME_RIME} <= why


def test_missing_word_takes_one_tricky_word_out_of_a_sentence_said_in_full():
    for seed in SEEDS:
        r = rounds.generate(Mode.MISSING_WORD, 4, seed)
        assert r.say in ph.SENTENCES
        assert r.show.count(ph.GAP) == 1
        word = right(r).picture
        assert r.show.replace(ph.GAP, word) == r.say
        assert right(r).word in ph.ALL_TRICKY
        # no other option is a word the sentence has, so only the missing one fits
        others = {o.word.lower() for o in r.options if not o.correct}
        assert not others & {w.strip(".?!,").lower() for w in r.say.split(" ")}
    assert all(
        any(w.strip(".?!").lower() in {t.lower() for t in ph.ALL_TRICKY} for w in s.split(" ")) for s in ph.SENTENCES
    )


def test_every_phonics_kind_has_a_transfer_kind_and_waits_until_its_skills_are_shown():
    for m in (Mode.SOUND_TALK, Mode.RHYME, Mode.COUNT_SOUNDS, Mode.READ_WORD, Mode.TRICKY_WORDS):
        primary = rounds.TEMPLATES[m].skills[0][0]
        assert rounds.HELD_OUT.get(rounds.TRANSFER[primary]) == primary
        for level in range(len(rounds.TEMPLATES[m].levels)):
            want = rounds.TEMPLATES[m].levels[level].choices
            assert all(len(rounds.at_level(m, level, s).options) == want for s in range(50))


def test_odd_one_out_with_two_to_pick_from_shows_the_word_to_rhyme_with():
    for seed in SEEDS:
        r = rounds.generate(Mode.ODD_RHYME, 2, seed)
        word = next(t for t in lexicon.words().decodable if t.picture == r.show)
        assert r.prompt == f"Which one does not rhyme with {word.word}?"
        assert [ph.rime(thing(o.id)) == ph.rime(word) for o in r.options].count(True) == 1
        assert ph.rime(thing(right(r).id)) != ph.rime(word)


def test_onset_rime_says_two_bits_and_never_the_word():
    for seed in range(20):
        r = rounds.generate(Mode.ONSET_RIME, 4, seed)
        right = next(o for o in r.options if o.correct)
        assert ", then " in r.say
        assert right.word not in r.say.lower().replace(f"{right.word}.", "")


def test_onset_rime_steps_add_a_rhyme_then_a_word_starting_the_same():
    def seen(top):
        found = set()
        for seed in range(60):
            r = ph.onset_rime(random.Random(seed), 4, top)
            found |= {o.distractor for o in r.options if not o.correct}
        return found

    assert not {"same_rime", "same_start"} & seen(ph.BITS_APART)
    assert "same_rime" in seen(ph.BITS_RHYME)
    assert {"same_rime", "same_start"} <= seen(ph.BITS_BOTH)


def test_robot_bits_is_right_only_when_the_bits_blend_to_the_picture():
    answers = set()
    for seed in range(40):
        r = rounds.generate(Mode.ROBOT_BITS, 2, seed)
        answers.add(r.answer)
        assert [o.id for o in r.options] == ["yes", "no"]
    assert answers == {"yes", "no"}


def test_a_wrong_robot_mostly_keeps_the_first_sound():
    kept = wrong = 0
    for seed in range(400):
        r = ph.robot_bits(random.Random(seed), 2)
        if r.answer == "no":
            said = r.hear.split(",")[0]
            wrong += 1
            kept += f" is {said}, then" in next(o.feedback for o in r.options if o.correct)
    assert 0.6 < kept / wrong < 0.9  # the first sound alone must not tell a wrong robot from a right one


def test_which_word_pairs_differ_by_one_sound_and_start_with_the_first_sound():
    for seed in range(40):
        r = ph.which_word(random.Random(seed), 2, ph.FIRST_SOUND)
        right = next(o for o in r.options if o.correct)
        wrong = next(o for o in r.options if not o.correct)
        assert wrong.distractor == "phonological_neighbour"
        a, b = (next(t for t in lexicon.words().decodable if t.id == o.id) for o in (right, wrong))
        assert [g.phoneme for g in a.sounds[1:]] == [g.phoneme for g in b.sounds[1:]]
        assert a.sounds[0].phoneme != b.sounds[0].phoneme


def test_same_different_is_the_same_word_twice_or_a_sound_apart():
    answers = {rounds.generate(Mode.SAME_DIFFERENT, 2, seed).answer for seed in range(40)}
    assert answers == {"same", "different"}


def test_blend_continuous_asks_for_a_blend_clip_and_loosens_the_overlap_with_each_step():
    for top in (ph.BLEND_RUN, ph.BLEND_EASY, ph.BLEND_LOOSE, ph.BLEND_JOINED, ph.BLEND_APART):
        r = ph.blend_continuous(random.Random(top), 4, top)
        assert r.hear.endswith(f"@{top}/")
        assert r.hear.count(".") >= 1
        word = next(o.word for o in r.options if o.correct)
        assert word not in r.say


def test_robot_blend_is_right_only_when_the_blend_is_the_word():
    answers = {rounds.generate(Mode.ROBOT_BLEND, 2, seed).answer for seed in range(40)}
    assert answers == {"yes", "no"}


# Phase 1 completes (0.63.0)


def test_last_sound_asks_for_the_end_and_the_trap_starts_with_the_sound():
    traps = 0
    for seed in SEEDS:
        r = ph.sound_position(random.Random(seed), 4, ph.LAST_TRAP)
        sound = r.hear[1:-1]
        assert r.say == f"Which word ends with {r.hear}?"
        words = {o.id: thing(o.id) for o in r.options}
        assert words[r.answer].sounds[-1].phoneme == sound
        assert all(len(t.sounds) == 3 for t in words.values())
        for o in r.options:
            if not o.correct:
                assert words[o.id].sounds[-1].phoneme != sound
            traps += o.distractor == dx.SAME_START
        # the first step has nothing starting with the sound, the next has one that does when the pack has such a word
        first = ph.sound_position(random.Random(seed), 4, ph.LAST)
        assert all(thing(o.id).sounds[0].phoneme != first.hear[1:-1] for o in first.options if not o.correct)
    assert traps


def test_middle_sound_asks_of_three_sound_words_and_only_the_answer_has_it_there():
    traps = 0
    for seed in SEEDS:
        r = ph.sound_position(random.Random(seed), 4, ph.MIDDLE)
        sound = r.hear[1:-1]
        assert "in the middle" in r.say
        for o in r.options:
            t = thing(o.id)
            assert len(t.sounds) == 3
            assert (t.sounds[1].phoneme == sound) == o.correct
            traps += o.distractor == dx.SAME_START
    assert traps


def test_beats_are_written_for_every_word_asked_and_are_whole_numbers_to_four():
    # BEATS may also hold later levels' words; the only words it lacks are coloured shapes, never asked
    missing = {t.word for t in lexicon.words().everything} - set(ph.BEATS)
    assert all(w.split()[-1] in {"circle", "square", "diamond"} for w in missing)
    assert set(ph.BEATS.values()) == {1, 2, 3, 4}
    assert ph.BEATS["elephant"] == 3
    assert ph.BEATS["police car"] == 3
    for top in (ph.ONE_OR_TWO, ph.UP_TO_THREE, ph.UP_TO_FOUR):
        for seed in range(100):
            r = ph.beats(random.Random(seed), 4, top)
            word = next(t for t in lexicon.words().everything if r.say.endswith(f"in {t.word}?"))
            assert r.answer == f"n{ph.BEATS[word.word]}"
            assert ph.BEATS[word.word] <= top
            assert max(int(o.word) for o in r.options) <= top


def test_change_a_sound_finds_the_word_made_and_the_old_word_is_a_trap():
    seen = set()
    for seed in SEEDS:
        r = ph.change_sound(random.Random(seed), 4, ph.CHANGE_ANY)
        start = next(t for t in lexicon.words().decodable if r.prompt.startswith(f"Say {t.word}."))
        made = thing(r.answer)
        differ = [i for i, (a, b) in enumerate(zip(ph._phonemes(start), ph._phonemes(made), strict=False)) if a != b]
        assert len(made.sounds) == len(start.sounds) == 3  # the skill's word shape, cvc
        assert len(differ) == 1
        old, new = (f"/{p}/" for p in (start.sounds[differ[0]].phoneme, made.sounds[differ[0]].phoneme))
        assert f"change the {old} to {new}" in r.say
        seen |= {o.distractor for o in r.options}
    assert dx.GIVEN in seen
    first = ph.change_sound(random.Random(1), 4, ph.CHANGE_FIRST)
    start = next(t for t in lexicon.words().decodable if first.prompt.startswith(f"Say {t.word}."))
    assert thing(first.answer).sounds[1:] == start.sounds[1:]


def test_the_transfer_kinds_say_it_the_other_way_round():
    answers = {rounds.generate(Mode.ROBOT_END, 2, seed).answer for seed in range(40)}
    assert answers == {"yes", "no"}
    answers = {rounds.generate(Mode.ROBOT_CHANGE, 2, seed).answer for seed in range(40)}
    assert answers == {"yes", "no"}
    for seed in SEEDS:
        r = rounds.generate(Mode.ROBOT_END, 2, seed)
        spoken = r.say.split("robot says ")[1].split(" ends with")[0]  # said, never printed
        word = next(t for t in lexicon.words().decodable if t.word == spoken)
        said = r.say.split("ends with ")[1].split(".")[0].strip("/")
        assert (word.sounds[-1].phoneme == said) == (r.answer == "yes")
        b = rounds.generate(Mode.BEATS_PICTURE, 4, seed)
        n = int(b.prompt.split("has ")[1].split(" ")[0])
        assert ph.BEATS[next(t for t in lexicon.words().everything if t.id == b.answer).word] == n
        assert all(
            ph.BEATS[next(t for t in lexicon.words().everything if t.id == o.id).word] != n
            for o in b.options
            if not o.correct
        )


# Phase 2 completes (0.64.0)


def test_capital_sound_taps_the_capital_for_the_sound_and_the_look_alikes_come_in_at_the_second_step():
    near = 0
    for seed in SEEDS:
        r = ph.capital_sound(random.Random(seed), 4, ph.CAPITAL_ANY)
        sound = r.hear[1:-1]
        assert r.say.startswith("Find the capital letter for the sound")
        assert all(o.word.isupper() and len(o.word) == 1 for o in r.options)
        gpcs = {g.grapheme.upper(): g.phoneme for g in ph._single_letters()}
        assert [gpcs[o.word] == sound for o in r.options] == [o.correct for o in r.options]  # c and k are both /k/
        assert sum(o.correct for o in r.options) == 1
        looks = ph.capital_sound(random.Random(seed), 4, ph.CAPITAL_LOOKS)
        near += sum(o.distractor == dx.CONFUSABLE_GRAPHEME for o in looks.options)
        assert all(o.distractor != dx.CONFUSABLE_GRAPHEME for o in r.options)
    assert near


def test_double_letters_are_two_letters_for_one_sound_and_digraphs_join_the_wrong_ones_later():
    digraphs = 0
    for seed in SEEDS:
        r = ph.double_letters(random.Random(seed), 4, ph.DOUBLES_ONLY)
        assert all(o.word in ph.DOUBLES for o in r.options)
        assert next(o for o in r.options if o.correct).word in ph.DOUBLES
        later = ph.double_letters(random.Random(seed), 4, ph.DOUBLES_AND_DIGRAPHS)
        digraphs += sum(o.word not in ph.DOUBLES for o in later.options)
        sounds = {ph._grapheme(o.word).phoneme for o in later.options}
        assert len(sounds) == len(later.options)  # no two letters make the same sound, so one answer is right
    assert digraphs


def test_the_robot_is_right_about_a_capital_only_when_it_says_the_letters_sound():
    answers = {rounds.generate(Mode.ROBOT_CAPITAL, 2, seed).answer for seed in range(40)}
    assert answers == {"yes", "no"}
    wrong: dict[str, set[str]] = {}
    for seed in range(300):
        r = rounds.generate(Mode.ROBOT_CAPITAL, 2, seed)
        sounds = {g.phoneme for g in ph._single_letters() if g.grapheme.upper() == r.show}
        said = r.hear[1:-1]
        assert (said in sounds) == (r.answer == "yes")
        assert r.hear in r.say
        if r.answer == "no":
            wrong.setdefault(r.show, set()).add(said)
    assert any(len(v) > 1 for v in wrong.values())  # the wrong sound is not always the same one for a letter


def test_double_count_is_one_sound_and_the_slip_is_counting_the_letters():
    firsts, answers = set[str](), set[str]()
    for seed in range(40):
        r = rounds.generate(Mode.DOUBLE_COUNT, 2, seed)
        assert {o.id for o in r.options} == {"n1", "n2"}
        # Two letters that are two sounds as often as not, or "one" would always be right.
        assert r.answer == ("n2" if r.show in ph.PAIRS else "n1")
        if r.answer == "n1":
            assert next(o for o in r.options if o.id == "n2").distractor == dx.LETTERS_COUNTED
        answers.add(r.answer)
        firsts.add(r.options[0].id)
    assert answers == firsts == {"n1", "n2"}  # the right one is not always first


# Phase 3 as skills (0.64.0)

GROUP_MODES = {
    "consonant": Mode.DIGRAPH_SOUNDS,
    "long_vowel": Mode.LONG_VOWEL_SOUNDS,
    "r_vowel": Mode.R_VOWEL_SOUNDS,
    "diphthong": Mode.DIPHTHONG_SOUNDS,
    "centring": Mode.CENTRING_SOUNDS,
}


@pytest.mark.parametrize("group", sorted(ph.GROUPS))
def test_a_groups_sounds_ask_for_its_own_letters_and_one_answer_is_right(group):
    own = set(ph.GROUPS[group])
    for seed in SEEDS:
        for top in (ph.GROUP_APART, ph.GROUP_OWN):
            r = ph.group_sound(group, random.Random(seed), 4, top)
            sound = r.hear[1:-1]
            right = [o for o in r.options if o.correct]
            assert len(right) == 1
            assert right[0].word in own
            assert [o.word for o in r.options].count(right[0].word) == 1
            phonemes = {g.grapheme: g.phoneme for g in ph._phase3_gpcs() if g.phoneme == sound}
            assert all(o.correct == (o.word in phonemes) for o in r.options)  # no wrong letter makes the sound
            if top == ph.GROUP_APART:  # the first step: other groups' letters only
                assert all(o.correct or o.word not in own for o in r.options)
    near = sum(
        o.word in own and not o.correct
        for seed in SEEDS
        for o in ph.group_sound(group, random.Random(seed), 4, ph.GROUP_OWN).options
    )
    assert near or len(own) == 2  # a group of three or more shows its own letters from step 1


def test_every_group_has_its_own_practice_kind_with_its_own_skill():
    skills = {rounds.TEMPLATES[m].skills[0][0] for m in GROUP_MODES.values()}
    assert len(skills) == len(GROUP_MODES)
    assert all(s.startswith("literacy.gpc.") for s in skills)


def test_letters_in_a_word_wrong_pictures_do_not_have_the_letters_in_their_spelling():
    for seed in SEEDS:
        r = ph.word_with_letters(random.Random(seed), 4)
        letters_ = r.show
        words = {o.id: thing(o.id) for o in r.options}
        assert sum(o.correct for o in r.options) == 1
        for o in r.options:
            has = any(g.grapheme == letters_ for g in words[o.id].sounds)
            assert has == o.correct
            if not o.correct:
                assert letters_ not in words[o.id].word


def test_x_and_qu_make_two_sounds_and_the_wrong_letters_make_one_of_them():
    shown = set()
    for seed in SEEDS:
        r = ph.two_sounds_letters(random.Random(seed), 4)
        right = next(o.word for o in r.options if o.correct)
        shown.add(right)
        assert right in ph.TWO_SOUNDS
        first, second = ph.TWO_SOUNDS[right]
        assert r.hear == f"/{first}/ /{second}/"
    assert shown == {"x", "qu"}


@pytest.mark.parametrize(
    "mode",
    [
        Mode.ROBOT_DIGRAPH,
        Mode.ROBOT_VOWEL_LETTERS,
        Mode.ROBOT_R_LETTERS,
        Mode.ROBOT_DIPHTHONG,
        Mode.ROBOT_CENTRING,
        Mode.ROBOT_WORD_WITH,
        Mode.ROBOT_TWO_SOUNDS,
    ],
)
def test_each_phase_3_robot_is_right_and_wrong_about_half_the_time(mode):
    answers = {rounds.generate(mode, 2, seed).answer for seed in range(40)}
    assert answers == {"yes", "no"}


def test_letter_name_says_the_name_and_taps_the_letter_with_look_alikes_from_the_last_step():
    for seed in range(120):
        r = ph.letter_name(random.Random(seed), 4, ph.NAME_LOOKS)
        right = next(o for o in r.options if o.correct)
        assert right.word.islower() or right.word.isupper()
        letter = right.id.removeprefix("n_")
        assert f"letter {letter}." in r.say
        assert len({o.id for o in r.options}) == len(r.options) == 4
        assert all(o.distractor in ("", dx.CONFUSABLE_GRAPHEME, dx.RANDOM) for o in r.options)
        assert ph.letter_name(random.Random(seed), 4, ph.NAME_CAPITAL).options[0].word.isupper()
        assert ph.letter_name(random.Random(seed), 4, ph.NAME_SMALL).options[0].word.islower()
    looks = sum(
        o.distractor == dx.CONFUSABLE_GRAPHEME
        for s in range(120)
        for o in ph.letter_name(random.Random(s), 4, 2).options
    )
    assert looks


def test_next_letter_asks_after_then_before_then_between_with_neighbours_as_wrong_answers():
    seen: set[str] = set()
    for seed in range(300):
        r = ph.next_letter(random.Random(seed), 4, ph.ALPHA_BETWEEN)
        seen.add(r.prompt)
        a, b, c = r.show.split()
        right = next(o for o in r.options if o.correct).word
        alphabet = ph.ALPHABET
        if c == "_":
            assert right == alphabet[alphabet.index(b) + 1]
        elif a == "_":
            assert right == alphabet[alphabet.index(b) - 1] == alphabet[alphabet.index(c) - 2]
        else:
            assert alphabet.index(right) == alphabet.index(a) + 1 == alphabet.index(c) - 1
        assert sum(o.correct for o in r.options) == 1
        assert ph.next_letter(random.Random(seed), 4, ph.ALPHA_AFTER).prompt == "Which letter comes next?"
    assert len(seen) == 3


def test_the_robots_are_right_about_letters_only_when_they_say_the_real_name_or_order():
    for mode in (Mode.ROBOT_LETTER_NAME, Mode.ROBOT_ALPHABET):
        assert {rounds.generate(mode, 2, s).answer for s in range(40)} == {"yes", "no"}
    for seed in range(300):
        r = rounds.generate(Mode.ROBOT_LETTER_NAME, 2, seed)
        said = r.say.removeprefix("The robot says this letter is called ").split(".")[0].split(" ")[0]
        assert (said == r.show) == (r.answer == "yes")
        a = rounds.generate(Mode.ROBOT_ALPHABET, 2, seed)
        first, said = a.show.split()
        assert (ph.ALPHABET.index(said) == ph.ALPHABET.index(first) + 1) == (a.answer == "yes")


def test_a_robot_never_says_a_wrong_sound_that_the_shown_letters_also_make():
    sounds: dict[str, set[str]] = {}
    for g in ph._phase3_gpcs():
        sounds.setdefault(g.grapheme, set()).add(g.phoneme)
    assert len(sounds["th"]) == len(sounds["oo"]) == 2  # the two spellings with two sounds
    for mode in (Mode.ROBOT_DIGRAPH, Mode.ROBOT_VOWEL_LETTERS):
        for seed in range(400):
            r = rounds.generate(mode, 2, seed)
            assert (r.hear[1:-1] in sounds[r.show]) == (r.answer == "yes")


def test_sounds_draws_its_sound_and_its_wrong_letters_only_from_what_the_step_has_taught() -> None:
    gpcs = lexicon.words().gpcs
    for level, step in enumerate(rounds.TEMPLATES[Mode.SOUNDS].levels):
        taught = {g.grapheme for g in gpcs[: step.top]}
        for seed in range(40):
            r = rounds.at_level(Mode.SOUNDS, level, seed)
            assert {o.word for o in r.options} <= taught
    first = rounds.TEMPLATES[Mode.SOUNDS].levels[0]
    assert first.top is not None
    assert "z" not in {g.grapheme for g in gpcs[: first.top]}  # a beginner is not asked for a Phase 3 sound


def test_a_wrong_tap_in_sounds_says_what_the_letters_it_was_make() -> None:
    r = rounds.at_level(Mode.SOUNDS, 0, 11)
    wrong = next(o for o in r.options if not o.correct)
    assert wrong.feedback.startswith(f"No, {wrong.word} says /")
    assert wrong.feedback.endswith("/.")


def test_sounds_never_says_an_example_word_spelt_like_a_tile_and_the_steps_climb_in_five() -> None:
    levels = rounds.TEMPLATES[Mode.SOUNDS].levels
    assert [lv.choices for lv in levels] == [2, 3, 4, 5, 6]
    assert [lv.top for lv in levels] == [8, 12, 23, 34, None]
    said: set[str] = set()
    for level in range(len(levels)):
        for seed in range(200):
            r = rounds.at_level(Mode.SOUNDS, level, seed)
            tiles = {o.word for o in r.options}
            line = next(x for x in voice.segments(r.say) if x.startswith("as in "))
            said.add(line)
            assert not set(re.findall(r"[a-z]+", line[6:])) & tiles - {"and"}
    assert len(said) > 100  # the same sound is not always introduced in the same order


def test_a_wrong_tap_in_sounds_also_asks_for_the_sound_again() -> None:
    r = rounds.at_level(Mode.SOUNDS, 1, 11)
    token = next(x for x in voice.segments(r.say) if voice.phoneme_of(x))
    wrong = next(o for o in r.options if not o.correct)
    assert wrong.feedback.endswith(f"Find the letters that make {token}.")


def test_a_wrong_letters_tap_names_the_letter_that_picture_starts_with() -> None:
    for seed in range(40):
        r = rounds.at_level(Mode.LETTERS, 1, seed)
        for o in r.options:
            if not o.correct:
                assert "starts with" in o.feedback
                assert r.prompt.rsplit(" ", 1)[1].rstrip("?") in o.feedback


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.BEATS_PICTURE,
                Mode.CENTRING_SOUNDS,
                Mode.COUNT_SOUNDS,
                Mode.DIGRAPH_SOUNDS,
                Mode.DIPHTHONG_SOUNDS,
                Mode.DOUBLE_COUNT,
                Mode.LETTERS,
                Mode.LONG_VOWEL_SOUNDS,
                Mode.MISSING_WORD,
                Mode.ODD_RHYME,
                Mode.ONSET_RIME,
                Mode.READ_WORD,
                Mode.RHYME,
                Mode.ROBOT_ALPHABET,
                Mode.ROBOT_BITS,
                Mode.ROBOT_BLEND,
                Mode.ROBOT_CAPITAL,
                Mode.ROBOT_CENTRING,
                Mode.ROBOT_CHANGE,
                Mode.ROBOT_DIGRAPH,
                Mode.ROBOT_DIPHTHONG,
                Mode.ROBOT_END,
                Mode.ROBOT_LETTER_NAME,
                Mode.ROBOT_R_LETTERS,
                Mode.ROBOT_TALK,
                Mode.ROBOT_TWO_SOUNDS,
                Mode.ROBOT_VOWEL_LETTERS,
                Mode.ROBOT_WORD_WITH,
                Mode.R_VOWEL_SOUNDS,
                Mode.SAME_DIFFERENT,
                Mode.SOUNDS,
                Mode.SOUNDS_PICTURE,
                Mode.SOUND_TALK,
                Mode.TRICKY_WORDS,
                Mode.WORD_FOR_PICTURE,
            ]
        )
    ):
        yield


def test_beats_never_asks_an_unclear_word_and_a_wrong_tap_cannot_read_as_the_answer():
    assert not {t.word for t in ph._beaten(ph.UP_TO_FOUR)} & ph.UNCLEAR_BEATS  # pyright: ignore[reportPrivateUsage]
    r = ph.beats(random.Random(1), 4)
    assert all(o.feedback == f"No, not {o.word}." for o in r.options if not o.correct)


def test_even_none_always_offers_zero_and_never_says_to_count_an_empty_frame():
    seen = set()
    for seed in range(40):
        r = early.count_none(random.Random(seed), 3)
        assert "0" in {o.word for o in r.options}
        empty = r.answer == "0"
        seen.add(empty)
        wrong = "No, not that one." if empty else "No, count them again."
        assert {o.feedback for o in r.options if not o.correct} == {wrong}
    assert seen == {True, False}


def test_or_and_ure_are_never_wrong_for_each_other_even_when_a_template_lists_the_wrong_letters():
    listed = {"r_vowel": ("ear", "air", "ure", "ar", "ur"), "centring": ("or", "ear", "air", "ar", "ur")}
    for group, wrong in listed.items():  # or is asked in one group, ure in the other
        for seed in range(60):
            r = ph.group_sound(group, random.Random(seed), 3, wrong_from=wrong)
            assert {"or", "ure"} - {o.word for o in r.options}


def test_letters_that_also_make_the_sound_are_no_wrong_tile():
    """or and ear make the sound of ur in word and learn (review, 2027-01-01)."""
    for group in ph.GROUPS:
        for seed in range(300):
            body = ph.group_sound(group, random.Random(seed), 4, ph.GROUP_OWN)
            sound = body.hear.strip("/")
            for o in body.options:
                assert o.correct or sound not in dx.ALSO_SAYS.get(o.word, frozenset()), (group, seed, o.word)


def test_the_pictures_are_named_when_their_beats_are_counted():
    assert ph.beats_picture(random.Random(1), 3).read_aloud
    r = rounds.generate(Mode.BEATS_PICTURE, 3, 1)
    assert r.read_aloud
    assert r.say_on_hover
    assert rounds.generate(Mode.BEATS_PICTURE, 2, 1, level=0).say_on_hover  # at a step, as the template's `aids` say


def test_the_first_step_of_which_word_is_it_keeps_to_three_letter_words():
    for seed in range(200):
        for choices in (2, 3):
            body = ph.word_for_picture(random.Random(seed), choices, top=0)
            assert len(body.options) == choices
            assert all(len(o.word) == 3 for o in body.options)
    assert any(len(o.word) > 4 for s in range(50) for o in ph.word_for_picture(random.Random(s), 3).options)


def test_the_middle_step_of_which_word_is_it_has_no_clusters():
    vowels = ph.VOWEL_LETTERS
    spelt = {t.word: [g.grapheme for g in t.sounds] for t in ph._things()}  # pyright: ignore[reportPrivateUsage]
    words = {o.word for s in range(200) for o in ph.word_for_picture(random.Random(s), 3, top=1).options}
    for word in words:
        assert "x" not in word
        assert "".join("v" if g[0] in vowels else "c" for g in spelt[word]).count("cc") == 0, word
    assert any(len(w) > 3 for w in words)  # wider than the first step: a letter pair is one sound


def test_the_later_steps_of_cluster_counting_ask_endings_half_the_time():
    asked = [phase4.count_cluster_sounds(random.Random(seed), 3, phase4.AT_START_OR_END).hear for seed in range(300)]
    ends = {t.word for t in phase4.clusters(phase4.AT_START_OR_END) if phase4._run(t, True)}
    assert 120 < sum(w in ends for w in asked) < 220


def test_a_word_to_count_has_two_sounds_or_more_and_the_first_ones_are_short(monkeypatch: pytest.MonkeyPatch) -> None:
    def word(w: str, *parts: str) -> lexicon.Thing:
        sounds = tuple(GPC(grapheme=p, phoneme=p, example=w) for p in parts)
        return lexicon.Thing(id=w, picture=w, word=w, category="things", article="a", onset=sounds[0], sounds=sounds)

    words = (word("ear", "ear"), word("hair", "h", "air"), word("cow", "c", "ow"), word("cat", "c", "a", "t"))
    monkeypatch.setattr(ph, "_heard", lambda _top: words)
    monkeypatch.setattr(ph, "_things", lambda _top=None: words)
    ph._countable.cache_clear()
    try:
        assert [t.word for t in ph._countable(ph.ONE_LETTER_EACH)] == ["cow", "cat"]
        assert [t.word for t in ph._countable(ph.TWO_LETTER_SOUNDS)] == ["hair", "cow"]
    finally:
        ph._countable.cache_clear()


def test_no_word_to_count_has_more_than_five_sounds(monkeypatch: pytest.MonkeyPatch) -> None:
    """The live words have "monster", six sounds, on the step that says up to five (review, 2027-01-01)."""

    def word(w: str, *parts: str) -> lexicon.Thing:
        sounds = tuple(GPC(grapheme=p, phoneme=p, example=w) for p in parts)
        return lexicon.Thing(id=w, picture=w, word=w, category="things", article="a", onset=sounds[0], sounds=sounds)

    words = (word("monster", "m", "o", "n", "s", "t", "er"), word("twister", "t", "w", "i", "st", "er"))
    monkeypatch.setattr(ph, "_heard", lambda _top: words)
    ph._countable.cache_clear()
    try:
        assert [t.word for t in ph._countable(ph.LONGER)] == ["twister"]
    finally:
        ph._countable.cache_clear()
