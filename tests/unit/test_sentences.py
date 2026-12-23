"""Sentences for words (sentences.py): the check, the writer, the pack file and Hear and find saying one."""

import dataclasses
import shutil
from pathlib import Path
from typing import Any

import pytest

from flashtap import cli, content, lexicon, rounds, sentences
from flashtap.rounds import Mode
from flashtap.templates.domains import choose

OTHERS = {"bear", "bears", "log", "logs", "police car", "car", "cars", "sun", "suns"}


def test_a_sentence_says_the_word_once_plainly_and_no_other_picture_word():
    ok = sentences.check("bear", "bears", "The bear is very sleepy.", OTHERS)
    assert ok is None
    assert sentences.check("bear", "bears", "Two bears came by.", OTHERS) is None  # the plural counts
    assert "does not say" in (sentences.check("bear", "bears", "It was a nice day.", OTHERS) or "")
    assert "another picture word" in (sentences.check("bear", "bears", "The bear sat on a log.", OTHERS) or "")
    assert sentences.check("bear", "bears", "Is the bear here?", OTHERS) is not None  # a question
    assert sentences.check("bear", "bears", "The bear is 3.", OTHERS) is not None  # a number
    assert sentences.check("bear", "bears", "The bear has no full stop", OTHERS) is not None
    assert "more than" in (sentences.check("bear", "bears", "The bear " + "walked " * 10 + "home.", OTHERS) or "")
    # a word inside the target is not "another" word: "car" in "police car"
    assert sentences.check("police car", "police cars", "The police car went by.", OTHERS) is None
    assert "another picture word" in (
        sentences.check("police car", "police cars", "The car is by the police car.", OTHERS) or ""
    )
    assert "another picture word" in (
        sentences.check("bear", "bears", "The bear heard the sun's hum.", OTHERS) or ""
    )  # a possessive
    assert "another picture word" in (sentences.check("bear", "bears", "The bear heard the sun’s hum.", OTHERS) or "")
    assert sentences.check("bear", "bears", "The bear fell down.", OTHERS) is None
    assert (
        sentences.check("bear", "bears", "The bear is dead.", OTHERS) is not None
    )  # a word a young learner is not told


def _fake(rows):
    def ask(prompt, params):  # the write role's answer, shaped as strata-models returns it
        assert "bear" in prompt
        return {"json": {"sentences": rows}, "model": "fake"}

    return ask


def test_writing_keeps_what_passes_asks_only_for_words_that_need_more_and_renders_a_pack_that_reads_back(tmp_path):
    rows = [
        {"word": "bear", "text": "The bear is very sleepy."},
        {"word": "bear", "text": "The bear sat on a log."},  # another picture word: refused
        {"word": "bear", "text": "The bear is very sleepy."},  # said already
        {"word": "bear", "text": "A big bear looked around."},
        {"word": "bee", "text": "A bee flew by."},  # not asked for: ignored
    ]
    table, w = sentences.write({}, {"bear": ("bear", "bears")}, OTHERS, ask=_fake(rows), per_word=2)
    assert table == {"bear": ["The bear is very sleepy.", "A big bear looked around."]}
    assert w.added == {"bear": 2}
    assert len(w.refused) == 2
    assert not w.failed
    # a word that has enough is not asked for again
    again, w2 = sentences.write(table, {"bear": ("bear", "bears")}, OTHERS, ask=_fake([]), per_word=2)
    assert again == table
    assert not w2.added
    path = tmp_path / "sentences.toml"
    path.write_text(sentences.render(table, 4), encoding="utf-8")
    assert sentences.read(path) == (table, 4)


def test_a_batch_the_model_cannot_answer_is_reported_and_loses_nothing():
    def broken(prompt, params):
        raise ConnectionError("strata-models is away")

    table, w = sentences.write({"bear": ["The bear is very sleepy."]}, {"owl": ("owl", "owls")}, OTHERS, ask=broken)
    assert table == {"bear": ["The bear is very sleepy."]}
    assert "away" in w.failed["owl"]


