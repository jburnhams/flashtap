"""`flashtap taxonomy coverage`, over real HTTP against a scripted strata-taxonomy (`http_server`)."""

import json
from typing import Any

import pytest
from strata_python.http_server import ScriptedServer

from flashtap import cli


def item(label: str, meaning: str, *, relation: str = "exact", **fields: str) -> dict[str, Any]:
    return {"id": label, "label": label, "meaning": meaning, "relation": relation, "fields": fields, "names": []}


def concept(word: str, meaning: str, level: int = 1, group: str = "things") -> dict[str, Any]:
    return item(word, meaning, group=group, level=str(level))


def serve(server: ScriptedServer, monkeypatch: pytest.MonkeyPatch) -> None:
    lists = {
        "key-concepts": [
            concept("Cat", "m-cat", group="animals"),  # by meaning and by name
            concept("rooster", "", group="animals"),  # no meaning to compare: a picture word's alias
            concept("feline", "m-cat", level=2),  # by meaning alone, through the shared catalogue
            concept("dog", "m-follow", level=2),  # the dog's name, but it means something else
            concept("medal", "m-medal", level=2),  # only a kind of medal is shared: broad, so missing
            concept("gold", "", level=3),  # a search keyword names no picture
            concept("zyzzyva", "m-weevil", level=3),  # nobody has it
            concept("sheep", "m-sheep", group="animals"),  # by the picture word, though its picture is a ewe
        ],
        "picture-words": [item("sheep", "m-sheep")],
        "pictures": [
            item("cat", "m-cat", name="cat"),
            item("ewe", "m-ewe", name="ewe"),
            item("dog", "m-dog", name="dog"),
            item("1st place medal", "m-medal", relation="broad", name="1st place medal"),
            item("unheld", "m-weevil", name="a picture flashtap has not got"),
        ],
    }
    meanings = {
        "m-medal": {"id": "m-medal", "part_of_speech": "noun", "words": ["medal"], "definition": "an award"},
    }
    for name, items in lists.items():
        body = {"name": name, "version": f"v-{name}", "items": items, "meanings": meanings}
        server.route("GET", f"/api/v1/lists/{name}", body)
    monkeypatch.setenv("STRATA_TAXONOMY_URL", server.url)


def test_what_there_is_no_picture_of(
    http_server: ScriptedServer, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    serve(http_server, monkeypatch)
    assert cli.main(["taxonomy", "missing", "--json"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert [m["word"] for m in got["missing"]] == ["dog", "medal", "gold", "zyzzyva"]
    assert got["missing"][1]["definition"] == "an award"
    assert got["wanted"] == 8
    assert got["levels"] == [
        {"level": 1, "covered": 3, "total": 3},
        {"level": 2, "covered": 1, "total": 3},
        {"level": 3, "covered": 0, "total": 2},
    ]
    assert (got["word_list"], got["version"]) == ("key-concepts", "v-key-concepts")


def test_a_level_and_a_group_as_text(
    http_server: ScriptedServer, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    serve(http_server, monkeypatch)
    assert cli.main(["taxonomy", "missing", "--level", "2", "--group", "things"]) == 0
    assert capsys.readouterr().out == (
        "2 of the 3 on key-concepts have no picture.\n  level 2: 1/3 covered\n  things (2): dog, medal\n"
    )


def test_an_unknown_group_is_a_clean_error(
    http_server: ScriptedServer, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    serve(http_server, monkeypatch)
    assert cli.main(["taxonomy", "missing", "--group", "bdoy"]) == 1
    got = capsys.readouterr()
    assert got.out == ""
    assert got.err == "flashtap taxonomy: no group 'bdoy' on key-concepts; it has animals, things\n"


def test_a_refusing_service_is_a_clean_error(
    http_server: ScriptedServer, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    http_server.route("GET", "/api/v1/lists/key-concepts", {"detail": "no such list"}, status=404)
    monkeypatch.setenv("STRATA_TAXONOMY_URL", http_server.url)
    assert cli.main(["taxonomy", "missing"]) == 1
    got = capsys.readouterr()
    assert got.out == ""
    assert got.err.startswith(f"flashtap taxonomy: strata-taxonomy at {http_server.url} did not answer:")
