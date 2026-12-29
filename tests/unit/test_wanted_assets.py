"""A template can name artwork that is not made yet: it drafts, and cannot go live until the artwork is there."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

import pytest
from sqlalchemy import Engine

from flashtap.cli import main
from flashtap.templates import api, runtime, wanted
from tests._synthetic import synthetic_templates_for_all_generators


def _spec(extensions: dict[str, Any]) -> dict[str, Any]:
    (base,) = [t for t in synthetic_templates_for_all_generators() if t.generator.ref == "strata.maths.measure_compare"]
    spec = base.model_dump(mode="json")
    spec["icon"] = {"picture": "picture:tadpole"}
    spec["extensions"] = extensions
    return spec


def test_a_draft_saves_with_artwork_still_to_make_and_cannot_publish(db_engine: Engine) -> None:
    spec = _spec({})
    draft = api.verify_spec(db_engine, spec, mode="draft")
    assert [i.message for i in draft.issues if i.code == "REF_UNKNOWN_PICTURE"] == []
    live = api.verify_spec(db_engine, spec, mode="publish")
    assert not live.ok
    assert any("picture:tadpole" in i.message for i in live.issues), live.issues
    assert draft.ok, draft.issues


def test_a_diagram_says_what_it_must_show() -> None:
    bare = _spec({"assets": {}})
    bare["icon"] = {"picture": "diagram:water-cycle"}
    assert [i.code for i in wanted.underspecified(bare)] == ["ASSET_UNDESCRIBED"]
    bare["extensions"]["assets"] = {
        "diagram:water-cycle": {"description": "The water cycle.", "requirements": ["an arrow for each change"]}
    }
    assert wanted.underspecified(bare) == []
    (item,) = wanted.missing(bare, {})
    assert (item.name, item.requirements) == ("water cycle", ("an arrow for each change",))
    assert "assets" not in wanted.for_verifier(bare)["extensions"]


class _Etch(BaseHTTPRequestHandler):
    """A strata-etch with two pages of requests and one picture awaiting approval, that keeps what it is sent."""

    sent: ClassVar[list[dict[str, Any]]] = []

    def _reply(self, body: object) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self) -> None:
        if self.path.startswith("/api/v1/picture/meta"):
            waiting = "name=river" in self.path
            self.send_response(404)
            self.end_headers()
            self.wfile.write(
                json.dumps({"detail": f"There is no {'approved ' if waiting else ''}picture of it."}).encode()
            )
        elif "after=" in self.path:
            self._reply({"items": [{"name": "newt"}], "next": None})
        else:
            self._reply({"items": [{"name": "Tadpole"}], "next": "7"})

    def do_POST(self) -> None:
        self.sent.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self._reply({})

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def etch() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Etch)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    _Etch.sent.clear()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()
    server.server_close()


def test_the_command_lists_what_is_wanted_and_asks_for_it_once(
    db_engine: Engine, etch: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    spec = _spec({"assets": {"scene:farm-yard": {"description": "A farm yard.", "requirements": ["three hens"]}}})
    spec["icon"] = {"picture": "picture:tadpole"}
    spec["title"] = "scene:farm-yard"
    saved, report = api.save_version(db_engine, spec["id"], api.SaveVersionIn(spec=spec, author="human"))
    assert saved is not None, report.issues
    monkeypatch.delenv("FLASHTAP_ETCH_URL", raising=False)
    monkeypatch.setattr("flashtap.learners.db.open_engine", lambda: db_engine)
    monkeypatch.setattr(db_engine, "dispose", lambda: None)

    assert main(["templates", "assets"]) == 0
    assert _Etch.sent == []
    assert "picture:tadpole" in capsys.readouterr().out
    assert main(["templates", "assets", "--template", spec["id"], "--request", "--etch", etch]) == 0
    assert [r["name"] for r in _Etch.sent] == ["farm yard scene"]
    assert "three hens" in _Etch.sent[0]["note"]
    with pytest.raises(ValueError, match="FLASHTAP_ETCH_URL"):
        main(["templates", "assets", "--request"])
    assert main(["templates", "assets", "--template", "no-such-template"]) == 0


def test_the_etch_address_must_be_a_web_one() -> None:
    with pytest.raises(ValueError, match="http"):
        wanted.request("file:///etc/passwd", "t", [])


def test_nothing_is_asked_twice_and_a_long_brief_is_kept_whole(etch: str) -> None:
    long = wanted.Wanted("scene:farm-yard", "scene", "farm yard", "A farm yard. " * 40, ("three hens",))
    pictures = [wanted.Wanted(f"picture:{n}", "picture", n) for n in ("newt", "river", "frog")]
    assert wanted.request(etch, "t", [*pictures, long]) == ["frog", "farm yard scene"]
    frog, scene = _Etch.sent
    assert "spec" not in frog
    assert len(scene["note"]) == wanted.NOTE_LIMIT
    assert scene["spec"] == {"kind": "illustration", "alt": long.description, "relations": ["three hens"]}


def test_a_tile_for_artwork_not_there_yet_shows_its_words() -> None:
    assert [runtime.drawable(r) for r in ("picture:sad-face", "diagram:water-cycle", "scene:farm-yard")] == [None] * 3
    assert runtime.drawable("picture:dog") == runtime.drawable("dog") == "noto:dog"
