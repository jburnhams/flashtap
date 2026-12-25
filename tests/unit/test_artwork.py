"""Approved artwork a template names is copied into the package, and then it counts as there and is drawn."""

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from flashtap import artwork
from flashtap.templates import runtime, seed
from flashtap.templates.helpers import restore_icon_prefix


class _Etch(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        ok = "name=farm+yard+scene" in self.path or "name=bendy+straw" in self.path
        self.send_response(200 if ok else 404)
        self.end_headers()
        self.wfile.write(b"<svg/>" if ok else b"{}")

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def held(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    tmp_path = tmp_path / "art"
    tmp_path.mkdir()
    monkeypatch.setattr(artwork, "DIR", tmp_path)
    (tmp_path / "scene-gone.svg").write_text("<svg/>")
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Etch)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    refs = ["scene:farm-yard", "picture:bendy-straw", "diagram:water-cycle"]
    assert artwork.fetch(url, refs, tmp_path) == ["picture:bendy-straw", "scene:farm-yard"]
    seed.catalogue_assets.cache_clear()
    yield tmp_path
    server.shutdown()
    server.server_close()
    artwork.held.cache_clear()
    seed.catalogue_assets.cache_clear()


def test_approved_artwork_is_there_and_drawn(held: Path) -> None:
    assert sorted(p.name for p in held.iterdir()) == ["picture-bendy-straw.svg", "scene-farm-yard.svg"]
    assert {"scene:farm-yard", "picture:bendy-straw", "bendy-straw"} <= set(seed.catalogue_assets())
    assert runtime.drawable("scene:farm-yard") == "art:scene-farm-yard"
    assert runtime.drawable("picture:bendy-straw") == "art:picture-bendy-straw"
    assert restore_icon_prefix("bendy-straw") == "art:picture-bendy-straw"
    assert runtime.drawable("diagram:water-cycle") is None
    assert runtime.drawable("picture:dog") == restore_icon_prefix("dog") == "noto:dog"


def test_the_etch_address_must_be_a_web_one() -> None:
    with pytest.raises(ValueError, match="http"):
        artwork.fetch("file:///etc", [])
