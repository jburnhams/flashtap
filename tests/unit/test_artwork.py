"""Artwork a template names is asked of strata-etch: what it has counts as there and is drawn as `art:`."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

import pytest

from flashtap import artwork
from flashtap.pictures import ready
from flashtap.templates import runtime, wanted
from flashtap.templates.helpers import restore_icon_prefix

HAS = {"farm yard scene", "bendy straw"}


class _Etch(BaseHTTPRequestHandler):
    asked: ClassVar[list[Any]] = []

    def do_POST(self) -> None:
        items = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["items"]
        self.asked.append(items)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"available": [i["name"] in HAS for i in items]}).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def etch(monkeypatch: pytest.MonkeyPatch) -> Iterator[type[_Etch]]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Etch)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("FLASHTAP_ETCH_URL", f"http://127.0.0.1:{server.server_address[1]}")
    monkeypatch.setenv("FLASHTAP_ETCH_BROWSER_URL", "/etch/")
    _Etch.asked.clear()
    artwork.forget()
    yield _Etch
    server.shutdown()
    server.server_close()
    artwork.forget()


def test_approved_artwork_is_there_and_drawn(etch: type[_Etch]) -> None:
    assert runtime.drawable("scene:farm-yard") == "art:scene-farm-yard"
    assert runtime.drawable("picture:bendy-straw") == "art:picture-bendy-straw"
    assert restore_icon_prefix("bendy-straw") == "art:picture-bendy-straw"
    assert runtime.drawable("diagram:water-cycle") is None
    assert runtime.drawable("picture:dog") == restore_icon_prefix("dog") == "noto:dog"
    asked = len(etch.asked)
    assert artwork.shown("scene:farm-yard")
    assert len(etch.asked) == asked  # kept a while
    assert wanted.missing({"a": "scene:farm-yard", "b": "diagram:water-cycle"}, {})[0].ref == "diagram:water-cycle"
    assert ready.wanted({"picture": "art:scene-farm-yard"}) == [{"name": "farm yard scene"}]


def test_with_no_etch_there_is_no_artwork(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FLASHTAP_ETCH_BROWSER_URL", raising=False)
    artwork.forget()
    assert runtime.drawable("scene:farm-yard") is None


def test_an_etch_that_does_not_answer_is_no_artwork(etch: type[_Etch], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLASHTAP_ETCH_URL", "http://127.0.0.1:1")
    assert artwork.shown("scene:farm-yard") == ""