def test_the_pack_check_refuses_a_bad_sentence_and_a_word_that_is_not_there(tmp_path):
    folder = tmp_path / "packs"
    shutil.copytree(content.PACKS, folder)
    (folder / "sentences.toml").write_text(
        sentences.render({"bear": ["The bear sat on the bed."], "nothing": ["A nothing is here."]}, 2),
        encoding="utf-8",
    )
    _, problems = content.build(folder)
    said = [str(p) for p in problems]
    assert any("bear" in x and "another picture word" in x for x in said)
    assert any("nothing" in x and "not in the packs" in x for x in said)
    (folder / "sentences.toml").write_text(
        sentences.render({"bear": ["The bear is very sleepy."]}, 2), encoding="utf-8"
    )
    assert content.build(folder)[1] == []


def test_hear_find_says_a_words_sentence_before_asking_for_it(monkeypatch):
    words = lexicon.words()
    plain = tuple(dataclasses.replace(t, sentences=()) for t in words.everything)  # whatever the shipped pack holds
    swapped = tuple(dataclasses.replace(t, sentences=(f"Here is the {t.word} now.",)) for t in words.later)
    monkeypatch.setattr(choose.lexicon, "words", lambda: dataclasses.replace(words, everything=plain, later=swapped))
    said = {rounds.generate(Mode.HEAR_FIND, 4, seed).say for seed in range(300)}
    assert any(s.startswith("Here is the ") and s.endswith(".") and "Find the" in s for s in said)
    assert any(s.startswith("Find the ") for s in said)  # a level 0 word has none yet
    r = next(
        rounds.generate(Mode.HEAR_FIND, 4, s)
        for s in range(300)
        if rounds.generate(Mode.HEAR_FIND, 4, s).say.startswith("Here")
    )
    sentence, _, ask = r.say.partition(". ")
    word = next(o.word for o in r.options if o.correct)
    assert sentence == f"Here is the {word} now"
    assert ask == f"Find the {word}."


def test_the_words_command_writes_the_pack_file(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "packs"
    shutil.copytree(content.PACKS, folder)
    (folder / "sentences.toml").write_text(sentences.render({}, 1), encoding="utf-8")  # not what the shipped pack holds
    monkeypatch.setattr(content, "PACKS", folder)

    def ask(prompt, params):
        return {"json": {"sentences": [{"word": "bear", "text": "The bear is very sleepy."}]}, "model": "fake"}

    monkeypatch.setattr("strata_python.clients.models.ask", lambda prompt, app, role, **kw: ask(prompt, kw))
    assert cli.main(["words", "sentences", "bear", "--per", "1"]) == 0
    assert "version 2" in capsys.readouterr().out
    assert sentences.read(Path(folder / "sentences.toml")) == ({"bear": ["The bear is very sleepy."]}, 2)


def test_only_hear_and_find_records_the_sentences_pack() -> None:
    # No other kind says a sentence, so writing one must not stop their old rounds from rebuilding.
    assert [m for m in rounds.PLAYABLE if "words.sentences" in rounds.content_of(m)] == [Mode.HEAR_FIND]


def test_the_writer_asks_for_a_long_enough_answer_while_someone_waits() -> None:
    sent: list[dict[str, Any]] = []

    def ask(prompt: str, params: dict[str, Any]) -> dict[str, Any]:
        sent.append(params)
        return {"json": {"sentences": []}}

    sentences.write({}, {"bear": ("bear", "bears")}, [], ask=ask)
    assert (sent[0]["max_tokens"], sent[0]["priority"]) == (sentences.MAX_TOKENS, "high")


def test_the_writer_is_told_what_a_words_picture_is_one_of() -> None:
    assert "'bat' (in animals)" in sentences.prompt_for({"bat": ("bats", 3)}, {"bat": "animals"})
    assert "(in" not in sentences.prompt_for({"map": ("maps", 3)}, {"bat": "animals"})


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(syn.synthetic_templates_for_modes([Mode.HEAR_FIND])):
        yield
